"""학습 베이스 모델(모든 모듈): 판을 학습할 때 처음 가중치를 가져오는 모델.

내장 bge-m3(실행할 때 받은 임베딩 모델 파일)와, 사람이 허깅페이스 저장소 이름을 적어 받은 모델이 있다.
받은 모델은 storage/models/base/<소유자--이름>/에 파일 그대로 두고(허깅페이스 캐시를 쓰지 않는다), 받은 판(커밋) ·
층 수 · 숨은 크기 · 받는 가장 긴 입력 · 파일마다 크기를 dent.json에 적는다. dent.json이 있어야 받은 것으로 친다.

받기는 커밋을 고정하고 파일마다 고유한 .part에 받아, 해시가 맞으면 옮긴다(큰 파일은 LFS sha256, 작은 파일은 git blob sha1).
수 GB라 요청 하나로 끝나지 않아 작업 실행기의 작업("system", "base_download")으로 받는다. 비공개 · 동의가 필요한
모델은 .env의 HF_TOKEN을 쓴다. 문장 분류를 학습할 수 있는 인코더 모델만 받는다(config.json의 model_type).
"""

import hashlib
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from dent.system import embedded_models, jobs
from dent.system import tokenizers as tokenizers_service
from dent.system import training as training_service
from dent.system.config import Settings, get_settings
from dent.system.db import get_sessionmaker
from dent.system.exceptions import (
    AppError,
    ConflictError,
    ExternalServiceError,
    InvalidInputError,
    NotFoundError,
)
from dent.system.models import Job, JobStatus

logger = logging.getLogger("dent.base_models")

# 받은 베이스 모델을 두는 폴더(storage/models/base/<소유자--이름>)와 받은 것을 적는 파일
BASE_DIR_NAME = "base"
MANIFEST_NAME = "dent.json"

# 출처: 내장 임베딩 모델 · 허깅페이스에서 받음
SOURCE_BUILTIN = "builtin"
SOURCE_HUB = "hub"

# 받기 작업의 종류(시스템 작업, 데이터셋 없음)
DOWNLOAD_JOB_KIND = "base_download"

# 허깅페이스 주소: 저장소 정보(파일마다 크기 · 해시) · 파일
HUB_URL = embedded_models.HUGGINGFACE_URL
INFO_PATH = "/api/models/{name}/revision/{revision}"
RESOLVE_PATH = "/{name}/resolve/{revision}/{file}"
REQUEST_TIMEOUT_S = 60.0

# 받을 파일: 설정 · 가중치(한 파일 또는 나눈 파일) · 토크나이저
CONFIG_FILE = "config.json"
WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")
WEIGHT_INDEX_FILES = ("model.safetensors.index.json", "pytorch_model.bin.index.json")
TOKENIZER_FILES = (
    "tokenizer.json",
    "vocab.txt",
    "sentencepiece.bpe.model",
    "spiece.model",
    "vocab.json",
    "merges.txt",
    "tokenizer_config.json",
    "special_tokens_map.json",
)
# 이 가운데 하나는 있어야 글을 토큰으로 바꿀 수 있다
TOKENIZER_CORE_FILES = TOKENIZER_FILES[:5]

# 문장 분류(AutoModelForSequenceClassification)로 학습할 수 있는 인코더 모델 종류
ENCODER_TYPES = (
    "bert",
    "roberta",
    "xlm-roberta",
    "camembert",
    "electra",
    "deberta",
    "deberta-v2",
    "distilbert",
    "mpnet",
)
# 위치 번호가 패딩 번호 뒤에서 시작해 받는 길이가 위치 임베딩보다 2 짧은 종류
POSITION_OFFSET_TYPES = ("roberta", "xlm-roberta", "camembert")
POSITION_OFFSET = 2

# 내장 bge-m3의 모양(파일이 없을 때): XLM-R large, 위치 임베딩 8194
BUILTIN_SHAPE = ("xlm-roberta", 24, 1024, 8192)

# 받는 동안 진행률을 적는 간격(초)과 읽는 조각(바이트)
PROGRESS_INTERVAL_S = 2.0
CHUNK_BYTES = 1024 * 1024

