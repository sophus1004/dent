"""모델 목록: 이 PC에 있는 모델을 한 곳에 모은다 — 학습한 모델 · 학습 베이스 모델 · 받은 토크나이저.

목록의 한 줄은 모델 하나다. 학습한 모델은 데이터셋 하나가 한 줄이고(판 줄), 판 · 파일은 자세히에서 본다.
시스템 모델(임베딩 · 판정 모델)은 목록에 넣지 않는다: 받기 · 로드 · 지우기 모두 설정 › 시스템 모델에서 한다.
정리는 파일만 지우고 기록은 남긴다. 쓰는 판 · 설정의 남길 판 수 안의 판 · 로드된 판은 지우지 않고, 학습이 도는 데이터셋은 건드리지 않는다.
고르는 것: 남길 판 수를 넘은 판의 파일, 학습이 남긴 폴더(기록이 없거나 파일을 지운 판 · 지운 데이터셋), 오래 멈춘 받다 만 파일(.part).

하나씩 지우기는 사람이 고른 하나만 지운다: 판의 파일 · 받아 둔 시스템 모델(설정에서) · 베이스 모델 · 토크나이저.
파일을 지워도 판은 그래프에 남는다. 판 하나의 기록(점수 · 예측)은 그래프 화면에서만, 자식 판이 없는 끝 판만 지운다.
모델(데이터셋의 모든 판)은 모델 화면에서 파일만 또는 기록까지 한꺼번에 지운다.

그래프: 판마다 부모는 하나(이어 학습한 판)이거나 없다(바탕 모델에서 처음부터). 바탕 모델이 나무의 뿌리(베이스 모델)다.
쓰는 판은 다른 판을 쓰는 모델로 둔 뒤에, 시스템 모델은 언로드한 뒤에만 지운다. 학습이 돌면 그 판 줄은 건드리지 않는다.
"""

import contextlib
import shutil
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from dent.system import base_models, embedded_models, serving, tokenizers
from dent.system import datasets as datasets_service
from dent.system import training as training_service
from dent.system.config import Settings
from dent.system.exceptions import ConflictError, NotFoundError
from dent.system.models import (
    Dataset,
    HelperRun,
    HelperRunKind,
    HelperRunStatus,
    Job,
    JobStatus,
    TrainedModel,
    TrainingStatus,
)

# 받다 만 파일(.part)을 멈춘 것으로 볼 시간(초). 받는 중인 파일은 계속 바뀌므로 그보다 오래 그대로면 멈춘 것이다.
PART_STALE_S = 3600

# 멈춘 시간을 시간 단위로 보인다
SECONDS_PER_HOUR = 3600

# 도는 학습: 이 데이터셋의 판 파일 · 폴더는 정리하지 않는다(학습 프로세스가 쓰는 중)
ACTIVE_STATUSES = (TrainingStatus.QUEUED, TrainingStatus.RUNNING)

# 데이터셋에 기다리거나 도는 작업이 있으면 그 데이터셋의 폴더도 건드리지 않는다
# (판 기록이 생기기 전인 메모리 확인 · 설정 찾기도 작업 폴더를 쓴다)
ACTIVE_JOB_STATUSES = (JobStatus.QUEUED, JobStatus.RUNNING)

# 줄의 출처
SOURCE_TRAINED = "trained"
SOURCE_BASE = "base"
SOURCE_TOKENIZER = "tokenizer"

# 베이스 모델 · 토크나이저의 상태: 받아 둠(storage)
STATE_READY = "ready"

BASE_USE = "학습 베이스"
TOKENIZER_USE = "길이 세기"

TRAINING_BUSY_MESSAGE = "학습이 도는 동안은 이 데이터셋의 판을 지우거나 바꿀 수 없습니다."
USED_VERSION_MESSAGE = "쓰는 판입니다. 다른 판을 쓰는 모델로 둔 뒤 지울 수 있습니다."
LOADED_VERSION_MESSAGE = "로드된 판입니다. 언로드한 뒤 지울 수 있습니다."
NOT_DONE_MESSAGE = "다 학습한 판만 쓰는 모델로 둘 수 있습니다."
BUILTIN_NOT_FOUND_MESSAGE = "내장 모델을 찾을 수 없습니다."
BUILTIN_RUNNING_MESSAGE = "로드된 모델입니다. 설정 › 시스템 모델에서 언로드한 뒤 지울 수 있습니다."
BASE_TRAINING_MESSAGE = "학습이 도는 동안은 베이스 모델을 지울 수 없습니다."
TOKENIZER_NOT_FOUND_MESSAGE = "토크나이저를 찾을 수 없습니다."
HAS_CHILDREN_MESSAGE = "이어 학습한 자식 판이 있는 판은 지울 수 없습니다. 자식 판을 먼저 지우세요."
NO_MODELS_MESSAGE = "이 데이터셋에는 학습한 판이 없습니다."
LOADED_MODEL_MESSAGE = "로드된 판이 있습니다. 언로드한 뒤 지울 수 있습니다."
OUTSIDE_CHILDREN_MESSAGE = "다른 데이터셋에서 이 모델의 판을 이어 학습한 판이 있어 기록을 지울 수 없습니다. 그 판을 먼저 지우세요."

