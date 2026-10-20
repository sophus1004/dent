"""분류 데이터의 학습 · 평가 분할: 새 문장의 분할 정하기 · 옮기기 · 누수(한 묶음이 양쪽에 걸침) 찾기와 맞추기 · 다시 나누기.

묶음은 같은 글(해시)과 가장 최근 뜻 분석의 근접 중복 쌍(이어진 것까지)이다. 묶음 열쇠는 묶음 안 가장 작은 글 해시이고,
쪽은 열쇠의 해시 몫으로 정한다(system/splits). 같은 묶음은 한쪽에 둔다: 근접 중복이 학습과 평가 양쪽에 들면 평가 점수가
부푼다. 새로 만든 문장(도우미)은 늘 학습이다(만든 글로 평가하지 않게). 평가셋도 데이터 쪽(사람 · 데이터 도우미)은 고친다.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from dent.modules.classification import service as classification_service
from dent.modules.classification.models import Map, MapStatus, NearDuplicate, Record
from dent.system import datasets as datasets_service
from dent.system import splits
from dent.system.exceptions import InvalidInputError
from dent.system.groups import Groups
from dent.system.splits import Split

SYNTHETIC_TO_EVAL_MESSAGE = "새로 만든 문장은 평가셋에 넣지 않습니다(만든 글로 평가하지 않게)."
SHARE_MESSAGE = "평가셋 몫은 {choices}% 가운데 하나입니다."


@dataclass(frozen=True)
class SplitSummary:
    """데이터셋의 분할 요약 (휴지통 밖 문장)."""

    # 쪽마다 문장 수
    train: int
    eval: int

    # 평가셋 몫(%) 설정
    share: int

    # 고를 수 있는 평가셋 몫(%)
    share_choices: list[int]

    # 누수: 학습 · 평가 양쪽에 걸친 묶음 수와 그 묶음의 문장 수
    leak_groups: int
    leak_records: int

    # 등급: 누수가 있거나 평가셋이 비면 warn
    grade: str


async def hash_keys(db: AsyncSession, *, dataset_id: int) -> dict[str, str]:
    """근접 중복으로 묶인 글 해시마다 묶음 열쇠(묶음 안 가장 작은 해시). 여기 없는 해시의 열쇠는 자기 해시다."""
    latest_map = (
        select(Map.id)
        .where(Map.dataset_id == dataset_id, Map.status == MapStatus.DONE)
        .order_by(Map.id.desc())
        .limit(1)
        .scalar_subquery()
    )
    pairs = (
        await db.execute(
            select(NearDuplicate.text_hash_a, NearDuplicate.text_hash_b).where(
                NearDuplicate.map_id == latest_map
            )
        )
    ).all()
    groups = Groups[str]()
    for text_hash_a, text_hash_b in pairs:
        groups.union(text_hash_a, text_hash_b)
    # Groups의 대표는 묶음에서 가장 작은 항목이다.
    return groups.representatives()


async def eval_share(db: AsyncSession, *, dataset_id: int) -> int:
    """데이터셋의 평가셋 몫(%)."""
    settings = await classification_service.get_settings(db, dataset_id=dataset_id)
    return int(settings.eval_share or splits.DEFAULT_EVAL_SHARE)


async def splits_for_new(
    db: AsyncSession, *, dataset_id: int, text_hashes: Iterable[str]
) -> dict[str, Split]:
    """새로 넣을 글 해시마다 분할: 같은 묶음에 먼저 든 문장이 있으면 그 쪽(많은 쪽, 같으면 규칙), 없으면 규칙.

    가져오기 · 데이터 추가가 문장을 넣기 전에 부른다(원본의 분할 칸이 있으면 그것이 먼저다).
    """
    wanted = set(text_hashes)
    if not wanted:
        return {}
    keys = await hash_keys(db, dataset_id=dataset_id)
    share = await eval_share(db, dataset_id=dataset_id)
    members: dict[str, set[str]] = defaultdict(set)
    for text_hash, key in keys.items():
        members[key].add(text_hash)
    group_hashes = {
        member for text_hash in wanted for member in members.get(keys.get(text_hash, text_hash), ())
    } | wanted
    existing: dict[str, Counter[str]] = defaultdict(Counter)
    for text_hash, split, count in await db.execute(
        select(Record.text_hash, Record.split, func.count())
        .where(
            Record.dataset_id == dataset_id,
            classification_service.IS_ACTIVE,
            Record.text_hash.in_(group_hashes),
        )
        .group_by(Record.text_hash, Record.split)
    ):
        existing[keys.get(text_hash, text_hash)][split] += count
    result: dict[str, Split] = {}
    for text_hash in wanted:
        key = keys.get(text_hash, text_hash)
        result[text_hash] = _majority(existing.get(key), key=key, share=share)
    return result


def _majority(counts: Counter[str] | None, *, key: str, share: int) -> Split:
    """묶음의 쪽: 많은 쪽, 같거나 없으면 규칙(열쇠의 해시 몫)."""
    if counts:
        train, evaluation = counts.get(Split.TRAIN, 0), counts.get(Split.EVAL, 0)
        if train != evaluation:
            return Split.TRAIN if train > evaluation else Split.EVAL
    return splits.split_of_key(key, share)


async def _group_rows(
    db: AsyncSession, *, dataset_id: int
) -> tuple[dict[str, str], dict[str, list[tuple[int, str, bool]]]]:
    """묶음 열쇠마다 휴지통 밖 문장(번호 · 쪽 · 새로 만든 문장인지). 열쇠는 hash_keys와 같다."""
    keys = await hash_keys(db, dataset_id=dataset_id)
    grouped: dict[str, list[tuple[int, str, bool]]] = defaultdict(list)
    for record_id, text_hash, split, synthetic in await db.execute(
        select(
            Record.id, Record.text_hash, Record.split, classification_service.IS_SYNTHETIC
        ).where(Record.dataset_id == dataset_id, classification_service.IS_ACTIVE)
    ):
        grouped[keys.get(text_hash, text_hash)].append((record_id, split, bool(synthetic)))
    return keys, grouped


async def summary(db: AsyncSession, *, dataset_id: int) -> SplitSummary:
    """쪽마다 문장 수 · 몫 · 누수 묶음."""
    counts = dict(
        (
            await db.execute(
                select(Record.split, func.count())
                .where(Record.dataset_id == dataset_id, classification_service.IS_ACTIVE)
                .group_by(Record.split)
            )
        ).all()
    )
    leaked = await leaks(db, dataset_id=dataset_id)
    evaluation = int(counts.get(Split.EVAL, 0))
    leak_records = sum(len(group) for group in leaked)
    return SplitSummary(
        train=int(counts.get(Split.TRAIN, 0)),
        eval=evaluation,
        share=await eval_share(db, dataset_id=dataset_id),
        share_choices=list(splits.EVAL_SHARE_CHOICES),
        leak_groups=len(leaked),
        leak_records=leak_records,
        grade="warn" if leak_records or evaluation == 0 else "good",
    )


async def leaks(db: AsyncSession, *, dataset_id: int) -> list[list[int]]:
    """학습 · 평가 양쪽에 걸친 묶음마다 그 문장 번호들 (휴지통 밖)."""
    _, grouped = await _group_rows(db, dataset_id=dataset_id)
    return [
        [record_id for record_id, _, _ in rows]
        for rows in grouped.values()
        if len({split for _, split, _ in rows}) > 1
    ]


async def fix_leaks(db: AsyncSession, *, dataset_id: int) -> int:
    """걸친 묶음을 한쪽으로 맞춘다: 새로 만든 문장이 있으면 학습, 아니면 많은 쪽(같으면 규칙). 옮긴 문장 수.

    데이터셋이 없으면 NotFoundError.
    """
    await classification_service.get_dataset(db, dataset_id=dataset_id)
    _, grouped = await _group_rows(db, dataset_id=dataset_id)
    share = await eval_share(db, dataset_id=dataset_id)
    moves: dict[Split, list[int]] = {Split.TRAIN: [], Split.EVAL: []}
    for key, rows in grouped.items():
        if len({split for _, split, _ in rows}) < 2:
            continue
        has_synthetic = any(synthetic for _, _, synthetic in rows)
        side = (
            Split.TRAIN
            if has_synthetic
            else _majority(Counter(split for _, split, _ in rows), key=key, share=share)
        )
        moves[side].extend(record_id for record_id, split, _ in rows if split != side)
    return await _save(db, dataset_id=dataset_id, moves=moves)


async def move(db: AsyncSession, *, dataset_id: int, record_ids: list[int], split: Split) -> int:
    """문장들을 그 묶음째 한쪽으로 옮긴다(묶음이 양쪽에 걸치지 않게). 옮긴 문장 수.

    새로 만든 문장을 평가로 옮기려 하면 InvalidInputError. 커밋은 부른 쪽이 한다.
    """
    _, grouped = await _group_rows(db, dataset_id=dataset_id)
    picked = set(record_ids)
    targets: list[int] = []
    for rows in grouped.values():
        if not picked.intersection(record_id for record_id, _, _ in rows):
            continue
        if split == Split.EVAL and any(synthetic for _, _, synthetic in rows):
            raise InvalidInputError(SYNTHETIC_TO_EVAL_MESSAGE)
        targets.extend(record_id for record_id, current, _ in rows if current != split)
    return await _apply(db, {split: targets})


async def resplit(db: AsyncSession, *, dataset_id: int, share: int) -> int:
    """평가셋 몫을 바꾸고 모든 문장을 규칙으로 다시 나눈다(사람이 옮긴 것 · 원본 분할도 덮는다). 바뀐 문장 수.

    데이터셋이 없으면 NotFoundError, 몫이 고를 수 있는 값이 아니면 InvalidInputError.
    """
    await classification_service.get_dataset(db, dataset_id=dataset_id)
    if share not in splits.EVAL_SHARE_CHOICES:
        choices = " · ".join(str(choice) for choice in splits.EVAL_SHARE_CHOICES)
        raise InvalidInputError(SHARE_MESSAGE.format(choices=choices))
    await classification_service.set_eval_share(db, dataset_id=dataset_id, share=share)
    _, grouped = await _group_rows(db, dataset_id=dataset_id)
    moves: dict[Split, list[int]] = {Split.TRAIN: [], Split.EVAL: []}
    for key, rows in grouped.items():
        has_synthetic = any(synthetic for _, _, synthetic in rows)
        side = Split.TRAIN if has_synthetic else splits.split_of_key(key, share)
        moves[side].extend(record_id for record_id, split, _ in rows if split != side)
    return await _save(db, dataset_id=dataset_id, moves=moves)


async def _save(db: AsyncSession, *, dataset_id: int, moves: dict[Split, list[int]]) -> int:
    """옮기고, 옮긴 것이 있으면 데이터셋 수정 시각을 적고 커밋한다. 옮긴 수."""
    moved = await _apply(db, moves)
    if moved:
        await datasets_service.touch_dataset(db, dataset_id=dataset_id)
    await db.commit()
    return moved


async def _apply(db: AsyncSession, moves: dict[Split, list[int]]) -> int:
    """쪽마다 문장 번호들을 그 쪽으로 바꾼다. 바꾼 수."""
    total = 0
    for side, record_ids in moves.items():
        if not record_ids:
            continue
        await db.execute(
            update(Record)
            .where(Record.id.in_(record_ids))
            .values(split=side.value, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
        total += len(record_ids)
    return total
