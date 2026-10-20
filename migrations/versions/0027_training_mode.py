"""학습 모드: 이 PC에서 학습한 모델 판과 문장마다 예측, 도우미 실행의 종류(데이터 · 학습).

- system_trained_models: 데이터셋마다 #1, #2 … 판(장치 · 설정 · 잰 것 · 유지/되돌림 · 쓰는 모델 · 파일 폴더).
- classification_model_predictions: 판이 문장마다 예측한 라벨 · 확률 · 틀린 문장의 칸(데이터 탓 · 모델 탓 · 애매) · Jev.
- system_helper_runs.kind: data(데이터 도우미) · training(학습 도우미). 모드마다 자기 종류의 마지막 실행을 보인다.

Revision ID: 0027
Revises: 0026
Create Date: 2026-10-20 11:38:11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_trained_models",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("module", sa.String(length=32), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column("base_model", sa.Text(), nullable=False),
        sa.Column("device", sa.String(length=16), nullable=False),
        sa.Column(
            "settings",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("train_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("eval_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("kept", sa.Boolean(), nullable=True),
        sa.Column(
            "fixes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("is_used", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("folder", sa.Text(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed', 'stopped')",
            name=op.f("ck_system_trained_models_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_system_trained_models_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["system_helper_runs.id"],
            name=op.f("fk_system_trained_models_run_id_system_helper_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_trained_models")),
        sa.UniqueConstraint(
            "dataset_id", "number", name=op.f("uq_system_trained_models_dataset_id_number")
        ),
    )
    op.create_index(
        op.f("ix_system_trained_models_dataset_id"),
        "system_trained_models",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        "uq_system_trained_models_used",
        "system_trained_models",
        ["dataset_id"],
        unique=True,
        postgresql_where=sa.text("is_used"),
    )
    op.create_table(
        "classification_model_predictions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("model_id", sa.BigInteger(), nullable=False),
        sa.Column("record_id", sa.BigInteger(), nullable=False),
        sa.Column("in_eval", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("label_id", sa.BigInteger(), nullable=True),
        sa.Column("predicted_label_id", sa.BigInteger(), nullable=True),
        sa.Column("predicted_prob", sa.REAL(), nullable=False),
        sa.Column("label_prob", sa.REAL(), nullable=False),
        sa.Column("bucket", sa.String(length=16), nullable=True),
        sa.Column("jev_label_id", sa.BigInteger(), nullable=True),
        sa.Column("jev_prob", sa.REAL(), nullable=True),
        sa.CheckConstraint(
            "bucket IN ('data', 'model', 'unsure')",
            name=op.f("ck_classification_model_predictions_bucket"),
        ),
        sa.ForeignKeyConstraint(
            ["jev_label_id"],
            ["classification_labels.id"],
            name=op.f("fk_classification_model_predictions_jev_label_id_classification_labels"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["classification_labels.id"],
            name=op.f("fk_classification_model_predictions_label_id_classification_labels"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["system_trained_models.id"],
            name=op.f("fk_classification_model_predictions_model_id_system_trained_models"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["predicted_label_id"],
            ["classification_labels.id"],
            name=op.f(
                "fk_classification_model_predictions_predicted_label_id_classification_labels"
            ),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["classification_records.id"],
            name=op.f("fk_classification_model_predictions_record_id_classification_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_model_predictions")),
        sa.UniqueConstraint(
            "model_id",
            "record_id",
            name=op.f("uq_classification_model_predictions_model_id_record_id"),
        ),
    )
    op.create_index(
        "ix_classification_model_predictions_bucket",
        "classification_model_predictions",
        ["model_id", "bucket"],
        unique=False,
    )
    op.create_index(
        op.f("ix_classification_model_predictions_record_id"),
        "classification_model_predictions",
        ["record_id"],
        unique=False,
    )
    op.add_column(
        "system_helper_runs",
        sa.Column("kind", sa.String(length=16), server_default="data", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_system_helper_runs_kind"), "system_helper_runs", "kind IN ('data', 'training')"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_system_helper_runs_kind"), "system_helper_runs", type_="check")
    op.drop_column("system_helper_runs", "kind")
    op.drop_index(
        op.f("ix_classification_model_predictions_record_id"),
        table_name="classification_model_predictions",
    )
    op.drop_index(
        "ix_classification_model_predictions_bucket", table_name="classification_model_predictions"
    )
    op.drop_table("classification_model_predictions")
    op.drop_index(
        "uq_system_trained_models_used",
        table_name="system_trained_models",
        postgresql_where=sa.text("is_used"),
    )
    op.drop_index(op.f("ix_system_trained_models_dataset_id"), table_name="system_trained_models")
    op.drop_table("system_trained_models")