# 그래프 뿌리(베이스 모델)의 출처: 기본 베이스 모델 · 그 밖(허깅페이스에서 받은 모델)
ROOT_DEFAULT = "default"
ROOT_OTHER = "other"


@dataclass
class ModelUse:
    """모델을 쓰는 곳 하나."""

    # 모듈 이름(예: classification). 모든 모듈이 같이 쓰는 연결이면 None
    module: str | None

    # 쓰는 일: 쓰는 모델 · 임베딩 연결 · 학습 베이스 · 길이 세기 …
    role: str


@dataclass
class ModelEntry:
    """목록의 한 줄: 모델 하나."""

    # 줄 열쇠: trained:<데이터셋> · base:<저장소> · tokenizer:<폴더>
    key: str

    # 출처: trained(학습한 모델) · base(학습 베이스 모델) · tokenizer
    # 시스템 모델(설정 › 시스템 모델)은 목록에 넣지 않는다: 받기 · 로드 · 지우기를 설정에서 한다
    source: str

    # 보일 이름: 데이터셋 이름 · 허깅페이스 저장소
    name: str

    # 학습한 모델의 모듈과 데이터셋. 아니면 None
    module: str | None
    dataset_id: int | None

    # 쓰는 곳
    uses: list[ModelUse]

    # 이 PC에서 차지하는 크기(바이트)
    size_bytes: int

    # 마지막으로 바뀐 때(학습이 끝난 때 · 파일을 받은 때). 모르면 None
    last_at: datetime | None

    # 학습한 모델: 판 수 · 쓰는 판 · 그 점수 · 가장 좋은 판 · 학습이 도는지
    versions: int = 0
    used_number: int | None = None
    used_score: float | None = None
    best_number: int | None = None
    running: bool = False

    # 베이스 모델 · 토크나이저: 상태 · 저장소 · 커밋 · 폴더 · 파일 수 · 크기
    state: str = ""
    repo: str | None = None
    revision: str | None = None
    folder: str | None = None
    file_count: int = 0
    total_bytes: int = 0


@dataclass
class ModelCatalog:
    """모델 목록과 합계."""

    # 줄들: 학습한 모델(최근 학습 순) → 베이스 모델 → 토크나이저
    entries: list[ModelEntry]

    # 모두 더한 크기 · storage 디스크의 여유 · 정리하면 비울 수 있는 크기(바이트)
    total_bytes: int
    free_bytes: int
    cleanable_bytes: int


@dataclass
class TrainedVersion:
    """학습한 모델의 판 하나(자세히)."""

    model: TrainedModel

    # 파일 크기(바이트). 파일을 지웠으면 0
    size_bytes: int

    # 데이터셋에서 점수가 가장 좋은 판인지
    is_best: bool


@dataclass
class TrainedLine:
    """데이터셋 하나의 판 줄(자세히)."""

    dataset: Dataset

    # 판들, 새것부터
    versions: list[TrainedVersion]


@dataclass
class GraphVersion:
    """그래프의 판 하나."""

    model: TrainedModel

    # 데이터셋 이름
    dataset_name: str

    # 파일 크기(바이트). 파일을 지웠으면 0
    size_bytes: int

    # 데이터셋에서 점수가 가장 좋은 판인지
    is_best: bool


@dataclass
class GraphRoot:
    """베이스 모델(나무) 하나: 판들의 바탕 모델."""

    # 바탕 모델 이름(예: beomi/kcbert-large)
    name: str

    # 출처: default(기본 베이스 모델) · other
    source: str


