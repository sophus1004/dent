"""모델 목록 테스트: 학습한 모델 줄(쓰는 판 · 가장 좋은 판 · 크기), 내장 모델 상태, 정리 계획(지우지 않는 것 · 남은 폴더 ·
받다 멈춘 파일), 정리(파일만 지우고 기록은 남김 · 그사이 바뀐 것은 건너뜀)."""

import os
import time

from dent.system import jobs, model_catalog, training
from dent.system.config import get_settings
from dent.system.models import TrainedModel, TrainingStatus
from tests.system.helpers import FILE_BYTES, make_trained_line


async def test_list_catalog_shows_one_row_per_dataset_with_used_and_best_versions(db_session):
    # 준비: #1 파일 지움 · #2 가장 좋음 · #3 쓰는 판
    dataset = await make_trained_line(
        db_session,
        "고객 문의",
        [(1, 0.90, False, False), (2, 0.95, False, True), (3, 0.93, True, True)],
    )

    # 실행
    catalog = await model_catalog.list_catalog(db_session, settings=get_settings())

    # 확인
    trained = [entry for entry in catalog.entries if entry.source == model_catalog.SOURCE_TRAINED]
    assert len(trained) == 1
    entry = trained[0]
    assert entry.key == f"trained:{dataset.id}"
    assert (entry.versions, entry.used_number, entry.used_score, entry.best_number) == (
        3,
        3,
        0.93,
        2,
    )
    assert entry.size_bytes == 2 * FILE_BYTES
    assert [use.role for use in entry.uses] == ["쓰는 모델"]
    builtin = {
        entry.key: entry
        for entry in catalog.entries
        if entry.source == model_catalog.SOURCE_BUILTIN
    }
    assert builtin["builtin:bge-m3"].state == model_catalog.STATE_MISSING
    assert builtin["builtin:bge-m3"].size_bytes == 0
    assert [use.role for use in builtin["builtin:bge-m3"].uses] == ["임베딩 연결", "학습 베이스"]
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_cleanup_plan_keeps_used_and_best_versions_and_finds_leftovers(db_session):
    # 준비: #1 쓰지 않는 판(파일 있음) · #2 가장 좋음 · #3 쓰는 판 · #4 파일을 지운 판의 폴더 · 학습 중간 폴더 · 지운 데이터셋 폴더 · .part
    settings = get_settings()
    dataset = await make_trained_line(
        db_session,
        "고객 문의",
        [
            (1, 0.90, False, True),
            (2, 0.95, False, True),
            (3, 0.93, True, True),
            (4, 0.91, False, False),
        ],
    )
    training.model_folder(settings, dataset_id=dataset.id, number=4).mkdir(parents=True)
    (training.model_folder(settings, dataset_id=dataset.id, number=1).parent / "search").mkdir()
    orphan = training.model_folder(settings, dataset_id=dataset.id + 1_000, number=1)
    orphan.mkdir(parents=True)
    stale = settings.embedded_models_path / "bge-m3" / "model.safetensors.part"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(b"0" * FILE_BYTES)
    old = time.time() - model_catalog.PART_STALE_S - 60
    os.utime(stale, (old, old))
    fresh = settings.embedded_models_path / "laya" / "model.part"
    fresh.parent.mkdir(parents=True, exist_ok=True)
    fresh.write_bytes(b"0")

    # 실행
    plan = await model_catalog.cleanup_plan(db_session, settings=settings)

    # 확인
    groups = {group.key: group for group in plan.groups}
    assert [item.name for item in groups["versions"].items] == ["고객 문의 #1"]
    assert groups["versions"].items[0].why == "#3이 쓰임"
    assert sorted(item.why for item in groups["folders"].items) == [
        "지운 데이터셋",
        "파일을 지운 판",
        "학습 중간 폴더",
    ]
    assert [item.key for item in groups["parts"].items] == [
        f"part:{stale.relative_to(settings.storage_path).as_posix()}"
    ]
    assert ("고객 문의 #3", "쓰는 판") in plan.protected
    assert ("고객 문의 #2", "가장 좋은 판") in plan.protected
    training.remove_dataset_models(settings, dataset_id=dataset.id)
    training.remove_dataset_models(settings, dataset_id=dataset.id + 1_000)
    stale.unlink()
    fresh.unlink()


async def test_cleanup_plan_skips_a_dataset_while_it_trains(db_session):
    # 준비: 쓰지 않는 판이 있지만 새 판을 학습하는 중
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    db_session.add(
        TrainedModel(
            dataset_id=dataset.id,
            module="classification",
            number=3,
            status=TrainingStatus.RUNNING,
            base_model="BAAI/bge-m3",
            device="cpu",
        )
    )
    await db_session.commit()
    training.model_folder(settings, dataset_id=dataset.id, number=3).mkdir(parents=True)

    # 실행
    plan = await model_catalog.cleanup_plan(db_session, settings=settings)

    # 확인
    assert plan.items == []
    assert ("고객 문의 #1", "학습 중") in plan.protected
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_clean_removes_files_keeps_records_and_skips_protected_keys(db_session):
    # 준비
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    models = {
        model.number: model
        for model in await training.list_models(db_session, dataset_id=dataset.id)
    }

    # 실행: 쓰지 않는 #1과 쓰는 #2를 함께 고름
    result = await model_catalog.clean(
        db_session,
        settings=settings,
        keys=[f"version:{models[1].id}", f"version:{models[2].id}", "part:없음"],
    )

    # 확인
    assert (result.removed, result.freed_bytes, result.skipped) == (1, FILE_BYTES, 2)
    await db_session.refresh(models[1])
    await db_session.refresh(models[2])
    assert models[1].folder is None
    assert models[2].folder is not None
    assert not training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    assert (settings.storage_path / models[2].folder / "model.safetensors").is_file()
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_cleanup_plan_skips_folders_of_a_dataset_with_a_waiting_or_running_job(db_session):
    # 준비: 판 기록이 생기기 전(메모리 확인 · 설정 찾기)의 학습 작업 폴더
    settings = get_settings()
    dataset = await make_trained_line(db_session, "고객 문의", [])
    work = training.model_folder(settings, dataset_id=dataset.id, number=1).parent / "probe"
    work.mkdir(parents=True)
    await jobs.enqueue_job(
        db_session, module="classification", kind="train", params={}, dataset_id=dataset.id
    )
    await db_session.commit()

    # 실행
    plan = await model_catalog.cleanup_plan(db_session, settings=settings)

    # 확인
    assert plan.items == []
    training.remove_dataset_models(settings, dataset_id=dataset.id)
