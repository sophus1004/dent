"""분할 테스트: 가져오기의 분할 칸 · 허깅페이스 분할 이름, 같은 글은 먼저 든 쪽, 묶음째 옮기기, 새 문장은 평가 불가,
누수 찾기 · 맞추기(진단 · 문장 목록), 다시 나누기, 평가셋이 없으면 학습을 막기, 내보내기의 분할 칸."""

from fastapi import status
from sqlalchemy import select

from dent.modules.classification import service as classification_service
from dent.modules.classification import splitting, training
from dent.modules.classification.models import Record
from dent.modules.classification.schemas import FieldMappingCreate, ImportCreate
from dent.system import splits
from dent.system.models import ImportStatus
from tests.modules.classification.helpers import Row, import_and_run
from tests.system.helpers import HF_REPO, huggingface_transport, upload

API = "/api/v1/classification"


def _file_import(upload_id: str, **overrides: object) -> ImportCreate:
    """새 데이터셋으로 파일을 가져오는 입력."""
    values: dict[str, object] = {
        "new_dataset_name": "분할 데이터",
        "source": "file",
        "upload_id": upload_id,
        "mapping": {"text": "text", "label": "label", "split": "split"},
    }
    values.update(overrides)
    return ImportCreate.model_validate(values)


async def _splits_by_text(db_session, dataset_id: int) -> dict[str, list[str]]:
    rows = await db_session.execute(
        select(Record.text, Record.split).where(Record.dataset_id == dataset_id).order_by(Record.id)
    )
    found: dict[str, list[str]] = {}
    for text, split in rows:
        found.setdefault(text, []).append(split)
    return found


# ---------- 가져오기 ----------


async def test_import_reads_the_split_column_and_splits_unknown_values_by_rule(db_session):
    # 준비: train · validation · test · 모르는 값 · 빈 칸
    content = (
        "text,label,split\n"
        "배송 언제 와요,배송,train\n"
        "환불해 주세요,환불,validation\n"
        "쿠폰이 안 돼요,쿠폰,test\n"
        "주문 취소요,주문,unlabeled\n"
        "교환할래요,교환,\n"
    ).encode()
    preview = await upload(db_session, "분할 칸.csv", content)

    # 실행
    finished = await import_and_run(db_session, _file_import(preview.upload_id))

    # 확인: 아는 이름은 그대로(검증은 평가), 모르는 값 · 빈 칸은 규칙, 분할 칸은 메타데이터에 남지 않는다
    assert finished.status == ImportStatus.DONE, finished.error
    found = await _splits_by_text(db_session, finished.dataset_id)
    assert found["배송 언제 와요"] == ["train"]
    assert found["환불해 주세요"] == ["eval"]
    assert found["쿠폰이 안 돼요"] == ["eval"]
    for text in ("주문 취소요", "교환할래요"):
        record = await db_session.scalar(select(Record).where(Record.text == text))
        assert record.split == splits.split_of_key(record.text_hash).value
        assert "split" not in record.extra


async def test_import_without_split_column_keeps_the_same_text_on_one_side(db_session):
    # 준비: 같은 글이 세 번
    content = "text,label\n안녕,인사\n안녕,인사\n반가워,인사\n안녕,인사\n".encode()
    preview = await upload(db_session, "같은 글.csv", content)

    # 실행
    finished = await import_and_run(
        db_session, _file_import(preview.upload_id, mapping={"text": "text", "label": "label"})
    )

    # 확인
    found = await _splits_by_text(db_session, finished.dataset_id)
    assert len(set(found["안녕"])) == 1


async def test_added_data_follows_the_side_of_the_same_text_already_there(db_session):
    # 준비: 처음 가져올 때 '안녕'을 평가로 두었다
    first = await upload(db_session, "하나.csv", "text,label,split\n안녕,인사,test\n".encode())
    created = await import_and_run(db_session, _file_import(first.upload_id))
    second = await upload(db_session, "둘.csv", "text,label\n안녕,인사\n".encode())

    # 실행: 분할 칸 없이 같은 글을 더한다
    await import_and_run(
        db_session,
        _file_import(
            second.upload_id,
            new_dataset_name=None,
            dataset_id=created.dataset_id,
            mapping={"text": "text", "label": "label"},
        ),
    )

    # 확인: 먼저 든 쪽(평가)을 따른다
    found = await _splits_by_text(db_session, created.dataset_id)
    assert found["안녕"] == ["eval", "eval"]


async def test_import_huggingface_uses_the_split_names(db_session):
    # 준비: train 둘(라벨 없는 줄 하나 빼고) · validation 하나
    data = ImportCreate(
        new_dataset_name="리뷰 감성",
        source="huggingface",
        repo=HF_REPO,
        config="default",
        mapping=FieldMappingCreate(text="text", label="label"),
    )

    # 실행
    finished = await import_and_run(db_session, data, transport=huggingface_transport())

    # 확인
    found = await _splits_by_text(db_session, finished.dataset_id)
    assert found == {"좋아요": ["train"], "별로예요": ["train"], "최고예요": ["eval"]}