@dataclass
class ModelGraph:
    """판 그래프."""

    # 베이스 모델들, 가장 먼저 쓴 것부터
    roots: list[GraphRoot]

    # 판들, 만든 차례대로
    versions: list[GraphVersion]

    # 학습이 기다리거나 도는 데이터셋(그 판들은 바꾸거나 지우지 않는다)
    busy_dataset_ids: list[int]


@dataclass
class CleanupItem:
    """정리할 수 있는 것 하나."""

    # 열쇠: version:<모델 번호> · folder:<storage 안 경로> · part:<storage 안 경로>
    key: str

    # 보일 이름과 까닭
    name: str
    why: str

    # 비울 크기(바이트)
    size_bytes: int

    # 지울 자리. 판이면 그 모델 기록도 함께 고친다
    path: Path
    model_id: int | None = None


@dataclass
class CleanupGroup:
    """까닭이 같은 정리 묶음."""

    # 묶음 열쇠: versions · folders · parts
    key: str
    title: str
    items: list[CleanupItem] = field(default_factory=list)


@dataclass
class CleanupPlan:
    """정리할 수 있는 것과 지우지 않는 것."""

    groups: list[CleanupGroup]

    # 지우지 않는 것: (이름, 까닭)
    protected: list[tuple[str, str]]

    @property
    def items(self) -> list[CleanupItem]:
        """묶음을 펼친 모든 것."""
        return [item for group in self.groups for item in group.items]


@dataclass
class CleanupResult:
    """정리한 결과."""

    # 지운 것 수 · 비운 크기(바이트) · 고른 것 가운데 이미 정리할 것이 아니어서 건너뛴 수
    removed: int
    freed_bytes: int
    skipped: int


async def list_catalog(db: AsyncSession, *, settings: Settings) -> ModelCatalog:
    """이 PC의 모델 목록과 합계."""
    entries = [
        *await _trained_entries(db, settings=settings),
        *_base_entries(settings),
        *_tokenizer_entries(settings),
    ]
    plan = await cleanup_plan(db, settings=settings)
    return ModelCatalog(
        entries=entries,
        total_bytes=sum(entry.size_bytes for entry in entries),
        free_bytes=_free_bytes(settings.storage_path),
        cleanable_bytes=sum(item.size_bytes for item in plan.items),
    )


async def trained_line(db: AsyncSession, *, settings: Settings, dataset_id: int) -> TrainedLine:
    """데이터셋 하나의 판 줄. 데이터셋이 없으면 NotFoundError."""
    dataset = await datasets_service.get_dataset(db, dataset_id=dataset_id)
    models = list(
        await db.scalars(
            select(TrainedModel)
            .where(TrainedModel.dataset_id == dataset_id)
            .order_by(TrainedModel.number.desc(), TrainedModel.id.desc())
            # 쓰는 모델로 두기(UPDATE 문) 뒤에 읽어도 지금 값이 보이게
            .execution_options(populate_existing=True)
        )
    )
    best = _best_number(models)
    versions = [
        TrainedVersion(
            model=model,
            size_bytes=_model_bytes(settings, model),
            is_best=best is not None and model.number == best,
        )
        for model in models
    ]
    return TrainedLine(dataset=dataset, versions=versions)


async def cleanup_plan(db: AsyncSession, *, settings: Settings) -> CleanupPlan:
    """정리할 수 있는 것(까닭별 묶음)과 지우지 않는 것."""
    rows = list(
        await db.execute(
            select(TrainedModel, Dataset.name)
            .join(Dataset, Dataset.id == TrainedModel.dataset_id)
            .order_by(TrainedModel.dataset_id, TrainedModel.number.desc())
        )
    )
    by_dataset: dict[int, list[TrainedModel]] = {}
    names: dict[int, str] = {}
    for model, name in rows:
        by_dataset.setdefault(model.dataset_id, []).append(model)
        names[model.dataset_id] = name
    busy = {
        dataset_id
        for dataset_id, models in by_dataset.items()
        if any(model.status in ACTIVE_STATUSES for model in models)
    } | await _datasets_with_active_jobs(db)

    versions = CleanupGroup(key="versions", title="남길 수를 넘은 판")
    protected: list[tuple[str, str]] = []
    loaded = await serving.loaded_model_ids(db)
    keep_count = await training_service.get_keep_files(db)
    for dataset_id, models in by_dataset.items():
        # 설정의 남길 판 수만큼(쓰는 판 · 점수 높은 판부터)은 학습이 끝날 때처럼 남긴다
        kept = training_service.files_to_keep(models, count=keep_count)
        rank = {model.id: index + 1 for index, model in enumerate(kept)}
        for model in models:
            label = f"{names[dataset_id]} #{model.number}"
            if model.folder is None:
                continue
            if model.is_used:
                protected.append((label, "쓰는 판"))
                continue
            if model.id in loaded:
                protected.append((label, "로드됨"))
                continue
            if model.id in rank:
                protected.append((label, f"남길 판 {rank[model.id]}/{keep_count}"))
                continue
            if dataset_id in busy:
                protected.append((label, "학습 중"))
                continue
            why = f"남길 판 {keep_count}개 밖"
            versions.items.append(
                CleanupItem(
                    key=f"version:{model.id}",
                    name=label,
                    why=why,
                    size_bytes=_model_bytes(settings, model),
                    path=training_service.model_folder(
                        settings, dataset_id=dataset_id, number=model.number
                    ),
                    model_id=model.id,
                )
            )

    folders = CleanupGroup(key="folders", title="학습이 남긴 폴더")
    folders.items = await _leftover_folders(db, settings=settings, by_dataset=by_dataset, busy=busy)
    parts = CleanupGroup(key="parts", title="받다 멈춘 파일")
    parts.items = _stale_parts(settings)

    groups = [group for group in (versions, folders, parts) if group.items]
    return CleanupPlan(groups=groups, protected=protected)


