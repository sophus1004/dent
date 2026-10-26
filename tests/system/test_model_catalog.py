"""모델 목록 테스트: 학습한 모델 줄(쓰는 판 · 가장 좋은 판 · 크기), 내장 모델 상태, 정리 계획(지우지 않는 것 · 남은 폴더 ·
받다 멈춘 파일), 정리(파일만 지우고 기록은 남김 · 그사이 바뀐 것은 건너뜀),
하나씩 바꾸기 · 지우기(쓰는 모델로 · 판 파일(기록은 남음) · 받아 둔 내장 모델 · 토크나이저 · 막는 까닭),
계보(출발 모델 · 부모 · 가장 좋은 판 · 학습 중인 데이터셋 · 끝 판만 기록 지우기)."""

import json
import os
import time

import pytest

from dent.system import embedded_models, jobs, model_catalog, tokenizers, training
from dent.system.config import get_settings
from dent.system.exceptions import ConflictError, NotFoundError
from dent.system.models import (
    ConnectionRole,
    HelperRun,
    HelperRunKind,
    HelperRunStatus,
    TrainedModel,
    TrainingStatus,
)
from tests.system.helpers import FILE_BYTES, link_parent, make_trained_line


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


async def test_use_version_moves_the_used_mark(db_session):
    # 준비
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )

    # 실행
    line = await model_catalog.use_version(
        db_session, settings=get_settings(), dataset_id=dataset.id, number=1
    )

    # 확인
    assert [(version.model.number, version.model.is_used) for version in line.versions] == [
        (2, False),
        (1, True),
    ]
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_use_version_raises_conflict_when_the_version_is_not_done(db_session):
    # 준비: #2는 멈춘 판
    dataset = await make_trained_line(db_session, "고객 문의", [(1, 0.90, True, True)])
    db_session.add(
        TrainedModel(
            dataset_id=dataset.id,
            module="classification",
            number=2,
            status=TrainingStatus.STOPPED,
            base_model="BAAI/bge-m3",
            device="cpu",
        )
    )
    await db_session.commit()

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.use_version(
            db_session, settings=get_settings(), dataset_id=dataset.id, number=2
        )
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_delete_version_files_frees_bytes_and_keeps_the_record(db_session):
    # 준비
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )

    # 실행
    freed = await model_catalog.delete_version_files(
        db_session, settings=settings, dataset_id=dataset.id, number=1
    )

    # 확인
    assert freed == FILE_BYTES
    assert not training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    model = await training.get_model(db_session, dataset_id=dataset.id, number=1)
    assert (model.folder, model.score) == (None, 0.90)
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_version_files_raises_conflict_when_the_version_is_used(db_session):
    # 준비
    settings = get_settings()
    dataset = await make_trained_line(db_session, "고객 문의", [(1, 0.90, True, True)])

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.delete_version_files(
            db_session, settings=settings, dataset_id=dataset.id, number=1
        )
    assert training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_version_files_raises_conflict_while_the_dataset_trains(db_session):
    # 준비: 판 기록이 생기기 전의 학습 도우미 실행(메모리 확인 · 설정 찾기)
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    db_session.add(
        HelperRun(
            module="classification",
            dataset_id=dataset.id,
            status=HelperRunStatus.RUNNING,
            kind=HelperRunKind.TRAINING,
        )
    )
    await db_session.commit()

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.delete_version_files(
            db_session, settings=settings, dataset_id=dataset.id, number=1
        )
    assert training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_version_files_raises_not_found_when_the_number_is_missing(db_session):
    # 준비
    dataset = await make_trained_line(db_session, "고객 문의", [(1, 0.90, True, True)])

    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_version_files(
            db_session, settings=get_settings(), dataset_id=dataset.id, number=9
        )
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_delete_builtin_removes_downloaded_files_and_last_choice(db_session):
    # 준비: 받아 둔 bge-m3(지난번에 '받아 둠'을 고름)
    settings = get_settings()
    folder = settings.embedded_models_path / "bge-m3"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.safetensors").write_bytes(b"0" * FILE_BYTES)
    choice = embedded_models.ModelChoice(role=ConnectionRole.EMBEDDING, device="cpu")
    embedded_models.save_choices(settings, {ConnectionRole.EMBEDDING: choice})

    # 실행
    freed = await model_catalog.delete_builtin(db_session, settings=settings, key="bge-m3")

    # 확인: 다음에 실행할 때 묻지 않고 다시 받지 않게 '올리지 않음'
    assert freed == FILE_BYTES
    assert not folder.exists()
    assert embedded_models.load_last_choices(settings) == {ConnectionRole.EMBEDDING: None}
    (settings.embedded_models_path / embedded_models.CHOICES_NAME).unlink()


