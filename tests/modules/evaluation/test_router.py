"""평가 API 테스트: 데이터셋 목록 · 설정 · 지우기, 진단의 사람 정답 고르기(화면 → 규칙 → 평가자가 모두 같을 때),
실행 목록 거르기, 검토 큐 · 사람 판정 · 과제 결정(빼기 · 합치기 · 그대로 두기) · 되돌리기, 휴지통, 규칙 위반(404 · 409 · 422)."""

from fastapi import status

from tests.modules.evaluation.helpers import (
    API,
    broken_run,
    cancel_run,
    import_rows,
    lookup_run,
    row,
)

FIRST = lookup_run("D1 주문 상태 알려 주세요", "D1", "배송 중", "D1은 배송 중입니다.")
SECOND = lookup_run("D2 주문은요?", "D2", "배송 완료", "D2는 배송 완료입니다.")


async def _dataset(db_session) -> int:
    """실행 다섯: R1 두 평가자 같음 · R2 두 평가자 갈림 · R3 판정 없음 · R4 형식 오류 · R5 같은 글의 다른 과제."""
    rows = [
        row("T1", "R1", FIRST, outcome="성공", rater="가"),
        row("T1", "R1", FIRST, outcome="성공", rater="나"),
        row("T1", "R2", FIRST, outcome="성공", rater="가"),
        row("T1", "R2", FIRST, outcome="실패", failed_step=4, failure="결과 읽기", rater="나"),
        row("T2", "R3", SECOND),
        row("T3", "R4", broken_run("D3 상태 알려 줘"), outcome="성공", rater="가"),
        row("T4", "R5", FIRST, outcome="성공", rater="가"),
    ]
    finished = await import_rows(db_session, rows)
    assert finished.status == "done", finished.error
    return finished.dataset_id


def _check(overview: dict, key: str) -> dict:
    return next(check for check in overview["checks"] if check["key"] == key)


async def _runs(client, dataset_id: int) -> dict[str, dict]:
    page = (await client.get(f"{API}/datasets/{dataset_id}/runs", params={"limit": 50})).json()
    keys = {}
    for item in page["items"]:
        run = (await client.get(f"{API}/runs/{item['id']}")).json()
        keys[run["run_key"]] = {**item, **run}
    return keys


async def test_list_and_get_dataset_show_counts(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)

    # 실행
    listed = (await client.get(f"{API}/datasets")).json()
    found = await client.get(f"{API}/datasets/{dataset_id}")

    # 확인: 과제 4 · 실행 5, 사람 정답은 R1(같음) · R4 · R5(한 사람)
    assert [item["id"] for item in listed] == [dataset_id]
    assert (listed[0]["task_count"], listed[0]["run_count"], listed[0]["judged_count"]) == (4, 5, 3)
    assert found.status_code == status.HTTP_200_OK
    assert found.json()["settings"] == {"handoff_low": 0.25, "handoff_high": 0.75}


async def test_get_dataset_returns_404_when_missing(client):
    # 실행
    response = await client.get(f"{API}/datasets/999")

    # 확인
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_settings_update_saves_and_rejects_reversed_range(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)

    # 실행
    saved = await client.patch(
        f"{API}/datasets/{dataset_id}/settings", json={"handoff_low": 0.3, "handoff_high": 0.7}
    )
    reversed_range = await client.patch(
        f"{API}/datasets/{dataset_id}/settings", json={"handoff_low": 0.8, "handoff_high": 0.2}
    )

    # 확인
    assert saved.json() == {"handoff_low": 0.3, "handoff_high": 0.7}
    assert reversed_range.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_overview_counts_gold_only_when_raters_agree(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)

    # 실행
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()

    # 확인: 갈린 R2와 판정 없는 R3이 판정 전, 같은 글 과제 하나 · 형식 오류 하나.
    # 두 평가자가 본 실행은 둘뿐이라 평가자 일치는 아직 재지 않는다.
    assert (overview["tasks"], overview["runs"], overview["judged"]) == (4, 5, 3)
    assert overview["raters"] == 2
    assert _check(overview, "unjudged")["count"] == 2
    waiting = {item["key"]: item["reason"] for item in overview["waiting"]}
    assert waiting["rater_agreement"] == "겹쳐 본 실행이 적음"
    assert _check(overview, "duplicate")["count"] == 1
    assert _check(overview, "tool_format")["count"] == 1
    assert overview["judge"] is None