async def clean(db: AsyncSession, *, settings: Settings, keys: list[str]) -> CleanupResult:
    """고른 것을 지운다. 그사이 정리할 것이 아니게 된 열쇠(쓰는 판이 됨 · 학습이 시작됨)는 건너뛴다. 커밋한다."""
    wanted = set(keys)
    plan = await cleanup_plan(db, settings=settings)
    chosen = [item for item in plan.items if item.key in wanted]
    freed = 0
    for item in chosen:
        freed += item.size_bytes
        if item.path.is_dir():
            shutil.rmtree(item.path, ignore_errors=True)
        elif item.path.exists():
            item.path.unlink(missing_ok=True)
        if item.model_id is not None:
            model = await db.get(TrainedModel, item.model_id)
            if model is not None:
                model.folder = None
    await db.commit()
    return CleanupResult(removed=len(chosen), freed_bytes=freed, skipped=len(wanted) - len(chosen))


# ---------- 하나씩 바꾸기 · 지우기 ----------


async def use_version(
    db: AsyncSession, *, settings: Settings, dataset_id: int, number: int
) -> TrainedLine:
    """판을 쓰는 모델로 둔다. 데이터셋 · 판이 없으면 NotFoundError, 학습 중이거나 다 학습하지 않았으면 ConflictError."""
    model = await _version(db, dataset_id=dataset_id, number=number)
    if model.status != TrainingStatus.DONE:
        raise ConflictError(NOT_DONE_MESSAGE)
    await training_service.set_used(db, model=model)
    await db.commit()
    return await trained_line(db, settings=settings, dataset_id=dataset_id)


async def delete_version_files(
    db: AsyncSession, *, settings: Settings, dataset_id: int, number: int
) -> int:
    """판의 모델 파일만 지운다(기록 · 점수 · 예측은 남아 판은 그래프에 그대로 있다). 비운 바이트.

    데이터셋 · 판이 없으면 NotFoundError, 학습 중이거나 쓰는 판이면 ConflictError. 이미 지웠으면 0.
    """
    model = await _removable_version(db, dataset_id=dataset_id, number=number)
    freed = _remove_version_folder(settings, model)
    model.folder = None
    await db.commit()
    return freed


async def delete_model_files(db: AsyncSession, *, settings: Settings, dataset_id: int) -> int:
    """데이터셋의 모든 판의 모델 파일을 지운다(쓰는 판 · 가장 좋은 판도). 기록 · 점수 · 예측은 남는다. 비운 바이트.

    데이터셋 · 판이 없으면 NotFoundError, 학습 중이거나 로드된 판이 있으면 ConflictError.
    """
    models = await _removable_model(db, dataset_id=dataset_id)
    freed = _remove_dataset_folder(settings, dataset_id=dataset_id)
    for model in models:
        model.folder = None
    await db.commit()
    return freed


