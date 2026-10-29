"""채점기 검증 테스트: 가져온 점수로 일치도 · 혼동 표 · 보정 · 넘길 범위, 판정 모델 판정으로 질문마다 성적 · 순서 뒤집힘,
채점기가 없으면 빈 값."""

from fastapi import status

from tests.modules.evaluation.helpers import (
    API,
    FLIP_MARK,
    build_analysis,
    connect_models,
    decision_model_transport,
    import_rows,
    lookup_run,
    row,
)


def _scored(index: int, outcome: str, score: float) -> dict:
    messages = lookup_run(f"D{index} 주문 상태", f"D{index}", "배송 중", "배송 중입니다.")
    failed = {"failed_step": 4, "failure": "결과 읽기"} if outcome == "실패" else {}
    return row(
        f"T{index}", f"R{index}", messages, outcome=outcome, rater="가", judge_score=score, **failed
    )


async def test_validation_with_imported_scores(client, db_session):
    # 준비: 사람 성공 · 점수 0.9 다섯, 사람 실패 · 0.1 셋, 사람 실패 · 0.8 하나(갈림), 사람 성공 · 0.5 하나(애매)
    rows = [_scored(i, "성공", 0.9) for i in range(5)]
    rows += [_scored(i, "실패", 0.1) for i in range(5, 8)]
    rows += [_scored(8, "실패", 0.8), _scored(9, "성공", 0.5)]
    finished = await import_rows(db_session, rows)

    # 실행
    response = await client.get(f"{API}/datasets/{finished.dataset_id}/validation")

    # 확인
    assert response.status_code == status.HTTP_200_OK
    found = response.json()
    assert (found["judge"], found["judge_name"], found["compared"]) == ("import", "가져온 점수", 10)
    assert found["agreement"] == 0.9
    assert found["flip_rate"] is None
    assert found["confusion"] == {
        "judge_success_human_success": 6,
        "judge_success_human_fail": 1,
        "judge_fail_human_success": 0,
        "judge_fail_human_fail": 3,
    }
    assert sum(item["count"] for item in found["calibration"]) == 10
    # 넘길 범위(0.25~0.75)에 든 것은 0.5 하나, 남은 아홉 가운데 틀린 것은 0.8 하나
    band = found["band"]
    assert (band["count"], band["handoff"]) == (1, 0.1)
    assert abs(band["error"] - 1 / 9) < 1e-9
    assert found["curve"][0] == {"handoff": 0.0, "error": 0.1}


async def test_validation_with_decision_model_has_question_stats_and_flips(client, db_session):
    # 준비: 실패한 실행(4번 단계 · 결과 읽기)과 판정 모델이 순서에 흔들리는 실행
    rows = [
        _scored(1, "성공", ""),
        _scored(2, "실패", ""),
        row(
            "T3",
            "R3",
            lookup_run(f"{FLIP_MARK} D3", "D3", "배송 중", "배송 중입니다."),
            outcome="성공",
            rater="가",
        ),
    ]
    finished = await import_rows(db_session, rows)
    await connect_models(db_session, embedding=False)
    await build_analysis(
        db_session, dataset_id=finished.dataset_id, decision_model=decision_model_transport()
    )

    # 실행
    found = (await client.get(f"{API}/datasets/{finished.dataset_id}/validation")).json()

    # 확인
    assert found["judge"] == "decision_model"
    assert found["compared"] == 3
    assert found["flip_rate"] > 0
    stats = {item["question"]: item for item in found["questions"]}
    assert "outcome" in stats
    assert "read_result" in stats
    assert stats["outcome"]["judged"] == 3
    assert stats["outcome"]["flip_rate"] > 0


async def test_validation_is_empty_without_judge_and_404_when_missing(client, db_session):
    # 준비
    finished = await import_rows(db_session, [_scored(1, "성공", "")])

    # 실행
    empty = (await client.get(f"{API}/datasets/{finished.dataset_id}/validation")).json()
    missing = await client.get(f"{API}/datasets/999/validation")

    # 확인
    assert (empty["judge"], empty["compared"], empty["agreement"], empty["band"]) == (
        None,
        0,
        None,
        None,
    )
    assert missing.status_code == status.HTTP_404_NOT_FOUND
