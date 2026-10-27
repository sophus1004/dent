"""학습 베이스 모델 테스트: 목록(내장 bge-m3 + 받은 모델), 저장소 살피기(판 · 모양 · 받을 파일, 인코더만),
받기(커밋 고정 · 해시 확인 · dent.json), 받기 작업, API(목록 · 살피기 · 받기 409), vocab.txt 토크나이저로 세기.

허깅페이스는 httpx.MockTransport로 바꿔 잰다(인터넷 없이).
"""

import hashlib
import json
import shutil

import httpx
import pytest
from fastapi import status

from dent.system import base_models, jobs, tokenizers
from dent.system.config import get_settings
from dent.system.exceptions import ExternalServiceError, InvalidInputError, NotFoundError
from dent.system.models import Job, JobStatus

NAME = "owner/tiny-bert"
REVISION = "a" * 40
WEIGHTS = b"weights" * 100
VOCAB = "[PAD]\n[UNK]\n[CLS]\n[SEP]\n안녕\n##하세요\n세계\n"
CONFIG = {
    "model_type": "bert",
    "num_hidden_layers": 2,
    "hidden_size": 64,
    "max_position_embeddings": 300,
}
TOKENIZER_CONFIG = {"do_lower_case": False}


def _blob(content: bytes) -> str:
    return hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()


def _files(config: dict | None = None, weights: bytes = WEIGHTS) -> dict[str, bytes]:
    return {
        "config.json": json.dumps(config or CONFIG).encode(),
        "model.safetensors": weights,
        "vocab.txt": VOCAB.encode(),
        "tokenizer_config.json": json.dumps(TOKENIZER_CONFIG).encode(),
        "README.md": b"# tiny",
    }


