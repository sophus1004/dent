"""학습 테스트: 시작 조건(바탕 모델 · 장치 · Jev · 도는 도우미), 자동 개선(학습 → 틀린 것 나누기 → 데이터 탓 절반 고치기 →
다시 학습 → 나빠지면 되돌림 → 가장 좋은 판을 쓰는 모델로), 한 번 학습, 멈추기, 판 읽기 · 쓰는 모델 바꾸기,
데이터 탭의 '모델이 틀린 것' 거르기.

학습 프로세스는 PyTorch 없이 도는 가짜다: '엉뚱'이 든 문장(라벨 가, 사실은 나)을 '나' 0.95로 예측하고,
평가셋에서는 회차마다 정해 둔 수만큼(DENT_FAKE_EVAL_WRONG) 다른 라벨로 틀린다. Jev는 '엉뚱'이면 '나' 0.9를 고른다.
"""

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import status
from sqlalchemy import select

from dent.modules.classification import training
from dent.modules.classification.jobs import run_training_job
from dent.modules.classification.models import ModelPrediction, Record
from dent.system import connections as connections_service
from dent.system import helper as helper_service
from dent.system import jobs
from dent.system import training as system_training
from dent.system.config import get_settings
from dent.system.devices import Device
from dent.system.models import (
    ConnectionRole,
    HelperEvent,
    HelperEventKind,
    HelperRun,
    HelperRunStatus,
    JobStatus,
    TrainingStatus,
)
from tests.modules.classification.helpers import Row
from tests.system.helpers import JEV_URL

API = "/api/v1/classification"

WRONG_LABEL = "엉뚱"

ROWS = [
    *[Row(f"가 쪽 평범한 문장 {index}", "가") for index in range(30)],
    *[Row(f"나 쪽 평범한 문장 {index}", "나") for index in range(30)],
    # 라벨을 '가'로 잘못 단 '나' 문장
    *[Row(f"{WRONG_LABEL}하게 단 나 문장 {index}", "가") for index in range(10)],
]

FAKE_TRAINER = """
import json, os, sys
from pathlib import Path
spec_path = Path(sys.argv[1])
spec = json.loads(spec_path.read_text())
state = Path(os.environ["DENT_FAKE_TRAINER_DIR"])
counter = state / "count"
n = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(n))
schedule = [int(x) for x in os.environ["DENT_FAKE_EVAL_WRONG"].split(",")]
eval_wrong = schedule[min(n, len(schedule)) - 1]
num = spec["num_labels"]
probabilities = []
wrong_left = eval_wrong
for step in range(1, 4):
    print(json.dumps({"phase": "fold 1/1", "done": step, "total": 3}), flush=True)
for text, label, part in zip(spec["texts"], spec["labels"], spec["split"]):
    predicted, prob = label, 0.9
    if "엉뚱" in text:
        predicted, prob = 1, 0.95
    elif part < 0 and wrong_left > 0:
        predicted, prob = (label + 1) % num, 0.6
        wrong_left -= 1
    row = [(1 - prob) / (num - 1)] * num
    row[predicted] = prob
    probabilities.append(row)
(spec_path.parent / "model").mkdir(exist_ok=True)
(spec_path.parent / "result.json").write_text(json.dumps({
    "probabilities": probabilities,
    "curve": {"train": [0.9, 0.4], "valid": [0.8, 0.5]},
    "best_epochs": [2],
    "final_epochs": 2,
    "train_accuracy": 1.0,
    "seconds": 1.0,
}))
"""

TRAINER_COMMAND = [sys.executable, "-c", FAKE_TRAINER]


