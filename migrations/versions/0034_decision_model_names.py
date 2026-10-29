"""'Jev'를 '판정 모델'(decision_model)로: 저장된 값 · 칸 이름 · 기록 속 열쇠를 옮긴다.

판정을 맡는 모델은 한 회사 제품(TypeSafe의 Jev)이 아니라 laya · d1 같은 판정 모델(decision model) 무리라서 이름을 바꾼다.
- 값: 연결 역할 · 도우미 사건 종류 · 평가 판정한 쪽의 'jev' → 'decision_model' (CHECK 제약도 함께)
- 칸: jev_calls · jev_label_id · jev_label_probability · jev_confidence · jev_prob · jev_probability → decision_model_…
  (그 칸의 외래 키 · NOT NULL 제약 이름도 새 이름으로, 긴 이름은 SQLAlchemy처럼 앞 55자 + 해시 4자리)
- 기록: 작업 · 도우미 · 분석 요약 · 판 기록 같은 DENT가 만든 JSON의 열쇠 · 값 "jev" · "jev_…" → "decision_model" · "decision_model_…"
  (사용자 데이터 칸(문장 · 메시지 · extra)은 건드리지 않는다)

Revision ID: 0034
Revises: 0033
Create Date: 2026-10-29 14:05:00
"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "jev"
NEW = "decision_model"

# 값이 바뀌는 칸과 그 CHECK 제약: (표, 칸, 제약 이름, 바꾸기 전 값들 · 'jev'가 든 차례 그대로)
VALUE_COLUMNS = [
    (
        "system_connections",
        "role",
        "ck_system_connections_role",
        ["embedding", "jev", "llm", "target"],
    ),
    (
        "system_helper_events",
        "kind",
        "ck_system_helper_events_kind",
        ["say", "jev", "llm", "change", "result", "hold", "permission", "notice", "report"],
    ),
    (
        "evaluation_verdicts",
        "judge",
        "ck_evaluation_verdicts_judge",
        ["human", "jev", "llm", "import", "rule"],
    ),
]

# 이름이 바뀌는 칸: (표, 옛 이름)
RENAMED_COLUMNS = [
    ("system_helper_runs", "jev_calls"),
    ("classification_label_suspects", "jev_label_id"),
    ("classification_label_suspects", "jev_label_probability"),
    ("classification_label_suspects", "jev_confidence"),
    ("classification_model_predictions", "jev_label_id"),
    ("classification_model_predictions", "jev_prob"),
    ("retrieval_suggestions", "jev_probability"),
]

# DENT가 만든 기록 JSON 칸: (표, 칸). 열쇠 · 값으로 든 "jev"를 바꾼다.
RECORD_COLUMNS = [
    ("system_jobs", "params"),
    ("system_jobs", "result"),
    ("system_jobs", "events"),
    ("system_helper_runs", "steps"),
    ("system_helper_runs", "permission"),
    ("system_helper_events", "payload"),
    ("system_exports", "options"),
    ("system_exports", "result"),
    ("system_trained_models", "settings"),
    ("system_trained_models", "metrics"),
    ("system_trained_models", "fixes"),
    ("classification_maps", "params"),
    ("classification_maps", "checks"),
    ("classification_helper_changes", "before"),
    ("classification_helper_changes", "after"),
    ("retrieval_analyses", "params"),
    ("retrieval_analyses", "checks"),
    ("retrieval_dataset_settings", "negative_scan"),
    ("retrieval_helper_changes", "before"),
    ("retrieval_helper_changes", "after"),
    ("generation_analyses", "params"),
    ("generation_analyses", "checks"),
    ("generation_changes", "before"),
    ("generation_changes", "after"),
    ("evaluation_analyses", "checks"),
    ("evaluation_changes", "before"),
    ("evaluation_changes", "after"),
    ("studio_flow_versions", "steps"),
    ("studio_flow_versions", "report"),
]

# PostgreSQL 이름 길이 상한과, 넘는 이름을 SQLAlchemy가 줄이는 방법(앞 55자 + '_' + md5 끝 4자리)
MAX_NAME = 63
KEEP_CHARS = MAX_NAME - 8
HASH_CHARS = 4


def _name(full: str) -> str:
    """제약 이름을 SQLAlchemy가 짓는 그대로(길면 줄인다)."""
    if len(full) <= MAX_NAME:
        return full
    return f"{full[:KEEP_CHARS]}_{hashlib.md5(full.encode()).hexdigest()[-HASH_CHARS:]}"


def _check(column: str, values: list[str]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


def _swap_values(old: str, new: str) -> None:
    """값 칸의 old를 new로 바꾸고, CHECK 제약을 new가 든 목록으로 다시 만든다."""
    for table, column, constraint, values in VALUE_COLUMNS:
        allowed = [new if value == OLD else value for value in values]
        op.drop_constraint(op.f(constraint), table, type_="check")
        op.execute(
            sa.text(f"UPDATE {table} SET {column} = :new WHERE {column} = :old").bindparams(
                new=new, old=old
            )
        )
        op.create_check_constraint(op.f(constraint), table, _check(column, allowed))


def _rename_columns(old: str, new: str) -> None:
    """칸 이름의 old를 new로 바꾸고, 그 칸의 외래 키 · NOT NULL 제약 이름도 맞춘다."""
    bind = op.get_bind()
    for table, name in RENAMED_COLUMNS:
        source = name.replace(OLD, old, 1)
        target = name.replace(OLD, new, 1)
        op.alter_column(table, source, new_column_name=target)
        # 그 칸의 외래 키 · NOT NULL 제약(PostgreSQL 18은 이름이 있다) 이름도 새 칸 이름으로
        rows = bind.execute(
            sa.text(
                "SELECT c.conname, c.contype::text, r.relname FROM pg_constraint c "
                "JOIN pg_class t ON t.oid = c.conrelid "
                "LEFT JOIN pg_class r ON r.oid = c.confrelid "
                "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey) "
                "WHERE t.relname = :table AND a.attname = :column AND c.contype IN ('f', 'n')"
            ).bindparams(table=table, column=target)
        ).all()
        for conname, contype, referred in rows:
            if contype == "f":
                wanted = _name(f"fk_{table}_{target}_{referred}")
            else:
                wanted = f"{table}_{target}_not_null"
            if conname != wanted:
                op.execute(f'ALTER TABLE {table} RENAME CONSTRAINT "{conname}" TO "{wanted}"')


def _rewrite_records(old: str, new: str) -> None:
    for table, column in RECORD_COLUMNS:
        op.execute(
            sa.text(
                f"UPDATE {table} SET {column} = "
                f"replace(replace({column}::text, :old_key, :new_key), :old_prefix, :new_prefix)::jsonb "
                f"WHERE {column}::text LIKE :pattern"
            ).bindparams(
                old_key=f'"{old}"',
                new_key=f'"{new}"',
                old_prefix=f'"{old}_',
                new_prefix=f'"{new}_',
                pattern=f'%"{old}%',
            )
        )


def upgrade() -> None:
    _swap_values(OLD, NEW)
    _rename_columns(OLD, NEW)
    _rewrite_records(OLD, NEW)


def downgrade() -> None:
    _rewrite_records(NEW, OLD)
    _rename_columns(NEW, OLD)
    _swap_values(NEW, OLD)