async def delete_model(db: AsyncSession, *, settings: Settings, dataset_id: int) -> int:
    """데이터셋의 모든 판을 기록까지 지운다(점수 · 예측 · 파일, 판 번호는 다시 쓰지 않는다). 비운 바이트.

    데이터셋 · 판이 없으면 NotFoundError, 학습 중 · 로드된 판 · 다른 데이터셋에서 이어 학습한 판이 있으면 ConflictError.
    """
    models = await _removable_model(db, dataset_id=dataset_id)
    ids = [model.id for model in models]
    # 같은 데이터셋 안의 자식 판은 함께 지우므로 다른 데이터셋의 자식만 막는다(남으면 부모가 비어 처음부터처럼 보인다)
    has_outside_children = await db.scalar(
        select(
            exists().where(TrainedModel.parent_id.in_(ids), TrainedModel.dataset_id != dataset_id)
        )
    )
    if has_outside_children:
        raise ConflictError(OUTSIDE_CHILDREN_MESSAGE)
    freed = _remove_dataset_folder(settings, dataset_id=dataset_id)
    # 모듈의 예측 표는 판을 CASCADE로 참조한다. 시스템은 판 줄만 지운다.
    await db.execute(delete(TrainedModel).where(TrainedModel.dataset_id == dataset_id))
    await db.commit()
    return freed


async def read_graph(db: AsyncSession, *, settings: Settings) -> ModelGraph:
    """모든 데이터셋의 판과 베이스 모델(그래프 화면)."""
    rows = list(
        await db.execute(
            select(TrainedModel, Dataset.name)
            .join(Dataset, Dataset.id == TrainedModel.dataset_id)
            .order_by(TrainedModel.created_at, TrainedModel.id)
        )
    )
    by_dataset: dict[int, list[TrainedModel]] = {}
    for model, _name in rows:
        by_dataset.setdefault(model.dataset_id, []).append(model)
    best = {dataset_id: _best_number(models) for dataset_id, models in by_dataset.items()}
    versions = [
        GraphVersion(
            model=model,
            dataset_name=name,
            size_bytes=_model_bytes(settings, model),
            is_best=model.number == best[model.dataset_id],
        )
        for model, name in rows
    ]
    roots: list[GraphRoot] = []
    for version in versions:
        name = version.model.base_model
        if all(root.name != name for root in roots):
            source = ROOT_DEFAULT if name == training_service.BASE_MODEL_NAME else ROOT_OTHER
            roots.append(GraphRoot(name=name, source=source))
    busy = await _datasets_with_training_runs(db) | {
        model.dataset_id for model, _name in rows if model.status in ACTIVE_STATUSES
    }
    return ModelGraph(roots=roots, versions=versions, busy_dataset_ids=sorted(busy))


async def delete_version(
    db: AsyncSession, *, settings: Settings, dataset_id: int, number: int
) -> int:
    """판 기록까지 지운다(점수 · 예측 · 파일, 번호는 다시 쓰지 않는다). 그래프 화면에서만 쓴다. 비운 바이트.

    데이터셋 · 판이 없으면 NotFoundError, 학습 중 · 쓰는 판 · 이어 학습한 자식 판이 있으면 ConflictError.
    """
    model = await _removable_version(db, dataset_id=dataset_id, number=number)
    has_children = await db.scalar(select(exists().where(TrainedModel.parent_id == model.id)))
    if has_children:
        raise ConflictError(HAS_CHILDREN_MESSAGE)
    freed = _remove_version_folder(settings, model)
    # 모듈의 예측 표는 판을 CASCADE로 참조한다. 시스템은 판 줄만 지운다.
    await db.execute(delete(TrainedModel).where(TrainedModel.id == model.id))
    await db.commit()
    return freed


async def delete_builtin(db: AsyncSession, *, settings: Settings, key: str) -> int:
    """storage에 받아 둔 시스템 모델 파일을 지운다(이 PC의 다른 폴더는 건드리지 않는다). 비운 바이트.

    없는 모델이면 NotFoundError, 로드되어 있으면 ConflictError. 학습 베이스 모델과 파일을 같이 쓰지 않아 학습과 상관없다.
    """
    model = embedded_models.CATALOG.get(key)
    if model is None:
        raise NotFoundError(BUILTIN_NOT_FOUND_MESSAGE)
    if embedded_models.is_running(model):
        raise ConflictError(BUILTIN_RUNNING_MESSAGE)
    return embedded_models.remove_downloaded(settings, model)


async def delete_base(db: AsyncSession, *, settings: Settings, name: str) -> int:
    """받은 학습 베이스 모델의 파일을 지운다. 비운 바이트.

    받지 않은 모델이면 NotFoundError, 학습이 도는 중이면 ConflictError(학습 프로세스가 그 파일을 읽는다).
    """
    if await training_active(db):
        raise ConflictError(BASE_TRAINING_MESSAGE)
    return base_models.remove(settings, name)