# 나눈 가중치 파일의 상한(수십 GB 모델을 막는다)
MAX_TOTAL_BYTES = 20 * 1024**3

NOT_FOUND_MESSAGE = "베이스 모델을 찾을 수 없습니다."
HUB_NOT_FOUND_MESSAGE = (
    "허깅페이스에서 모델을 찾을 수 없습니다(이름 · 공개 여부 · HF_TOKEN을 보세요)."
)
NOT_ENCODER_MESSAGE = "문장 분류를 학습할 수 없는 모델입니다({model_type}). 인코더 모델(BERT · RoBERTa · ELECTRA …)만 받습니다."
NO_WEIGHTS_MESSAGE = "가중치 파일(model.safetensors · pytorch_model.bin)이 없는 저장소입니다."
NO_TOKENIZER_MESSAGE = (
    "토크나이저 파일(tokenizer.json · vocab.txt · sentencepiece …)이 없는 저장소입니다."
)
TOO_LARGE_MESSAGE = "모델 파일이 너무 큽니다({size}). 20GB 이하만 받습니다."
ALREADY_MESSAGE = "이미 받은 베이스 모델입니다."
DOWNLOADING_MESSAGE = "이 모델을 받는 중입니다."
HASH_MISMATCH_MESSAGE = "받은 파일이 허깅페이스의 파일과 다릅니다({file}). 다시 받아 주세요."
DOWNLOAD_FAILED_MESSAGE = "허깅페이스에서 받지 못했습니다({reason})."


@dataclass(frozen=True)
class BaseModel:
    """학습 베이스 모델 하나."""

    # 이름(허깅페이스 저장소, 예: BAAI/bge-m3)
    name: str
    # 출처: builtin · hub
    source: str
    # 파일 폴더. 내장 모델을 받지 않았으면 None
    folder: Path | None
    # 받은 판(커밋)
    revision: str
    # 가중치 파일 크기 합(바이트)
    weight_bytes: int
    # 모델 종류(config.json의 model_type) · 층 수 · 숨은 크기 · 받는 가장 긴 입력(토큰, 시작 · 끝 포함)
    model_type: str
    layers: int
    hidden: int
    max_tokens: int

    @property
    def ready(self) -> bool:
        return self.folder is not None


@dataclass(frozen=True)
class RepoFile:
    """받을 파일 하나: 저장소 안 경로 · 크기 · 해시(LFS면 sha256, 아니면 git blob sha1)."""

    path: str
    size: int
    sha256: str | None
    blob: str | None


@dataclass(frozen=True)
class RepoPlan:
    """받기 전에 본 저장소: 판 · 모양 · 받을 파일."""

    name: str
    revision: str
    model_type: str
    layers: int
    hidden: int
    max_tokens: int
    files: list[RepoFile]

    @property
    def total_bytes(self) -> int:
        return sum(item.size for item in self.files)


# ---------- 목록 ----------


def base_folder(settings: Settings, name: str) -> Path:
    """받은 베이스 모델의 폴더(storage/models/base/소유자--이름)."""
    return settings.embedded_models_path / BASE_DIR_NAME / name.replace("/", "--")


def shape_of(config: dict[str, Any]) -> tuple[str, int, int, int]:
    """config.json → (모델 종류, 층 수, 숨은 크기, 받는 가장 긴 입력)."""
    model_type = str(config.get("model_type", ""))
    layers = int(config.get("num_hidden_layers") or config.get("n_layers") or 0)
    hidden = int(config.get("hidden_size") or config.get("dim") or 0)
    positions = int(config.get("max_position_embeddings") or 0)
    offset = POSITION_OFFSET if model_type in POSITION_OFFSET_TYPES else 0
    return model_type, layers, hidden, max(positions - offset, 0)


def list_base_models(settings: Settings) -> list[BaseModel]:
    """학습 베이스 모델들: 내장 bge-m3가 먼저, 받은 모델은 이름 순."""
    models = [_builtin(settings)]
    root = settings.embedded_models_path / BASE_DIR_NAME
    if root.is_dir():
        for folder in sorted(root.iterdir()):
            model = _from_manifest(folder)
            if model is not None:
                models.append(model)
    return models


