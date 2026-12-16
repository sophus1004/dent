"""외부 평가 표시명은 데이터셋 이름과 분할 이름을 함께 담는다."""

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("system_model_eval_scores", "target_name", type_=sa.Text())


def downgrade() -> None:
    # 이전 스키마로 돌아갈 때 긴 표시명만 줄인다. 대상 식별자는 별개다.
    op.alter_column(
        "system_model_eval_scores",
        "target_name",
        type_=sa.String(200),
        postgresql_using="left(target_name, 200)",
    )
