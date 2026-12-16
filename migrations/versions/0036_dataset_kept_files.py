"""데이터셋마다 체크포인트를 남길 버전 수.

- system_datasets.kept_model_files: 학습 준비 카드 · 모델 화면에서 정한 수. 비면 지난번에 정한 값(system_settings의
  kept_model_files)을 쓴다. 한 곳의 값을 모든 데이터셋이 쓰면 다른 데이터셋에서 수를 줄였을 때 정리 화면이 이 데이터셋의
  체크포인트까지 지울 것으로 보여, 데이터셋마다 둔다.
- 버전이 있는 데이터셋은 지금 값(없으면 기본 3)으로 채운다(지금 남은 체크포인트가 정리 대상으로 바뀌지 않게).

Revision ID: 0036
Revises: 0035
Create Date: 2026-11-12 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "system_datasets"
COLUMN = "kept_model_files"
# 채울 값: 지난번에 정한 값이 1~20 정수면 그것, 아니면 기본 3
FILL = """
UPDATE system_datasets AS d
SET kept_model_files = COALESCE(
    (
        SELECT (s.value #>> '{}')::int
        FROM system_settings AS s
        WHERE s.key = 'kept_model_files'
          AND jsonb_typeof(s.value) = 'number'
          AND (s.value #>> '{}')::numeric BETWEEN 1 AND 20
    ),
    3
)
WHERE EXISTS (SELECT 1 FROM system_trained_models AS m WHERE m.dataset_id = d.id)
"""


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.Integer(), nullable=True))
    op.execute(FILL)


def downgrade() -> None:
    op.drop_column(TABLE, COLUMN)
