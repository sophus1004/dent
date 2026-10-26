"""모델 목록 API 테스트: 목록 · 판 줄 · 정리 계획 · 정리, 규칙 위반(404 · 422)."""

from fastapi import status

from dent.system import training
from dent.system.config import get_settings
from tests.system.helpers import FILE_BYTES, make_trained_line

API = "/api/v1/models"


async def test_get_catalog_returns_trained_rows_and_totals(client, db_session):
    # 준비
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )

    # 실행
    response = await client.get(API)

    # 확인
    assert response.status_code == status.HTTP_200_OK
    body = response.json()
    trained = [entry for entry in body["entries"] if entry["source"] == "trained"]
    assert trained[0]["name"] == "고객 문의"
    assert trained[0]["used_number"] == 2
    assert body["cleanable_bytes"] == FILE_BYTES
    assert body["free_bytes"] > 0
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_get_trained_line_returns_versions_newest_first(client, db_session):
    # 준비
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, False), (2, 0.95, True, True)]
    )

    # 실행
    response = await client.get(f"{API}/trained/{dataset.id}")

    # 확인
    assert response.status_code == status.HTTP_200_OK
    versions = response.json()["versions"]
    assert [(v["number"], v["is_used"], v["is_best"], v["has_files"]) for v in versions] == [
        (2, True, True, True),
        (1, False, False, False),
    ]
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_get_trained_line_returns_404_when_dataset_is_missing(client, db_session):
    # 실행
    response = await client.get(f"{API}/trained/999")

    # 확인
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_cleanup_removes_chosen_files(client, db_session):
    # 준비
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    plan = (await client.get(f"{API}/cleanup")).json()
    keys = [item["key"] for group in plan["groups"] for item in group["items"]]

    # 실행
    response = await client.post(f"{API}/cleanup", json={"keys": keys})

    # 확인
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"removed": 1, "freed_bytes": FILE_BYTES, "skipped": 0}
    assert (await client.get(f"{API}/cleanup")).json()["groups"] == []
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_cleanup_returns_422_when_no_keys_are_given(client, db_session):
    # 실행
    response = await client.post(f"{API}/cleanup", json={"keys": []})

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
