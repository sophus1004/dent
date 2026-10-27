"""모델 목록 API (/api/v1/models): 이 PC의 모델(학습한 모델 · 내장 모델 · 토크나이저)을 한 곳에서 보고 파일을 정리한다.

정리는 파일만 지우고 기록은 남긴다. 쓰는 판 · 가장 좋은 판 · 내장 모델 · 학습 중인 데이터셋은 지우지 않는다.
하나씩: 판을 쓰는 모델로 두기 · 판 파일 지우기 · 받아 둔 내장 모델 지우기 · 토크나이저 지우기.
그래프: 모든 판과 베이스 모델. 판 기록 지우기는 그래프 화면만 쓴다(끝 판만, 파일을 지워도 판은 그래프에 남는다).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from dent.system import model_catalog as catalog_service
from dent.system.config import get_settings
from dent.system.db import get_db
from dent.system.schemas import (
    BoardValueRead,
    CleanupCreate,
    CleanupGroupRead,
    CleanupItemRead,
    CleanupPlanRead,
    CleanupResultRead,
    GraphRead,
    GraphRootRead,
    GraphVersionRead,
    LossCurveRead,
    ModelCatalogRead,
    ModelEntryRead,
    ModelRemovedRead,
    ModelUseRead,
    ProtectedModelRead,
    TrainedLineRead,
    TrainedVersionRead,
)

router = APIRouter(prefix="/models", tags=["모델"])

Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("")
async def get_catalog(db: Db) -> ModelCatalogRead:
    """모델 목록 · 모두 더한 크기 · 디스크 여유 · 정리하면 비울 크기."""
    catalog = await catalog_service.list_catalog(db, settings=get_settings())
    return ModelCatalogRead(
        entries=[_entry_read(entry) for entry in catalog.entries],
        total_bytes=catalog.total_bytes,
        free_bytes=catalog.free_bytes,
        cleanable_bytes=catalog.cleanable_bytes,
    )


@router.get("/trained/{dataset_id}")
async def get_trained_line(dataset_id: int, db: Db) -> TrainedLineRead:
    """데이터셋 하나의 판 줄(새것부터). 데이터셋이 없으면 404."""
    line = await catalog_service.trained_line(db, settings=get_settings(), dataset_id=dataset_id)
    return _line_read(line)


@router.get("/graph")
async def get_graph(db: Db) -> GraphRead:
    """판 그래프: 베이스 모델 · 판(부모 · 데이터셋 · 점수) · 학습 중인 데이터셋."""
    graph = await catalog_service.read_graph(db, settings=get_settings())
    return GraphRead(
        roots=[GraphRootRead(name=root.name, source=root.source) for root in graph.roots],
        versions=[_graph_version_read(version) for version in graph.versions],
        busy_dataset_ids=graph.busy_dataset_ids,
    )


@router.post("/trained/{dataset_id}/{number}/use")
async def use_version(dataset_id: int, number: int, db: Db) -> TrainedLineRead:
    """판을 쓰는 모델로 둔다. 없으면 404, 학습 중이거나 다 학습하지 않았으면 409."""
    line = await catalog_service.use_version(
        db, settings=get_settings(), dataset_id=dataset_id, number=number
    )
    return _line_read(line)


@router.delete("/trained/{dataset_id}/{number}/files")
async def delete_version_files(dataset_id: int, number: int, db: Db) -> ModelRemovedRead:
    """판의 모델 파일만 지운다(기록 · 점수는 남는다). 없으면 404, 학습 중이거나 쓰는 판이면 409."""
    freed = await catalog_service.delete_version_files(
        db, settings=get_settings(), dataset_id=dataset_id, number=number
    )
    return ModelRemovedRead(freed_bytes=freed)


@router.delete("/trained/{dataset_id}/{number}")
async def delete_version(dataset_id: int, number: int, db: Db) -> ModelRemovedRead:
    """판 기록까지 지운다(그래프 화면). 없으면 404, 학습 중 · 쓰는 판 · 자식 판이 있으면 409."""
    freed = await catalog_service.delete_version(
        db, settings=get_settings(), dataset_id=dataset_id, number=number
    )
    return ModelRemovedRead(freed_bytes=freed)


@router.delete("/builtin/{key}")
async def delete_builtin(key: str, db: Db) -> ModelRemovedRead:
    """받아 둔 내장 모델 파일을 지운다. 없으면 404, 이번 실행에 올렸거나 학습이 쓰는 중이면 409."""
    freed = await catalog_service.delete_builtin(db, settings=get_settings(), key=key)
    return ModelRemovedRead(freed_bytes=freed)


@router.delete("/tokenizers/{name}")
async def delete_tokenizer(name: str) -> ModelRemovedRead:
    """받은 토크나이저를 지운다. 없으면 404."""
    freed = catalog_service.delete_tokenizer(get_settings(), name=name)
    return ModelRemovedRead(freed_bytes=freed)


@router.get("/cleanup")
async def get_cleanup(db: Db) -> CleanupPlanRead:
    """정리할 수 있는 것(까닭별 묶음)과 지우지 않는 것."""
    plan = await catalog_service.cleanup_plan(db, settings=get_settings())
    return CleanupPlanRead(
        groups=[
            CleanupGroupRead(
                key=group.key,
                title=group.title,
                items=[
                    CleanupItemRead(
                        key=item.key, name=item.name, why=item.why, size_bytes=item.size_bytes
                    )
                    for item in group.items
                ],
            )
            for group in plan.groups
        ],
        protected=[ProtectedModelRead(name=name, why=why) for name, why in plan.protected],
        total_bytes=sum(item.size_bytes for item in plan.items),
    )


@router.post("/cleanup")
async def run_cleanup(data: CleanupCreate, db: Db) -> CleanupResultRead:
    """고른 것의 파일을 지운다(기록은 남는다). 열쇠가 비었으면 422."""
    result = await catalog_service.clean(db, settings=get_settings(), keys=data.keys)
    return CleanupResultRead(
        removed=result.removed, freed_bytes=result.freed_bytes, skipped=result.skipped
    )


def _entry_read(entry: catalog_service.ModelEntry) -> ModelEntryRead:
    return ModelEntryRead(
        key=entry.key,
        source=entry.source,
        name=entry.name,
        module=entry.module,
        dataset_id=entry.dataset_id,
        uses=[ModelUseRead(module=use.module, role=use.role) for use in entry.uses],
        size_bytes=entry.size_bytes,
        last_at=entry.last_at,
        versions=entry.versions,
        used_number=entry.used_number,
        used_score=entry.used_score,
        best_number=entry.best_number,
        running=entry.running,
        state=entry.state,
        repo=entry.repo,
        revision=entry.revision,
        folder=entry.folder,
        file_count=entry.file_count,
        total_bytes=entry.total_bytes,
    )


def _line_read(line: catalog_service.TrainedLine) -> TrainedLineRead:
    return TrainedLineRead(
        dataset_id=line.dataset.id,
        dataset_name=line.dataset.name,
        module=line.dataset.module,
        versions=[_version_read(version) for version in line.versions],
    )


def _graph_version_read(version: catalog_service.GraphVersion) -> GraphVersionRead:
    model = version.model
    base = _version_read(
        catalog_service.TrainedVersion(
            model=model, size_bytes=version.size_bytes, is_best=version.is_best
        )
    )
    return GraphVersionRead(
        **base.model_dump(),
        id=model.id,
        parent_id=model.parent_id,
        dataset_id=model.dataset_id,
        dataset_name=version.dataset_name,
        module=model.module,
    )


def _version_read(version: catalog_service.TrainedVersion) -> TrainedVersionRead:
    model = version.model
    metrics = model.metrics or {}
    seconds = metrics.get("seconds")
    peak_bytes = metrics.get("peak_bytes")
    return TrainedVersionRead(
        number=model.number,
        status=model.status,
        base_model=model.base_model,
        device=model.device,
        score=model.score,
        is_used=model.is_used,
        is_best=version.is_best,
        kept=model.kept,
        train_count=model.train_count,
        eval_count=model.eval_count,
        settings=model.settings or {},
        seconds=float(seconds) if isinstance(seconds, (int, float)) else None,
        peak_bytes=int(peak_bytes) if isinstance(peak_bytes, (int, float)) else None,
        board=_board_read(metrics.get("board")),
        curve=_curve_read(metrics.get("curve"), metrics.get("best_epochs")),
        data_key=model.data_key,
        size_bytes=version.size_bytes,
        has_files=model.folder is not None,
        run_id=model.run_id,
        created_at=model.created_at,
        finished_at=model.finished_at,
    )


def _board_read(board: Any) -> list[BoardValueRead]:
    """metrics.board에서 이름 · 값이 맞는 칸만(모양이 다른 칸은 건너뛴다)."""
    if not isinstance(board, list):
        return []
    return [
        BoardValueRead(name=item["name"], value=float(item["value"]))
        for item in board
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and isinstance(item.get("value"), (int, float))
    ]


def _curve_read(curve: Any, best_epochs: Any) -> LossCurveRead | None:
    """metrics.curve(첫 폴드의 에폭마다 학습 · 검증 손실)와 그 폴드가 멈춘 에폭. 모양이 다르면 None."""
    if not isinstance(curve, dict):
        return None

    def losses(key: str) -> list[float]:
        values = curve.get(key)
        if not isinstance(values, list):
            return []
        return [float(value) for value in values if isinstance(value, (int, float))]

    valid = losses("valid")
    if not valid:
        return None
    first = best_epochs[0] if isinstance(best_epochs, list) and best_epochs else None
    return LossCurveRead(
        train=losses("train"),
        valid=valid,
        best_epoch=int(first) if isinstance(first, (int, float)) else None,
    )
