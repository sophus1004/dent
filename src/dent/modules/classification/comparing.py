"""학습한 판 견주기(모델 화면의 리더보드): 같은 데이터로 학습한 판들이 평가셋 문장마다 어떻게 갈렸는지.

평가셋 문장마다 두 판이 맞혔는지로 네 칸(둘 다 맞음 · 앞 판만 맞힘 · 뒤 판만 맞힘 · 둘 다 틀림)을 세고, 엇갈린 문장으로
한쪽 부호 검정을 한다(학습 도우미가 판을 유지 · 되돌릴 때 쓰는 검정 · 문턱과 같다). 점수가 조금 달라도 엇갈린 문장이
몇 개뿐이면 우연과 가를 수 없다. 맞혔는지는 학습할 때의 라벨로 잰다(판마다 남긴 예측).
데이터 지문이 다른 판은 평가셋이나 라벨이 달라 견주지 않는다.
"""

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dent.modules.classification import training as classification_training
from dent.modules.classification.models import Label, ModelPrediction, Record
from dent.system import training as training_service
from dent.system.exceptions import InvalidInputError
from dent.system.models import TrainedModel, TrainingStatus

# 칸마다 보일 문장 수(엇갈린 문장은 보통 수십 개라 이만큼이면 다 보인다)
COMPARE_ITEMS_MAX = 50

# 한 번에 1위와 견줄 수 있는 판 수(리더보드 한 데이터의 판)
MAX_AGREEMENT_VERSIONS = 200

NOT_DONE_MESSAGE = "다 학습한 판만 견줄 수 있습니다."
OTHER_DATA_MESSAGE = "데이터가 다른 판은 견줄 수 없습니다(라벨이나 분할이 바뀌었습니다)."
SAME_VERSION_MESSAGE = "서로 다른 판 둘을 고르세요."

# 문장 칸: 앞 판만 맞힘 · 뒤 판만 맞힘 · 둘 다 틀림(보일 문장이 있는 칸)
KIND_A_ONLY = "a_only"
KIND_B_ONLY = "b_only"
KIND_BOTH_WRONG = "both_wrong"


@dataclass
class CompareItem:
    """두 판이 갈렸거나 함께 틀린 평가셋 문장 하나."""

    record_id: int
    text: str
    # 학습할 때의 라벨 · 앞 판이 고른 라벨 · 뒤 판이 고른 라벨(라벨을 지웠으면 None)
    label: str | None
    a_label: str | None
    b_label: str | None


@dataclass
class Comparison:
    """두 판 견주기."""

    # 앞 판 · 뒤 판 번호
    a: int
    b: int
    # 두 판이 함께 예측한 평가셋 문장 수와 네 칸
    eval_count: int
    both_right: int
    a_only: int
    b_only: int
    both_wrong: int
    # 둘 다 틀렸는데 같은 다른 라벨을 고른 문장 수(라벨 의심)
    same_wrong: int
    # 엇갈린 문장의 한쪽 부호 검정(더 많이 맞힌 쪽이 우연히 그만큼 앞설 확률) · 우연 범위인지(p > 문턱)
    p: float
    same: bool
    # 칸마다 문장(문장 번호 순, 칸마다 COMPARE_ITEMS_MAX개까지)
    items: dict[str, list[CompareItem]] = field(default_factory=dict)


@dataclass
class Agreement:
    """기준 판과 견준 판 하나."""

    number: int
    # 이 판만 맞힘 · 기준 판만 맞힘 · 둘 다 틀림
    won: int
    lost: int
    both_wrong: int
    p: float
    same: bool


def chance(won: int, lost: int) -> float:
    """엇갈린 문장으로 본 한쪽 부호 검정: 더 많이 맞힌 쪽이 우연히 그만큼 앞설 확률."""
    return classification_training.sign_test_p(min(won, lost), max(won, lost))


def is_chance(p: float) -> bool:
    """두 판의 차이가 우연과 가를 수 없는지(학습 도우미의 되돌림 문턱과 같은 기준)."""
    return p > classification_training.ROLLBACK_P


