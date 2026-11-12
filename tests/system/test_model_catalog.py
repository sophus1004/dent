"""모델 목록 테스트: 학습한 모델 줄(쓰는 판 · 가장 좋은 판 · 크기), 시스템 모델은 목록에 없음, 정리 계획(지우지 않는 것 · 남은 폴더 ·
받다 멈춘 파일), 정리(파일만 지우고 기록은 남김 · 그사이 바뀐 것은 건너뜀),
하나씩 바꾸기 · 지우기(쓰는 모델로 · 판 파일(기록은 남음) · 받아 둔 시스템 모델 · 토크나이저 · 막는 까닭),
모델째 지우기(모든 판의 파일만 · 기록까지, 학습 중 · 로드됨 · 다른 데이터셋의 자식 판은 막음),
그래프(베이스 모델 · 부모 · 가장 좋은 판 · 학습 중인 데이터셋 · 끝 판만 기록 지우기)."""

import json
import os
import time

import pytest
from sqlalchemy import select

from dent.system import jobs, model_catalog, tokenizers, training
from dent.system.config import get_settings
from dent.system.exceptions import ConflictError, NotFoundError
from dent.system.models import (
    Dataset,
    HelperRun,
    HelperRunKind,
    HelperRunStatus,
    LoadedModel,
    TrainedModel,
    TrainingStatus,
)
from tests.system.helpers import FILE_BYTES, link_parent, make_trained_line, place_default_base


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
    # 시스템 모델은 설정 › 시스템 모델에서 보므로 목록에 없다
    assert {entry.source for entry in catalog.entries} <= {"trained", "base", "tokenizer"}
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_cleanup_plan_keeps_used_and_top_versions_and_finds_leftovers(db_session):
    # 준비: 판 파일은 2개까지 남김 · #1 남길 수 밖(파일 있음) · #2 가장 좋음 · #3 쓰는 판 · #4 파일을 지운 판의 폴더 ·
    # 학습 중간 폴더 · 지운 데이터셋 폴더 · .part
    settings = get_settings()
    await training.set_keep_files(db_session, count=2)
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
    assert groups["versions"].items[0].why == "남길 판 2개 밖"
    assert sorted(item.why for item in groups["folders"].items) == [
        "지운 데이터셋",
        "파일을 지운 판",
        "학습 중간 폴더",
    ]
    assert [item.key for item in groups["parts"].items] == [
        f"part:{stale.relative_to(settings.storage_path).as_posix()}"
    ]
    assert ("고객 문의 #3", "쓰는 판") in plan.protected
    assert ("고객 문의 #2", "남길 판 2/2") in plan.protected
    training.remove_dataset_models(settings, dataset_id=dataset.id)
    training.remove_dataset_models(settings, dataset_id=dataset.id + 1_000)
    stale.unlink()
    fresh.unlink()


async def test_cleanup_plan_skips_a_dataset_while_it_trains(db_session):
    # 준비: 남길 수(1)를 넘은 판이 있지만 새 판을 학습하는 중
    settings = get_settings()
    await training.set_keep_files(db_session, count=1)
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    db_session.add(
        TrainedModel(
            dataset_id=dataset.id,
            module="classification",
            number=3,
            status=TrainingStatus.RUNNING,
            base_model=training.BASE_MODEL_NAME,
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
    # 준비: 판 파일은 쓰는 판 하나만 남김
    settings = get_settings()
    await training.set_keep_files(db_session, count=1)
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    models = {
        model.number: model
        for model in await training.list_models(db_session, dataset_id=dataset.id)
    }

    # 실행: 남길 수 밖의 #1과 쓰는 #2를 함께 고름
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
            base_model=training.BASE_MODEL_NAME,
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


async def test_delete_model_files_removes_every_version_file_and_keeps_records(db_session):
    # 준비: 쓰는 판 · 가장 좋은 판까지 파일이 있는 모델
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.95, False, True), (2, 0.90, True, True)]
    )

    # 실행
    freed = await model_catalog.delete_model_files(
        db_session, settings=settings, dataset_id=dataset.id
    )

    # 확인: 파일은 모두 지우고 판 기록 · 점수 · 쓰는 판은 남는다
    assert freed == 2 * FILE_BYTES
    assert not (settings.embedded_models_path / "trained" / str(dataset.id)).exists()
    models = list(
        await db_session.scalars(
            select(TrainedModel)
            .where(TrainedModel.dataset_id == dataset.id)
            .order_by(TrainedModel.number)
            .execution_options(populate_existing=True)
        )
    )
    assert [(m.number, m.folder, m.score, m.is_used) for m in models] == [
        (1, None, 0.95, False),
        (2, None, 0.90, True),
    ]


