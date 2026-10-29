"""스튜디오 테이블: 워크플로우와 그 판(요청 한 번에 LLM이 만든 워크플로우 · 만드는 단계 · 보고).

Revision ID: 0033
Revises: 0032
Create Date: 2026-10-28 18:53:54
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "studio_flows",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_studio_flows")),
    )
    op.create_table(
        "studio_flow_versions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("flow_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("request", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="building", nullable=False),
        sa.Column(
            "spec",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "steps",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "report",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("tokens", sa.Integer(), server_default="0", nullable=False),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "kind IN ('create', 'change', 'answer')", name=op.f("ck_studio_flow_versions_kind")
        ),
        sa.CheckConstraint(
            "status IN ('building', 'asking', 'ready', 'failed')",
            name=op.f("ck_studio_flow_versions_status"),
        ),
        sa.ForeignKeyConstraint(
            ["flow_id"],
            ["studio_flows.id"],
            name=op.f("fk_studio_flow_versions_flow_id_studio_flows"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["system_jobs.id"],
            name=op.f("fk_studio_flow_versions_job_id_system_jobs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_studio_flow_versions")),
        sa.UniqueConstraint(
            "flow_id", "number", name=op.f("uq_studio_flow_versions_flow_id_number")
        ),
    )
    op.create_index(
        op.f("ix_studio_flow_versions_flow_id"), "studio_flow_versions", ["flow_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_studio_flow_versions_flow_id"), table_name="studio_flow_versions")
    op.drop_table("studio_flow_versions")
    op.drop_table("studio_flows")
