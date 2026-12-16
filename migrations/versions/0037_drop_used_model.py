"""'쓰는 모델'을 없앤다: 버전마다 표시하던 칸(is_used)과 데이터셋마다 하나뿐이게 막던 부분 UNIQUE를 지운다.

사람이 고르던 대표 버전 대신, 대표가 필요한 곳(데이터 모드 진단의 '학습' 줄 · 데이터 탭의 '모델' 거르기 · 데이터셋 머리의 F1)은
늘 가장 좋은 버전(평가셋 점수가 가장 높은 다 학습한 버전)을 쓴다. 체크포인트 남기기도 점수 높은 순이다.

Revision ID: 0037
Revises: 0036
Create Date: 2026-11-12 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | Sequence[str] | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "system_trained_models"
INDEX = "uq_system_trained_models_used"


def upgrade() -> None:
    op.drop_index(INDEX, table_name=TABLE)
    op.drop_column(TABLE, "is_used")


def downgrade() -> None:
    op.add_column(TABLE, sa.Column("is_used", sa.Boolean(), server_default="false", nullable=False))
    op.create_index(INDEX, TABLE, ["dataset_id"], unique=True, postgresql_where=sa.text("is_used"))