# ---------- 옮기기 · 누수 · 다시 나누기 ----------


async def test_moving_a_sentence_moves_its_same_text_group(client, make_dataset):
    # 준비
    made = await make_dataset(
        "옮기기",
        [
            Row("안녕", "인사", split="train"),
            Row("안녕", "인사", split="train"),
            Row("잘가", "인사"),
        ],
    )

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/records/bulk",
        json={"record_ids": [made.records[0].id], "action": "to_eval"},
    )

    # 확인: 같은 글 둘이 함께 평가로 간다
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"changed": 2}
    listed = await client.get(f"{API}/datasets/{made.dataset.id}/records", params={"split": "eval"})
    assert [item["text"] for item in listed.json()["items"]].count("안녕") == 2


async def test_moving_a_new_sentence_to_eval_returns_422(client, db_session, make_dataset):
    # 준비: 도우미가 만든 새 문장
    made = await make_dataset("새 문장", [Row("새로 만든 문장", "인사", split="train")])
    made.records[0].extra = dict(classification_service.NEW_SENTENCE_EXTRA)
    await db_session.commit()

    # 실행
    response = await client.post(
        f"{API}/datasets/{made.dataset.id}/records/bulk",
        json={"record_ids": [made.records[0].id], "action": "to_eval"},
    )

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert response.json() == {"detail": splitting.SYNTHETIC_TO_EVAL_MESSAGE}


async def test_leaks_show_in_diagnosis_and_records_and_are_fixed_to_the_majority(
    client, make_dataset
):
    # 준비: 같은 글이 학습 둘 · 평가 하나로 걸쳤다
    made = await make_dataset(
        "누수",
        [
            Row("배송 언제 와요", "배송", split="train"),
            Row("배송 언제 와요", "배송", split="train"),
            Row("배송 언제 와요", "배송", split="eval"),
            Row("환불해 주세요", "환불", split="eval"),
        ],
    )
    dataset = f"{API}/datasets/{made.dataset.id}"

    # 실행
    summary = await client.get(f"{dataset}/split")
    overview = await client.get(f"{dataset}/overview")
    leaked = await client.get(f"{dataset}/records", params={"problem": "split_leak"})
    fixed = await client.post(f"{dataset}/split/fix-leaks")

    # 확인: 한 묶음 · 세 문장이 걸쳤고, 맞추면 많은 쪽(학습)으로 간다
    assert summary.json()["leak_groups"] == 1
    assert summary.json()["leak_records"] == 3
    assert summary.json()["grade"] == "warn"
    assert overview.json()["split"]["leak_records"] == 3
    assert "split_leak" in [problem["kind"] for problem in overview.json()["problems"]]
    assert leaked.json()["total"] == 3
    assert fixed.status_code == status.HTTP_200_OK
    assert (fixed.json()["leak_groups"], fixed.json()["train"], fixed.json()["eval"]) == (0, 3, 1)


async def test_resplit_changes_the_share_and_splits_everything_by_rule(client, make_dataset):
    # 준비: 모두 학습으로 둔 문장 200개
    rows = [
        Row(f"문장 {index}", "가" if index % 2 else "나", split="train") for index in range(200)
    ]
    made = await make_dataset("다시 나누기", rows)
    dataset = f"{API}/datasets/{made.dataset.id}"

    # 실행
    response = await client.post(f"{dataset}/split/resplit", json={"share": 20})
    rejected = await client.post(f"{dataset}/split/resplit", json={"share": 33})

    # 확인: 몫 20%를 규칙으로 나눴고 고를 수 없는 몫은 422
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    assert body["share"] == 20
    assert 25 <= body["eval"] <= 55
    assert body["train"] + body["eval"] == 200
    assert rejected.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_training_is_blocked_when_there_is_no_eval_set(
    client, make_dataset, monkeypatch, tmp_path
):
    # 준비: 모두 학습 쪽인 데이터셋 (바탕 모델 · 패키지는 있는 것처럼)
    from dent.system import training as system_training

    monkeypatch.setattr(system_training, "base_model_folder", lambda _settings: tmp_path)
    monkeypatch.setattr(system_training, "missing_packages", list)
    rows = [Row(f"문장 {index}", "가" if index % 2 else "나", split="train") for index in range(40)]
    made = await make_dataset("평가셋 없음", rows)

    # 실행
    state = await client.get(f"{API}/datasets/{made.dataset.id}/training")

    # 확인
    assert state.json()["plan"]["blocked"] == training.NO_EVAL_MESSAGE
    assert state.json()["plan"]["eval_rows"] == 0
