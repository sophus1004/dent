"""올린 판 표를 만들고, 분류 판에 라벨 이름과 문턱 표를 채운다(판을 올려 예측하기 · 스튜디오).

- system_loaded_models: 메모리에 올린 판(원하는 상태). 관리 프로세스가 읽어 판마다 모델 서버를 띄운다.
- 분류 판의 settings.label_names: 모델이 내는 칸 차례의 라벨 이름. 학습할 때 라벨 번호 순으로 칸을 매겼으므로,
  판마다 남긴 예측의 '학습할 때의 라벨' 번호를 작은 것부터 늘어놓아 이름을 붙인다. 지운 라벨은 번호 그대로 둔다.
- 분류 판의 metrics.thresholds: 평가셋에서 가장 높은 확률이 문턱 이상인 문장 수와 그중 맞힌 수(문턱마다).
  dent.modules.classification.training.threshold_table과 같은 문턱으로 센다(마이그레이션은 앱 코드를 불러오지 않는다).

Revision ID: 0032
Revises: 0031
Create Date: 2026-10-28 21:00:00
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 문턱 표의 문턱 (classification.training.THRESHOLD_STEPS와 같다)
THRESHOLD_STEPS = (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 0.98, 0.99)


def _fill_labels(bind: sa.Connection) -> None:
    rows = bind.execute(
        sa.text(
            "SELECT p.model_id, p.label_id, l.name FROM ("
            "  SELECT DISTINCT model_id, label_id FROM classification_model_predictions"
            "  WHERE label_id IS NOT NULL) p "
            "JOIN system_trained_models m ON m.id = p.model_id "
            "LEFT JOIN classification_labels l ON l.id = p.label_id "
            "WHERE NOT (m.settings ? 'label_names') "
            "ORDER BY p.model_id, p.label_id"
        )
    ).all()
    names: dict[int, list[str]] = {}
    for model_id, label_id, name in rows:
        names.setdefault(model_id, []).append(name or str(label_id))
    for model_id, labels in names.items():
        bind.execute(
            sa.text(
                "UPDATE system_trained_models SET settings = settings || "
                "jsonb_build_object('label_names', CAST(:labels AS jsonb)) WHERE id = :id"
            ),
            {"labels": json.dumps(labels, ensure_ascii=False), "id": model_id},
        )


def _fill_thresholds(bind: sa.Connection) -> None:
    columns = ", ".join(
        f"count(*) FILTER (WHERE predicted_prob >= {th}) AS auto_{i}, "
        f"count(*) FILTER (WHERE predicted_prob >= {th} AND predicted_label_id = label_id) AS correct_{i}"
        for i, th in enumerate(THRESHOLD_STEPS)
    )
    rows = bind.execute(
        sa.text(
            f"SELECT p.model_id, {columns} FROM classification_model_predictions p "
            "JOIN system_trained_models m ON m.id = p.model_id "
            "WHERE p.in_eval AND NOT (m.metrics ? 'thresholds') GROUP BY p.model_id"
        )
    ).mappings()
    for row in rows:
        table = [
            {"th": th, "auto": int(row[f"auto_{i}"]), "correct": int(row[f"correct_{i}"])}
            for i, th in enumerate(THRESHOLD_STEPS)
        ]
        bind.execute(
            sa.text(
                "UPDATE system_trained_models SET metrics = metrics || "
                "jsonb_build_object('thresholds', CAST(:table AS jsonb)) WHERE id = :id"
            ),
            {"table": json.dumps(table), "id": row["model_id"]},
        )


def upgrade() -> None:
    op.create_table(
        "system_loaded_models",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("trained_model_id", sa.BigInteger(), nullable=False),
        sa.Column("device", sa.String(length=16), nullable=False),
        sa.Column("port", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trained_model_id"],
            ["system_trained_models.id"],
            name=op.f("fk_system_loaded_models_trained_model_id_system_trained_models"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_loaded_models")),
        sa.UniqueConstraint("port", name=op.f("uq_system_loaded_models_port")),
        sa.UniqueConstraint(
            "trained_model_id", name=op.f("uq_system_loaded_models_trained_model_id")
        ),
    )
    bind = op.get_bind()
    _fill_labels(bind)
    _fill_thresholds(bind)


def downgrade() -> None:
    op.drop_table("system_loaded_models")
    # 채운 라벨 이름 · 문턱 표는 그대로 둔다(있어도 옛 코드가 읽지 않는다).