def delete_tokenizer(settings: Settings, *, name: str) -> int:
    """받은 토크나이저(storage/models/tokenizers/<소유자--이름>)를 지운다. 비운 바이트. 없으면 NotFoundError.

    받는 중인 파일(.part)은 받는 작업이 옮겨 넣으므로 건드리지 않는다. 지운 뒤 새로 세는 글은 글자 수로 어림한다.
    """
    root = settings.embedded_models_path / tokenizers.TOKENIZERS_DIR_NAME
    folder = root / name
    # 주소의 이름이 폴더 밖(.. 같은 것)을 가리키지 않게
    is_child = name not in {"", ".", ".."} and Path(name).name == name
    if not is_child or not folder.is_dir():
        raise NotFoundError(TOKENIZER_NOT_FOUND_MESSAGE)
    freed = 0
    for path in folder.rglob("*"):
        if path.is_file() and not path.name.endswith(embedded_models.PART_SUFFIX):
            freed += path.stat().st_size
            path.unlink(missing_ok=True)
    # 받는 중인 파일이 남아 있으면 폴더는 그대로 둔다
    with contextlib.suppress(OSError):
        folder.rmdir()
    tokenizers.load.cache_clear()
    return freed


async def _version(db: AsyncSession, *, dataset_id: int, number: int) -> TrainedModel:
    """바꿀 수 있는 판. 데이터셋 · 판이 없으면 NotFoundError, 학습이 돌면 ConflictError."""
    await datasets_service.get_dataset(db, dataset_id=dataset_id)
    model = await training_service.get_model(db, dataset_id=dataset_id, number=number)
    if await training_active(db, dataset_id=dataset_id):
        raise ConflictError(TRAINING_BUSY_MESSAGE)
    return model


async def _removable_version(db: AsyncSession, *, dataset_id: int, number: int) -> TrainedModel:
    """지울 수 있는 판. _version에 더해 쓰는 판이거나 로드된 판이면 ConflictError."""
    model = await _version(db, dataset_id=dataset_id, number=number)
    if model.is_used:
        raise ConflictError(USED_VERSION_MESSAGE)
    if model.id in await serving.loaded_model_ids(db):
        raise ConflictError(LOADED_VERSION_MESSAGE)
    return model


async def _removable_model(db: AsyncSession, *, dataset_id: int) -> list[TrainedModel]:
    """모두 지울 수 있는 데이터셋의 판들. 데이터셋 · 판이 없으면 NotFoundError, 학습 중 · 로드된 판이 있으면 ConflictError."""
    await datasets_service.get_dataset(db, dataset_id=dataset_id)
    models = list(
        await db.scalars(select(TrainedModel).where(TrainedModel.dataset_id == dataset_id))
    )
    if not models:
        raise NotFoundError(NO_MODELS_MESSAGE)
    if await training_active(db, dataset_id=dataset_id):
        raise ConflictError(TRAINING_BUSY_MESSAGE)
    loaded = await serving.loaded_model_ids(db)
    if any(model.id in loaded for model in models):
        raise ConflictError(LOADED_MODEL_MESSAGE)
    return models


def _remove_dataset_folder(settings: Settings, *, dataset_id: int) -> int:
    """데이터셋의 모델 폴더(모든 판 · 학습이 남긴 폴더)를 지운다. 비운 바이트."""
    folder = settings.embedded_models_path / training_service.TRAINED_DIR_NAME / str(dataset_id)
    freed = embedded_models.folder_bytes(folder)
    training_service.remove_dataset_models(settings, dataset_id=dataset_id)
    return freed


def _remove_version_folder(settings: Settings, model: TrainedModel) -> int:
    """판 폴더(모델 파일 · 학습 설정)를 지운다. 비운 바이트."""
    folder = training_service.model_folder(
        settings, dataset_id=model.dataset_id, number=model.number
    )
    freed = embedded_models.folder_bytes(folder)
    shutil.rmtree(folder, ignore_errors=True)
    return freed