async def test_list_runs_filters_by_problem_and_search(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)

    # 실행
    broken = (
        await client.get(f"{API}/datasets/{dataset_id}/runs", params={"problem": "tool_format"})
    ).json()
    searched = (await client.get(f"{API}/datasets/{dataset_id}/runs", params={"q": "D2"})).json()
    clean = (
        await client.get(f"{API}/datasets/{dataset_id}/runs", params={"problem": "none"})
    ).json()

    # 확인
    assert broken["total"] == 1
    assert broken["items"][0]["problems"] == ["tool_format"]
    assert [item["task_text"] for item in searched["items"]] == ["D2 주문은요?"]
    # 실행 단위 문제(형식 · 판정 전)가 없는 것: R1 · R5
    assert clean["total"] == 2


async def test_screen_verdict_becomes_gold_and_undo_restores_queue(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    queue = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "unjudged"})
    ).json()
    split = (await _runs(client, dataset_id))["R2"]

    # 실행: 갈린 R2에 화면에서 실패(4번 단계 · 결과 읽기)를 적는다
    decided = await client.post(
        f"{API}/runs/{split['id']}/verdict",
        json={"outcome": "fail", "step": 3, "failure": "read_result", "check": "unjudged"},
    )
    after = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "unjudged"})
    ).json()
    undone = await client.post(f"{API}/changes/{decided.json()['change']['id']}/undo")
    again = await client.post(f"{API}/changes/{decided.json()['change']['id']}/undo")
    restored = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "unjudged"})
    ).json()

    # 확인
    assert queue["unit"] == "run"
    assert queue["total"] == 2
    assert decided.status_code == status.HTTP_200_OK
    gold = decided.json()["run"]["gold"]
    assert (gold["outcome"], gold["step"], gold["failure"], gold["rater"]) == (
        "fail",
        3,
        "read_result",
        "검토",
    )
    assert after["total"] == 1
    assert undone.json()["undone_at"] is not None
    assert again.status_code == status.HTTP_409_CONFLICT
    assert restored["ids"] == queue["ids"]


async def test_verdict_rejects_fail_without_step_and_step_out_of_range(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    run = (await _runs(client, dataset_id))["R3"]

    # 실행
    without_step = await client.post(f"{API}/runs/{run['id']}/verdict", json={"outcome": "fail"})
    out_of_range = await client.post(
        f"{API}/runs/{run['id']}/verdict",
        json={"outcome": "fail", "step": 40, "failure": "read_result"},
    )
    missing = await client.post(f"{API}/runs/999/verdict", json={"outcome": "success"})

    # 확인
    assert without_step.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert out_of_range.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
    assert out_of_range.json() == {"detail": "틀린 단계가 실행의 메시지 범위를 벗어났습니다."}
    assert missing.status_code == status.HTTP_404_NOT_FOUND


async def test_merge_moves_runs_to_representative_and_undo_moves_back(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    queue = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "duplicate"})
    ).json()
    [extra] = queue["ids"]

    # 실행
    merged = await client.post(
        f"{API}/tasks/{extra}/decide", json={"check": "duplicate", "action": "merge"}
    )
    first_task = (await _runs(client, dataset_id))["R1"]["task_id"]
    representative = (await client.get(f"{API}/tasks/{first_task}")).json()
    undone = await client.post(f"{API}/changes/{merged.json()['change']['id']}/undo")
    back = (await client.get(f"{API}/tasks/{extra}")).json()

    # 확인: 여분의 실행이 대표로 옮겨 가고 여분은 빠진다. 되돌리면 실행도 돌아온다.
    assert queue["unit"] == "task"
    assert merged.status_code == status.HTTP_200_OK
    assert merged.json()["task"]["trashed"] is True
    assert len(representative["runs"]) == 3
    assert undone.status_code == status.HTTP_200_OK
    assert back["trashed"] is False
    assert len(back["runs"]) == 1


