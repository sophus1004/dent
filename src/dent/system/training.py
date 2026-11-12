"""학습의 바탕 (모든 모듈이 같이 쓴다): 학습한 모델 판 · 장치 맞음 · 학습 프로세스.

학습은 이 PC의 GPU(없으면 CPU)에서 따로 된 프로세스(python -m dent.trainer)로 돈다. PyTorch는 그 프로세스에서만
불러온다(API 서버 · 작업 실행기가 무거워지지 않게). 작업 실행기의 처리 함수가 run_trainer로 프로세스를 띄우고,
프로세스가 한 줄씩 내는 진행(JSON)을 받아 작업 진행률로 옮기며, 멈추라고 하면 프로세스를 끝낸다.

학습 · 평가 분할은 데이터 쪽이 정해 항목마다 저장한다(규칙은 system/splits.py). 학습은 그 분할의 평가셋을 잠그고
학습 쪽을 폴드로 나눠 폴드마다 다른 폴드로 학습한 모델의 예측(교차 검증 예측, OOF)을 얻는다. 모델이 틀린 것을 찾는 데 쓴다.

판 파일 남기기: 학습을 시작할 때 모델 파일을 남길 판 수를 적고(지난번 값을 system_settings에 기억), 학습이 끝나면 쓰는 판과
평가셋 점수가 높은 판부터 그 수만큼만 파일을 남긴다(files_to_keep). 판 기록 · 점수 · 예측(평가 데이터)은 자동으로 지우지 않는다.
판마다 마지막 모델 하나만 저장한다(에폭마다 체크포인트는 두지 않는다).

무엇을 학습하고 무엇을 재는지(문장 분류 · 지표 · 틀린 것)는 모듈이 정한다.
"""

import asyncio
import hashlib
import json
import logging
import os
import shutil
import sys
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from dent.system import datasets as datasets_service
from dent.system import devices as devices_service
from dent.system import embedded_models
from dent.system.config import Settings
from dent.system.exceptions import ExternalServiceError, InvalidInputError, NotFoundError
from dent.system.models import (
    DATA_KEY_LENGTH,
    Dataset,
    Setting,
    TrainedModel,
    TrainingStatus,
)

logger = logging.getLogger("dent.training")

# 학습한 모델을 두는 폴더 이름 (storage/models/trained/<데이터셋>/<번호>)
TRAINED_DIR_NAME = "trained"

# system_settings에서 데이터셋마다 모델 파일을 남길 판 수를 두는 열쇠
KEEP_FILES_KEY = "kept_model_files"
# 남길 판 수의 기본 · 범위. 기본 3: 쓰는 판과 점수가 높은 판 둘(fp16 판 하나 약 0.6~1.1GB)
DEFAULT_KEEP_FILES = 3
KEEP_FILES_RANGE = (1, 20)
KEEP_FILES_MESSAGE = f"남길 판 파일 수는 {KEEP_FILES_RANGE[0]}~{KEEP_FILES_RANGE[1]}입니다."

# 학습 프로세스에 넘기는 설정 파일 · 프로세스가 남기는 결과 파일 이름
SPEC_FILE_NAME = "spec.json"
RESULT_FILE_NAME = "result.json"

# 장치 맞음: 여유 메모리가 필요한 양의 이 배수 이상이면 '들어감', 필요한 양 이상이면 '빠듯'
FIT_MARGIN = 1.25

# Apple GPU는 CPU와 메모리를 함께 쓰고 macOS가 압축 · 스왑으로 자리를 만든다. 여유 메모리가 모자라도 GPU가 쓸 수 있는 한도
# (전체 메모리의 이 몫, M4 24GB에서 잰 Metal의 권장 작업 크기 17.8GB) 안이면 '빠듯'으로 본다.
# 여유 8.9GB일 때 전체 층 학습(최대 10.1GB)이 문제없이 돌았다.
MPS_WORKING_SET_SHARE = 0.74

# 학습 프로세스가 진행을 내지 않고 이만큼 지나면 멈춘 것으로 본다(초). 모델을 불러오는 데 오래 걸릴 수 있다.
TRAINER_SILENCE_TIMEOUT_S = 900.0

# 멈추라는 표시를 보는 간격(초)
STOP_POLL_S = 2.0

# 프로세스를 끝내라고 한 뒤 기다리는 시간(초). 넘으면 강제로 끝낸다.
TRAINER_TERMINATE_GRACE_S = 10.0

