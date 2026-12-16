"""검색 질의마다 학습 · 평가 분할을 저장한다(검색 학습의 평가셋을 데이터 쪽에서 정한다).

- retrieval_queries.split: train · eval. 있던 질의는 묶음째 나눈다. 묶음은 같은 글 · 가장 최근 뜻 분석의 근접 중복 질의 ·
  정답 문서의 원문이 같은 질의(중복 묶음 대표 · 청크면 나누기 전 원문) · 같은 청크에서 만든 질의이고, 묶음 열쇠(쪽을 정하는
  질의의 가장 작은 글 해시)의 해시 몫이 15% 미만이면 평가다(system/splits.is_eval_key와 같은 규칙).
  AI가 만든 질의(synthetic)는 원본 질의가 있는 데이터셋에서는 늘 학습이고, 원본 질의가 없는 데이터셋(문서만)에서는 함께 나눈다.
- retrieval_dataset_settings.eval_share: 평가셋 몫(%), 기본 15.

마이그레이션은 앱 코드를 부르지 않으므로 묶음 잇기와 해시 몫을 여기서 같은 규칙으로 다시 계산한다.

Revision ID: 0038
Revises: 0037
Create Date: 2026-11-18 18:00:00
"""

import hashlib
from collections import defaultdict
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# system/splits.py와 같은 값: 씨앗 · 해시 앞자리 수 · 기본 몫
SPLIT_SEED = "dent-split-42"
SPLIT_HASH_DIGITS = 12
EVAL_SHARE = 15

# 한 문장으로 바꾸는 질의 번호 수
UPDATE_CHUNK = 5_000


class _Groups:
    """작은 번호를 대표로 잇는 묶음(system/groups.Groups와 같은 규칙)."""

    def __init__(self) -> None:
        self.parent: dict[int, int] = {}

    def add(self, item: int) -> None:
        self.parent.setdefault(item, item)

    def find(self, item: int) -> int:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, left: int, right: int) -> None:
        self.add(left)
        self.add(right)
        root_left, root_right = self.find(left), self.find(right)
        if root_left != root_right:
            low, high = sorted((root_left, root_right))
            self.parent[high] = low


def _is_eval(key: str) -> bool:
    digest = hashlib.sha256(f"{SPLIT_SEED}:{key}".encode()).hexdigest()
    return int(digest[:SPLIT_HASH_DIGITS], 16) % 100 < EVAL_SHARE