async def test_task_decide_returns_409_without_partner_and_422_for_run_check(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    task_id = (await _runs(client, dataset_id))["R3"]["task_id"]

    # 실행
    no_partner = await client.post(
        f"{API}/tasks/{task_id}/decide", json={"check": "duplicate", "action": "merge"}
    )
    run_check = await client.post(
        f"{API}/tasks/{task_id}/decide", json={"check": "unjudged", "action": "keep"}
    )

    # 확인
    assert no_partner.status_code == status.HTTP_409_CONFLICT
    assert no_partner.json() == {"detail": "합칠 같은 과제가 없습니다."}
    assert run_check.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


async def test_keep_hides_duplicate_and_exclude_goes_to_trash(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    [extra] = (
        await client.get(f"{API}/datasets/{dataset_id}/review", params={"check": "duplicate"})
    ).json()["ids"]
    broken_task = (await _runs(client, dataset_id))["R4"]["task_id"]

    # 실행
    await client.post(f"{API}/tasks/{extra}/decide", json={"check": "duplicate", "action": "keep"})
    await client.post(
        f"{API}/datasets/{dataset_id}/tasks/bulk", json={"ids": [broken_task], "action": "exclude"}
    )
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()
    trash = (
        await client.get(f"{API}/datasets/{dataset_id}/runs", params={"status": "trash"})
    ).json()

    # 확인
    assert _check(overview, "duplicate")["count"] == 0
    assert _check(overview, "duplicate")["kept"] == 1
    assert _check(overview, "tool_format")["count"] == 0
    assert (overview["tasks"], overview["trashed"]) == (3, 1)
    assert trash["total"] == 1


async def test_restore_and_empty_trash(client, db_session):
    # 준비
    dataset_id = await _dataset(db_session)
    runs = await _runs(client, dataset_id)
    ids = [runs["R3"]["task_id"], runs["R4"]["task_id"]]
    await client.post(
        f"{API}/datasets/{dataset_id}/tasks/bulk", json={"ids": ids, "action": "exclude"}
    )

    # 실행
    restored = await client.post(
        f"{API}/datasets/{dataset_id}/tasks/bulk", json={"ids": ids[:1], "action": "restore"}
    )
    emptied = await client.delete(f"{API}/datasets/{dataset_id}/trash")
    overview = (await client.get(f"{API}/datasets/{dataset_id}/overview")).json()

    # 확인
    assert restored.json() == {"changed": 1}
    assert emptied.json() == {"changed": 1}
    assert (overview["tasks"], overview["runs"], overview["trashed"]) == (3, 4, 0)
    assert (await client.get(f"{API}/tasks/{ids[1]}")).status_code == status.HTTP_404_NOT_FOUND


async def test_cancel_run_has_steps_and_delete_dataset(client, db_session):
    # 준비
    finished = await import_rows(
        db_session, [row("T1", "R1", cancel_run("D5 주문 취소해 주세요", "D5", confirm=True))]
    )

    # 실행
    run_id = (await client.get(f"{API}/datasets/{finished.dataset_id}/runs")).json()["items"][0][
        "id"
    ]
    run = (await client.get(f"{API}/runs/{run_id}")).json()
    deleted = await client.delete(f"{API}/datasets/{finished.dataset_id}")
    gone = await client.get(f"{API}/datasets/{finished.dataset_id}")

    # 확인
    assert [message["role"] for message in run["messages"]][:3] == ["user", "assistant", "tool"]
    assert deleted.status_code == status.HTTP_204_NO_CONTENT
    assert gone.status_code == status.HTTP_404_NOT_FOUND