async def training_active(db: AsyncSession, *, dataset_id: int | None = None) -> bool:
    """학습이 기다리거나 도는지: 학습 도우미 실행 · 대기하거나 학습 중인 판. 데이터셋을 주지 않으면 어느 데이터셋이든.

    판 기록이 생기기 전(메모리 확인 · 설정 찾기)에도 실행은 돈다. 학습은 앞 판의 점수 · 예측과 견주므로 그동안 판을 건드리지 않는다.
    """
    run_where = [
        HelperRun.kind == HelperRunKind.TRAINING,
        HelperRun.status == HelperRunStatus.RUNNING,
    ]
    model_where = [TrainedModel.status.in_(ACTIVE_STATUSES)]
    if dataset_id is not None:
        run_where.append(HelperRun.dataset_id == dataset_id)
        model_where.append(TrainedModel.dataset_id == dataset_id)
    running = await db.scalar(select(exists().where(*run_where)))
    training = await db.scalar(select(exists().where(*model_where)))
    return bool(running or training)


# ---------- 줄 만들기 ----------


async def _trained_entries(db: AsyncSession, *, settings: Settings) -> list[ModelEntry]:
    rows = list(
        await db.execute(
            select(TrainedModel, Dataset.name)
            .join(Dataset, Dataset.id == TrainedModel.dataset_id)
            .order_by(TrainedModel.dataset_id, TrainedModel.number.desc())
        )
    )
    grouped: dict[int, tuple[str, list[TrainedModel]]] = {}
    for model, name in rows:
        grouped.setdefault(model.dataset_id, (name, []))[1].append(model)
    training_runs = await _datasets_with_training_runs(db)
    entries = []
    for dataset_id, (name, models) in grouped.items():
        used = next((model for model in models if model.is_used), None)
        finished = [model.finished_at or model.created_at for model in models]
        module = models[0].module
        uses = [ModelUse(module=module, role="쓰는 모델" if used is not None else "학습한 판")]
        entries.append(
            ModelEntry(
                key=f"{SOURCE_TRAINED}:{dataset_id}",
                source=SOURCE_TRAINED,
                name=name,
                module=module,
                dataset_id=dataset_id,
                uses=uses,
                size_bytes=sum(_model_bytes(settings, model) for model in models),
                last_at=max(finished) if finished else None,
                versions=len(models),
                used_number=used.number if used is not None else None,
                used_score=used.score if used is not None else None,
                best_number=_best_number(models),
                running=dataset_id in training_runs
                or any(model.status in ACTIVE_STATUSES for model in models),
            )
        )
    # 최근에 학습한 데이터셋부터(같으면 데이터셋 번호 순)
    entries.sort(
        key=lambda entry: (
            -(entry.last_at.timestamp() if entry.last_at else 0),
            entry.dataset_id or 0,
        )
    )
    return entries


def _base_entries(settings: Settings) -> list[ModelEntry]:
    entries = []
    for model in base_models.downloaded_base_models(settings):
        assert model.folder is not None
        files = [
            path
            for path in model.folder.rglob("*")
            if path.is_file() and path.name != base_models.MANIFEST_NAME
        ]
        size = embedded_models.folder_bytes(model.folder)
        manifest = model.folder / base_models.MANIFEST_NAME
        entries.append(
            ModelEntry(
                key=f"{SOURCE_BASE}:{model.name}",
                source=SOURCE_BASE,
                name=model.name,
                module=None,
                dataset_id=None,
                uses=[ModelUse(module=None, role=BASE_USE)],
                size_bytes=size,
                last_at=datetime.fromtimestamp(manifest.stat().st_mtime, tz=UTC),
                state=STATE_READY,
                repo=model.name,
                revision=model.revision,
                folder=str(model.folder),
                file_count=len(files),
                total_bytes=size,
            )
        )
    return entries


def _tokenizer_entries(settings: Settings) -> list[ModelEntry]:
    root = settings.embedded_models_path / tokenizers.TOKENIZERS_DIR_NAME
    if not root.is_dir():
        return []
    entries = []
    for folder in sorted(item for item in root.iterdir() if item.is_dir()):
        files = [path for path in folder.rglob("*") if path.is_file()]
        if not files:
            continue
        stamp = max(path.stat().st_mtime for path in files)
        entries.append(
            ModelEntry(
                key=f"{SOURCE_TOKENIZER}:{folder.name}",
                source=SOURCE_TOKENIZER,
                name=folder.name.replace("--", "/"),
                module=None,
                dataset_id=None,
                uses=[ModelUse(module=None, role=TOKENIZER_USE)],
                size_bytes=sum(path.stat().st_size for path in files),
                last_at=datetime.fromtimestamp(stamp).astimezone(),
                state=STATE_READY,
                folder=str(folder),
                file_count=len(files),
            )
        )
    return entries