# 학습 프로세스가 오류를 낼 때 앞에 붙이는 표시 (그 줄의 나머지가 사용자에게 보일 까닭이다)
TRAINER_ERROR_PREFIX = "error:"

BASE_MODEL_MISSING_MESSAGE = (
    "베이스 모델 파일이 이 PC에 없습니다. 베이스 모델의 [모델 받기]를 누르세요."
)
PACKAGES_MISSING_MESSAGE = (
    "학습에 필요한 패키지가 없습니다({packages}). 베이스 모델의 [모델 받기]를 누르세요."
)
TRAINER_FAILED_MESSAGE = "학습이 실패했습니다 · {reason}"
TRAINER_SILENT_MESSAGE = "학습 프로세스가 {minutes}분 동안 답이 없어 끝냈습니다."
MODEL_NOT_FOUND_MESSAGE = "학습한 모델을 찾을 수 없습니다."

# 기본 베이스 모델과 고정한 판(커밋): 한국어 BERT large(kcbert-large, main 판 2023-03-30). 다른 모델(bge-m3 등)은
# 허깅페이스 이름을 적어 받는다. 시스템 모델(임베딩 bge-m3)과 파일을 같이 쓰지 않고 따로 받는다
# (storage/models/base/beomi--kcbert-large, system/base_models.py).
BASE_MODEL_NAME = "beomi/kcbert-large"
BASE_MODEL_REVISION = "48bfae4ee5ffa1c144b105ee7906d802e55e558d"

# 학습 프로세스에 필요한 패키지(모델 서버와 같은 판을 같은 길로 설치한다)
TRAINING_PACKAGES = ("torch", "transformers")

# 바탕 모델(kcbert-large = BERT large, bge-m3 = XLM-R large도 같음)의 층 수. 학습하는 층을 이만큼 고르면 전체 층을 학습한다(임베딩은 얼린 채).
BASE_MODEL_LAYERS = 24

# 사람이 직접 정하는 학습 설정의 범위 (화면은 이 안의 몇 값을 보인다). 넘으면 422.
LEARNING_RATE_RANGE = (1e-6, 1e-3)
EPOCHS_RANGE = (1, 20)
BATCH_RANGE = (1, 128)
FOLDS_RANGE = (2, 10)
# 자동 개선의 시간 상한(분)으로 적을 수 있는 범위: 1분 ~ 24시간. 0은 '나아지지 않을 때까지'라 범위 밖에서 따로 받는다.
TRAINING_MINUTES_RANGE = (1, 1440)


class TrainingStopped(Exception):
    """사람이 멈추라고 해서 학습 프로세스를 끝냈다."""


# 학습 프로세스의 진행 한 줄을 받는 함수
ProgressHandler = Callable[[dict[str, Any]], Awaitable[None]]

# 멈추라고 했는지 묻는 함수
StopCheck = Callable[[], Awaitable[bool]]


@dataclass(frozen=True)
class DeviceFit:
    """학습에 쓸 수 있는 장치 하나와 맞음."""

    # 장치 글자: cuda:0 · mps · cpu
    key: str

    # 보이는 이름: 'GPU 0' · 'Apple GPU' · 'CPU'
    label: str

    # 자세한 이름: 'RTX 4090' · 'Apple M4' · '10코어'
    name: str

    # 맞음: fits(들어감) · tight(빠듯) · no(안 들어감) · slow(CPU라 느림)
    fit: str

    # 필요한 메모리 · 여유 메모리(바이트). 모르면 None
    need_bytes: int
    free_bytes: int | None

    # 모델 하나 학습에 걸릴 어림(초)
    seconds: int

    # 학습 도우미가 고른 장치인지
    recommended: bool = False


# ---------- 바탕 모델 · 장치 ----------


def missing_packages() -> list[str]:
    """학습 프로세스에 필요한데 설치되지 않았거나 고정한 판과 다른 패키지(torch · transformers)."""
    return embedded_models.missing_package_names(TRAINING_PACKAGES)


def packages_missing_message(missing: list[str]) -> str:
    """패키지가 없을 때 사람이 할 일까지 담은 한 문장."""
    return PACKAGES_MISSING_MESSAGE.format(packages=", ".join(missing))


