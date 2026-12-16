"""검색 평가 데이터 테이블을 더한다(모델 모드 · 평가 데이터).

- retrieval_eval_sets: 가져온 평가 데이터 한 벌(이름 · 정답 칸이 가리키는 것 · 고른 칸 · 질의 수 · 정답 수).
- retrieval_eval_queries: 평가 데이터의 질의와 정답들.
- retrieval_eval_runs: 평가 데이터를 로드한 버전 하나로 잰 한 번(상태 · 점수). 버전 기록을 지우면 함께 지운다.
- retrieval_eval_results: 질의마다 결과(첫 정답 순위 · 점수 · 정답마다 순위 · 위 10).

Revision ID: 0041
Revises: 0040
Create Date: 2026-11-19 18:40:21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "retrieval_eval_sets",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("answer_by", sa.String(length=16), nullable=False),
        sa.Column(
            "columns",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("query_count", sa.Integer(), nullable=False),
        sa.Column("answer_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "answer_by IN ('document', 'doc_key', 'origin', 'text')",
            name=op.f("ck_retrieval_eval_sets_answer_by"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_retrieval_eval_sets_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_eval_sets")),
    )
    op.create_index(
        op.f("ix_retrieval_eval_sets_dataset_id"),
        "retrieval_eval_sets",
        ["dataset_id"],
        unique=False,
    )
    op.create_table(
        "retrieval_eval_queries",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("eval_set_id", sa.BigInteger(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "answers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["eval_set_id"],
            ["retrieval_eval_sets.id"],
            name=op.f("fk_retrieval_eval_queries_eval_set_id_retrieval_eval_sets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_eval_queries")),
    )
    op.create_index(
        op.f("ix_retrieval_eval_queries_eval_set_id"),
        "retrieval_eval_queries",
        ["eval_set_id"],
        unique=False,
    )
    op.create_table(
        "retrieval_eval_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("eval_set_id", sa.BigInteger(), nullable=False),
        sa.Column("trained_model_id", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "metrics",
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
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'done', 'failed')",
            name=op.f("ck_retrieval_eval_runs_status"),
        ),
        sa.ForeignKeyConstraint(
            ["eval_set_id"],
            ["retrieval_eval_sets.id"],
            name=op.f("fk_retrieval_eval_runs_eval_set_id_retrieval_eval_sets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trained_model_id"],
            ["system_trained_models.id"],
            name=op.f("fk_retrieval_eval_runs_trained_model_id_system_trained_models"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_eval_runs")),
    )
    op.create_index(
        op.f("ix_retrieval_eval_runs_eval_set_id"),
        "retrieval_eval_runs",
        ["eval_set_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_retrieval_eval_runs_trained_model_id"),
        "retrieval_eval_runs",
        ["trained_model_id"],
        unique=False,
    )
    op.create_table(
        "retrieval_eval_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("eval_run_id", sa.BigInteger(), nullable=False),
        sa.Column("eval_query_id", sa.BigInteger(), nullable=False),
        sa.Column("scored", sa.Boolean(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("ndcg", sa.REAL(), nullable=False),
        sa.Column("recall", sa.REAL(), nullable=False),
        sa.Column("all_found", sa.Boolean(), nullable=False),
        sa.Column(
            "found",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "top",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["eval_query_id"],
            ["retrieval_eval_queries.id"],
            name=op.f("fk_retrieval_eval_results_eval_query_id_retrieval_eval_queries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["eval_run_id"],
            ["retrieval_eval_runs.id"],
            name=op.f("fk_retrieval_eval_results_eval_run_id_retrieval_eval_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_eval_results")),
        sa.UniqueConstraint(
            "eval_run_id",
            "eval_query_id",
            name=op.f("uq_retrieval_eval_results_eval_run_id_eval_query_id"),
        ),
    )
    op.create_index(
        op.f("ix_retrieval_eval_results_eval_query_id"),
        "retrieval_eval_results",
        ["eval_query_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_retrieval_eval_results_eval_run_id"),
        "retrieval_eval_results",
        ["eval_run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_retrieval_eval_results_eval_run_id"), table_name="retrieval_eval_results"
    )
    op.drop_index(
        op.f("ix_retrieval_eval_results_eval_query_id"), table_name="retrieval_eval_results"
    )
    op.drop_table("retrieval_eval_results")
    op.drop_index(op.f("ix_retrieval_eval_runs_trained_model_id"), table_name="retrieval_eval_runs")
    op.drop_index(op.f("ix_retrieval_eval_runs_eval_set_id"), table_name="retrieval_eval_runs")
    op.drop_table("retrieval_eval_runs")
    op.drop_index(
        op.f("ix_retrieval_eval_queries_eval_set_id"), table_name="retrieval_eval_queries"
    )
    op.drop_table("retrieval_eval_queries")
    op.drop_index(op.f("ix_retrieval_eval_sets_dataset_id"), table_name="retrieval_eval_sets")
    op.drop_table("retrieval_eval_sets")
