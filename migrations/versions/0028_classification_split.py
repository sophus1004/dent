"""분류 문장마다 학습 · 평가 분할을 저장한다(분할을 데이터 쪽에서 정한다).

- classification_records.split: train · eval. 있던 문장은 글 해시의 해시 몫으로 평가셋 15%를 정한다
  (system/splits.is_eval_key와 같은 규칙. 새로 만든 문장(도우미)은 학습). 근접 중복이 양쪽에 걸친 것은 진단의 '분할 누수'가 알린다.
- classification_dataset_settings.eval_share: 평가셋 몫(%), 기본 15.

Revision ID: 0028
Revises: 0027
Create Date: 2026-10-20 15:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# system/splits.py의 규칙과 같다: sha256("dent-split-42:" + 열쇠)의 16진수 앞 12자리를 수로 읽어 100으로 나눈 나머지가
# 평가셋 몫 미만이면 평가. 마이그레이션은 앱 코드를 부르지 않으므로 SQL로 같은 계산을 한다.
BACKFILL = """
UPDATE classification_records
SET split = 'eval'
WHERE (
    ('x' || substr(encode(sha256(convert_to('dent-split-42:' || text_hash, 'UTF8')), 'hex'), 1, 12))
    ::bit(48)::bigint % 100
) < 15
AND NOT (extra @> '{"도우미": "새 문장"}'::jsonb)
"""


def upgrade() -> None:
    op.add_column(
        "classification_records",
        sa.Column("split", sa.String(length=8), server_default="train", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_classification_records_split"),
        "classification_records",
        "split IN ('train', 'eval')",
    )
    op.create_index(
        "ix_classification_records_dataset_id_split",
        "classification_records",
        ["dataset_id", "split"],
        unique=False,
    )
    op.execute(BACKFILL)
    op.add_column(
        "classification_dataset_settings",
        sa.Column("eval_share", sa.Integer(), server_default="15", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("classification_dataset_settings", "eval_share")
    op.drop_index("ix_classification_records_dataset_id_split", table_name="classification_records")
    op.drop_constraint(
        op.f("ck_classification_records_split"), "classification_records", type_="check"
    )
    op.drop_column("classification_records", "split")
