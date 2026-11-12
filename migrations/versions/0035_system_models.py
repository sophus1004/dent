"""시스템 모델 여러 개: 역할마다 연결을 여럿 등록한다(번호 · 이름), '학습할 모델' 역할은 LLM 목록으로 옮긴다.

- system_connections: 번호(id)를 기본 키로, 이름(name)을 더한다(있던 줄은 모델 이름, 없으면 역할 이름).
  역할은 더 이상 하나뿐이 아니라 기본 키가 아니다(역할마다 찾는 일이 잦아 색인).
- 학습할 모델(target) 줄은 LLM 줄이 된다(이름 '학습할 모델 · <모델>'). 생성 데이터셋 설정에 비교 만들기의 응답을 쓸 모델
  (pair_connection_id)을 더하고, 학습할 모델이 있었으면 모든 생성 데이터셋이 그 줄을 쓰게 채운다(전처럼 그 모델이 응답을 쓴다).
- 역할의 기본은 따로 적지 않는다: 고르기 전에는 실행할 때 올린 내장 모델, 없으면 가장 먼저 등록한 줄(전과 같은 줄)이다.

Revision ID: 0035
Revises: 0034
Create Date: 2026-10-29 21:10:00
"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "system_connections"
SETTINGS = "generation_dataset_settings"
PAIR_COLUMN = "pair_connection_id"
OLD_ROLES = "role IN ('embedding', 'decision_model', 'llm', 'target')"
NEW_ROLES = "role IN ('embedding', 'decision_model', 'llm')"
ROLE_NAMES = {"embedding": "임베딩", "decision_model": "판정 모델", "llm": "LLM"}
TARGET_NAME = "학습할 모델"

# PostgreSQL 이름 길이 상한과, 넘는 이름을 SQLAlchemy가 줄이는 방법(앞 55자 + '_' + md5 끝 4자리)
MAX_NAME = 63
KEEP_CHARS = MAX_NAME - 8
HASH_CHARS = 4


def _name(full: str) -> str:
    """제약 이름을 SQLAlchemy가 짓는 그대로(길면 줄인다)."""
    if len(full) <= MAX_NAME:
        return full
    return f"{full[:KEEP_CHARS]}_{hashlib.md5(full.encode()).hexdigest()[-HASH_CHARS:]}"


PAIR_FK = _name(f"fk_{SETTINGS}_{PAIR_COLUMN}_{TABLE}")


def upgrade() -> None:
    op.add_column(
        TABLE, sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False)
    )
    op.add_column(TABLE, sa.Column("name", sa.Text(), nullable=True))
    op.execute(
        sa.text(
            f"UPDATE {TABLE} SET name = CASE "
            "WHEN role = 'target' THEN :target || COALESCE(' · ' || model, '') "
            "WHEN model IS NOT NULL THEN model "
            "WHEN role = 'embedding' THEN :embedding "
            "WHEN role = 'decision_model' THEN :decision_model ELSE :llm END"
        ).bindparams(target=TARGET_NAME, **ROLE_NAMES)
    )
    op.alter_column(TABLE, "name", nullable=False)
    op.drop_constraint(op.f("pk_system_connections"), TABLE, type_="primary")
    op.create_primary_key(op.f("pk_system_connections"), TABLE, ["id"])
    op.create_index(op.f("ix_system_connections_role"), TABLE, ["role"])

    op.add_column(SETTINGS, sa.Column(PAIR_COLUMN, sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f(PAIR_FK), SETTINGS, TABLE, [PAIR_COLUMN], ["id"], ondelete="SET NULL"
    )
    # 학습할 모델을 쓰던 비교 만들기가 그대로 그 모델을 쓰게 한다.
    op.execute(
        f"UPDATE {SETTINGS} SET {PAIR_COLUMN} = "
        f"(SELECT id FROM {TABLE} WHERE role = 'target' ORDER BY id LIMIT 1)"
    )
    op.drop_constraint(op.f("ck_system_connections_role"), TABLE, type_="check")
    op.execute(f"UPDATE {TABLE} SET role = 'llm' WHERE role = 'target'")
    op.create_check_constraint(op.f("ck_system_connections_role"), TABLE, NEW_ROLES)


def downgrade() -> None:
    # 옛 모양은 역할마다 한 줄이라 역할마다 가장 먼저 등록한 줄만 남기고, 비교 만들기의 모델은 학습할 모델로 돌린다.
    op.drop_constraint(op.f("ck_system_connections_role"), TABLE, type_="check")
    op.create_check_constraint(op.f("ck_system_connections_role"), TABLE, OLD_ROLES)
    op.execute(
        f"UPDATE {TABLE} SET role = 'target' WHERE id = "
        f"(SELECT {PAIR_COLUMN} FROM {SETTINGS} WHERE {PAIR_COLUMN} IS NOT NULL LIMIT 1) "
        f"AND id <> (SELECT min(id) FROM {TABLE} WHERE role = 'llm')"
    )
    op.drop_constraint(op.f(PAIR_FK), SETTINGS, type_="foreignkey")
    op.drop_column(SETTINGS, PAIR_COLUMN)
    op.execute(
        f"DELETE FROM {TABLE} t WHERE id <> (SELECT min(id) FROM {TABLE} s WHERE s.role = t.role)"
    )
    op.drop_index(op.f("ix_system_connections_role"), TABLE)
    op.drop_constraint(op.f("pk_system_connections"), TABLE, type_="primary")
    op.create_primary_key(op.f("pk_system_connections"), TABLE, ["role"])
    op.drop_column(TABLE, "name")
    op.drop_column(TABLE, "id")
