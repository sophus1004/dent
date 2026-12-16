"""모델 평가: 학습한 버전(또는 베이스 모델)을 고른 장치에 로드해 대상(데이터셋 안의 분할 · 다른 데이터셋의 분할)마다 잰다.

- system_model_evals: 평가 한 번(버전 · 로드할 곳 · 대상들 · 상태 · 작업)
- system_model_eval_scores: 대상마다 점수(지표 · 사실)
- classification_model_eval_results · retrieval_model_eval_results: 항목(문장 · 질의)마다 결과
- system_datasets.model_eval_columns: 평가 표에 더한 데이터셋 밖 대상 열쇠들

Revision ID: 0044
Revises: 0043
Create Date: 2026-11-25 16:29:17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0044"
down_revision: str | Sequence[str] | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "system_model_evals",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("module", sa.String(length=32), nullable=False),
        sa.Column("model_id", sa.BigInteger(), nullable=True),
        sa.Column("base_model", sa.Text(), nullable=False),
        sa.Column("device", sa.String(length=16), nullable=False),
        sa.Column(
            "targets",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("current", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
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
            name=op.f("ck_system_model_evals_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_system_model_evals_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["system_jobs.id"],
            name=op.f("fk_system_model_evals_job_id_system_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["system_trained_models.id"],
            name=op.f("fk_system_model_evals_model_id_system_trained_models"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_model_evals")),
    )
    op.create_index(
        op.f("ix_system_model_evals_dataset_id"), "system_model_evals", ["dataset_id"], unique=False
    )
    op.create_index(
        op.f("ix_system_model_evals_model_id"), "system_model_evals", ["model_id"], unique=False
    )
    op.create_table(
        "system_model_eval_scores",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("eval_id", sa.BigInteger(), nullable=False),
        sa.Column("target", sa.String(length=200), nullable=False),
        sa.Column("target_name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "facts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('done', 'skipped')", name=op.f("ck_system_model_eval_scores_status")
        ),
        sa.ForeignKeyConstraint(
            ["eval_id"],
            ["system_model_evals.id"],
            name=op.f("fk_system_model_eval_scores_eval_id_system_model_evals"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_model_eval_scores")),
        sa.UniqueConstraint(
            "eval_id", "target", name=op.f("uq_system_model_eval_scores_eval_id_target")
        ),
    )
    op.create_index(
        op.f("ix_system_model_eval_scores_eval_id"),
        "system_model_eval_scores",
        ["eval_id"],
        unique=False,
    )
    op.create_table(
        "classification_model_eval_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("score_id", sa.BigInteger(), nullable=False),
        sa.Column("record_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("predicted", sa.String(length=200), nullable=False),
        sa.Column("probability", sa.REAL(), nullable=False),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["score_id"],
            ["system_model_eval_scores.id"],
            name=op.f("fk_classification_model_eval_results_score_id_system_model_eval_scores"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_classification_model_eval_results")),
    )
    op.create_index(
        op.f("ix_classification_model_eval_results_score_id"),
        "classification_model_eval_results",
        ["score_id"],
        unique=False,
    )
    op.create_table(
        "retrieval_model_eval_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("score_id", sa.BigInteger(), nullable=False),
        sa.Column("query_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("ndcg", sa.REAL(), nullable=False),
        sa.Column("recall", sa.REAL(), nullable=False),
        sa.Column(
            "top",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["score_id"],
            ["system_model_eval_scores.id"],
            name=op.f("fk_retrieval_model_eval_results_score_id_system_model_eval_scores"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_model_eval_results")),
    )
    op.create_index(
        op.f("ix_retrieval_model_eval_results_score_id"),
        "retrieval_model_eval_results",
        ["score_id"],
        unique=False,
    )
    op.add_column(
        "system_datasets",
        sa.Column(
            "model_eval_columns",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("system_datasets", "model_eval_columns")
    op.drop_index(
        op.f("ix_retrieval_model_eval_results_score_id"), table_name="retrieval_model_eval_results"
    )
    op.drop_table("retrieval_model_eval_results")
    op.drop_index(
        op.f("ix_classification_model_eval_results_score_id"),
        table_name="classification_model_eval_results",
    )
    op.drop_table("classification_model_eval_results")
    op.drop_index(
        op.f("ix_system_model_eval_scores_eval_id"), table_name="system_model_eval_scores"
    )
    op.drop_table("system_model_eval_scores")
    op.drop_index(op.f("ix_system_model_evals_model_id"), table_name="system_model_evals")
    op.drop_index(op.f("ix_system_model_evals_dataset_id"), table_name="system_model_evals")
    op.drop_table("system_model_evals")