def _hub(files: dict[str, bytes], *, sha_of_weights: bytes | None = None) -> httpx.MockTransport:
    """가짜 허깅페이스: 저장소 정보(?blobs=true)와 파일. 가중치는 LFS(sha256), 나머지는 git blob."""

    def sibling(path: str, content: bytes) -> dict:
        if path.endswith(".safetensors"):
            digest = hashlib.sha256(sha_of_weights if sha_of_weights is not None else content)
            return {
                "rfilename": path,
                "size": len(content),
                "lfs": {"sha256": digest.hexdigest(), "size": len(content)},
            }
        return {"rfilename": path, "size": len(content), "blobId": _blob(content)}

    def reply(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == f"/api/models/{NAME}/revision/main":
            return httpx.Response(
                200, json={"sha": REVISION, "siblings": [sibling(p, c) for p, c in files.items()]}
            )
        prefix = f"/{NAME}/resolve/{REVISION}/"
        if path.startswith(prefix) and path[len(prefix) :] in files:
            return httpx.Response(200, content=files[path[len(prefix) :]])
        return httpx.Response(404)

    return httpx.MockTransport(reply)


@pytest.fixture(autouse=True)
def _clean_base_folder():
    yield
    shutil.rmtree(
        get_settings().embedded_models_path / base_models.BASE_DIR_NAME, ignore_errors=True
    )


async def test_inspect_repo_returns_revision_shape_and_files_to_download():
    # 실행
    plan = await base_models.inspect_repo(NAME, transport=_hub(_files()))

    # 확인: 설정 · 가중치 · 토크나이저만(README는 받지 않는다), BERT는 위치 임베딩 그대로가 한도
    assert plan.revision == REVISION
    assert (plan.model_type, plan.layers, plan.hidden, plan.max_tokens) == ("bert", 2, 64, 300)
    assert [item.path for item in plan.files] == [
        "config.json",
        "model.safetensors",
        "vocab.txt",
        "tokenizer_config.json",
    ]


async def test_inspect_repo_rejects_a_decoder_and_reports_a_missing_repo():
    # 준비
    decoder = _files(config={**CONFIG, "model_type": "llama"})

    # 실행 · 확인
    with pytest.raises(InvalidInputError, match="인코더 모델"):
        await base_models.inspect_repo(NAME, transport=_hub(decoder))
    with pytest.raises(NotFoundError):
        await base_models.inspect_repo("owner/missing", transport=_hub(_files()))


async def test_download_writes_files_and_manifest_then_lists_the_model():
    # 준비
    transport = _hub(_files())
    plan = await base_models.inspect_repo(NAME, transport=transport)
    seen: list[int] = []

    async def progress(done: int) -> None:
        seen.append(done)

    # 실행
    model = await base_models.download(
        get_settings(), plan, on_progress=progress, transport=transport
    )

    # 확인: 내장 bge-m3가 먼저, 받은 모델은 판 · 모양과 함께 목록에 있다
    assert (model.name, model.revision, model.max_tokens, model.weight_bytes) == (
        NAME,
        REVISION,
        300,
        len(WEIGHTS),
    )
    assert (model.folder / "vocab.txt").read_text(encoding="utf-8") == VOCAB
    assert seen[-1] == plan.total_bytes
    names = [item.name for item in base_models.list_base_models(get_settings())]
    assert names == ["BAAI/bge-m3", NAME]


async def test_download_rejects_a_file_whose_hash_differs():
    # 준비: 저장소 정보의 sha256과 다른 가중치
    transport = _hub(_files(), sha_of_weights=b"other")
    plan = await base_models.inspect_repo(NAME, transport=transport)

    async def progress(_done: int) -> None:
        return None

    # 실행 · 확인: 받은 것으로 치지 않고 .part도 남기지 않는다
    with pytest.raises(ExternalServiceError, match="model.safetensors"):
        await base_models.download(get_settings(), plan, on_progress=progress, transport=transport)
    folder = base_models.base_folder(get_settings(), NAME)
    assert not (folder / base_models.MANIFEST_NAME).exists()
    assert list(folder.glob("*.part")) == []
    assert [item.name for item in base_models.list_base_models(get_settings())] == ["BAAI/bge-m3"]


async def test_download_job_finishes_with_the_name_and_bytes(db_session):
    # 준비
    job = await base_models.start_download(db_session, settings=get_settings(), name=NAME)

    # 실행
    await base_models.run_download_job(job, transport=_hub(_files()))

    # 확인
    finished = await jobs.get_job(db_session, job_id=job.id)
    await db_session.refresh(finished)
    assert finished.status == JobStatus.DONE
    assert finished.result["name"] == NAME
    assert (finished.module, finished.dataset_id) == (jobs.SYSTEM_MODULE, None)


async def test_download_job_fails_with_the_reason_when_the_repo_is_missing(db_session):
    # 준비
    job = await base_models.start_download(
        db_session, settings=get_settings(), name="owner/missing"
    )

    # 실행
    await base_models.run_download_job(job, transport=_hub(_files()))

    # 확인
    failed = await db_session.get(Job, job.id)
    await db_session.refresh(failed)
    assert failed.status == JobStatus.FAILED
    assert failed.error == base_models.HUB_NOT_FOUND_MESSAGE


async def test_base_models_api_lists_builtin_and_returns_409_when_downloading_twice(
    client, db_session
):
    # 실행
    listed = await client.get("/api/v1/base-models")
    first = await client.post("/api/v1/base-models", json={"name": NAME})
    second = await client.post("/api/v1/base-models", json={"name": NAME})

    # 확인
    assert listed.status_code == status.HTTP_200_OK
    assert listed.json()[0]["name"] == "BAAI/bge-m3"
    assert listed.json()[0]["source"] == "builtin"
    assert first.status_code == status.HTTP_202_ACCEPTED
    assert second.status_code == status.HTTP_409_CONFLICT
    assert second.json() == {"detail": base_models.DOWNLOADING_MESSAGE}


def test_count_folder_texts_uses_vocab_txt_when_there_is_no_tokenizer_json(tmp_path):
    # 준비: BERT WordPiece 낱말 목록과 대소문자를 지키는 설정
    (tmp_path / "vocab.txt").write_text(VOCAB, encoding="utf-8")
    (tmp_path / "tokenizer_config.json").write_text(json.dumps(TOKENIZER_CONFIG), encoding="utf-8")

    # 실행
    counts = tokenizers.count_folder_texts(tmp_path, ["안녕하세요 세계"])

    # 확인: [CLS] 안녕 ##하세요 세계 [SEP]
    assert counts == [5]
    assert tokenizers.count_folder_texts(tmp_path / "missing", ["안녕"]) is None
