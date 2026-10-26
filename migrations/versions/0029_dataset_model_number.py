"""데이터셋마다 마지막으로 매긴 학습한 모델 판 번호를 둔다(판 기록을 지워도 번호를 다시 쓰지 않게).

- system_datasets.last_model_number: 있던 데이터셋은 가장 큰 판 번호로 채운다.

Revision ID: 0029
Revises: 0028
Create Date: 2026-10-26 10:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BACKFILL = """
UPDATE system_datasets AS dataset
SET last_model_number = found.number
FROM (
    SELECT dataset_id, max(number) AS number FROM system_trained_models GROUP BY dataset_id
) AS found
WHERE found.dataset_id = dataset.id
"""


def upgrade() -> None:
    op.add_column(
        "system_datasets",
        sa.Column("last_model_number", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(BACKFILL)


def downgrade() -> None:
    op.drop_column("system_datasets", "last_model_number")