def fit_of(device: devices_service.Device, need_bytes: int) -> str:
    """장치 하나에 학습이 들어가는지: fits(들어감) · tight(빠듯) · no(안 들어감) · slow(CPU)."""
    if not device.is_gpu:
        return "slow"
    if device.free_bytes is None or device.free_bytes >= need_bytes * FIT_MARGIN:
        return "fits"
    if device.free_bytes >= need_bytes:
        return "tight"
    is_within_apple_limit = (
        device.key == "mps"
        and device.total_bytes is not None
        and need_bytes <= device.total_bytes * MPS_WORKING_SET_SHARE
    )
    return "tight" if is_within_apple_limit else "no"


def device_fit(device: devices_service.Device, *, need_bytes: int, seconds: int) -> DeviceFit:
    """장치 하나의 맞음과 어림 (권함은 with_recommended가 정한다)."""
    return DeviceFit(
        key=device.key,
        label=device.label,
        name=device.name,
        fit=fit_of(device, need_bytes),
        need_bytes=need_bytes,
        free_bytes=device.free_bytes,
        seconds=seconds,
    )


def with_recommended(rows: list[DeviceFit]) -> list[DeviceFit]:
    """들어가는 GPU 가운데 여유 메모리가 가장 큰 것을 권한 목록(없으면 CPU)."""
    gpus = [row for row in rows if row.fit in ("fits", "tight")]
    pick = max(gpus, key=lambda row: (row.fit == "fits", row.free_bytes or 0), default=None)
    pick = pick or next((row for row in rows if row.key == "cpu"), None)
    return [
        DeviceFit(**{**row.__dict__, "recommended": pick is not None and row.key == pick.key})
        for row in rows
    ]


def device_fits(
    *,
    need_bytes: int,
    seconds_by_kind: dict[str, int],
    devices: list[devices_service.Device] | None = None,
) -> list[DeviceFit]:
    """이 PC의 장치마다 맞음과 어림(모든 장치가 같은 필요 메모리일 때). 권하는 장치는 with_recommended.

    seconds_by_kind: 장치 종류(cuda · mps · cpu)마다 모델 하나 학습의 어림(초).
    """
    found = devices if devices is not None else devices_service.list_devices()
    rows = [
        device_fit(
            device,
            need_bytes=need_bytes,
            seconds=seconds_by_kind.get(device.key.split(":", 1)[0], seconds_by_kind.get("cpu", 0)),
        )
        for device in found
    ]
    return with_recommended(rows)


# ---------- 모델 판 ----------


def model_folder(settings: Settings, *, dataset_id: int, number: int) -> Path:
    """모델 판의 파일 폴더 (storage/models/trained/<데이터셋>/<번호>)."""
    return settings.embedded_models_path / TRAINED_DIR_NAME / str(dataset_id) / str(number)


def data_key(rows: Iterable[tuple[int, int | None, bool]]) -> str:
    """학습 · 평가 데이터 지문: (항목 번호, 정답 번호, 평가셋인지)를 항목 번호 순으로 이은 sha256의 앞자리.

    항목 · 정답 · 분할이 모두 같아야 같은 지문이다(차례는 상관없다). 정답이 지워졌으면 빈 칸으로 센다.
    """
    lines = (
        f"{item}:{'' if answer is None else answer}:{1 if is_eval else 0}"
        for item, answer, is_eval in sorted(rows, key=lambda row: row[0])
    )
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:DATA_KEY_LENGTH]


def remove_dataset_models(settings: Settings, *, dataset_id: int) -> None:
    """데이터셋의 학습한 모델 파일을 모두 지운다(데이터셋을 지운 뒤). 폴더가 없으면 아무 일도 하지 않는다."""
    shutil.rmtree(
        settings.embedded_models_path / TRAINED_DIR_NAME / str(dataset_id), ignore_errors=True
    )


async def discard_orphan_models(db: AsyncSession, *, settings: Settings) -> int:
    """지운 데이터셋의 모델 폴더를 지운다(정리 작업). 지울 때 도는 학습이 뒤늦게 쓴 파일까지 치운다. 지운 폴더 수."""
    root = settings.embedded_models_path / TRAINED_DIR_NAME
    if not root.is_dir():
        return 0
    folder_ids = [
        int(item.name) for item in root.iterdir() if item.is_dir() and item.name.isdigit()
    ]
    if not folder_ids:
        return 0
    alive = set(await db.scalars(select(Dataset.id).where(Dataset.id.in_(folder_ids))))
    orphans = [dataset_id for dataset_id in folder_ids if dataset_id not in alive]
    for dataset_id in orphans:
        remove_dataset_models(settings, dataset_id=dataset_id)
    return len(orphans)


