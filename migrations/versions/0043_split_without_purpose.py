"""분할에서 용도를 뺀다(분할은 이름 있는 나눔일 뿐, 어느 분할로 학습 · 평가할지는 학습할 때 고른다).

- system_splits.purpose 칸과 그 제약을 지운다. 학습 준비 카드가 분할 이름으로 처음 자리를 짐작한다
  (train → 학습 · validation → 검증 · test → 평가).

Revision ID: 0043
Revises: 0042
Create Date: 2026-11-25 14:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: str | Sequence[str] | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 되돌릴 때 이름으로 다시 채우는 용도 (그 밖의 이름은 안 씀)
PURPOSE_OF_NAME = (("train", "train"), ("validation", "dev"), ("test", "eval"))


def upgrade() -> None:
    op.drop_constraint(op.f("ck_system_splits_purpose"), "system_splits", type_="check")
    op.drop_column("system_splits", "purpose")


def downgrade() -> None:
    op.add_column(
        "system_splits",
        sa.Column("purpose", sa.String(length=16), server_default="none", nullable=False),
    )
    for name, purpose in PURPOSE_OF_NAME:
        op.execute(
            sa.text("UPDATE system_splits SET purpose = :purpose WHERE name = :name").bindparams(
                purpose=purpose, name=name
            )
        )
    op.alter_column("system_splits", "purpose", server_default=None)
    op.create_check_constraint(
        op.f("ck_system_splits_purpose"),
        "system_splits",
        "purpose IN ('train', 'dev', 'eval', 'none')",
    )
