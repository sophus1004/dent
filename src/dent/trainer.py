"""학습 프로세스 (python -m dent.trainer <spec.json>): 문장 분류 모델을 이 PC의 장치에서 미세 조정한다.

PyTorch는 여기와 모델 서버에서만 불러온다. 작업 실행기(system/training.run_trainer)가 이 프로세스를 띄우고,
여기는 진행을 한 줄에 JSON 하나로 낸다({"phase", "done", "total", …}). 실패하면 'error: 까닭' 한 줄을 내고 1로 끝난다.

하는 일 (spec이 정한다):
1. 폴드마다: 다른 폴드로 학습하고 그 폴드를 검증으로 써서 검증 손실이 나빠지면 멈춘다(조기 종료).
   그 폴드의 예측(교차 검증 예측, OOF)을 모은다. 모델이 틀린 문장을 찾고, 설정 찾기에서 후보를 견주는 데 쓴다.
2. 마지막: 평가셋 밖 모든 줄로, 폴드들이 고른 에폭 수(중간값)만큼 학습하고 평가셋을 예측한다. 모델 파일을 남긴다.
설정 찾기는 folds_to_run(돌 폴드)과 final=false로 몇 폴드만 돌고 마지막 학습 없이 그 폴드의 예측만 돌려준다.
메모리 확인(probe=true)은 가장 긴 문장들로 배치 하나를 PROBE_STEPS걸음 돌려 최대 메모리를 재고, 메모리가 모자라면
실패 대신 {"ok": false}를 돌려준다(부른 쪽이 배치를 줄여 다시 본다).
학습하는 층(unfreeze, 전체면 모든 층)과 분류 머리를 학습하고 임베딩은 얼린다. 학습률은 워밍업 뒤 0까지 선형으로 줄인다.
"""

import json
import math
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any

# 결과 파일 이름 (system/training.RESULT_FILE_NAME과 같다)
RESULT_FILE_NAME = "result.json"

# 진행을 내는 간격(학습 걸음 수). 너무 잦으면 작업 기록이 바빠진다.
PROGRESS_EVERY_STEPS = 5

# 예측할 때 한 번에 넣는 줄 수
PREDICT_BATCH = 64

# 학습률 워밍업 몫: 처음 이만큼의 걸음 동안 0에서 정한 학습률까지 올린다(큰 인코더 미세 조정의 흔한 값).
WARMUP_SHARE = 0.06

# 메모리 확인의 걸음 수: 옵티마이저 상태가 처음 걸음에 잡히므로 두 걸음을 돌려 학습 중의 모양을 본다.
PROBE_STEPS = 2


def emit(message: dict[str, Any]) -> None:
    """진행 한 줄을 낸다(작업 실행기가 한 줄씩 읽는다)."""
    print(json.dumps(message, ensure_ascii=False), flush=True)


def fail(reason: str) -> int:
    """실패 한 줄을 내고 끝남 코드 1을 돌려준다."""
    print(f"error: {reason}", flush=True)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        return fail("학습 설정 파일을 주세요.")
    spec_path = Path(args[0])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    try:
        result = train(spec, out_dir=spec_path.parent)
    except Exception as error:  # noqa: BLE001 - 어떤 오류든 까닭 한 줄로 알린다
        message = str(error)
        if "out of memory" in message.lower():
            return fail(f"장치 메모리가 모자랍니다({spec.get('device')}). 다른 장치를 고르세요.")
        return fail(message.splitlines()[0][:300] if message else type(error).__name__)
    (spec_path.parent / RESULT_FILE_NAME).write_text(json.dumps(result), encoding="utf-8")
    return 0