async def test_delete_builtin_raises_conflict_when_chosen_in_this_run(
    db_session, choose_embedded_models
):
    # 준비
    choose_embedded_models(embedding="bge-m3")

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.delete_builtin(db_session, settings=get_settings(), key="bge-m3")


async def test_delete_builtin_raises_not_found_for_an_unknown_model(db_session):
    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_builtin(db_session, settings=get_settings(), key="없음")


def test_delete_tokenizer_removes_files_but_keeps_a_download_in_progress():
    # 준비
    settings = get_settings()
    path = tokenizers.tokenizer_path(settings, "Qwen/Qwen3-8B")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"model": {}}), encoding="utf-8")
    partial = path.with_name(f"{path.name}.abc.part")
    partial.write_bytes(b"0")

    # 실행
    freed = model_catalog.delete_tokenizer(settings, name="Qwen--Qwen3-8B")

    # 확인
    assert freed == len(json.dumps({"model": {}}))
    assert not path.exists()
    assert partial.exists()
    partial.unlink()
    path.parent.rmdir()


@pytest.mark.parametrize("name", ["..", ".", "없음"])
def test_delete_tokenizer_raises_not_found_outside_the_tokenizer_folder(name):
    # 준비
    settings = get_settings()
    (settings.embedded_models_path / tokenizers.TOKENIZERS_DIR_NAME).mkdir(
        parents=True, exist_ok=True
    )

    # 실행 · 확인
    with pytest.raises(NotFoundError):
        model_catalog.delete_tokenizer(settings, name=name)


async def test_read_lineage_marks_best_versions_parents_and_busy_datasets(db_session):
    # 준비: 고객 #1 · #2(가장 좋음), 상담 #1은 고객 #2에서 이어 학습 · 상담은 학습 중
    settings = get_settings()
    customer = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, True, True), (2, 0.95, False, False)]
    )
    consult = await make_trained_line(db_session, "상담 문의", [(1, 0.93, True, True)])
    await link_parent(db_session, child=(consult.id, 1), parent=(customer.id, 2))
    db_session.add(
        HelperRun(
            module="classification",
            dataset_id=consult.id,
            status=HelperRunStatus.RUNNING,
            kind=HelperRunKind.TRAINING,
        )
    )
    await db_session.commit()

    # 실행
    lineage = await model_catalog.read_lineage(db_session, settings=settings)

    # 확인
    assert [(root.name, root.source) for root in lineage.roots] == [("BAAI/bge-m3", "builtin")]
    by_key = {(v.dataset_name, v.model.number): v for v in lineage.versions}
    assert by_key[("고객 문의", 2)].is_best
    assert by_key[("고객 문의", 2)].size_bytes == 0
    assert by_key[("상담 문의", 1)].model.parent_id == by_key[("고객 문의", 2)].model.id
    assert lineage.busy_dataset_ids == [consult.id]
    for dataset in (customer, consult):
        training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_version_raises_conflict_when_a_child_continues_from_it(db_session):
    # 준비: #1에서 이어 학습한 #2
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    await link_parent(db_session, child=(dataset.id, 2), parent=(dataset.id, 1))

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.delete_version(
            db_session, settings=settings, dataset_id=dataset.id, number=1
        )
    assert training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_version_removes_an_end_version_and_its_files(db_session):
    # 준비
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )

    # 실행
    freed = await model_catalog.delete_version(
        db_session, settings=settings, dataset_id=dataset.id, number=1
    )

    # 확인
    assert freed == FILE_BYTES
    assert not training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
    numbers = [
        model.number for model in await training.list_models(db_session, dataset_id=dataset.id)
    ]
    assert numbers == [2]
    training.remove_dataset_models(settings, dataset_id=dataset.id)