def fake_jev() -> httpx.MockTransport:
    """'엉뚱'이 든 문장은 '나' 0.9, 나머지는 '가' 0.95를 고르는 가짜 Jev."""

    def reply(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        choice, prob = ("나", 0.9) if WRONG_LABEL in body["state"]["text"] else ("가", 0.95)
        other = "가" if choice == "나" else "나"
        answer = {
            "type": "choice",
            "choice": choice,
            "probabilities": {choice: prob, other: 1 - prob},
            "confidence": 0.8,
        }
        return httpx.Response(
            200, json={"model": "laya", "answers": {name: answer for name in body["questions"]}}
        )

    return httpx.MockTransport(reply)


@pytest.fixture
def fake_base(monkeypatch, tmp_path) -> Path:
    """바탕 모델 폴더와 학습 패키지가 있는 것처럼 둔다(가짜 학습 프로세스는 읽지 않는다)."""
    monkeypatch.setattr(system_training, "base_model_folder", lambda _settings: tmp_path)
    monkeypatch.setattr(system_training, "missing_packages", list)
    return tmp_path


def schedule(monkeypatch, tmp_path, eval_wrong: str) -> None:
    """가짜 학습 프로세스가 회차마다 평가셋에서 틀릴 수."""
    state = tmp_path / "fake-trainer"
    state.mkdir(exist_ok=True)
    monkeypatch.setenv("DENT_FAKE_TRAINER_DIR", str(state))
    monkeypatch.setenv("DENT_FAKE_EVAL_WRONG", eval_wrong)


async def _connect_jev(db_session) -> None:
    await connections_service.save_connection(
        db_session, role=ConnectionRole.JEV, base_url=JEV_URL, model=None
    )


async def _start(client, dataset_id: int, **body: Any) -> int:
    payload = {"device": "cpu", "mode": "auto", "minutes": 0, **body}
    response = await client.post(f"{API}/datasets/{dataset_id}/training", json=payload)
    assert response.status_code == status.HTTP_201_CREATED, response.text
    return response.json()["id"]


async def _run(db_session, run_id: int) -> None:
    """작업 실행기처럼 실행의 작업을 처리 함수에 넘긴다."""
    run = await helper_service.get_run(db_session, run_id=run_id)
    assert run.job_id is not None
    job = await jobs.get_job(db_session, job_id=run.job_id)
    await run_training_job(job, jev_transport=fake_jev(), command=TRAINER_COMMAND)


async def _labels_of(db_session, record_ids: list[int]) -> dict[int, str]:
    rows = await db_session.execute(
        select(Record.id, Record.label_id)
        .where(Record.id.in_(record_ids))
        .execution_options(populate_existing=True)
    )
    return dict(rows.all())


# ---------- 자동 개선 ----------


async def test_auto_training_fixes_data_rolls_back_a_worse_round_and_uses_the_best(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 평가셋 틀림 2 → 1(나아짐) → 6(새로 틀림 5 · 나빠짐 · 되돌림) → 6(또 나빠짐 → 멈춤)
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "2,1,6,6")
    run_id = await _start(client, made.dataset.id)

    # 실행
    await _run(db_session, run_id)

    # 확인: 판마다 결정과 쓰는 모델
    models = list(
        reversed(await system_training.list_models(db_session, dataset_id=made.dataset.id))
    )
    assert [model.status for model in models] == [TrainingStatus.DONE] * len(models)
    assert [model.kept for model in models][:3] == [True, True, False]
    used = await system_training.used_model(db_session, dataset_id=made.dataset.id)
    assert used is not None and used.number == 2
    assert models[0].metrics["counts"]["data"] > 0

    # 확인: #1 뒤 고친 것은 남고, #2 뒤 고친 것은 #3이 나빠져 되돌렸다
    na = made.labels["나"].id
    ga = made.labels["가"].id
    first_fixed = models[0].fixes["records"]
    second_fixed = models[1].fixes["records"]
    assert first_fixed and second_fixed
    assert set(first_fixed).isdisjoint(second_fixed)
    labels = await _labels_of(db_session, [*first_fixed, *second_fixed])
    assert {labels[record_id] for record_id in first_fixed} == {na}
    assert {labels[record_id] for record_id in second_fixed} == {ga}
    assert models[1].fixes["reverted"] == len(second_fixed)

    # 확인: 실행은 보고로 끝나고 작업도 끝났다
    run = await helper_service.get_run(db_session, run_id=run_id)
    assert run.status == HelperRunStatus.DONE
    kinds = list(
        await db_session.scalars(select(HelperEvent.kind).where(HelperEvent.run_id == run_id))
    )
    assert HelperEventKind.REPORT.value in kinds
    assert HelperEventKind.HOLD.value in kinds
    job = await jobs.get_job(db_session, job_id=run.job_id)
    assert job.status == JobStatus.DONE


async def test_auto_training_keeps_the_fixes_when_the_drop_is_within_chance(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 평가셋 틀림 2 → 1 → 3(F1은 내리지만 새로 틀림 2 · 새로 맞힘 0이라 우연 범위)
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "2,1,3,3")
    run_id = await _start(client, made.dataset.id)

    # 실행
    await _run(db_session, run_id)

    # 확인: 되돌리지 않고 #2 뒤 고친 라벨이 남는다
    models = list(
        reversed(await system_training.list_models(db_session, dataset_id=made.dataset.id))
    )
    assert [model.kept for model in models][:3] == [True, True, True]
    assert "reverted" not in models[1].fixes
    second_fixed = models[1].fixes["records"]
    labels = await _labels_of(db_session, second_fixed)
    assert {labels[record_id] for record_id in second_fixed} == {made.labels["나"].id}
    used = await system_training.used_model(db_session, dataset_id=made.dataset.id)
    assert used is not None and used.number == 2


def test_sign_test_p_is_small_only_when_new_mistakes_clearly_outnumber():
    # 실행 · 확인
    assert training.sign_test_p(0, 0) == 1.0
    assert training.sign_test_p(1, 2) == 0.5
    assert training.sign_test_p(0, 5) == 1 / 32
    assert training.sign_test_p(3, 0) == 1.0
    assert training.sign_test_p(1, 6) <= training.ROLLBACK_P < training.sign_test_p(1, 5)


async def test_auto_training_fixes_only_half_of_the_data_blame_each_round(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 평가셋 점수는 그대로(나아지지 않음 두 번에서 멈춘다)
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id)

    # 실행
    await _run(db_session, run_id)

    # 확인: 첫 판의 데이터 탓 가운데 절반(올림)만 고쳤다
    first = (await system_training.list_models(db_session, dataset_id=made.dataset.id))[-1]
    found = first.fixes["found"]
    assert first.fixes["relabel"] == -(-found // 2)
    run = await helper_service.get_run(db_session, run_id=run_id)
    assert run.status == HelperRunStatus.DONE


async def test_once_training_makes_one_model_without_fixing(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: Jev 없이 한 번 학습
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id, mode="once")

    # 실행
    await _run(db_session, run_id)

    # 확인: 판 하나 · 쓰는 모델 · 고친 것 없음 · Jev 없이 확신한 틀림은 애매(사람 확인)
    models = await system_training.list_models(db_session, dataset_id=made.dataset.id)
    assert [model.number for model in models] == [1]
    assert models[0].is_used
    assert models[0].fixes == {}
    assert models[0].metrics["counts"]["data"] == 0
    assert models[0].metrics["counts"]["unsure"] > 0
    assert models[0].score is not None
    assert models[0].metrics["per_label"]


async def test_manual_settings_reach_the_trainer_and_the_model_record(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 층 · 학습률 · 에폭 · 배치 · 길이 · 겹을 직접 정하고 한 번 학습
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    manual = {"unfreeze": 8, "lr": 2e-5, "epochs": 3, "batch": 8, "max_len": 128, "folds": 3}
    run_id = await _start(client, made.dataset.id, mode="once", settings=manual)

    # 실행
    await _run(db_session, run_id)

    # 확인: 판의 설정과 학습 프로세스에 넘긴 설정이 직접 정한 값이다
    [model] = await system_training.list_models(db_session, dataset_id=made.dataset.id)
    assert {key: model.settings[key] for key in manual} == manual
    assert model.settings["manual"] == list(manual)
    folder = system_training.model_folder(get_settings(), dataset_id=made.dataset.id, number=1)
    spec = json.loads((folder / system_training.SPEC_FILE_NAME).read_text())
    assert {key: spec[key] for key in manual} == manual
    assert set(spec["split"]) == {-1, 0, 1, 2}


async def test_auto_settings_leave_the_model_record_without_manual_fields(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 설정을 비우고(자동) 한 번 학습
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id, mode="once", settings=None)

    # 실행
    await _run(db_session, run_id)

    # 확인: 학습 도우미의 값(전체 층 · 학습률 · cpu 배치 16)이고 직접 정한 칸이 없다
    [model] = await system_training.list_models(db_session, dataset_id=made.dataset.id)
    assert model.settings["unfreeze"] == system_training.BASE_MODEL_LAYERS
    assert model.settings["lr"] == training.LEARNING_RATE
    assert model.settings["batch"] == training.BATCH_BY_KIND["cpu"]
    assert model.settings["manual"] == []


async def test_training_plan_reestimates_memory_and_time_for_manual_settings(
    client, make_dataset, fake_base
):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행: 자동 계획, 위 2층만으로 직접 정한 계획, 긴 길이로 직접 정한 계획
    url = f"{API}/datasets/{made.dataset.id}/training/plan"
    auto = await client.get(url)
    fewer = await client.get(url, params={"unfreeze": 2})
    longer = await client.get(url, params={"max_len": 512})

    # 확인: 직접 정한 칸만 바뀌고, 메모리 · 시간 어림이 그만큼 줄거나 는다
    assert auto.status_code == fewer.status_code == longer.status_code == status.HTTP_200_OK
    auto_plan, fewer_plan, longer_plan = auto.json(), fewer.json(), longer.json()
    assert auto_plan["manual"] == [] and auto_plan["settings"] == auto_plan["auto"]
    assert fewer_plan["manual"] == ["unfreeze"]
    assert fewer_plan["settings"]["unfreeze"] == 2
    assert fewer_plan["auto"]["unfreeze"] == auto_plan["auto"]["unfreeze"]
    assert fewer_plan["settings"]["lr"] == auto_plan["settings"]["lr"]

    def cpu_row(plan: dict) -> dict:
        return next(row for row in plan["devices"] if row["key"] == "cpu")

    assert cpu_row(fewer_plan)["need_bytes"] < cpu_row(auto_plan)["need_bytes"]
    assert cpu_row(fewer_plan)["seconds"] < cpu_row(auto_plan)["seconds"]
    assert cpu_row(longer_plan)["need_bytes"] > cpu_row(auto_plan)["need_bytes"]
    assert cpu_row(longer_plan)["seconds"] > cpu_row(auto_plan)["seconds"]
    manual_plan = longer_plan
    assert set(manual_plan["choices"]) == {"unfreeze", "lr", "folds"}
    assert set(manual_plan["ranges"]) == set(training.SETTING_KEYS)
    assert manual_plan["ranges"]["epochs"] == list(system_training.EPOCHS_RANGE)
    assert manual_plan["device_auto"]["cpu"]["batch"] == training.BATCH_BY_KIND["cpu"]
    assert manual_plan["device_auto"]["cpu"]["unfreeze"] == system_training.BASE_MODEL_LAYERS


def test_device_plan_trains_all_layers_where_they_fit_and_fewer_on_a_small_gpu():
    # 준비: 넉넉한 GPU · 작은 GPU · CPU
    gib = 1024**3
    devices = [
        Device(
            key="cuda:0", label="GPU 0", name="큰 GPU", total_bytes=48 * gib, free_bytes=40 * gib
        ),
        Device(
            key="cuda:1", label="GPU 1", name="작은 GPU", total_bytes=8 * gib, free_bytes=7 * gib
        ),
        Device(key="cpu", label="CPU", name="16코어", total_bytes=64 * gib, free_bytes=40 * gib),
    ]

    # 실행
    rows, device_auto = training.device_plan(devices, pool_rows=1_000, longest_chars=60, manual={})

    # 확인: 큰 GPU · CPU는 전체 층, 작은 GPU는 들어가는 만큼만이고 여전히 GPU를 권한다
    by_key = {row.key: row for row in rows}
    assert device_auto["cuda:0"].unfreeze == system_training.BASE_MODEL_LAYERS
    assert device_auto["cpu"].unfreeze == system_training.BASE_MODEL_LAYERS
    assert device_auto["cuda:1"].unfreeze < system_training.BASE_MODEL_LAYERS
    assert by_key["cuda:1"].fit != "no"
    assert [row.key for row in rows if row.recommended] == ["cuda:0"]


async def test_training_returns_422_when_a_manual_setting_is_out_of_range(
    client, make_dataset, fake_base
):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행
    plan = await client.get(f"{API}/datasets/{made.dataset.id}/training/plan", params={"lr": 0.5})
    start = await client.post(
        f"{API}/datasets/{made.dataset.id}/training",
        json={"device": "cpu", "mode": "once", "settings": {"unfreeze": 30}},
    )

    # 확인
    assert plan.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert start.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_deleting_the_dataset_removes_its_model_files(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 한 번 학습해 모델 파일 폴더가 생긴다
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id, mode="once")
    await _run(db_session, run_id)
    folder = system_training.model_folder(get_settings(), dataset_id=made.dataset.id, number=1)
    assert folder.is_dir()

    # 실행
    response = await client.delete(f"{API}/datasets/{made.dataset.id}")

    # 확인
    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert not folder.parent.exists()


async def test_training_rows_split_the_same_text_the_same_way_in_another_dataset(
    db_session, make_dataset
):
    # 준비: 같은 문장을 다른 순서로 가져온 두 데이터셋
    first = await make_dataset("학습 하나", ROWS)
    second = await make_dataset("학습 둘", list(reversed(ROWS)))

    # 실행
    rows_one = await training.training_rows(db_session, dataset_id=first.dataset.id, folds=5)
    rows_two = await training.training_rows(db_session, dataset_id=second.dataset.id, folds=5)

    # 확인: 평가셋 · 겹이 문장 번호가 아니라 글로 정해진다
    assert {row.text: row.split for row in rows_one} == {row.text: row.split for row in rows_two}
    assert any(row.split < 0 for row in rows_one)


# ---------- 시작 조건 ----------


async def test_start_training_returns_422_when_base_model_is_missing(client, make_dataset):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cpu", "mode": "once"}
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": system_training.BASE_MODEL_MISSING_MESSAGE}


async def test_start_training_returns_422_when_training_packages_are_missing(
    client, make_dataset, fake_base, monkeypatch
):
    # 준비
    made = await make_dataset("학습", ROWS)
    monkeypatch.setattr(system_training, "missing_packages", lambda: ["torch", "transformers"])

    # 실행
    state = await client.get(f"{API}/datasets/{made.dataset.id}/training")
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cpu", "mode": "once"}
    )

    # 확인
    message = system_training.packages_missing_message(["torch", "transformers"])
    assert state.json()["plan"]["blocked"] == message
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": message}


async def test_start_training_returns_422_for_an_unknown_device(client, make_dataset, fake_base):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cuda:9", "mode": "once"}
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": "이 PC에 없는 장치입니다: cuda:9"}


async def test_start_training_returns_422_when_auto_has_no_jev(client, make_dataset, fake_base):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cpu", "mode": "auto"}
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": training.JEV_NEEDED_MESSAGE}


async def test_start_training_returns_422_when_there_are_too_few_sentences(
    client, make_dataset, fake_base
):
    # 준비
    made = await make_dataset("학습", ROWS[:10])

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cpu", "mode": "once"}
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": training.TOO_FEW_MESSAGE}


async def test_start_training_returns_409_while_the_data_helper_runs(
    client, db_session, make_dataset, fake_base
):
    # 준비: 데이터 도우미가 도는 중
    made = await make_dataset("학습", ROWS)
    db_session.add(
        HelperRun(
            module="classification",
            dataset_id=made.dataset.id,
            status=HelperRunStatus.RUNNING.value,
        )
    )
    await db_session.commit()

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/training", json={"device": "cpu", "mode": "once"}
    )

    # 확인
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {"detail": training.ALREADY_RUNNING_MESSAGE}


async def test_training_state_returns_404_for_an_unknown_dataset(client):
    # 실행
    response = await client.get(f"{API}/datasets/999999/training")

    # 확인
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ---------- 멈추기 · 끝내기 ----------


async def test_stopping_during_training_stops_the_model_and_the_run(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비: 학습 프로세스가 진행을 낸 뒤에 멈추라고 한 것처럼 둔다
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id, mode="once")
    calls = {"count": 0}

    async def stop_after_start(_db, *, run_id: int) -> bool:
        calls["count"] += 1
        return calls["count"] > 1

    monkeypatch.setattr(helper_service, "is_stop_requested", stop_after_start)

    # 실행
    await _run(db_session, run_id)

    # 확인
    run = await helper_service.get_run(db_session, run_id=run_id)
    assert run.status == HelperRunStatus.STOPPED
    models = await system_training.list_models(db_session, dataset_id=made.dataset.id)
    assert [model.status for model in models] == [TrainingStatus.STOPPED]
    job = await jobs.get_job(db_session, job_id=run.job_id)
    assert job.status == JobStatus.CANCELED


async def test_finish_training_returns_409_when_nothing_runs(client, make_dataset):
    # 준비
    made = await make_dataset("학습", ROWS)

    # 실행
    response = await client.post(f"{API}/datasets/{made.dataset.id}/training/finish")

    # 확인
    assert response.status_code == status.HTTP_409_CONFLICT
    assert response.json() == {"detail": training.NOT_RUNNING_MESSAGE}


async def test_finish_training_marks_the_run_to_finish_with_the_best(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id)

    # 실행
    response = await client.post(f"{API}/datasets/{made.dataset.id}/training/finish")

    # 확인
    assert response.status_code == status.HTTP_200_OK
    run = await helper_service.get_run(db_session, run_id=run_id)
    assert run.stop_requested
    assert run.permission == {training.FINISH_FLAG: True}


# ---------- 읽기 · 쓰는 모델 ----------


async def test_training_state_and_model_reads_show_plan_models_buckets_and_rows(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "2,1,3,3")
    run_id = await _start(client, made.dataset.id)
    await _run(db_session, run_id)
    dataset_id = made.dataset.id

    # 실행
    state = (await client.get(f"{API}/datasets/{dataset_id}/training")).json()
    detail = (await client.get(f"{API}/datasets/{dataset_id}/training/models/1")).json()
    wrong = (
        await client.get(f"{API}/datasets/{dataset_id}/training/models/1/rows?bucket=data")
    ).json()
    eval_rows = (
        await client.get(
            f"{API}/datasets/{dataset_id}/training/models/1/rows?eval=true&wrong=false"
        )
    ).json()
    helper_state = (await client.get(f"{API}/datasets/{dataset_id}/training/helper")).json()

    # 확인
    assert state["plan"]["rows"] == len(ROWS)
    assert "cpu" in [device["key"] for device in state["plan"]["devices"]]
    assert state["plan"]["blocked"] is None
    assert state["used"] == 2
    assert state["best"] == 2
    assert [model["number"] for model in state["models"]][-1] == 1
    assert state["run"]["kind"] == "training"
    assert detail["number"] == 1
    assert detail["samples"]["data"]
    assert {row["bucket"] for row in wrong["items"]} == {"data"}
    assert all(WRONG_LABEL in row["text"] for row in wrong["items"])
    assert eval_rows["total"] == state["models"][-1]["eval_count"]
    assert helper_state["run"]["id"] == run_id


async def test_use_model_switches_the_used_model_and_rejects_unknown_or_stopped_models(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비
    made = await make_dataset("학습", ROWS)
    await _connect_jev(db_session)
    schedule(monkeypatch, tmp_path, "2,1,3,3")
    run_id = await _start(client, made.dataset.id)
    await _run(db_session, run_id)
    dataset_id = made.dataset.id

    # 실행
    switched = await client.post(f"{API}/datasets/{dataset_id}/training/models/1/use")
    missing = await client.post(f"{API}/datasets/{dataset_id}/training/models/99/use")

    # 확인
    assert switched.status_code == status.HTTP_200_OK
    assert switched.json()["is_used"] is True
    used = await system_training.used_model(db_session, dataset_id=dataset_id)
    assert used is not None and used.number == 1
    assert missing.status_code == status.HTTP_404_NOT_FOUND


async def test_records_can_be_filtered_by_the_used_model_bucket(
    client, db_session, make_dataset, fake_base, monkeypatch, tmp_path
):
    # 준비
    made = await make_dataset("학습", ROWS)
    schedule(monkeypatch, tmp_path, "1")
    run_id = await _start(client, made.dataset.id, mode="once")
    await _run(db_session, run_id)

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/records?model_bucket=unsure&limit=200"
    )

    # 확인: 쓰는 모델(#1)이 애매로 둔 문장(Jev 없이 확신한 '엉뚱' 틀림)만
    body = response.json()
    assert response.status_code == status.HTTP_200_OK
    unsure = await db_session.scalar(
        select(ModelPrediction.id).where(ModelPrediction.bucket == "unsure").limit(1)
    )
    assert unsure is not None
    assert body["total"] > 0
    assert all(WRONG_LABEL in item["text"] for item in body["items"])