async def test_delete_model_removes_every_record_and_keeps_the_numbering(db_session):
    # 준비: #1에서 이어 학습한 #2(같은 데이터셋 안의 자식은 함께 지운다)
    settings = get_settings()
    dataset = await make_trained_line(
        db_session, "고객 문의", [(1, 0.90, False, True), (2, 0.95, True, True)]
    )
    await link_parent(db_session, child=(dataset.id, 2), parent=(dataset.id, 1))

    # 실행
    freed = await model_catalog.delete_model(db_session, settings=settings, dataset_id=dataset.id)

    # 확인: 판 기록 · 파일이 없고, 다음 판 번호는 #3부터
    assert freed == 2 * FILE_BYTES
    left = await db_session.scalars(
        select(TrainedModel).where(TrainedModel.dataset_id == dataset.id)
    )
    assert list(left) == []
    assert not (settings.embedded_models_path / "trained" / str(dataset.id)).exists()
    assert await training.next_number(db_session, dataset_id=dataset.id) == 3
    catalog = await model_catalog.list_catalog(db_session, settings=settings)
    assert f"trained:{dataset.id}" not in {entry.key for entry in catalog.entries}


async def test_delete_model_raises_conflict_while_training_or_loaded(db_session):
    # 준비: 로드된 판이 있는 모델 · 학습이 도는 모델
    settings = get_settings()
    loaded = await make_trained_line(db_session, "로드됨", [(1, 0.90, True, True)])
    model = await _only_version(db_session, loaded.id)
    db_session.add(LoadedModel(trained_model_id=model.id, device="cpu", port=18_011))
    busy = await make_trained_line(db_session, "학습 중", [(1, 0.90, True, True)])
    db_session.add(
        HelperRun(
            module="classification",
            dataset_id=busy.id,
            status=HelperRunStatus.RUNNING,
            kind=HelperRunKind.TRAINING,
        )
    )
    await db_session.commit()

    # 실행 · 확인
    for dataset in (loaded, busy):
        with pytest.raises(ConflictError):
            await model_catalog.delete_model_files(
                db_session, settings=settings, dataset_id=dataset.id
            )
        with pytest.raises(ConflictError):
            await model_catalog.delete_model(db_session, settings=settings, dataset_id=dataset.id)
        assert training.model_folder(settings, dataset_id=dataset.id, number=1).exists()
        training.remove_dataset_models(settings, dataset_id=dataset.id)


async def test_delete_model_raises_conflict_when_another_dataset_continues_from_it(db_session):
    # 준비: 다른 데이터셋의 판이 이 모델의 #1에서 이어 학습했다
    settings = get_settings()
    parent = await make_trained_line(db_session, "고객 문의", [(1, 0.90, True, True)])
    child = await make_trained_line(db_session, "상담 문의", [(1, 0.93, True, True)])
    await link_parent(db_session, child=(child.id, 1), parent=(parent.id, 1))

    # 실행 · 확인: 기록은 막고, 파일만 지우기는 된다
    with pytest.raises(ConflictError):
        await model_catalog.delete_model(db_session, settings=settings, dataset_id=parent.id)
    freed = await model_catalog.delete_model_files(
        db_session, settings=settings, dataset_id=parent.id
    )
    assert freed == FILE_BYTES
    training.remove_dataset_models(settings, dataset_id=child.id)


async def test_delete_model_raises_not_found_without_versions(db_session):
    # 준비: 학습한 판이 없는 데이터셋
    dataset = Dataset(module="classification", name="판 없음")
    db_session.add(dataset)
    await db_session.commit()

    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_model(db_session, settings=get_settings(), dataset_id=dataset.id)


async def test_delete_version_files_raises_not_found_when_the_number_is_missing(db_session):
    # 준비
    dataset = await make_trained_line(db_session, "고객 문의", [(1, 0.90, True, True)])

    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_version_files(
            db_session, settings=get_settings(), dataset_id=dataset.id, number=9
        )
    training.remove_dataset_models(get_settings(), dataset_id=dataset.id)


async def test_delete_builtin_removes_downloaded_files(db_session):
    # 준비: 받아 둔 bge-m3
    settings = get_settings()
    folder = settings.embedded_models_path / "bge-m3"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.safetensors").write_bytes(b"0" * FILE_BYTES)

    # 실행
    freed = await model_catalog.delete_builtin(db_session, settings=settings, key="bge-m3")

    # 확인
    assert freed == FILE_BYTES
    assert not folder.exists()


