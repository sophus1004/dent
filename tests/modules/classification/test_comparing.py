"""판 견주기 API 테스트: 두 판의 평가셋 네 칸 · 부호 검정 · 칸마다 문장, 기준 판과 견주기(리더보드의 권함),
규칙 위반(같은 판 · 다 학습하지 않음 · 데이터가 다름 422, 없는 판 404)."""

from fastapi import status

from dent.modules.classification.models import ModelPrediction
from dent.system.models import TrainedModel, TrainingStatus
from tests.modules.classification.helpers import MadeDataset, Row

API = "/api/v1/classification"

# 평가셋 문장 10개(모두 '역사')
ROWS = [Row(f"평가 문장 {index}", "역사") for index in range(10)]

# 판마다 문장별로 고른 라벨
# 0~3 둘 다 맞음 · 4 앞 판만 · 5~7 뒤 판만 · 8 둘 다 같은 다른 라벨 · 9 둘 다 틀렸는데 다른 라벨
FIRST = ["역사"] * 5 + ["과학"] * 3 + ["지리", "과학"]
SECOND = ["역사"] * 4 + ["과학"] + ["역사"] * 3 + ["지리", "지리"]
# 앞 판이 맞힌 0~4를 모두 틀린 판
WORSE = ["과학"] * 8 + ["지리", "과학"]


async def _model(
    db_session,
    made: MadeDataset,
    number: int,
    picks: list[str],
    *,
    data_key: str = "same-data",
    state: TrainingStatus = TrainingStatus.DONE,
) -> TrainedModel:
    """판 하나와 평가셋 문장마다 예측을 넣는다."""
    model = TrainedModel(
        dataset_id=made.dataset.id,
        module="classification",
        number=number,
        status=state,
        base_model="BAAI/bge-m3",
        device="cpu",
        score=0.9,
        data_key=data_key,
    )
    db_session.add(model)
    await db_session.flush()
    db_session.add_all(
        ModelPrediction(
            model_id=model.id,
            record_id=record.id,
            in_eval=True,
            label_id=record.label_id,
            predicted_label_id=made.labels[pick].id,
            predicted_prob=0.9,
            label_prob=0.5,
        )
        for record, pick in zip(made.records, picks, strict=False)
    )
    await db_session.commit()
    return model


async def _made(make_dataset) -> MadeDataset:
    return await make_dataset("견주기", ROWS, extra_labels=("과학", "지리"))


async def test_compare_returns_four_cells_chance_and_sentences(client, db_session, make_dataset):
    # 준비
    made = await _made(make_dataset)
    await _model(db_session, made, 1, FIRST)
    await _model(db_session, made, 2, SECOND)

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/training/compare", params={"a": 1, "b": 2}
    )

    # 확인: 엇갈린 문장 1 : 3이라 우연과 가를 수 없다(한쪽 부호 검정 5/16)
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    cells = [body[key] for key in ("both_right", "a_only", "b_only", "both_wrong", "same_wrong")]
    assert (body["eval_count"], cells) == (10, [4, 1, 3, 2, 1])
    assert (body["p"], body["same"]) == (0.3125, True)
    assert body["items"]["a_only"] == [
        {
            "record_id": made.records[4].id,
            "text": "평가 문장 4",
            "label": "역사",
            "a_label": "역사",
            "b_label": "과학",
        }
    ]
    assert [item["text"] for item in body["items"]["b_only"]] == [
        "평가 문장 5",
        "평가 문장 6",
        "평가 문장 7",
    ]


async def test_compare_returns_422_when_the_data_differs(client, db_session, make_dataset):
    # 준비: 라벨을 고친 뒤 학습한 판(지문이 다름)
    made = await _made(make_dataset)
    await _model(db_session, made, 1, FIRST)
    await _model(db_session, made, 2, SECOND, data_key="other-data")

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/training/compare", params={"a": 1, "b": 2}
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {
        "detail": "데이터가 다른 판은 견줄 수 없습니다(라벨이나 분할이 바뀌었습니다)."
    }


async def test_compare_returns_422_for_the_same_or_an_unfinished_version(
    client, db_session, make_dataset
):
    # 준비
    made = await _made(make_dataset)
    await _model(db_session, made, 1, FIRST)
    await _model(db_session, made, 2, SECOND, state=TrainingStatus.FAILED)
    url = f"{API}/datasets/{made.dataset.id}/training/compare"

    # 실행
    same = await client.get(url, params={"a": 1, "b": 1})
    failed = await client.get(url, params={"a": 1, "b": 2})

    # 확인
    assert same.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert same.json() == {"detail": "서로 다른 판 둘을 고르세요."}
    assert failed.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert failed.json() == {"detail": "다 학습한 판만 견줄 수 있습니다."}


async def test_compare_returns_404_when_a_version_is_missing(client, db_session, make_dataset):
    # 준비
    made = await _made(make_dataset)
    await _model(db_session, made, 1, FIRST)

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/training/compare", params={"a": 1, "b": 9}
    )

    # 확인
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_agreement_marks_versions_within_chance_and_skips_other_data(
    client, db_session, make_dataset
):
    # 준비: 1위 #1, 비슷한 #2, 확실히 나쁜 #3, 실패한 #4, 데이터가 다른 #5, 평가셋 예측이 없는 #6
    made = await _made(make_dataset)
    await _model(db_session, made, 1, FIRST)
    await _model(db_session, made, 2, SECOND)
    await _model(db_session, made, 3, WORSE)
    await _model(db_session, made, 4, SECOND, state=TrainingStatus.FAILED)
    await _model(db_session, made, 5, SECOND, data_key="other-data")
    await _model(db_session, made, 6, [])

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/training/agreement",
        params={"against": 1, "numbers": [2, 3, 4, 5, 6]},
    )

    # 확인: #3은 1위만 맞힌 문장 5 : 0이라 우연이 아니다(1/32)
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == [
        {"number": 2, "won": 3, "lost": 1, "both_wrong": 2, "p": 0.3125, "same": True},
        {"number": 3, "won": 0, "lost": 5, "both_wrong": 5, "p": 0.03125, "same": False},
    ]


async def test_agreement_returns_404_when_the_base_version_is_missing(
    client, db_session, make_dataset
):
    # 준비
    made = await _made(make_dataset)

    # 실행
    response = await client.get(
        f"{API}/datasets/{made.dataset.id}/training/agreement",
        params={"against": 1, "numbers": [2]},
    )

    # 확인
    assert response.status_code == status.HTTP_404_NOT_FOUND