def _eval_ids(bind: sa.Connection) -> list[int]:
    """묶음째 나눠 평가가 되는 질의 번호들."""
    queries: dict[int, dict[int, tuple[str, bool, bool, int | None]]] = defaultdict(dict)
    for query_id, dataset_id, text_hash, source, active, source_document_id in bind.execute(
        sa.text(
            "SELECT id, dataset_id, text_hash, source, trashed_at IS NULL, source_document_id "
            "FROM retrieval_queries"
        )
    ):
        queries[dataset_id][query_id] = (
            text_hash,
            source == "synthetic",
            bool(active),
            source_document_id,
        )
    if not queries:
        return []
    # 코퍼스 문서의 중복 묶음(같은 본문 · 근접 중복)과 청크의 원문
    documents: dict[int, list[tuple[int, str]]] = defaultdict(list)
    origin_of: dict[int, int] = {}
    for document_id, dataset_id, text_hash, active, source_document_id in bind.execute(
        sa.text(
            "SELECT id, dataset_id, text_hash, trashed_at IS NULL AND replaced_at IS NULL, "
            "source_document_id FROM retrieval_documents ORDER BY id"
        )
    ):
        if active:
            documents[dataset_id].append((document_id, text_hash))
        if source_document_id is not None:
            origin_of[document_id] = source_document_id
    positives: dict[int, list[int]] = defaultdict(list)
    for query_id, document_id in bind.execute(
        sa.text("SELECT query_id, document_id FROM retrieval_judgments WHERE grade >= 1")
    ):
        positives[query_id].append(document_id)
    latest = dict(
        bind.execute(
            sa.text(
                "SELECT dataset_id, max(id) FROM retrieval_analyses WHERE status = 'done' "
                "GROUP BY dataset_id"
            )
        ).all()
    )
    near: dict[tuple[int, str], list[tuple[int, int]]] = defaultdict(list)
    if latest:
        analysis_dataset = {analysis_id: dataset_id for dataset_id, analysis_id in latest.items()}
        for analysis_id, kind, item_a, item_b in bind.execute(
            sa.text(
                "SELECT analysis_id, kind, item_a, item_b FROM retrieval_near_duplicates "
                "WHERE analysis_id = ANY(:ids)"
            ),
            {"ids": list(analysis_dataset)},
        ):
            near[(analysis_dataset[analysis_id], kind)].append((item_a, item_b))

    chosen: list[int] = []
    for dataset_id, rows in queries.items():
        has_originals = any(active and not synthetic for _, synthetic, active, _ in rows.values())
        group_of = _Groups()
        first_by_hash: dict[str, int] = {}
        for document_id, text_hash in documents.get(dataset_id, []):
            group_of.union(first_by_hash.setdefault(text_hash, document_id), document_id)
        for item_a, item_b in near.get((dataset_id, "document"), []):
            if item_a in group_of.parent and item_b in group_of.parent:
                group_of.union(item_a, item_b)

        active_ids = sorted(query_id for query_id, row in rows.items() if row[2])
        grouped = _Groups()
        first_of: dict[int, int] = {}
        same_text: dict[str, int] = {}
        for query_id in active_ids:
            text_hash, _synthetic, _active, source_document_id = rows[query_id]
            grouped.add(query_id)
            grouped.union(same_text.setdefault(text_hash, query_id), query_id)
            docs = list(positives.get(query_id, []))
            if source_document_id is not None:
                docs.append(source_document_id)
            for document_id in docs:
                origins = {
                    group_of.find(document_id) if document_id in group_of.parent else document_id
                }
                if document_id in origin_of:
                    origins.add(origin_of[document_id])
                for origin in origins:
                    grouped.union(first_of.setdefault(origin, query_id), query_id)
        for item_a, item_b in near.get((dataset_id, "query"), []):
            if item_a in grouped.parent and item_b in grouped.parent:
                grouped.union(item_a, item_b)
        members: dict[int, list[int]] = defaultdict(list)
        for query_id in active_ids:
            members[grouped.find(query_id)].append(query_id)
        for group in members.values():
            deciders = [q for q in group if not (has_originals and rows[q][1])]
            if deciders and _is_eval(min(rows[q][0] for q in deciders)):
                chosen.extend(deciders)
        # 휴지통의 질의는 묶음에 넣지 않고 제 글 해시로 나눈다(되살리면 그 쪽 그대로).
        for query_id, (text_hash, synthetic, active, _) in rows.items():
            if not active and not (has_originals and synthetic) and _is_eval(text_hash):
                chosen.append(query_id)
    return chosen


def upgrade() -> None:
    op.add_column(
        "retrieval_queries",
        sa.Column("split", sa.String(length=8), server_default="train", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_retrieval_queries_split"), "retrieval_queries", "split IN ('train', 'eval')"
    )
    op.create_index(
        "ix_retrieval_queries_dataset_id_split",
        "retrieval_queries",
        ["dataset_id", "split"],
        unique=False,
    )
    op.add_column(
        "retrieval_dataset_settings",
        sa.Column("eval_share", sa.Integer(), server_default="15", nullable=False),
    )
    bind = op.get_bind()
    chosen = _eval_ids(bind)
    for start in range(0, len(chosen), UPDATE_CHUNK):
        bind.execute(
            sa.text("UPDATE retrieval_queries SET split = 'eval' WHERE id = ANY(:ids)"),
            {"ids": chosen[start : start + UPDATE_CHUNK]},
        )


def downgrade() -> None:
    op.drop_column("retrieval_dataset_settings", "eval_share")
    op.drop_index("ix_retrieval_queries_dataset_id_split", table_name="retrieval_queries")
    op.drop_constraint(op.f("ck_retrieval_queries_split"), "retrieval_queries", type_="check")
    op.drop_column("retrieval_queries", "split")
