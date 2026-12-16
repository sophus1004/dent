"""검색 문서에 원문 속성 칸을 더한다.

- retrieval_documents.attributes: 가져올 때 고른 원문 속성 칸들의 값 {칸 이름: 값}(시행일 · 버전 · 부서 …).
  나누면 청크가 물려받고, 코퍼스 내보내기가 metadata.attributes로 싣는다. 이미 있는 문서는 빈 값이다.

Revision ID: 0040
Revises: 0039
Create Date: 2026-11-19 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "retrieval_documents",
        sa.Column(
            "attributes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("retrieval_documents", "attributes")