def train(spec: dict[str, Any], *, out_dir: Path) -> dict[str, Any]:
    """spec대로 학습하고 결과(폴드 예측 · 평가셋 예측 · 곡선 · 에폭 · 시간)를 돌려준다."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    from transformers.utils import logging as transformers_logging

    transformers_logging.disable_progress_bar()
    transformers_logging.set_verbosity_error()

    started = time.monotonic()
    device = str(spec["device"])
    seed = int(spec.get("seed", 42))
    random.seed(seed)
    torch.manual_seed(seed)
    texts: list[str] = spec["texts"]
    labels: list[int] = spec["labels"]
    split: list[int] = spec["split"]
    folds = int(spec["folds"])
    # 돌 폴드(설정 찾기는 몇 폴드만)와 마지막 학습을 할지
    folds_to_run = [int(fold) for fold in spec.get("folds_to_run") or range(folds)]
    is_final = bool(spec.get("final", True))
    num_labels = int(spec["num_labels"])
    base = spec["base"]

    emit({"phase": "load", "done": 0, "total": 1})
    tokenizer = AutoTokenizer.from_pretrained(base, local_files_only=True)
    encoded = tokenizer(texts, truncation=True, max_length=int(spec["max_len"]))["input_ids"]

    pool = [i for i, part in enumerate(split) if part >= 0]
    eval_rows = [i for i, part in enumerate(split) if part < 0]
    batch_size = int(spec["batch"])
    max_epochs = int(spec["epochs"])
    fold_steps = [
        math.ceil(sum(1 for i in pool if split[i] != fold) / batch_size) for fold in range(folds)
    ]
    final_steps_per_epoch = math.ceil(len(pool) / batch_size)
    # 진행 분모: 도는 폴드마다 최대 에폭 + 마지막 학습 최대 에폭 (조기 종료하면 그만큼 뺀다)
    total_steps = max_epochs * (
        sum(fold_steps[fold] for fold in folds_to_run) + (final_steps_per_epoch if is_final else 0)
    )
    state = {"done": 0, "total": total_steps}
    # 학습하는 동안 장치가 가장 많이 쓴 메모리(바이트). 메모리 어림을 실제 값으로 맞추려고 결과에 싣는다.
    peak = {"bytes": 0}

    def note_memory() -> None:
        if device == "mps":
            used = int(torch.mps.driver_allocated_memory())
        elif device.startswith("cuda"):
            used = int(torch.cuda.max_memory_allocated(device))
        else:
            used = 0
        peak["bytes"] = max(peak["bytes"], used)

    def new_model() -> Any:
        model = AutoModelForSequenceClassification.from_pretrained(
            base,
            num_labels=num_labels,
            local_files_only=True,
            # Apple GPU의 빠른 어텐션은 드롭아웃을 받지 않아 거기서만 어텐션 드롭아웃을 끈다(다른 드롭아웃은 그대로).
            **({"attention_probs_dropout_prob": 0.0} if device == "mps" else {}),
        )
        for parameter in model.base_model.parameters():
            parameter.requires_grad = False
        layers = model.base_model.encoder.layer
        for layer in layers[len(layers) - int(spec["unfreeze"]) :]:
            for parameter in layer.parameters():
                parameter.requires_grad = True
        for parameter in model.classifier.parameters():
            parameter.requires_grad = True
        # BERT 계열은 풀러(첫 토큰 → 분류기 앞 층)를 거쳐 분류하므로 풀러도 학습한다(XLM-R 분류 모델에는 없다).
        pooler = getattr(model.base_model, "pooler", None)
        if pooler is not None:
            for parameter in pooler.parameters():
                parameter.requires_grad = True
        return model.to(device)

    def batches(rows: list[int], *, shuffle: bool) -> list[list[int]]:
        order = list(rows)
        if shuffle:
            random.shuffle(order)
        else:
            # 예측은 길이가 비슷한 줄끼리 묶어 패딩을 줄인다.
            order.sort(key=lambda i: len(encoded[i]))
        size = batch_size if shuffle else PREDICT_BATCH
        return [order[start : start + size] for start in range(0, len(order), size)]

    def tensors(rows: list[int]) -> tuple[Any, Any]:
        padded = tokenizer.pad({"input_ids": [encoded[i] for i in rows]}, return_tensors="pt")
        return padded["input_ids"].to(device), padded["attention_mask"].to(device)

    def run_epoch(model: Any, optimizer: Any, scheduler: Any, rows: list[int], phase: str) -> float:
        model.train()
        total = 0.0
        count = 0
        for batch in batches(rows, shuffle=True):
            ids, mask = tensors(batch)
            target = torch.tensor([labels[i] for i in batch], device=device)
            output = model(input_ids=ids, attention_mask=mask, labels=target)
            optimizer.zero_grad()
            output.loss.backward()
            optimizer.step()
            scheduler.step()
            note_memory()
            total += float(output.loss.item()) * len(batch)
            count += len(batch)
            state["done"] += 1
            if state["done"] % PROGRESS_EVERY_STEPS == 0:
                emit({"phase": phase, "done": state["done"], "total": state["total"]})
        return total / max(count, 1)

    def predict(model: Any, rows: list[int]) -> tuple[dict[int, list[float]], float]:
        model.eval()
        probabilities: dict[int, list[float]] = {}
        loss_sum = 0.0
        with torch.inference_mode():
            for batch in batches(rows, shuffle=False):
                ids, mask = tensors(batch)
                logits = model(input_ids=ids, attention_mask=mask).logits.float()
                target = torch.tensor([labels[i] for i in batch], device=device)
                loss_sum += float(
                    torch.nn.functional.cross_entropy(logits, target, reduction="sum")
                )
                for i, row in zip(batch, torch.softmax(logits, dim=-1).cpu().tolist(), strict=True):
                    probabilities[i] = [round(value, 5) for value in row]
        return probabilities, loss_sum / max(len(rows), 1)

    def optimizer_for(model: Any) -> Any:
        trainable = [parameter for parameter in model.parameters() if parameter.requires_grad]
        return torch.optim.AdamW(trainable, lr=float(spec["lr"]), weight_decay=0.01)

    def schedule_for(optimizer: Any, steps_per_epoch: int) -> Any:
        """워밍업 뒤 최대 에폭 끝에서 0이 되게 선형으로 줄이는 학습률 일정.

        마지막 학습도 최대 에폭 기준으로 줄여, 폴드들이 고른 에폭에서 폴드와 같은 학습률을 지나게 한다.
        """
        total = max(1, max_epochs * steps_per_epoch)
        warmup = max(1, math.ceil(total * WARMUP_SHARE))

        def factor(step: int) -> float:
            if step < warmup:
                return (step + 1) / warmup
            return max(0.0, (total - step) / max(1, total - warmup))

        return torch.optim.lr_scheduler.LambdaLR(optimizer, factor)

    def release(model: Any) -> None:
        del model
        if device == "mps":
            torch.mps.empty_cache()
        elif device.startswith("cuda"):
            torch.cuda.empty_cache()

    if spec.get("probe"):
        return probe(
            spec,
            model_of=new_model,
            optimizer_of=optimizer_for,
            tensors=tensors,
            pool=pool,
            labels=labels,
            encoded=encoded,
            batch_size=batch_size,
            device=device,
            note_memory=note_memory,
            peak=peak,
            started=started,
        )

    oof: dict[int, list[float]] = {}
    best_epochs: list[int] = []
    curve: dict[str, list[float]] = {"train": [], "valid": []}
    patience = int(spec.get("patience", 1))
    fold_losses: list[float] = []
    for fold in folds_to_run:
        train_rows = [i for i in pool if split[i] != fold]
        valid_rows = [i for i in pool if split[i] == fold]
        model = new_model()
        optimizer = optimizer_for(model)
        scheduler = schedule_for(optimizer, fold_steps[fold])
        best_loss = math.inf
        best_probs: dict[int, list[float]] = {}
        best_epoch = 1
        bad = 0
        for epoch in range(1, max_epochs + 1):
            train_loss = run_epoch(
                model, optimizer, scheduler, train_rows, f"fold {fold + 1}/{folds}"
            )
            probs, valid_loss = predict(model, valid_rows)
            if fold == folds_to_run[0]:
                curve["train"].append(round(train_loss, 4))
                curve["valid"].append(round(valid_loss, 4))
            if valid_loss < best_loss:
                best_loss, best_probs, best_epoch, bad = valid_loss, probs, epoch, 0
            else:
                bad += 1
                if bad > patience:
                    # 남은 에폭의 걸음은 하지 않으므로 진행 분모에서 뺀다.
                    state["total"] -= (max_epochs - epoch) * fold_steps[fold]
                    break
        oof.update(best_probs)
        best_epochs.append(best_epoch)
        fold_losses.append(round(best_loss, 4))
        release(model)

    if not is_final:
        # 설정 찾기: 돈 폴드의 예측 · 에폭 · 검증 손실만 돌려준다.
        emit({"phase": "done", "done": state["total"], "total": state["total"]})
        return {
            "probabilities": [oof.get(i) for i in range(len(texts))],
            "best_epochs": best_epochs,
            "fold_losses": fold_losses,
            "seconds": round(time.monotonic() - started, 1),
            "peak_bytes": peak["bytes"],
        }

    final_epochs = max(1, round(statistics.median(best_epochs))) if best_epochs else max_epochs
    state["total"] -= (max_epochs - final_epochs) * final_steps_per_epoch
    model = new_model()
    optimizer = optimizer_for(model)
    scheduler = schedule_for(optimizer, final_steps_per_epoch)
    train_accuracy_rows = pool
    for _epoch in range(final_epochs):
        run_epoch(model, optimizer, scheduler, pool, "final")
    eval_probs, eval_loss = predict(model, eval_rows) if eval_rows else ({}, 0.0)
    train_probs, _ = predict(model, train_accuracy_rows)
    train_correct = sum(
        1
        for i, row in train_probs.items()
        if max(range(num_labels), key=row.__getitem__) == labels[i]
    )
    if spec.get("save_model", True):
        # 반 정밀도로 남겨 파일을 절반으로 줄인다(분류 예측에는 차이가 없다).
        target = out_dir / "model"
        model.to(torch.float16).save_pretrained(target)
        tokenizer.save_pretrained(target)
    release(model)
    emit({"phase": "done", "done": state["total"], "total": state["total"]})
    probabilities = [oof.get(i) or eval_probs.get(i) for i in range(len(texts))]
    return {
        "probabilities": probabilities,
        "curve": curve,
        "best_epochs": best_epochs,
        "final_epochs": final_epochs,
        "eval_loss": round(eval_loss, 4),
        "train_accuracy": round(train_correct / max(len(train_accuracy_rows), 1), 4),
        "seconds": round(time.monotonic() - started, 1),
        "peak_bytes": peak["bytes"],
    }


def probe(
    spec: dict[str, Any],
    *,
    model_of: Any,
    optimizer_of: Any,
    tensors: Any,
    pool: list[int],
    labels: list[int],
    encoded: list[list[int]],
    batch_size: int,
    device: str,
    note_memory: Any,
    peak: dict[str, int],
    started: float,
) -> dict[str, Any]:
    """메모리 확인: 가장 긴 batch_size개 문장(최대 길이로 잘린 채)으로 PROBE_STEPS걸음 학습해 최대 메모리를 잰다.

    배치는 늘 그 안에서 가장 긴 줄에 맞춰 채워지므로, 가장 긴 문장들의 배치가 학습 중 가장 큰 배치다.
    메모리가 모자라면 {"ok": false}를 돌려준다(다른 오류는 그대로 던진다).
    """
    import torch

    rows = sorted(pool, key=lambda index: len(encoded[index]), reverse=True)[:batch_size]
    emit({"phase": "probe", "done": 0, "total": PROBE_STEPS})
    model = model_of()
    optimizer = optimizer_of(model)
    model.train()
    try:
        for step in range(1, PROBE_STEPS + 1):
            ids, mask = tensors(rows)
            target = torch.tensor([labels[index] for index in rows], device=device)
            output = model(input_ids=ids, attention_mask=mask, labels=target)
            optimizer.zero_grad()
            output.loss.backward()
            optimizer.step()
            note_memory()
            emit({"phase": "probe", "done": step, "total": PROBE_STEPS})
    except RuntimeError as error:
        if "out of memory" not in str(error).lower():
            raise
        return {
            "ok": False,
            "peak_bytes": peak["bytes"],
            "tokens": max((len(encoded[index]) for index in rows), default=0),
            "seconds": round(time.monotonic() - started, 1),
        }
    return {
        "ok": True,
        "peak_bytes": peak["bytes"],
        "tokens": max((len(encoded[index]) for index in rows), default=0),
        "seconds": round(time.monotonic() - started, 1),
    }


if __name__ == "__main__":
    raise SystemExit(main())
