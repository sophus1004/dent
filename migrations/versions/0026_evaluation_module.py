"""평가 모듈 테이블: 에이전트 실행 기록(과제 · 실행)과 판정, 대조할 학습 데이터, 결정 기록, 분석.

- evaluation_tasks · evaluation_runs: 과제와 그 실행(메시지 · 도구 정의 · 규칙 표시 · 출처).
- evaluation_verdicts: 사람 · Jev · LLM · 가져온 점수 · 규칙의 판정(질문 · 단계 · 답 · 순서 바꾼 답 · 확률).
- evaluation_references: 과제와 겹치는지 대조할 학습 데이터 글.
- evaluation_changes: 과제 빼기 · 합치기 · 판정 · 실패 표시 · 만든 실패의 전 · 후 (되돌리기).
- evaluation_analyses · evaluation_near_duplicates · evaluation_contaminations: 분석 한 번과 그 결과.
- evaluation_dataset_settings: 사람에게 넘길 확률 범위.

Revision ID: 0026
Revises: 0025
Create Date: 2026-10-19 14:26:16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0026"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "evaluation_dataset_settings",
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("handoff_low", sa.REAL(), server_default="0.25", nullable=False),
        sa.Column("handoff_high", sa.REAL(), server_default="0.75", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_dataset_settings_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dataset_id", name=op.f("pk_evaluation_dataset_settings")),
    )
    op.create_table(
        "evaluation_analyses",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("model_id", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.String(length=16), server_default="queued", nullable=False),
        sa.Column(
            "checks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("task_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("run_count", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("dataset_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("job_id", sa.BigInteger(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'done', 'failed', 'canceled')",
            name=op.f("ck_evaluation_analyses_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_analyses_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["system_jobs.id"],
            name=op.f("fk_evaluation_analyses_job_id_system_jobs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["system_embedding_models.id"],
            name=op.f("fk_evaluation_analyses_model_id_system_embedding_models"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_analyses")),
    )
    op.create_index(
        op.f("ix_evaluation_analyses_dataset_id"),
        "evaluation_analyses",
        ["dataset_id"],
        unique=False,
    )
    op.create_index(
        "uq_evaluation_analyses_building",
        "evaluation_analyses",
        ["dataset_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_table(
        "evaluation_references",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("import_id", sa.BigInteger(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_references_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["system_imports.id"],
            name=op.f("fk_evaluation_references_import_id_system_imports"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_references")),
    )
    op.create_index(
        "ix_evaluation_references_dataset_id_import_id",
        "evaluation_references",
        ["dataset_id", "import_id"],
        unique=False,
    )
    op.create_table(
        "evaluation_tasks",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("import_id", sa.BigInteger(), nullable=True),
        sa.Column("task_key", sa.String(length=200), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_hash", sa.String(length=64), nullable=False),
        sa.Column("source", sa.String(length=16), server_default="original", nullable=False),
        sa.Column(
            "kept",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("trashed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "source IN ('original', 'synthetic')", name=op.f("ck_evaluation_tasks_source")
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_tasks_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["system_imports.id"],
            name=op.f("fk_evaluation_tasks_import_id_system_imports"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_tasks")),
    )
    op.create_index(
        "ix_evaluation_tasks_dataset_id_import_id",
        "evaluation_tasks",
        ["dataset_id", "import_id"],
        unique=False,
    )
    op.create_index(
        "ix_evaluation_tasks_dataset_id_task_key",
        "evaluation_tasks",
        ["dataset_id", "task_key"],
        unique=False,
    )
    op.create_index(
        "ix_evaluation_tasks_same_text",
        "evaluation_tasks",
        ["dataset_id", "text_hash"],
        unique=False,
    )
    op.create_table(
        "evaluation_contaminations",
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("reference_id", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.String(length=16), server_default="ngram", nullable=False),
        sa.Column("coverage", sa.REAL(), nullable=True),
        sa.Column("similarity", sa.REAL(), nullable=True),
        sa.CheckConstraint(
            "method IN ('ngram', 'paraphrase', 'similar')",
            name=op.f("ck_evaluation_contaminations_method"),
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["evaluation_analyses.id"],
            name=op.f("fk_evaluation_contaminations_analysis_id_evaluation_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"],
            ["evaluation_references.id"],
            name=op.f("fk_evaluation_contaminations_reference_id_evaluation_references"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["evaluation_tasks.id"],
            name=op.f("fk_evaluation_contaminations_task_id_evaluation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "analysis_id", "task_id", name=op.f("pk_evaluation_contaminations")
        ),
    )
    op.create_index(
        op.f("ix_evaluation_contaminations_reference_id"),
        "evaluation_contaminations",
        ["reference_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_contaminations_task_id"),
        "evaluation_contaminations",
        ["task_id"],
        unique=False,
    )
    op.create_table(
        "evaluation_near_duplicates",
        sa.Column("analysis_id", sa.BigInteger(), nullable=False),
        sa.Column("task_a", sa.BigInteger(), nullable=False),
        sa.Column("task_b", sa.BigInteger(), nullable=False),
        sa.Column("similarity", sa.REAL(), nullable=False),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["evaluation_analyses.id"],
            name=op.f("fk_evaluation_near_duplicates_analysis_id_evaluation_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_a"],
            ["evaluation_tasks.id"],
            name=op.f("fk_evaluation_near_duplicates_task_a_evaluation_tasks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["task_b"],
            ["evaluation_tasks.id"],
            name=op.f("fk_evaluation_near_duplicates_task_b_evaluation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "analysis_id", "task_a", "task_b", name=op.f("pk_evaluation_near_duplicates")
        ),
    )
    op.create_index(
        "ix_evaluation_near_duplicates_task_a",
        "evaluation_near_duplicates",
        ["task_a"],
        unique=False,
    )
    op.create_index(
        "ix_evaluation_near_duplicates_task_b",
        "evaluation_near_duplicates",
        ["task_b"],
        unique=False,
    )
    op.create_table(
        "evaluation_runs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=False),
        sa.Column("import_id", sa.BigInteger(), nullable=True),
        sa.Column("run_key", sa.String(length=200), nullable=True),
        sa.Column("messages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "tools", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "marks",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("answer_length", sa.Integer(), server_default="0", nullable=False),
        sa.Column("source", sa.String(length=16), server_default="original", nullable=False),
        sa.Column("synthetic_of", sa.BigInteger(), nullable=True),
        sa.Column(
            "kept",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("trashed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "extra",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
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
        sa.CheckConstraint(
            "source IN ('original', 'synthetic')", name=op.f("ck_evaluation_runs_source")
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_runs_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["system_imports.id"],
            name=op.f("fk_evaluation_runs_import_id_system_imports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["synthetic_of"],
            ["evaluation_runs.id"],
            name=op.f("fk_evaluation_runs_synthetic_of_evaluation_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["evaluation_tasks.id"],
            name=op.f("fk_evaluation_runs_task_id_evaluation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_runs")),
    )
    op.create_index(
        op.f("ix_evaluation_runs_dataset_id"), "evaluation_runs", ["dataset_id"], unique=False
    )
    op.create_index(
        "ix_evaluation_runs_dataset_id_import_id",
        "evaluation_runs",
        ["dataset_id", "import_id"],
        unique=False,
    )
    op.create_index(
        "ix_evaluation_runs_dataset_id_run_key",
        "evaluation_runs",
        ["dataset_id", "run_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_runs_synthetic_of"), "evaluation_runs", ["synthetic_of"], unique=False
    )
    op.create_index(
        op.f("ix_evaluation_runs_task_id"), "evaluation_runs", ["task_id"], unique=False
    )
    op.create_table(
        "evaluation_changes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("task_id", sa.BigInteger(), nullable=True),
        sa.Column("run_id", sa.BigInteger(), nullable=True),
        sa.Column("check_key", sa.String(length=32), nullable=True),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("helper_run_id", sa.BigInteger(), nullable=True),
        sa.Column("event_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "action IN ('exclude', 'merge', 'keep', 'verdict', 'fail', 'synth')",
            name=op.f("ck_evaluation_changes_action"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_changes_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["system_helper_events.id"],
            name=op.f("fk_evaluation_changes_event_id_system_helper_events"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["helper_run_id"],
            ["system_helper_runs.id"],
            name=op.f("fk_evaluation_changes_helper_run_id_system_helper_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["evaluation_runs.id"],
            name=op.f("fk_evaluation_changes_run_id_evaluation_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["evaluation_tasks.id"],
            name=op.f("fk_evaluation_changes_task_id_evaluation_tasks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_changes")),
    )
    op.create_index(
        "ix_evaluation_changes_dataset_id_id",
        "evaluation_changes",
        ["dataset_id", "id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_changes_helper_run_id"),
        "evaluation_changes",
        ["helper_run_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_changes_run_id"), "evaluation_changes", ["run_id"], unique=False
    )
    op.create_index(
        op.f("ix_evaluation_changes_task_id"), "evaluation_changes", ["task_id"], unique=False
    )
    op.create_table(
        "evaluation_verdicts",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("dataset_id", sa.BigInteger(), nullable=False),
        sa.Column("run_id", sa.BigInteger(), nullable=False),
        sa.Column("import_id", sa.BigInteger(), nullable=True),
        sa.Column("judge", sa.String(length=16), nullable=False),
        sa.Column("rater", sa.String(length=200), nullable=True),
        sa.Column("question", sa.String(length=32), nullable=False),
        sa.Column("step", sa.Integer(), nullable=True),
        sa.Column("choice", sa.String(length=16), nullable=False),
        sa.Column("failure", sa.String(length=32), nullable=True),
        sa.Column("flipped", sa.String(length=16), nullable=True),
        sa.Column("probability", sa.REAL(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("analysis_id", sa.BigInteger(), nullable=True),
        sa.Column("helper_run_id", sa.BigInteger(), nullable=True),
        sa.Column("event_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "choice IN ('yes', 'no', 'na', 'success', 'fail')",
            name=op.f("ck_evaluation_verdicts_choice"),
        ),
        sa.CheckConstraint(
            "judge IN ('human', 'jev', 'llm', 'import', 'rule')",
            name=op.f("ck_evaluation_verdicts_judge"),
        ),
        sa.CheckConstraint(
            "question IN ('outcome', 'right_tool', 'args_grounded', 'confirm', 'read_result', 'answer_grounded', 'format', 'other')",
            name=op.f("ck_evaluation_verdicts_question"),
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["system_imports.id"],
            name=op.f("fk_evaluation_verdicts_import_id_system_imports"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["analysis_id"],
            ["evaluation_analyses.id"],
            name=op.f("fk_evaluation_verdicts_analysis_id_evaluation_analyses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["system_datasets.id"],
            name=op.f("fk_evaluation_verdicts_dataset_id_system_datasets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["system_helper_events.id"],
            name=op.f("fk_evaluation_verdicts_event_id_system_helper_events"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["helper_run_id"],
            ["system_helper_runs.id"],
            name=op.f("fk_evaluation_verdicts_helper_run_id_system_helper_runs"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["evaluation_runs.id"],
            name=op.f("fk_evaluation_verdicts_run_id_evaluation_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evaluation_verdicts")),
    )
    op.create_index(
        op.f("ix_evaluation_verdicts_import_id"), "evaluation_verdicts", ["import_id"], unique=False
    )
    op.create_index(
        op.f("ix_evaluation_verdicts_analysis_id"),
        "evaluation_verdicts",
        ["analysis_id"],
        unique=False,
    )
    op.create_index(
        "ix_evaluation_verdicts_dataset_judge",
        "evaluation_verdicts",
        ["dataset_id", "judge", "question"],
        unique=False,
    )
    op.create_index(
        op.f("ix_evaluation_verdicts_run_id"), "evaluation_verdicts", ["run_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_evaluation_verdicts_import_id"), table_name="evaluation_verdicts")
    op.drop_index(op.f("ix_evaluation_verdicts_run_id"), table_name="evaluation_verdicts")
    op.drop_index("ix_evaluation_verdicts_dataset_judge", table_name="evaluation_verdicts")
    op.drop_index(op.f("ix_evaluation_verdicts_analysis_id"), table_name="evaluation_verdicts")
    op.drop_table("evaluation_verdicts")
    op.drop_index(op.f("ix_evaluation_changes_task_id"), table_name="evaluation_changes")
    op.drop_index(op.f("ix_evaluation_changes_run_id"), table_name="evaluation_changes")
    op.drop_index(op.f("ix_evaluation_changes_helper_run_id"), table_name="evaluation_changes")
    op.drop_index("ix_evaluation_changes_dataset_id_id", table_name="evaluation_changes")
    op.drop_table("evaluation_changes")
    op.drop_index(op.f("ix_evaluation_runs_task_id"), table_name="evaluation_runs")
    op.drop_index(op.f("ix_evaluation_runs_synthetic_of"), table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_dataset_id_run_key", table_name="evaluation_runs")
    op.drop_index("ix_evaluation_runs_dataset_id_import_id", table_name="evaluation_runs")
    op.drop_index(op.f("ix_evaluation_runs_dataset_id"), table_name="evaluation_runs")
    op.drop_table("evaluation_runs")
    op.drop_index("ix_evaluation_near_duplicates_task_b", table_name="evaluation_near_duplicates")
    op.drop_index("ix_evaluation_near_duplicates_task_a", table_name="evaluation_near_duplicates")
    op.drop_table("evaluation_near_duplicates")
    op.drop_index(
        op.f("ix_evaluation_contaminations_task_id"), table_name="evaluation_contaminations"
    )
    op.drop_index(
        op.f("ix_evaluation_contaminations_reference_id"), table_name="evaluation_contaminations"
    )
    op.drop_table("evaluation_contaminations")
    op.drop_index("ix_evaluation_tasks_same_text", table_name="evaluation_tasks")
    op.drop_index("ix_evaluation_tasks_dataset_id_task_key", table_name="evaluation_tasks")
    op.drop_index("ix_evaluation_tasks_dataset_id_import_id", table_name="evaluation_tasks")
    op.drop_table("evaluation_tasks")
    op.drop_index(
        "ix_evaluation_references_dataset_id_import_id", table_name="evaluation_references"
    )
    op.drop_table("evaluation_references")
    op.drop_index(
        "uq_evaluation_analyses_building",
        table_name="evaluation_analyses",
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.drop_index(op.f("ix_evaluation_analyses_dataset_id"), table_name="evaluation_analyses")
    op.drop_table("evaluation_analyses")
    op.drop_table("evaluation_dataset_settings")