def get_base_model(settings: Settings, name: str | None) -> BaseModel:
    """이름의 베이스 모델(없으면 내장 bge-m3). 모르는 이름이면 NotFoundError."""
    wanted = name or training_service.BASE_MODEL_NAME
    for model in list_base_models(settings):
        if model.name == wanted:
            return model
    raise NotFoundError(NOT_FOUND_MESSAGE)


def _builtin(settings: Settings) -> BaseModel:
    catalog = embedded_models.CATALOG[training_service.BASE_MODEL_KEY]
    folder = training_service.base_model_folder(settings)
    shape = BUILTIN_SHAPE
    config_path = folder / CONFIG_FILE if folder else None
    if config_path is not None and config_path.is_file():
        shape = shape_of(json.loads(config_path.read_text(encoding="utf-8")))
    model_type, layers, hidden, max_tokens = shape
    return BaseModel(
        name=training_service.BASE_MODEL_NAME,
        source=SOURCE_BUILTIN,
        folder=folder,
        revision=catalog.revision,
        weight_bytes=training_service.base_model_bytes(),
        model_type=model_type,
        layers=layers,
        hidden=hidden,
        max_tokens=max_tokens,
    )


def _from_manifest(folder: Path) -> BaseModel | None:
    manifest = folder / MANIFEST_NAME
    if not manifest.is_file():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return BaseModel(
            name=str(data["name"]),
            source=SOURCE_HUB,
            folder=folder,
            revision=str(data["revision"]),
            weight_bytes=int(data["weight_bytes"]),
            model_type=str(data["model_type"]),
            layers=int(data["layers"]),
            hidden=int(data["hidden"]),
            max_tokens=int(data["max_tokens"]),
        )
    except (KeyError, TypeError, ValueError):
        logger.warning("베이스 모델 기록을 읽지 못했습니다: %s", manifest)
        return None


# ---------- 저장소 살피기 ----------


