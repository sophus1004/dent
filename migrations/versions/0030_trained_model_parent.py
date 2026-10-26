"""학습한 모델 판에 부모 판(가중치를 이어받은 판)을 둔다. 그래프 화면이 이 칸으로 판을 잇는다.

- system_trained_models.parent_id: 이어 학습한 판의 부모. 처음부터 학습한 판(지금까지의 모든 판)은 비운다.

Revision ID: 0030
Revises: 0029
Create Date: 2026-10-26 17:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | Sequence[str] | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("system_trained_models", sa.Column("parent_id", sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_system_trained_models_parent_id_system_trained_models"),
        "system_trained_models",
        "system_trained_models",
        ["parent_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_system_trained_models_parent_id"), "system_trained_models", ["parent_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_system_trained_models_parent_id"), table_name="system_trained_models")
    op.drop_constraint(
        op.f("fk_system_trained_models_parent_id_system_trained_models"),
        "system_trained_models",
        type_="foreignkey",
    )
    op.drop_column("system_trained_models", "parent_id")