# ---------- 정리 후보 ----------


async def _leftover_folders(
    db: AsyncSession,
    *,
    settings: Settings,
    by_dataset: dict[int, list[TrainedModel]],
    busy: set[int],
) -> list[CleanupItem]:
    """학습한 모델 폴더 가운데 기록이 가리키지 않는 것: 지운 데이터셋 · 기록이 없거나 파일을 지운 판 · 판 밖의 폴더."""
    root = settings.embedded_models_path / training_service.TRAINED_DIR_NAME
    if not root.is_dir():
        return []
    folder_ids = [
        int(item.name) for item in root.iterdir() if item.is_dir() and item.name.isdigit()
    ]
    alive = (
        set(await db.scalars(select(Dataset.id).where(Dataset.id.in_(folder_ids))))
        if folder_ids
        else set()
    )
    items = []
    for dataset_dir in sorted(item for item in root.iterdir() if item.is_dir()):
        if not dataset_dir.name.isdigit():
            continue
        dataset_id = int(dataset_dir.name)
        if dataset_id not in alive:
            items.append(
                _folder_item(settings, dataset_dir, f"데이터셋 {dataset_id}", "지운 데이터셋")
            )
            continue
        if dataset_id in busy:
            continue
        kept = {
            model.number for model in by_dataset.get(dataset_id, []) if model.folder is not None
        }
        for child in sorted(item for item in dataset_dir.iterdir() if item.is_dir()):
            is_kept_version = child.name.isdigit() and int(child.name) in kept
            if is_kept_version:
                continue
            why = "파일을 지운 판" if child.name.isdigit() else "학습 중간 폴더"
            items.append(
                _folder_item(settings, child, f"데이터셋 {dataset_id} · {child.name}", why)
            )
    return items


def _folder_item(settings: Settings, path: Path, name: str, why: str) -> CleanupItem:
    relative = path.relative_to(settings.storage_path)
    return CleanupItem(
        key=f"folder:{relative.as_posix()}",
        name=name,
        why=why,
        size_bytes=embedded_models.folder_bytes(path),
        path=path,
    )


def _stale_parts(settings: Settings) -> list[CleanupItem]:
    root = settings.embedded_models_path
    if not root.is_dir():
        return []
    now = time.time()
    items = []
    for path in sorted(root.rglob(f"*{embedded_models.PART_SUFFIX}")):
        if not path.is_file():
            continue
        stat = path.stat()
        idle = now - stat.st_mtime
        if idle < PART_STALE_S:
            continue
        relative = path.relative_to(settings.storage_path)
        items.append(
            CleanupItem(
                key=f"part:{relative.as_posix()}",
                name=relative.as_posix(),
                why=f"멈춘 지 {int(idle // SECONDS_PER_HOUR)}시간",
                size_bytes=stat.st_size,
                path=path,
            )
        )
    return items


# ---------- 작은 도움 ----------


async def _datasets_with_training_runs(db: AsyncSession) -> set[int]:
    """학습 도우미가 도는 데이터셋 번호(판 기록이 생기기 전인 메모리 확인 · 설정 찾기도)."""
    rows = await db.scalars(
        select(HelperRun.dataset_id).where(
            HelperRun.kind == HelperRunKind.TRAINING, HelperRun.status == HelperRunStatus.RUNNING
        )
    )
    return {int(dataset_id) for dataset_id in rows}


async def _datasets_with_active_jobs(db: AsyncSession) -> set[int]:
    """기다리거나 도는 작업이 있는 데이터셋 번호."""
    rows = await db.scalars(
        select(Job.dataset_id)
        .where(Job.status.in_(ACTIVE_JOB_STATUSES), Job.dataset_id.is_not(None))
        .distinct()
    )
    return {int(dataset_id) for dataset_id in rows}


def _best_number(models: list[TrainedModel]) -> int | None:
    """점수가 가장 좋은 끝난 판 번호(같으면 나중 판). 없으면 None."""
    scored = [
        model for model in models if model.status == TrainingStatus.DONE and model.score is not None
    ]
    if not scored:
        return None
    return max(scored, key=lambda model: (model.score, model.number)).number


def _model_bytes(settings: Settings, model: TrainedModel) -> int:
    if model.folder is None:
        return 0
    return embedded_models.folder_bytes(settings.storage_path / model.folder)


def _free_bytes(path: Path) -> int:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return 0
