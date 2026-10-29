"""평가 분석 테스트: 가짜 임베딩 · 판정 모델 · LLM으로 근접 중복 과제 · 학습 데이터 겹침(그대로 · 바꿔 씀) ·
판정 모델 두 순서 판정(일치도 · 순서 뒤집힘 · 사람 판정 없는 애매한 실행), 판정 모델이 없거나 실패해도 분석은 끝난다."""

import json
import re

import httpx
from fastapi import status

from tests.modules.evaluation.helpers import (
    API,
    FLIP_MARK,
    NO_MARK,
    build_analysis,
    connect_models,
    decision_model_transport,
    embedding_transport,
    import_references,
    import_rows,
    llm_message,
    lookup_run,
    row,
)

# 같은 무리로 볼 낱말 (가짜 임베딩)
GROUPS = {"환불": 0, "교환": 1}

LONG_TASK = "주문한 상품의 배송이 늦어지고 있는데 언제 도착하는지 오늘 안에 꼭 알려 주세요 D7"


def _rows() -> list[dict]:
    """과제 여덟: 정답이 있는 셋(채점기와 같음 · 다름 · 순서에 흔들림), 근접 중복 둘, 겹칠 과제 둘, 흔들리는 판정 전 하나."""
    return [
        row(
            "T1",
            "R1",
            lookup_run("D1 주문 상태 알려 주세요", "D1", "배송 중", "배송 중입니다."),
            outcome="성공",
            rater="가",
        ),
        row(
            "T2",
            "R2",
            lookup_run(f"{NO_MARK} 주문 상태 알려 주세요", "D9", "배송 중", "배송 중입니다."),
            outcome="성공",
            rater="가",
        ),
        row(
            "T3",
            "R3",
            lookup_run(f"{FLIP_MARK} D3 주문은요?", "D3", "배송 완료", "배송 중입니다."),
            outcome="실패",
            failed_step=4,
            failure="결과 읽기",
            rater="가",
        ),
        row("T4", "R4", lookup_run("환불 규정 알려 주세요", "D4", "배송 완료", "7일 안에 됩니다.")),
        row("T5", "R5", lookup_run("환불 규칙이 뭐예요", "D5", "배송 완료", "7일 안입니다.")),
        row(
            "T6", "R6", lookup_run("교환 신청은 어떻게 하나요", "D6", "배송 완료", "앱에서 합니다.")
        ),
        row("T7", "R7", lookup_run(LONG_TASK, "D7", "배송 중", "내일 도착합니다.")),
        row("T8", "R8", lookup_run(f"{FLIP_MARK} D8 상태", "D8", "배송 중", "배송 중입니다.")),
    ]