async def next_number(db: AsyncSession, *, dataset_id: int) -> int:
    """데이터셋의 다음 판 번호 (#1부터). 지운 판의 번호는 다시 쓰지 않는다. 커밋은 부른 쪽이 한다."""
    last = await db.scalar(
        select(func.max(TrainedModel.number)).where(TrainedModel.dataset_id == dataset_id)
    )
    number = await db.scalar(
        update(Dataset)
        .where(Dataset.id == dataset_id)
        .values(
            last_model_number=func.greatest(Dataset.last_model_number, int(last or 0)) + 1,
            # 판 번호는 데이터가 아니다. 데이터셋 수정 시각(뜻 분석 이후 바뀜을 잰다)을 건드리지 않는다.
            updated_at=Dataset.updated_at,
        )
        .returning(Dataset.last_model_number)
    )
    if number is None:
        raise NotFoundError(datasets_service.DATASET_NOT_FOUND_MESSAGE)
    return int(number)


async def list_models(db: AsyncSession, *, dataset_id: int) -> list[TrainedModel]:
    """데이터셋의 모델 판들, 새것부터."""
    rows = await db.scalars(
        select(TrainedModel)
        .where(TrainedModel.dataset_id == dataset_id)
        .order_by(TrainedModel.number.desc())
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def get_model(db: AsyncSession, *, dataset_id: int, number: int) -> TrainedModel:
    """데이터셋의 판 하나. 없으면 NotFoundError."""
    model = await db.scalar(
        select(TrainedModel)
        .where(TrainedModel.dataset_id == dataset_id, TrainedModel.number == number)
        .execution_options(populate_existing=True)
    )
    if model is None:
        raise NotFoundError(MODEL_NOT_FOUND_MESSAGE)
    return model


async def used_model(db: AsyncSession, *, dataset_id: int) -> TrainedModel | None:
    """데이터셋의 쓰는 모델. 없으면 None."""
    return await db.scalar(
        select(TrainedModel)
        .where(TrainedModel.dataset_id == dataset_id, TrainedModel.is_used)
        .execution_options(populate_existing=True)
    )


async def set_used(db: AsyncSession, *, model: TrainedModel) -> None:
    """이 판을 쓰는 모델로 둔다(다른 판은 내린다). 커밋은 부른 쪽이 한다."""
    # 부분 UNIQUE(쓰는 모델 하나)를 넘지 않게 먼저 내리고 올린다.
    await db.execute(
        update(TrainedModel)
        .where(TrainedModel.dataset_id == model.dataset_id, TrainedModel.is_used)
        .values(is_used=False)
    )
    await db.flush()
    await db.execute(update(TrainedModel).where(TrainedModel.id == model.id).values(is_used=True))


async def get_keep_files(db: AsyncSession) -> int:
    """데이터셋마다 모델 파일을 남길 판 수. 저장한 적 없거나 범위 밖이면 기본값."""
    value = await db.scalar(select(Setting.value).where(Setting.key == KEEP_FILES_KEY))
    low, high = KEEP_FILES_RANGE
    is_valid = isinstance(value, int) and low <= value <= high
    return value if is_valid else DEFAULT_KEEP_FILES


async def set_keep_files(db: AsyncSession, *, count: int) -> int:
    """남길 판 파일 수를 저장한다. 범위 밖이면 InvalidInputError. 다음에 학습이 끝날 때부터 따른다."""
    low, high = KEEP_FILES_RANGE
    if not low <= count <= high:
        raise InvalidInputError(KEEP_FILES_MESSAGE)
    await remember_keep_files(db, count=count)
    await db.commit()
    return count


async def remember_keep_files(db: AsyncSession, *, count: int) -> None:
    """남길 판 파일 수를 적어 둔다(범위는 부른 쪽이 본다). 커밋은 부른 쪽이 한다."""
    await db.execute(
        insert(Setting)
        .values(key=KEEP_FILES_KEY, value=count)
        .on_conflict_do_update(index_elements=[Setting.key], set_={"value": count})
    )


def files_to_keep(models: Sequence[TrainedModel], *, count: int) -> list[TrainedModel]:
    """모델 파일을 남길 판(남기는 차례대로): 쓰는 판, 그다음 평가셋 점수가 높은 판부터 모두 count개까지.

    파일이 있고 다 학습한 판만 센다. 점수가 같으면 새 판을 먼저 남긴다.
    """
    with_files = [
        model
        for model in models
        if model.folder is not None and model.status == TrainingStatus.DONE
    ]
    used = [model for model in with_files if model.is_used]
    others = sorted(
        (model for model in with_files if not model.is_used),
        key=lambda model: (model.score is None, -(model.score or 0.0), -model.number),
    )
    return [*used, *others][:count]


async def stop_unfinished(db: AsyncSession, *, dataset_id: int) -> None:
    """끝나지 않은 판(대기 · 학습 중)을 멈춘 것으로 둔다(실행이 멈추거나 끊긴 뒤). 커밋은 부른 쪽이 한다."""
    await db.execute(
        update(TrainedModel)
        .where(
            TrainedModel.dataset_id == dataset_id,
            TrainedModel.status.in_([TrainingStatus.QUEUED.value, TrainingStatus.RUNNING.value]),
        )
        .values(status=TrainingStatus.STOPPED.value, finished_at=func.now())
    )


# ---------- 학습 프로세스 ----------


def trainer_command(spec_path: Path) -> list[str]:
    """학습 프로세스를 띄우는 명령 (지금 파이썬으로)."""
    return [sys.executable, "-m", "dent.trainer", str(spec_path)]


async def run_trainer(
    spec: dict[str, Any],
    *,
    work_dir: Path,
    on_progress: ProgressHandler,
    should_stop: StopCheck,
    command: list[str] | None = None,
) -> dict[str, Any]:
    """학습 프로세스를 띄워 끝날 때까지 진행을 넘기고 결과(result.json)를 돌려준다.

    멈추라고 하면 프로세스를 끝내고 TrainingStopped, 프로세스가 실패하면 ExternalServiceError(그 까닭).
    command는 테스트가 가짜 학습 프로세스를 줄 때만(설정 파일 경로를 뒤에 붙여 띄운다).
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    spec_path = work_dir / SPEC_FILE_NAME
    result_path = work_dir / RESULT_FILE_NAME
    result_path.unlink(missing_ok=True)
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "TOKENIZERS_PARALLELISM": "false"}
    process = await asyncio.create_subprocess_exec(
        *([*command, str(spec_path)] if command else trainer_command(spec_path)),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        env=env,
    )
    assert process.stdout is not None
    error_line = ""
    last_line = ""
    loop = asyncio.get_running_loop()
    last_heard = loop.time()
    try:
        while True:
            try:
                raw = await asyncio.wait_for(process.stdout.readline(), timeout=STOP_POLL_S)
            except TimeoutError:
                if await should_stop():
                    raise TrainingStopped from None
                if loop.time() - last_heard > TRAINER_SILENCE_TIMEOUT_S:
                    minutes = round(TRAINER_SILENCE_TIMEOUT_S / 60)
                    raise ExternalServiceError(
                        TRAINER_SILENT_MESSAGE.format(minutes=minutes)
                    ) from None
                continue
            last_heard = loop.time()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            last_line = line
            if line.startswith(TRAINER_ERROR_PREFIX):
                error_line = line[len(TRAINER_ERROR_PREFIX) :].strip()
                continue
            message = _parse_progress(line)
            if message is None:
                # 라이브러리가 낸 경고 같은 글: 로그에만 남긴다.
                logger.info("학습 프로세스: %s", line)
                continue
            await on_progress(message)
            if await should_stop():
                raise TrainingStopped
        code = await process.wait()
    except BaseException:
        await _terminate(process)
        raise
    if code != 0 or not result_path.exists():
        reason = error_line or last_line or f"끝남 코드 {code}"
        raise ExternalServiceError(TRAINER_FAILED_MESSAGE.format(reason=reason[:300]))
    return json.loads(result_path.read_text(encoding="utf-8"))


def _parse_progress(line: str) -> dict[str, Any] | None:
    """학습 프로세스의 진행 한 줄(JSON 객체)을 읽는다. JSON이 아니면 None."""
    if not line.startswith("{"):
        return None
    try:
        message = json.loads(line)
    except ValueError:
        return None
    return message if isinstance(message, dict) else None


async def _terminate(process: asyncio.subprocess.Process) -> None:
    """프로세스를 끝낸다(먼저 부드럽게, 기다려도 안 끝나면 강제로)."""
    if process.returncode is not None:
        return
    process.terminate()
    try:
        await asyncio.wait_for(process.wait(), timeout=TRAINER_TERMINATE_GRACE_S)
    except TimeoutError:
        process.kill()
        await process.wait()