def _client(transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
    headers = {}
    token = get_settings().hf_token
    if token is not None:
        headers["Authorization"] = f"Bearer {token.get_secret_value()}"
    return httpx.AsyncClient(
        base_url=HUB_URL,
        headers=headers,
        timeout=REQUEST_TIMEOUT_S,
        follow_redirects=True,
        transport=transport,
    )


async def _get_json(client: httpx.AsyncClient, path: str) -> Any:
    try:
        response = await client.get(path)
    except httpx.HTTPError as error:
        raise ExternalServiceError(
            DOWNLOAD_FAILED_MESSAGE.format(reason=type(error).__name__)
        ) from error
    if response.status_code in (401, 403, 404):
        raise NotFoundError(HUB_NOT_FOUND_MESSAGE)
    if response.status_code >= 400:
        raise ExternalServiceError(
            DOWNLOAD_FAILED_MESSAGE.format(reason=f"HTTP {response.status_code}")
        )
    return response.json()


async def inspect_repo(name: str, *, transport: httpx.AsyncBaseTransport | None = None) -> RepoPlan:
    """저장소의 지금 판과 받을 파일. 없으면 NotFoundError, 인코더가 아니거나 파일이 모자라면 InvalidInputError."""
    tokenizers_service.check_model_name(name)
    async with _client(transport) as client:
        info = await _get_json(client, INFO_PATH.format(name=name, revision="main") + "?blobs=true")
        revision = str(info["sha"])
        siblings = {
            item["rfilename"]: RepoFile(
                path=item["rfilename"],
                size=int(item.get("size") or (item.get("lfs") or {}).get("size") or 0),
                sha256=(item.get("lfs") or {}).get("sha256"),
                blob=None if item.get("lfs") else item.get("blobId"),
            )
            for item in info.get("siblings", [])
        }
        if CONFIG_FILE not in siblings:
            raise InvalidInputError(NOT_ENCODER_MESSAGE.format(model_type="config.json 없음"))
        config = await _get_json(
            client, RESOLVE_PATH.format(name=name, revision=revision, file=CONFIG_FILE)
        )
        model_type, layers, hidden, max_tokens = shape_of(config)
        if model_type not in ENCODER_TYPES:
            raise InvalidInputError(NOT_ENCODER_MESSAGE.format(model_type=model_type or "모름"))
        weights = await _weight_files(client, name=name, revision=revision, siblings=siblings)
    if not any(file in siblings for file in TOKENIZER_CORE_FILES):
        raise InvalidInputError(NO_TOKENIZER_MESSAGE)
    tokenizer = [siblings[file] for file in TOKENIZER_FILES if file in siblings]
    plan = RepoPlan(
        name=name,
        revision=revision,
        model_type=model_type,
        layers=layers,
        hidden=hidden,
        max_tokens=max_tokens,
        files=[siblings[CONFIG_FILE], *weights, *tokenizer],
    )
    if plan.total_bytes > MAX_TOTAL_BYTES:
        raise InvalidInputError(
            TOO_LARGE_MESSAGE.format(size=f"{plan.total_bytes / 1024**3:.1f}GB")
        )
    return plan


async def _weight_files(
    client: httpx.AsyncClient, *, name: str, revision: str, siblings: dict[str, RepoFile]
) -> list[RepoFile]:
    """가중치 파일: safetensors 한 파일 → 나눈 safetensors → bin 한 파일 → 나눈 bin 차례로 있는 것."""
    for single, index in zip(WEIGHT_FILES, WEIGHT_INDEX_FILES, strict=True):
        if single in siblings:
            return [siblings[single]]
        if index in siblings:
            data = await _get_json(
                client, RESOLVE_PATH.format(name=name, revision=revision, file=index)
            )
            shards = sorted(set(data.get("weight_map", {}).values()))
            if shards and all(shard in siblings for shard in shards):
                return [siblings[index], *(siblings[shard] for shard in shards)]
    raise InvalidInputError(NO_WEIGHTS_MESSAGE)


# ---------- 받기 ----------


ProgressHandler = Callable[[int], Awaitable[None]]


async def download(
    settings: Settings,
    plan: RepoPlan,
    *,
    on_progress: ProgressHandler,
    transport: httpx.AsyncBaseTransport | None = None,
) -> BaseModel:
    """저장소의 파일을 받아 폴더에 두고 dent.json을 적는다. 해시가 다르면 ExternalServiceError."""
    folder = base_folder(settings, plan.name)
    folder.mkdir(parents=True, exist_ok=True)
    done = 0
    async with _client(transport) as client:
        for item in plan.files:
            target = folder / item.path
            if _matches(target, item):
                done += item.size
                await on_progress(done)
                continue
            done = await _download_one(
                client, plan, item, target, done=done, on_progress=on_progress
            )
    weight_bytes = sum(
        item.size for item in plan.files if item.path.endswith((".safetensors", ".bin"))
    )
    manifest = {
        "name": plan.name,
        "revision": plan.revision,
        "weight_bytes": weight_bytes,
        "model_type": plan.model_type,
        "layers": plan.layers,
        "hidden": plan.hidden,
        "max_tokens": plan.max_tokens,
        "files": [asdict(item) for item in plan.files],
    }
    part = folder / f"{MANIFEST_NAME}.{uuid.uuid4().hex}.part"
    part.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )
    part.replace(folder / MANIFEST_NAME)
    model = _from_manifest(folder)
    assert model is not None
    return model


def _new_digest(item: RepoFile) -> Any:
    if item.sha256:
        return hashlib.sha256()
    # git blob sha1: "blob <크기>\0" 뒤에 내용
    digest = hashlib.sha1()
    digest.update(f"blob {item.size}\0".encode())
    return digest


def _expected(item: RepoFile) -> str | None:
    return item.sha256 or item.blob


def _matches(target: Path, item: RepoFile) -> bool:
    """이미 받은 파일인지(크기 · 해시가 같음)."""
    if not target.is_file() or target.stat().st_size != item.size:
        return False
    digest = _new_digest(item)
    with target.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_BYTES), b""):
            digest.update(chunk)
    return _expected(item) is None or digest.hexdigest() == _expected(item)


