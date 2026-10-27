"""학습한 모델 판에 데이터 지문을 두고, 분류 판의 리더보드 지표를 채운다(모델 화면의 리더보드).

- system_trained_models.data_key: 학습 · 평가 데이터 지문(항목 · 정답 · 분할). 같은 지문의 판끼리만 순위를 매긴다.
  이미 있는 분류 판은 판마다 남긴 예측(학습할 때의 라벨 · 평가셋인지)으로 채운다. 예측이 없는 판은 비운다.
- 분류 판의 metrics.board: Accuracy · 매크로 Precision · Recall · F1. 라벨별 지표(per_label)로 채운다.

지문은 dent.system.training.data_key와 같은 방법으로 센다(마이그레이션은 앱 코드를 불러오지 않는다).

Revision ID: 0031
Revises: 0030
Create Date: 2026-10-27 18:30:00
"""

import hashlib
import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 데이터 지문의 길이(sha256 16진수 앞자리)
DATA_KEY_LENGTH = 16


def _finish(digest: Any) -> str:
    return digest.hexdigest()[:DATA_KEY_LENGTH]


def _fill_data_keys(bind: sa.Connection) -> None:
    # 예측은 판마다 수만 줄이 될 수 있어 판 · 항목 순으로 흘려 읽으며 판마다 지문을 이어 센다.
    # 흘려 읽기는 이 문장에만 건다(연결에 걸면 alembic의 판 기록 UPDATE까지 줄 수를 모르게 된다).
    result = bind.execute(
        sa.text(
            "SELECT model_id, record_id, label_id, in_eval FROM classification_model_predictions "
            "ORDER BY model_id, record_id"
        ).execution_options(stream_results=True)
    )
    keys: dict[int, str] = {}
    current: int | None = None
    digest: Any = None
    for model_id, record_id, label_id, in_eval in result:
        line = f"{record_id}:{'' if label_id is None else label_id}:{1 if in_eval else 0}"
        if model_id != current:
            if current is not None:
                keys[current] = _finish(digest)
            current, digest = model_id, hashlib.sha256(line.encode())
        else:
            digest.update(("\n" + line).encode())
    if current is not None:
        keys[current] = _finish(digest)
    for model_id, key in keys.items():
        bind.execute(
            sa.text("UPDATE system_trained_models SET data_key = :key WHERE id = :id"),
            {"key": key, "id": model_id},
        )


def _board(metrics: dict[str, Any]) -> list[dict[str, Any]] | None:
    per_label = metrics.get("per_label")
    accuracy = metrics.get("accuracy")
    if not isinstance(per_label, list) or not isinstance(accuracy, (int, float)):
        return None
    present = [item for item in per_label if item.get("support")]

    def mean(key: str) -> float:
        values = [float(item.get(key) or 0) for item in present]
        return round(sum(values) / len(values), 4) if values else 0.0

    return [
        {"name": "Accuracy", "value": round(float(accuracy), 4)},
        {"name": "Precision", "value": mean("precision")},
        {"name": "Recall", "value": mean("recall")},
        {"name": "F1", "value": mean("f1")},
    ]


def _fill_boards(bind: sa.Connection) -> None:
    rows = bind.execute(
        sa.text("SELECT id, metrics FROM system_trained_models WHERE module = 'classification'")
    )
    for model_id, metrics in list(rows):
        if not isinstance(metrics, dict) or "board" in metrics:
            continue
        board = _board(metrics)
        if board is None:
            continue
        bind.execute(
            sa.text(
                "UPDATE system_trained_models SET metrics = CAST(:metrics AS jsonb) WHERE id = :id"
            ),
            {
                "metrics": json.dumps({**metrics, "board": board}, ensure_ascii=False),
                "id": model_id,
            },
        )


def upgrade() -> None:
    op.add_column(
        "system_trained_models",
        sa.Column("data_key", sa.String(length=DATA_KEY_LENGTH), nullable=True),
    )
    bind = op.get_bind()
    _fill_data_keys(bind)
    _fill_boards(bind)


def downgrade() -> None:
    op.execute("UPDATE system_trained_models SET metrics = metrics - 'board'")
    op.drop_column("system_trained_models", "data_key")