async def test_delete_builtin_raises_conflict_when_loaded(db_session, choose_embedded_models):
    # 준비
    choose_embedded_models(embedding="bge-m3")

    # 실행 · 확인
    with pytest.raises(ConflictError):
        await model_catalog.delete_builtin(db_session, settings=get_settings(), key="bge-m3")


async def test_delete_builtin_raises_not_found_for_an_unknown_model(db_session):
    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_builtin(db_session, settings=get_settings(), key="없음")


async def _only_version(db_session, dataset_id: int) -> TrainedModel:
    return (
        await db_session.scalars(select(TrainedModel).where(TrainedModel.dataset_id == dataset_id))
    ).one()


async def test_list_catalog_shows_downloaded_base_model_without_system_models(
    db_session, monkeypatch, tmp_path
):
    # 준비: 학습 베이스 bge-m3만 받아 두었다(시스템 모델 bge-m3는 받지 않음)
    folder = place_default_base(monkeypatch, tmp_path / "base")
    (folder / "model.safetensors").write_bytes(b"0" * FILE_BYTES)

    # 실행
    catalog = await model_catalog.list_catalog(db_session, settings=get_settings())

    # 확인: 베이스 모델은 따로 된 줄이다
    by_key = {entry.key: entry for entry in catalog.entries}
    base = by_key[f"base:{training.BASE_MODEL_NAME}"]
    assert (base.source, base.state, base.file_count) == ("base", "ready", 1)
    assert [use.role for use in base.uses] == ["학습 베이스"]
    assert base.size_bytes > FILE_BYTES
    assert not any(key.startswith("builtin:") for key in by_key)


async def test_delete_base_removes_files_but_raises_conflict_while_training(
    db_session, monkeypatch, tmp_path
):
    # 준비: 받아 둔 베이스 모델 · 학습이 도는 데이터셋
    folder = place_default_base(monkeypatch, tmp_path / "base")
    (folder / "model.safetensors").write_bytes(b"0" * FILE_BYTES)
    dataset = await make_trained_line(db_session, "학습 중", [(1, 0.9, True, False)])
    model = await _only_version(db_session, dataset.id)
    model.status = TrainingStatus.RUNNING
    await db_session.commit()

    # 실행: 학습이 도는 동안 → 학습이 끝난 뒤
    with pytest.raises(ConflictError):
        await model_catalog.delete_base(
            db_session, settings=get_settings(), name=training.BASE_MODEL_NAME
        )
    model.status = TrainingStatus.DONE
    await db_session.commit()
    freed = await model_catalog.delete_base(
        db_session, settings=get_settings(), name=training.BASE_MODEL_NAME
    )

    # 확인
    assert freed > FILE_BYTES
    assert not folder.exists()


async def test_delete_base_raises_not_found_before_download(db_session):
    # 실행 · 확인
    with pytest.raises(NotFoundError):
        await model_catalog.delete_base(
            db_session, settings=get_settings(), name=training.BASE_MODEL_NAME
        )


async def test_delete_system_bge_m3_is_allowed_while_training(db_session):
    # 준비: 시스템 모델 bge-m3 파일 · 학습이 도는 데이터셋(학습은 베이스 모델 폴더를 쓴다)
    settings = get_settings()
    folder = settings.embedded_models_path / "bge-m3"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "model.safetensors").write_bytes(b"0" * FILE_BYTES)
    dataset = await make_trained_line(db_session, "학습 중", [(1, 0.9, True, False)])
    model = await _only_version(db_session, dataset.id)
    model.status = TrainingStatus.RUNNING
    await db_session.commit()

    # 실행
    freed = await model_catalog.delete_builtin(db_session, settings=settings, key="bge-m3")

    # 확인
    assert freed == FILE_BYTES
    assert not folder.exists()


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


async def test_read_graph_marks_best_versions_parents_and_busy_datasets(db_session):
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
    graph = await model_catalog.read_graph(db_session, settings=settings)

    # 확인
    assert [(root.name, root.source) for root in graph.roots] == [
        (training.BASE_MODEL_NAME, "default")
    ]
    by_key = {(v.dataset_name, v.model.number): v for v in graph.versions}
    assert by_key[("고객 문의", 2)].is_best
    assert by_key[("고객 문의", 2)].size_bytes == 0
    assert by_key[("상담 문의", 1)].model.parent_id == by_key[("고객 문의", 2)].model.id
    assert graph.busy_dataset_ids == [consult.id]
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