async def _download_one(
    client: httpx.AsyncClient,
    plan: RepoPlan,
    item: RepoFile,
    target: Path,
    *,
    done: int,
    on_progress: ProgressHandler,
) -> int:
    target.parent.mkdir(parents=True, exist_ok=True)
    # 받기 작업끼리 겹쳐도 서로 덮어쓰지 않게 고유한 이름에 받는다
    part = target.with_name(f"{target.name}.{uuid.uuid4().hex}.part")
    digest = _new_digest(item)
    written = 0
    path = RESOLVE_PATH.format(name=plan.name, revision=plan.revision, file=item.path)
    try:
        async with client.stream("GET", path) as response:
            if response.status_code >= 400:
                raise ExternalServiceError(
                    DOWNLOAD_FAILED_MESSAGE.format(reason=f"HTTP {response.status_code}")
                )
            with part.open("wb") as handle:
                async for chunk in response.aiter_bytes(CHUNK_BYTES):
                    handle.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
                    await on_progress(done + written)
    except httpx.HTTPError as error:
        part.unlink(missing_ok=True)
        raise ExternalServiceError(
            DOWNLOAD_FAILED_MESSAGE.format(reason=type(error).__name__)
        ) from error
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    is_same = written == item.size and (
        _expected(item) is None or digest.hexdigest() == _expected(item)
    )
    if not is_same:
        part.unlink(missing_ok=True)
        raise ExternalServiceError(HASH_MISMATCH_MESSAGE.format(file=item.path))
    part.replace(target)
    return done + written


# ---------- 작업 ----------


def _job_name_matches(name: str) -> Any:
    return Job.params["name"].astext == name


async def start_download(db: AsyncSession, *, settings: Settings, name: str) -> Job:
    """받기 작업을 넣는다. 이미 받았거나 받는 중이면 ConflictError. 커밋까지 한다."""
    tokenizers_service.check_model_name(name)
    if any(model.name == name for model in list_base_models(settings)):
        raise ConflictError(ALREADY_MESSAGE)
    running = await db.scalar(
        select(Job.id).where(
            Job.module == jobs.SYSTEM_MODULE,
            Job.kind == DOWNLOAD_JOB_KIND,
            Job.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]),
            _job_name_matches(name),
        )
    )
    if running is not None:
        raise ConflictError(DOWNLOADING_MESSAGE)
    job = await jobs.enqueue_job(
        db,
        module=jobs.SYSTEM_MODULE,
        kind=DOWNLOAD_JOB_KIND,
        params={"name": name},
        dedupe_key=f"{jobs.SYSTEM_MODULE}:{DOWNLOAD_JOB_KIND}:{name}",
    )
    await db.commit()
    return job


async def run_download_job(job: Job, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
    """받기 작업 하나: 저장소를 다시 살피고(판 고정) 받는다. 실패하면 같은 문장으로 작업을 실패로 끝낸다."""
    settings = get_settings()
    name = str(job.params["name"])
    try:
        plan = await inspect_repo(name, transport=transport)
        async with get_sessionmaker()() as session:
            await jobs.start_phase(
                session, job_id=job.id, phase="downloading", total=plan.total_bytes
            )
            await session.commit()
        written = {"at": 0.0}

        async def progress(done: int) -> None:
            now = time.monotonic()
            if now - written["at"] < PROGRESS_INTERVAL_S and done < plan.total_bytes:
                return
            written["at"] = now
            async with get_sessionmaker()() as session:
                await jobs.set_progress(session, job_id=job.id, done=done, total=plan.total_bytes)
                await session.commit()

        model = await download(settings, plan, on_progress=progress, transport=transport)
    except AppError as error:
        async with get_sessionmaker()() as session:
            await jobs.fail_job(session, job_id=job.id, message=str(error))
        return
    async with get_sessionmaker()() as session:
        await jobs.finish_job(
            session,
            job_id=job.id,
            result={"name": model.name, "revision": model.revision, "bytes": plan.total_bytes},
        )
        await session.commit()
