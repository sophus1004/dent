"""검색 학습의 결과를 둔다.

- retrieval_model_results: 학습한 검색 버전(system_trained_models)이 평가 질의마다 찾은 결과(첫 정답 순위 · nDCG@10 ·
  Recall@10 · 위 10 문서 · 정답마다 순위). 버전 기록이나 질의를 지우면 함께 지운다.
- retrieval_base_scores: 베이스 모델을 학습 없이 잰 점수(리더보드의 '베이스' 줄). 데이터셋 · 베이스 모델 · 데이터 지문마다 하나.

Revision ID: 0039
Revises: 0038
Create Date: 2026-11-18 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# system/models.py의 DATA_KEY_LENGTH와 같다
DATA_KEY_LENGTH = 16


def upgrade() -> None:
    op.create_table(
        "retrieval_model_results",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("trained_model_id", sa.BigInteger(), nullable=False),
        sa.Column("query_id", sa.BigInteger(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("ndcg", sa.REAL(), nullable=False),
        sa.Column("recall", sa.REAL(), nullable=False),
        sa.Column(
            "top",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "positives",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["query_id"],
            ["retrieval_queries.id"],
            name=op.f("fk_retrieval_model_results_query_id_retrieval_queries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["trained_model_id"],
            ["system_trained_models.id"],
            name=op.f("fk_retrieval_model_results_trained_model_id_system_trained_models"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_model_results")),
        sa.UniqueConstraint(
            "trained_model_id",
            "query_id",
            name=op.f("uq_retrieval_model_results_trained_model_id_query_id"),
        ),
    )
    op.create_index(
        op.f("ix_retrieval_model_results_query_id"),
        "retrieval_model_results",
        ["query_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_retrieval_model_results_trained_model_id"),
        "retrieval_model_results",
        ["trained_model_id"],
        unique=False,
    )
    op.create_table(
        "retrieval_base_scores",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("base_model", sa.Text(), nullable=False),
        sa.Column("data_key", sa.String(length=DATA_KEY_LENGTH), nullable=False),
        sa.Column(
            "metrics",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "ranks",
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
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_retrieval_base_scores_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retrieval_base_scores")),
        sa.UniqueConstraint(
            "dataset_id",
            "base_model",
            "data_key",
            name=op.f("uq_retrieval_base_scores_dataset_id_base_model_data_key"),
        ),
    )
    op.create_index(
        op.f("ix_retrieval_base_scores_dataset_id"),
        "retrieval_base_scores",
        ["dataset_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_retrieval_base_scores_dataset_id"), table_name="retrieval_base_scores")
    op.drop_table("retrieval_base_scores")
    op.drop_index(
        op.f("ix_retrieval_model_results_trained_model_id"), table_name="retrieval_model_results"
    )
    op.drop_index(op.f("ix_retrieval_model_results_query_id"), table_name="retrieval_model_results")
    op.drop_table("retrieval_model_results")