async def compare(db: AsyncSession, *, dataset_id: int, a: int, b: int) -> Comparison:
    """두 판을 평가셋 문장마다 견준다. 판이 없으면 NotFoundError, 같은 판 · 다 학습하지 않음 · 데이터가 다르면 InvalidInputError."""
    if a == b:
        raise InvalidInputError(SAME_VERSION_MESSAGE)
    first = await _done_model(db, dataset_id=dataset_id, number=a)
    second = await _done_model(db, dataset_id=dataset_id, number=b)
    _check_same_data(first, second)
    answers = await _eval_answers(db, model_ids=[first.id, second.id])
    first_answers, second_answers = answers.get(first.id, {}), answers.get(second.id, {})
    kinds: dict[str, list[int]] = {KIND_A_ONLY: [], KIND_B_ONLY: [], KIND_BOTH_WRONG: []}
    both_right = same_wrong = 0
    common = sorted(first_answers.keys() & second_answers.keys())
    for record_id in common:
        label, first_pick = first_answers[record_id]
        _label, second_pick = second_answers[record_id]
        first_right, second_right = first_pick == label, second_pick == label
        if first_right and second_right:
            both_right += 1
        elif first_right:
            kinds[KIND_A_ONLY].append(record_id)
        elif second_right:
            kinds[KIND_B_ONLY].append(record_id)
        else:
            kinds[KIND_BOTH_WRONG].append(record_id)
            same_wrong += first_pick == second_pick
    won, lost = len(kinds[KIND_B_ONLY]), len(kinds[KIND_A_ONLY])
    p = chance(won, lost)
    shown = {kind: ids[:COMPARE_ITEMS_MAX] for kind, ids in kinds.items()}
    texts = await _texts(db, record_ids=[record_id for ids in shown.values() for record_id in ids])
    names = await _label_names(db, dataset_id=dataset_id)
    items = {
        kind: [
            CompareItem(
                record_id=record_id,
                text=texts.get(record_id, ""),
                label=names.get(first_answers[record_id][0]),
                a_label=names.get(first_answers[record_id][1]),
                b_label=names.get(second_answers[record_id][1]),
            )
            for record_id in ids
        ]
        for kind, ids in shown.items()
    }
    return Comparison(
        a=a,
        b=b,
        eval_count=len(common),
        both_right=both_right,
        a_only=lost,
        b_only=won,
        both_wrong=len(kinds[KIND_BOTH_WRONG]),
        same_wrong=same_wrong,
        p=p,
        same=is_chance(p),
        items=items,
    )


async def agreement(
    db: AsyncSession, *, dataset_id: int, against: int, numbers: list[int]
) -> list[Agreement]:
    """판들을 기준 판(예: 1위)과 평가셋 문장마다 견준다. 기준 판이 없으면 NotFoundError, 다 학습하지 않았으면 InvalidInputError.

    다 학습하지 않았거나 기준 판과 데이터가 다르거나 함께 예측한 평가셋 문장이 없는 판은 건너뛴다
    (리더보드는 같은 데이터의 판만 묻고, 견줄 문장이 없으면 우연인지 알 수 없다).
    """
    base = await _done_model(db, dataset_id=dataset_id, number=against)
    candidates = list(
        await db.scalars(
            select(TrainedModel).where(
                TrainedModel.dataset_id == dataset_id,
                TrainedModel.number.in_(numbers),
                TrainedModel.number != against,
                TrainedModel.status == TrainingStatus.DONE.value,
                TrainedModel.data_key == base.data_key,
            )
        )
    )
    answers = await _eval_answers(db, model_ids=[base.id, *(model.id for model in candidates)])
    base_answers = answers.get(base.id, {})
    results = []
    for model in sorted(candidates, key=lambda item: item.number):
        mine = answers.get(model.id, {})
        common = base_answers.keys() & mine.keys()
        if not common:
            continue
        won = lost = both_wrong = 0
        for record_id in common:
            label, base_pick = base_answers[record_id]
            _label, my_pick = mine[record_id]
            base_right, my_right = base_pick == label, my_pick == label
            won += my_right and not base_right
            lost += base_right and not my_right
            both_wrong += not base_right and not my_right
        p = chance(won, lost)
        results.append(
            Agreement(
                number=model.number,
                won=won,
                lost=lost,
                both_wrong=both_wrong,
                p=p,
                same=is_chance(p),
            )
        )
    return results


async def _done_model(db: AsyncSession, *, dataset_id: int, number: int) -> TrainedModel:
    model = await training_service.get_model(db, dataset_id=dataset_id, number=number)
    if model.status != TrainingStatus.DONE.value:
        raise InvalidInputError(NOT_DONE_MESSAGE)
    return model


def _check_same_data(first: TrainedModel, second: TrainedModel) -> None:
    # 지문을 모르면 같은 데이터인지 알 수 없으니 견주지 않는다
    is_same = first.data_key is not None and first.data_key == second.data_key
    if not is_same:
        raise InvalidInputError(OTHER_DATA_MESSAGE)


async def _eval_answers(
    db: AsyncSession, *, model_ids: list[int]
) -> dict[int, dict[int, tuple[int | None, int | None]]]:
    """판마다 평가셋 문장 → (학습할 때의 라벨, 판이 고른 라벨)."""
    rows = await db.execute(
        select(
            ModelPrediction.model_id,
            ModelPrediction.record_id,
            ModelPrediction.label_id,
            ModelPrediction.predicted_label_id,
        ).where(ModelPrediction.model_id.in_(model_ids), ModelPrediction.in_eval)
    )
    answers: dict[int, dict[int, tuple[int | None, int | None]]] = {}
    for model_id, record_id, label_id, predicted_label_id in rows:
        answers.setdefault(model_id, {})[record_id] = (label_id, predicted_label_id)
    return answers


async def _texts(db: AsyncSession, *, record_ids: list[int]) -> dict[int, str]:
    if not record_ids:
        return {}
    rows = await db.execute(select(Record.id, Record.text).where(Record.id.in_(record_ids)))
    return {record_id: text for record_id, text in rows}


async def _label_names(db: AsyncSession, *, dataset_id: int) -> dict[int | None, str]:
    rows = await db.execute(select(Label.id, Label.name).where(Label.dataset_id == dataset_id))
    return {label_id: name for label_id, name in rows}
