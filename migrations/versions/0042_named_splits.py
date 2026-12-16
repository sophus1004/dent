"""분할을 이름 + 용도로 바꾼다(분류 · 검색).

- system_splits: 데이터셋의 분할(이름 · 용도 학습용 train · 검증용 dev · 평가용 eval · 안 씀 none · 차례 · 출처 글).
- system_split_logs: 분할을 바꾼 기록(가져오기 · 나누기 · 누수 맞추기 · 옮기기 …, 되돌릴 일은 옮긴 항목을 함께).
- classification_records.split_id · retrieval_queries.split_id: 항목의 분할(지우면 '분할 없음').
  있던 두 쪽(train · eval)은 데이터셋마다 분할 'train'(학습용) · 'test'(평가용)로 옮기고 옛 split 칸을 지운다.

Revision ID: 0042
Revises: 0041
Create Date: 2026-11-24 10:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 옮길 모듈 표: (항목 표, 모듈 이름)
ITEM_TABLES = (("classification_records", "classification"), ("retrieval_queries", "retrieval"))

# 옛 쪽 → (새 분할 이름, 용도, 차례)
OLD_SIDES = (("train", "train", "train", 1), ("eval", "test", "eval", 2))

# 옮긴 분할의 출처 글
MIGRATED_NOTE = "이전 분할"


def upgrade() -> None:
    op.create_table(
        "system_splits",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("note", sa.String(length=200), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('train', 'dev', 'eval', 'none')", name=op.f("ck_system_splits_purpose")
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_system_splits_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_splits")),
        sa.UniqueConstraint("dataset_id", "name", name=op.f("uq_system_splits_dataset_id_name")),
    )
    op.create_index(
        op.f("ix_system_splits_dataset_id"), "system_splits", ["dataset_id"], unique=False
    )
    op.create_table(
        "system_split_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column(
            "summary",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "moves",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_splits",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('import', 'split', 'fix', 'move', 'merge', 'delete')",
            name=op.f("ck_system_split_logs_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_system_split_logs_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_split_logs")),
    )
    op.create_index(
        op.f("ix_system_split_logs_dataset_id"), "system_split_logs", ["dataset_id"], unique=False
    )
    for table, module in ITEM_TABLES:
        op.add_column(table, sa.Column("split_id", sa.BigInteger(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}_split_id_system_splits"),
            table,
            "system_splits",
            ["split_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(op.f(f"ix_{table}_split_id"), table, ["split_id"], unique=False)
        # 이 모듈의 데이터셋마다 두 분할을 만들고(항목이 없어도: 빈 평가용도 보이게) 옛 쪽을 옮긴다.
        for old, name, purpose, position in OLD_SIDES:
            op.execute(
                sa.text(
                    "INSERT INTO system_splits (dataset_id, name, purpose, position, note) "
                    "SELECT id, :name, :purpose, :position, :note FROM system_datasets "
                    "WHERE module = :module"
                ).bindparams(
                    name=name, purpose=purpose, position=position, note=MIGRATED_NOTE, module=module
                )
            )
            op.execute(
                sa.text(
                    f"UPDATE {table} AS item SET split_id = split.id FROM system_splits AS split "
                    "WHERE split.dataset_id = item.dataset_id AND split.name = :name "
                    "AND item.split = :old"
                ).bindparams(name=name, old=old)
            )
        op.drop_index(f"ix_{table}_dataset_id_split", table_name=table)
        op.drop_constraint(op.f(f"ck_{table}_split"), table, type_="check")
        op.drop_column(table, "split")


def downgrade() -> None:
    for table, _module in ITEM_TABLES:
        op.add_column(
            table,
            sa.Column("split", sa.String(length=8), server_default="train", nullable=False),
        )
        op.execute(
            sa.text(
                f"UPDATE {table} AS item SET split = 'eval' FROM system_splits AS split "
                "WHERE split.id = item.split_id AND split.purpose = 'eval'"
            )
        )
        op.create_check_constraint(op.f(f"ck_{table}_split"), table, "split IN ('train', 'eval')")
        op.create_index(f"ix_{table}_dataset_id_split", table, ["dataset_id", "split"])
        op.drop_index(op.f(f"ix_{table}_split_id"), table_name=table)
        op.drop_constraint(op.f(f"fk_{table}_split_id_system_splits"), table, type_="foreignkey")
        op.drop_column(table, "split_id")
    op.drop_index(op.f("ix_system_split_logs_dataset_id"), table_name="system_split_logs")
    op.drop_table("system_split_logs")
    op.drop_index(op.f("ix_system_splits_dataset_id"), table_name="system_splits")
    op.drop_table("system_splits")