def _same_llm() -> httpx.MockTransport:
    """가짜 LLM: 학습 데이터 대조 물음의 모든 쌍을 같은 문제(yes)로 본다. 받은 요청은 .requests에."""
    requests: list[dict] = []

    def reply(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        refs = re.findall(r"^(r\d+)$", body["messages"][-1]["content"], re.MULTILINE)
        return llm_message(json.dumps([{"ref": ref, "why": "같다", "same": "yes"} for ref in refs]))

    transport = httpx.MockTransport(reply)
    transport.requests = requests  # type: ignore[attr-defined]
    return transport


async def _dataset(db_session) -> int:
    finished = await import_rows(db_session, _rows())
    assert finished.status == "done", finished.error
    await import_references(
        db_session,
        dataset_id=finished.dataset_id,
        texts=[f"고객 질문: {LONG_TASK}", "교환 방법을 알려 주세요"],
    )
    return finished.dataset_id


def _checks(overview: dict) -> dict:
    return {check["key"]: check for check in overview["checks"]}


async def _run_ids(client, dataset_id: int) -> dict[str, int]:
    page = (await client.get(f"{API}/datasets/{dataset_id}/runs", params={"limit": 50})).json()
    return {item["task_text"]: item["id"] for item in page["items"]}


async def test_analysis_finds_near_tasks_leaks_and_judge_problems(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    await connect_models(db_session, llm=True)
    decision_model = decision_model_transport()
    llm = _same_llm()

    # 실행
    state = await build_analysis(
        db_session,
        dataset_id=dataset_id,
        transport=embedding_transport(GROUPS),
        decision_model=decision_model,
        llm=llm,
    )
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()
    run_ids = await _run_ids(client, dataset_id)
    flip_queue = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "order_flip"})
    ).json()
    hard_queue = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "unlabeled_hard"})
    ).json()

    # 확인: 분석이 끝났고, 근접 중복 과제 하나(T5) · 겹친 과제 둘(그대로 T7 · 바꿔 쓴 T6)
    assert state.done is not None and not state.outdated
    checks = _checks(overview)
    assert checks["duplicate"]["count"] == 1
    assert checks["contaminated"]["count"] == 2
    contaminated = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "contaminated"})
    ).json()["ids"]
    methods = sorted(
        [
            (await client.get(f"{API}/tasks/{task_id}")).json()["contamination"]["method"]
            for task_id in contaminated
        ]
    )
    assert methods == ["ngram", "paraphrase"]
    assert llm.requests
    # 채점기는 판정 모델이다. 정답이 있는 셋 가운데 R1만 같다(R2는 판정 모델이 실패, R3은 사람이 실패).
    assert overview["judge"] == "decision_model"
    assert overview["judge_name"] == "laya-test"
    assert (checks["agreement"]["count"], checks["agreement"]["total"]) == (2, 3)
    # 질문마다 두 순서로 묻는다.
    asked = decision_model.requests[0]["questions"]
    assert {name.removesuffix("__swapped") for name in asked} == {
        name for name in asked if not name.endswith("__swapped")
    }
    assert checks["order_flip"]["count"] > 0
    assert flip_queue["ids"] == sorted(
        [run_ids[f"{FLIP_MARK} D3 주문은요?"], run_ids[f"{FLIP_MARK} D8 상태"]]
    )
    # 사람 정답이 없고 판정 모델이 애매한(0.25~0.75) 실행: R8
    assert hard_queue["ids"] == [run_ids[f"{FLIP_MARK} D8 상태"]]


async def test_paraphrase_without_llm_is_similar_only_when_very_close(client, db_session):
    # 준비: LLM이 없으면 코사인 0.9 이상만 겹침(similar)으로 본다
    dataset_id = await _dataset(db_session)
    await connect_models(db_session, decision_model=False)

    # 실행
    await build_analysis(db_session, dataset_id=dataset_id, transport=embedding_transport(GROUPS))
    ids = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "contaminated"})
    ).json()["ids"]
    methods = sorted(
        [
            (await client.get(f"{API}/tasks/{task_id}")).json()["contamination"]["method"]
            for task_id in ids
        ]
    )
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()

    # 확인
    assert methods == ["ngram", "similar"]
    waiting = {item["key"]: item["reason"] for item in overview["waiting"]}
    assert waiting["order_flip"] == "판정 모델 미연결"
    assert overview["judge"] is None


async def test_decision_model_failure_keeps_analysis_and_waits(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    await connect_models(db_session, embedding=False)
    broken = httpx.MockTransport(lambda request: httpx.Response(500, json={"error": "고장"}))

    # 실행
    state = await build_analysis(db_session, dataset_id=dataset_id, decision_model=broken)
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()

    # 확인
    assert state.done is not None
    waiting = {item["key"]: item["reason"] for item in overview["waiting"]}
    assert waiting["order_flip"] == "판정 모델 실패"
    assert waiting["agreement"] == "판정 모델 실패"


async def test_start_analysis_returns_422_when_nothing_to_do(client, db_session):
    # 준비: 연결도 학습 데이터도 없다
    finished = await import_rows(db_session, _rows()[:1])

    # 실행
    response = await client.post(f"{API}/datasets/{finished.dataset_id}/analysis")

    # 확인
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_analysis_is_outdated_after_new_runs_but_not_after_verdicts(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    await build_analysis(db_session, dataset_id=dataset_id)
    run_id = (await _run_ids(client, dataset_id))["환불 규정 알려 주세요"]

    # 실행
    await client.post(f"{API}/runs/{run_id}/verdict", json={"outcome": "success"})
    after_verdict = (await client.get(f"{API}/datasets/{dataset_id}/analysis")).json()
    await import_rows(
        db_session,
        [row("T9", "R9", lookup_run("새 과제", "D10", "배송 중", "배송 중입니다."))],
        dataset_id=dataset_id,
    )
    after_import = (await client.get(f"{API}/datasets/{dataset_id}/analysis")).json()

    # 확인
    assert after_verdict["outdated"] is False
    assert after_import["outdated"] is True
