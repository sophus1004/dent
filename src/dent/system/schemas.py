"""시스템 API의 입출력 모양 (Pydantic): 올린 파일, 허깅페이스 미리 보기, 데이터셋 목록, 가져오기 기록, 작업,
외부 모델 연결, 도우미 실행, 내보낸 파일.

입력은 <Name>Create·<Name>Update, 출력은 <Name>Read로 이름 짓는다. JSON 이름은 snake_case다.
입력 문자열은 앞뒤 공백을 지운 뒤 길이를 검사한다(공백만 있는 값도 걸리게).
모듈은 이 모양을 가져다 쓰거나 이어 받아도 된다(예: 분류의 가져오기 입력은 SourceCreate를 이어 받는다).
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from dent.system.connections import FactValue
from dent.system.models import (
    API_KEY_MAX_LENGTH,
    CONNECTION_NAME_MAX_LENGTH,
    DATASET_NAME_MAX_LENGTH,
    MAX_WORKERS,
    MIN_WORKERS,
    MODEL_NAME_MAX_LENGTH,
    STATUS_MAX_LENGTH,
    ConnectionRole,
    ExportStatus,
    HelperEventKind,
    HelperRunStatus,
    ImportSource,
    ImportStatus,
    LlmProvider,
)

# 설명 입력의 최대 글자 수. 기준을 몇 문단 적을 수 있을 만큼.
DESCRIPTION_MAX_LENGTH = 5_000

# 허깅페이스 저장소 이름("소유자/이름")과 구성·분할 이름의 최대 길이
HF_NAME_MAX_LENGTH = 200

# 서버 주소의 최대 길이. 긴 경로가 붙은 주소도 들어가게.
BASE_URL_MAX_LENGTH = 500

# 원본 칸 값. 파일과 허깅페이스의 값을 JSON에 담을 수 있는 모양으로 바꾼 것이다.
CellValue = str | int | float | None


# ---------- 데이터셋 ----------


class DatasetRead(BaseModel):
    """데이터셋 한 건 (모든 모듈)."""

    model_config = ConfigDict(from_attributes=True)

    # 데이터셋 번호
    id: int

    # 이 데이터셋을 가진 모듈 (예: classification)
    module: str

    # 이름
    name: str

    # 설명
    description: str

    # 만든 시각
    created_at: datetime

    # 마지막으로 바뀐 시각
    updated_at: datetime


class DatasetUpdate(BaseModel):
    """데이터셋 고치기 입력. 준 값만 바꾼다."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 새 이름. 같은 모듈의 다른 데이터셋과 겹치지 않아야 한다.
    name: str | None = Field(default=None, min_length=1, max_length=DATASET_NAME_MAX_LENGTH)

    # 새 설명
    description: str | None = Field(default=None, max_length=DESCRIPTION_MAX_LENGTH)


# ---------- 올린 파일 · 허깅페이스 미리 보기 ----------


class FilePreviewRead(BaseModel):
    """올린 파일의 미리 보기."""

    # 올린 파일 번호 (uuid4 16진수 32자)
    upload_id: str

    # 저장한 파일 이름
    file_name: str

    # 형식: csv(.tsv 포함) · xlsx · jsonl(.json 포함)
    format: Literal["csv", "xlsx", "jsonl"]

    # 파일 크기(바이트)
    size_bytes: int

    # 글자 인코딩. csv만 있다.
    encoding: Literal["utf-8", "cp949"] | None

    # 칸 구분자. csv만 있다.
    delimiter: Literal[",", "\t", ";"] | None

    # 엑셀 시트 이름들. csv면 빈 목록.
    sheets: list[str]

    # 미리 보는 시트. csv면 null.
    sheet: str | None

    # 열 이름들 (첫 줄)
    columns: list[str]

    # 앞쪽 몇 줄 {열 이름: 값}
    rows: list[dict[str, CellValue]]

    # rows 각 줄의 줄 번호. csv는 파일의 줄(칸 이름 줄이 1), 엑셀은 시트의 행 번호다.
    # 가져오기가 건너뛴 줄을 알릴 때와 같은 번호라서, 화면이 두 번호를 맞춰 보일 수 있다.
    lines: list[int]

    # 전체 데이터 줄 수 (첫 줄 제외, 빈 줄 제외)
    row_count: int | None


class HuggingFacePreviewCreate(BaseModel):
    """허깅페이스 데이터셋 미리 보기 입력."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 저장소 이름. 예: "klue/klue"
    repo: str = Field(min_length=1, max_length=HF_NAME_MAX_LENGTH)

    # 구성 이름. 없으면 첫 구성.
    config: str | None = Field(default=None, max_length=HF_NAME_MAX_LENGTH)

    # 미리 볼 분할 이름. 없으면 첫 분할.
    split: str | None = Field(default=None, max_length=HF_NAME_MAX_LENGTH)


class HuggingFaceSplitRead(BaseModel):
    """허깅페이스 데이터셋의 분할 하나."""

    # 분할 이름 (예: train)
    name: str

    # 줄 수. 모르면 null.
    num_rows: int | None


class HuggingFacePreviewRead(BaseModel):
    """허깅페이스 데이터셋의 미리 보기."""

    # 저장소 이름
    repo: str

    # 구성 이름들
    configs: list[str]

    # 미리 보는 구성
    config: str

    # 이 구성의 분할들
    splits: list[HuggingFaceSplitRead]

    # 미리 보는 분할
    split: str

    # 열 이름들
    columns: list[str]

    # 번호로 저장된 라벨 열(ClassLabel)의 이름 목록 {열 이름: [라벨 이름, ...]}
    label_names: dict[str, list[str]]

    # 앞쪽 몇 줄. 라벨 번호는 이름으로 바꿔 보여 준다.
    rows: list[dict[str, CellValue]]


# ---------- 가져오기 ----------


class SourceCreate(BaseModel):
    """가져올 곳 입력: 올린 파일이나 허깅페이스. 모듈의 가져오기 입력이 이것을 이어 받는다."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 가져올 곳: file · huggingface
    source: ImportSource

    # 올린 파일 번호 (file)
    upload_id: str | None = None

    # 엑셀 시트 이름 (file, xlsx). 없으면 첫 시트.
    sheet: str | None = None

    # 허깅페이스 저장소 이름 (huggingface)
    repo: str | None = Field(default=None, max_length=HF_NAME_MAX_LENGTH)

    # 허깅페이스 구성 이름 (huggingface). 없으면 첫 구성.
    config: str | None = Field(default=None, max_length=HF_NAME_MAX_LENGTH)

    # 가져올 허깅페이스 분할들 (huggingface). null이면 전부.
    splits: list[str] | None = None


class ExamplePlantedRead(BaseModel):
    """예시 데이터에 일부러 심은 문제 하나: 검사 이름과 수 (진단에 그 수만큼 보여야 한다)."""

    # 검사 이름 (진단과 같은 낱말)
    name: str

    # 심은 수 (검사의 단위대로: 건 · 무리 · 쌍 · 문서 …)
    count: int

    # 수의 단위 (건 · 무리 · 쌍 · 문서 · 배 …)
    unit: str


class ExampleRead(BaseModel):
    """내장 예시 데이터셋 하나 (모듈의 example_data)."""

    # 예시 열쇠 (넣기 주소에 쓴다)
    key: str

    # 넣을 때 만드는 데이터셋 이름 · 설명
    name: str
    description: str

    # 예시 파일 이름 · 줄 수
    file_name: str
    rows: int

    # 일부러 심은 문제들 (없으면 빈 목록: 깨끗한 대조군)
    planted: list[ExamplePlantedRead]

    # 이미 넣었으면 그 데이터셋 번호 (같은 이름의 데이터셋)
    dataset_id: int | None


class SkippedLineRead(BaseModel):
    """가져오면서 건너뛴 줄 하나."""

    # 원본의 줄 번호. csv는 파일 줄(머리줄 = 1), 엑셀은 시트 행 번호, 허깅페이스는 1부터 센 순서.
    line: int

    # 건너뛴 이유 (예: 빈 문장)
    reason: str


class ImportRead(BaseModel):
    """가져오기 한 번의 기록."""

    model_config = ConfigDict(from_attributes=True)

    # 가져오기 번호
    id: int

    # 데이터셋 번호
    dataset_id: int

    # 가져온 곳: file · huggingface
    source: ImportSource

    # 가져온 곳 이름. 파일 이름이나 "저장소 · 구성"
    source_name: str

    # 상태: queued · running · done · failed
    status: ImportStatus

    # 처리하는 작업 번호. 진행률은 /api/v1/jobs/{job_id}로 본다.
    job_id: int | None

    # 원본 전체 줄 수. 읽기 전에는 null.
    rows_total: int | None

    # 넣은 줄 수
    rows_added: int

    # 건너뛴 줄 수
    rows_skipped: int

    # 건너뛴 줄과 이유 (앞의 몇 줄만)
    skipped_lines: list[SkippedLineRead]

    # 모듈만의 결과 (예: 분류의 new_labels)
    result: dict[str, Any]

    # 실패 이유
    error: str | None

    # 시작한 시각
    created_at: datetime

    # 끝난 시각
    finished_at: datetime | None


# ---------- 작업 ----------


class JobRead(BaseModel):
    """작업 한 건의 상태."""

    model_config = ConfigDict(from_attributes=True)

    # 작업 번호
    id: int

    # 작업을 넣은 모듈 (예: classification)
    module: str

    # 작업 종류 (예: import)
    kind: str

    # 작업이 다루는 데이터셋 번호. 없거나 지운 데이터셋이면 null
    dataset_id: int | None

    # 넣을 때의 데이터셋 이름. 데이터셋을 지웠으면 dataset_id는 null이고 이름만 남는다.
    dataset_name: str | None

    # 상태: queued · running · done · failed · canceled
    status: str

    # 처리한 양
    progress_done: int

    # 전체 양. 모르면 null
    progress_total: int | None

    # 결과 요약. 끝나기 전에는 null
    result: dict[str, Any] | None

    # 실패 이유. 사용자에게 보여줄 한국어 문장
    error: str | None

    # 끊겨서 다시 시작한 횟수
    attempts: int

    # 사용자가 멈추라고 했는지
    cancel_requested: bool

    # 이 작업을 꺼낸 작업 실행기 번호. 꺼내기 전이면 null
    worker: int | None

    # 대기 중인 까닭: dataset(같은 데이터셋의 앞 작업을 기다림) · worker(빈 작업 실행기를 기다림). 대기가 아니면 null
    waiting: str | None = None

    # 일어난 일(시작 · 단계 · 다시 보내기 · 쓴 연결). 한 줄은 {"type", "at", ...}이고 시각 순이다.
    events: list[dict[str, Any]]

    # 넣은 시각
    created_at: datetime

    # 시작한 시각
    started_at: datetime | None

    # 끝난 시각
    finished_at: datetime | None


class JobCountsRead(BaseModel):
    """상태별 작업 수."""

    # 대기
    queued: int

    # 도는 중
    running: int

    # 완료
    done: int

    # 실패
    failed: int

    # 멈춤
    canceled: int


class JobPageRead(BaseModel):
    """작업 목록 한 쪽."""

    # 이 쪽의 작업들. 최근에 넣은 것부터
    items: list[JobRead]

    # 거르기에 맞는 전체 수
    total: int

    # 상태 거르기만 뺀 같은 조건의 상태별 수
    counts: JobCountsRead


# ---------- 작업 실행기 ----------


class WorkersUpdate(BaseModel):
    """작업 실행기 수 바꾸기 입력."""

    # 함께 돌 작업 실행기 수. 저장하면 관리 프로세스가 곧 늘리거나 줄인다.
    count: int = Field(ge=MIN_WORKERS, le=MAX_WORKERS)


class WorkerSlotRead(BaseModel):
    """작업 실행기 번호 하나."""

    # 번호 (1부터)
    slot: int

    # 상태: running · starting · draining(끝나면 종료) · restarting · failed · stopped
    state: str

    # 이 번호가 도는 작업. 없으면 null
    job: JobRead | None


class WorkersRead(BaseModel):
    """작업 실행기 전체 모습."""

    # 정한 실행기 수
    count: int

    # 고를 수 있는 범위
    min_count: int
    max_count: int

    # 관리 프로세스가 지켜보는지. false면 수를 바꿔도 저장만 한다(실행기를 손으로 띄운 개발 실행).
    managed: bool

    # 자리를 잡고 실행 중인 실행기 수
    running: int

    # 도는 작업 수
    busy: int

    # 대기 작업 수
    queued: int

    # 번호마다
    slots: list[WorkerSlotRead]


# ---------- 외부 모델 연결 ----------


class ConnectionUpdate(BaseModel):
    """등록한 모델 고치기 입력(역할은 바꾸지 않는다)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 화면에 보일 이름. 비우면 모델 이름(없으면 역할 이름)으로 채운다.
    name: str | None = Field(default=None, max_length=CONNECTION_NAME_MAX_LENGTH)

    # 서버 주소. http:// 또는 https://로 시작한다. 끝의 /는 떼고 저장한다.
    base_url: str = Field(min_length=1, max_length=BASE_URL_MAX_LENGTH)

    # 모델 이름. 비우면 서버가 고른다(판정 모델은 자동 고르기). 임베딩은 꼭, LLM은 저장할 때 꼭 있어야 한다.
    model: str | None = Field(default=None, max_length=MODEL_NAME_MAX_LENGTH)

    # LLM 공급자. LLM이면 꼭 있어야 하고, 다른 역할이면 버린다.
    provider: LlmProvider | None = None

    # 서버 API 키. 비우면 그 줄에 저장된 키를 그대로 쓴다(같은 공급자 · 주소일 때만).
    api_key: str | None = Field(default=None, max_length=API_KEY_MAX_LENGTH)


class ConnectionCreate(ConnectionUpdate):
    """모델 등록 입력."""

    # 역할: embedding · decision_model · llm
    role: ConnectionRole


class ConnectionCheckCreate(ConnectionCreate):
    """저장하지 않고 연결만 확인하는 입력."""

    # 고치는 중인 줄의 번호(키를 비웠을 때 그 줄의 키를 쓴다). 새로 등록하는 중이면 null
    connection_id: int | None = None


class DefaultUpdate(BaseModel):
    """역할의 기본 고르기 입력."""

    # 등록한 모델 번호. null이면 로드해 둔 내장 모델
    connection_id: int | None = None


class ConnectionCheckRead(BaseModel):
    """연결을 확인한 결과."""

    # 쓸 수 있는지
    ok: bool

    # 짧은 낱말 줄. 되면 사실(예: '1024차원 · 42ms'), 안 되면 까닭(예: '연결 거부')
    detail: str

    # 알아낸 값. 임베딩: dim · latency_ms, 판정 모델: device · loaded · latency_ms · model,
    # LLM: models(이름 순) · latency_ms · model
    facts: dict[str, FactValue]


class ConnectionRead(BaseModel):
    """등록한 모델(또는 로드해 둔 내장 모델) 하나와 마지막 확인 결과."""

    # 등록 번호. 로드해 둔 내장 모델이면 null(받기 · 로드는 /api/v1/models/builtin)
    id: int | None

    # 역할: embedding · decision_model · llm
    role: ConnectionRole

    # 화면에 보일 이름
    name: str

    # 내장 모델 이름(bge-m3 · d1-2B). 등록한 모델이면 null
    embedded: str | None

    # 역할의 기본인지(쓰는 곳이 따로 고르지 않으면 이것을 쓴다)
    is_default: bool

    # 서버 주소
    base_url: str

    # 모델 이름. 비어 있으면 서버가 고른다.
    model: str | None

    # LLM 공급자. LLM이 아니면 null
    provider: LlmProvider | None

    # 저장된 API 키의 앞뒤 몇 글자(예: 'sk-p…rCoA'). 키 자체는 내보내지 않는다. 없으면 null
    api_key_hint: str | None

    # 마지막으로 저장한 시각. 내장 모델이면 null
    updated_at: datetime | None

    # 마지막 확인 결과
    check: ConnectionCheckRead


# ---------- LLM 도우미 ----------


class HelperRunRead(BaseModel):
    """도우미 실행 한 번 (도우미 창의 머리와 단계 줄)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    module: str
    dataset_id: int

    # 처리하는 작업 번호. 없으면 null
    job_id: int | None

    # running · asking · done · stopped · failed
    status: HelperRunStatus

    # 종류: data(데이터 도우미) · training(학습 도우미)
    kind: str

    # 단계 줄: [{key, no, title, status, facts, delta, plan}]
    steps: list[dict[str, Any]]

    # 지금 단계 번호 (0 = 계획)
    step_now: int

    # 쓴 LLM 모델 이름
    model: str | None

    # 쓴 LLM 토큰 · 판정 모델에 물은 수 · 바꾼 문장 수 · 사람에게 넘긴 수
    llm_tokens: int
    decision_model_calls: int
    changed: int
    held: int

    # [멈추기]를 눌렀는지
    stop_requested: bool

    # 허락을 묻는 새 문장 만들기 계획 (asking일 때)
    permission: dict[str, Any] | None

    # 실패 · 멈춤 이유 (한국어 문장)
    error: str | None

    created_at: datetime
    finished_at: datetime | None


class HelperEventRead(BaseModel):
    """도우미 사건 하나 (도우미 창의 말 · 카드 한 줄)."""

    model_config = ConfigDict(from_attributes=True)

    id: int

    # 단계 번호 (0 = 계획)
    step: int

    # say · decision_model · llm · change · result · hold · permission · notice · report
    kind: HelperEventKind

    # 종류마다 다른 내용 (화면이 그대로 그린다)
    payload: dict[str, Any]

    created_at: datetime


# AI로 고치기: 한 번에 고를 수 있는 검사 열쇠의 최대 수
MAX_FIX_KEYS = 32

# AI로 고치기에 사람이 고친 더할 수: 검사마다 칸 수 · 칸 하나의 최대 수
MAX_FIX_ADD_CELLS = 200
MAX_FIX_ADD = 10_000

# 검사 하나의 더할 수 {칸 열쇠: 수}
FixAdds = Annotated[
    dict[str, Annotated[int, Field(ge=0, le=MAX_FIX_ADD)]], Field(max_length=MAX_FIX_ADD_CELLS)
]


class HelperLeftAddRead(BaseModel):
    """남은 것 줄에서 사람이 고칠 수 있는 더할 수 한 칸 (예: 라벨마다 새 문장 수)."""

    model_config = ConfigDict(from_attributes=True)

    # 칸 열쇠 (AI로 고치기의 adds에 보낸다)
    key: str

    # 칸 이름 · 지금 수 · 계획한 더할 수 · 상한
    name: str
    now: int
    add: int
    max: int


class HelperLeftItemRead(BaseModel):
    """도우미가 끝난 뒤 남은 것 한 줄 (지금 진단으로 센다)."""

    # 검사 열쇠 (AI로 고치기에 보낸다)
    key: str

    # 검사 이름 · 값 · 단위 · 작은 글
    name: str
    value: str
    unit: str
    sub: str

    # 등급 (warn · bad)
    grade: str

    # 묶음: ai(AI로 고칠 수 있음) · direct(직접 권장, 고를 수는 있다) · blocked(AI로 못 고침)
    group: Literal["ai", "direct", "blocked"]

    # AI로 고치면 하는 일 (blocked면 빈 글)
    how: str

    # 어림 비용: LLM 토큰 · 판정 모델 호출
    tokens: int
    decision_model: int

    # AI로 못 고칠 때 할 일 (blocked만)
    action: str

    # → 로 갈 곳을 모듈 화면이 정하는 대상 · 문제 거르기 (모듈마다 뜻이 다르다. 없으면 빈 글)
    view_target: str
    view_problem: str

    # 사람이 고칠 수 있는 더할 수 칸들과 그 표의 작은 글 (없으면 빈 목록)
    adds: list[HelperLeftAddRead]
    adds_note: str


class HelperLeftRead(BaseModel):
    """남은 것 목록. 도우미 실행이 없으면 빈 목록."""

    items: list[HelperLeftItemRead]


class HelperFixCreate(BaseModel):
    """AI로 고치기: 고른 검사 열쇠들 (남은 것의 ai · direct 줄)과 사람이 고친 더할 수."""

    keys: list[str] = Field(min_length=1, max_length=MAX_FIX_KEYS)

    # 검사마다 {칸 열쇠: 더할 수} (남은 것 줄의 adds를 고친 값). 주지 않으면 모듈의 계획대로.
    adds: dict[str, FixAdds] = Field(default_factory=dict, max_length=MAX_FIX_KEYS)


# ---------- 내보낸 파일 ----------


class ExportRead(BaseModel):
    """내보내기 한 번 (내려받기는 /api/v1/exports/{id}/file)."""

    model_config = ConfigDict(from_attributes=True)

    id: int

    # 만든 모듈
    module: str

    # 데이터셋 번호
    dataset_id: int

    # 모듈이 정한 형식 이름
    format: str

    # 모듈이 받은 선택
    options: dict[str, Any]

    # queued · running · done · failed
    status: ExportStatus

    # 내려받을 때의 파일 이름
    file_name: str

    # 파일 크기(바이트). 만들기 전에는 null.
    size_bytes: int | None

    # 모듈만의 결과 (질의 · 판정 수 …)
    result: dict[str, Any]

    # 만드는 작업 번호 (진행률은 /api/v1/jobs/{job_id})
    job_id: int | None

    # 실패 이유
    error: str | None

    created_at: datetime
    finished_at: datetime | None

    # 파일을 지운 시각 (보관 기간이 지남)
    deleted_at: datetime | None


# ---------- 모델 목록 (/api/v1/models) ----------

# 정리 한 번에 고르는 열쇠 하나의 길이 상한 (storage 안 경로를 담는다)
CLEANUP_KEY_MAX_LENGTH = 1024

# 정리 한 번에 받는 열쇠 수 상한
CLEANUP_MAX_KEYS = 500

# 판을 로드할 장치 글자의 최대 길이 (판 기록의 장치 칸과 같다)
LOAD_DEVICE_MAX_LENGTH = STATUS_MAX_LENGTH

# 예측할 문장 하나의 최대 글자 수 · 한 번에 받는 문장 수(serving과 모델 서버가 같은 값을 쓴다)
PREDICT_TEXT_MAX_LENGTH = 5_000
PREDICT_MAX_TEXTS = 64


class ModelUseRead(BaseModel):
    """모델을 쓰는 곳 하나."""

    # 모듈 이름(예: classification). 모든 모듈이 같이 쓰는 연결이면 null
    module: str | None

    # 쓰는 일: 쓰는 모델 · 학습한 판 · 학습 베이스 · 길이 세기
    role: str


class ModelEntryRead(BaseModel):
    """목록의 한 줄: 모델 하나(학습한 모델은 데이터셋 하나)."""

    # 줄 열쇠: trained:<데이터셋> · base:<저장소> · tokenizer:<폴더>
    key: str

    # 출처: trained(학습한 모델) · base(학습 베이스 모델) · tokenizer. 시스템 모델은 설정 › 시스템 모델에서 본다
    source: Literal["trained", "base", "tokenizer"]

    # 보일 이름: 데이터셋 이름 · 허깅페이스 저장소
    name: str

    # 학습한 모델의 모듈 · 데이터셋. 아니면 null
    module: str | None
    dataset_id: int | None

    # 쓰는 곳
    uses: list[ModelUseRead]

    # 이 PC(storage)에서 차지하는 크기(바이트)
    size_bytes: int

    # 마지막으로 바뀐 때. 모르면 null
    last_at: datetime | None

    # 학습한 모델: 판 수 · 쓰는 판 · 그 점수 · 가장 좋은 판 · 학습이 도는지
    versions: int
    used_number: int | None
    used_score: float | None
    best_number: int | None
    running: bool

    # 베이스 모델 · 토크나이저: 상태(ready) · 저장소 · 커밋 · 폴더 · 파일 수 · 크기
    state: str
    repo: str | None
    revision: str | None
    folder: str | None
    file_count: int
    total_bytes: int


class ModelCatalogRead(BaseModel):
    """모델 목록과 합계."""

    entries: list[ModelEntryRead]

    # 모두 더한 크기 · storage 디스크 여유 · 정리하면 비울 수 있는 크기(바이트)
    total_bytes: int
    free_bytes: int
    cleanable_bytes: int


class BaseModelRead(BaseModel):
    """학습 베이스 모델 하나(기본 kcbert-large · 허깅페이스에서 받은 모델)."""

    model_config = ConfigDict(from_attributes=True)

    # 이름(허깅페이스 저장소) · 출처(default · hub) · 이 PC에 파일이 있는지 · 받은 판(커밋)
    name: str
    source: str
    ready: bool
    revision: str

    # 가중치 파일 크기(바이트) · 모델 종류 · 층 수 · 숨은 크기 · 받는 가장 긴 입력(토큰)
    weight_bytes: int
    model_type: str
    layers: int
    hidden: int
    max_tokens: int


class BaseModelCreate(BaseModel):
    """베이스 모델 받기 · 살피기 입력: 허깅페이스 저장소 이름."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 저장소 이름(소유자/이름)
    name: str = Field(min_length=3, max_length=MODEL_NAME_MAX_LENGTH)


class RepoFileRead(BaseModel):
    """받을 파일 하나."""

    path: str
    size: int


class RepoPlanRead(BaseModel):
    """받기 전에 본 저장소: 판 · 모양 · 받을 파일과 크기."""

    name: str
    revision: str
    model_type: str
    layers: int
    hidden: int
    max_tokens: int
    files: list[RepoFileRead]
    total_bytes: int


class BaseDownloadRead(BaseModel):
    """넣은 받기 작업."""

    name: str
    job_id: int


class BoardValueRead(BaseModel):
    """리더보드 지표 하나(모듈이 정한 이름 · 값)."""

    # 지표 이름(열 이름, 예: Accuracy · F1) · 평가셋 값
    name: str
    value: float


class LossCurveRead(BaseModel):
    """에폭마다 손실(첫 폴드): 학습 · 검증. 검증 손실이 가장 낮은 에폭에서 멈춘다."""

    train: list[float]
    valid: list[float]

    # 검증 손실이 가장 낮았던 에폭(1부터). 모르면 None
    best_epoch: int | None


class TrainedVersionRead(BaseModel):
    """학습한 모델의 판 하나."""

    # 판 번호(#n)와 상태
    number: int
    status: str

    # 바탕 모델 · 장치
    base_model: str
    device: str

    # 평가셋 점수(모듈의 주 지표) · 쓰는 판인지 · 가장 좋은 판인지 · 학습 도우미의 결정(유지 · 되돌림)
    score: float | None
    is_used: bool
    is_best: bool
    kept: bool | None

    # 학습에 쓴 줄 수 · 평가셋 줄 수
    train_count: int
    eval_count: int

    # 학습 설정(학습률 · 에폭 · 배치 · 최대 길이 · 폴드 …)과 걸린 초 · 장치의 최대 메모리(바이트)
    settings: dict[str, Any]
    seconds: float | None
    peak_bytes: int | None

    # 리더보드 지표(모듈이 정한 차례). 다 학습하지 못했으면 빈 목록
    board: list[BoardValueRead]

    # 에폭마다 손실(리더보드의 그림). 모듈이 적지 않았으면 None
    curve: LossCurveRead | None

    # 학습 · 평가 데이터 지문. 같으면 같은 데이터로 학습한 판이다. 모르면 None
    data_key: str | None

    # 파일 크기(바이트). 파일을 지웠으면 0 · 파일이 있는지
    size_bytes: int
    has_files: bool

    # 만든 실행 번호
    run_id: int | None

    created_at: datetime
    finished_at: datetime | None


class TrainedLineRead(BaseModel):
    """데이터셋 하나의 판 줄."""

    dataset_id: int
    dataset_name: str
    module: str

    # 판들, 새것부터
    versions: list[TrainedVersionRead]


class CleanupItemRead(BaseModel):
    """정리할 수 있는 것 하나."""

    # 열쇠: version:<모델 번호> · folder:<storage 안 경로> · part:<storage 안 경로>
    key: str
    name: str
    why: str
    size_bytes: int


class CleanupGroupRead(BaseModel):
    """까닭이 같은 정리 묶음."""

    # versions · folders · parts
    key: str
    title: str
    items: list[CleanupItemRead]


class ProtectedModelRead(BaseModel):
    """지우지 않는 것 하나."""

    name: str
    why: str


class CleanupPlanRead(BaseModel):
    """정리할 수 있는 것과 지우지 않는 것."""

    groups: list[CleanupGroupRead]
    protected: list[ProtectedModelRead]

    # 모두 더한 크기(바이트)
    total_bytes: int


class CleanupCreate(BaseModel):
    """정리 입력: 지울 것의 열쇠들."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 지울 것의 열쇠(정리 계획의 key). 그사이 정리할 것이 아니게 된 열쇠는 건너뛴다.
    keys: list[Annotated[str, Field(min_length=1, max_length=CLEANUP_KEY_MAX_LENGTH)]] = Field(
        min_length=1, max_length=CLEANUP_MAX_KEYS
    )


class CleanupResultRead(BaseModel):
    """정리한 결과."""

    # 지운 것 수 · 비운 크기(바이트) · 건너뛴 수
    removed: int
    freed_bytes: int
    skipped: int


class ModelRemovedRead(BaseModel):
    """모델 하나를 지운 결과."""

    # 비운 크기(바이트)
    freed_bytes: int


class ModelSettingsRead(BaseModel):
    """학습한 모델 파일의 설정(지난번 학습 준비 카드에 적은 남길 판 수, 정리 화면이 읽는다)."""

    # 데이터셋마다 모델 파일을 남길 판 수(쓰는 판 · 점수 높은 판부터) · 고를 수 있는 범위
    keep_files: int
    min_keep_files: int
    max_keep_files: int


class ModelSettingsUpdate(BaseModel):
    """학습한 모델 파일의 설정 바꾸기."""

    # 데이터셋마다 모델 파일을 남길 판 수. 범위 밖이면 422
    keep_files: int


class DeviceRead(BaseModel):
    """이 PC의 장치 하나(판을 로드할 곳)."""

    # 장치 글자(cuda:0 · mps · cpu) · 사람이 읽는 이름 · 자세한 이름
    key: str
    label: str
    name: str

    # GPU인지 · 전체 · 여유 메모리(바이트, 모르면 None)
    is_gpu: bool
    total_bytes: int | None
    free_bytes: int | None


class EmbeddedRowRead(BaseModel):
    """설정 › 시스템 모델의 내장 모델 한 줄."""

    # 열쇠(bge-m3 · d1-2b) · 보일 이름 · 역할 · 받을 크기(바이트)
    key: str
    name: str
    role: ConnectionRole
    total_bytes: int

    # 라이선스의 제한 태그 · 그 내용. 제한이 없으면 ''
    license_tag: str
    license_note: str

    # 상태: none · downloading · ready, 로드했으면 starting · loading · ok · failed · stopped · no_supervisor
    state: str

    # 까닭 (실패 까닭 · 로그 파일). 없으면 ''
    detail: str

    # 로드한 장치 글자(mps · cuda:0 · cpu). 로드하지 않았으면 null
    device: str | None

    # 받는 중: 단계(packages · downloading) · 받은 바이트
    phase: str | None
    done_bytes: int

    # 파일은 있는데 패키지가 없는지
    needs_packages: bool


class EmbeddedDownloadRead(BaseModel):
    """받기 작업을 넣은 결과."""

    # 내장 모델 열쇠 · 작업 번호
    key: str
    job_id: int


class LoadCreate(BaseModel):
    """판 · 내장 모델 로드 입력."""

    model_config = ConfigDict(str_strip_whitespace=True)

    # 로드할 장치 (PyTorch 장치 글자): cuda:0 · mps · cpu
    device: str = Field(min_length=1, max_length=LOAD_DEVICE_MAX_LENGTH)


class LoadedRead(BaseModel):
    """로드한 판 하나와 지금 단계."""

    # 판 기록 번호(모든 데이터셋에서 하나) · 데이터셋 · 판 번호 · 모듈 · 베이스 모델 · 점수
    model_id: int
    dataset_id: int
    dataset_name: str
    number: int
    module: str
    base_model: str
    score: float | None

    # 로드한 장치 · 포트 · 로드한 시각
    device: str
    port: int
    created_at: datetime

    # 단계: starting · loading · ok · failed · stopped · no_supervisor, 화면 글 · 까닭이나 장치 글
    phase: str
    phase_text: str
    detail: str

    # 장치 메모리(바이트) · 불러온 초. 모르면 None
    memory_bytes: int | None
    load_seconds: float | None


class LoadedListRead(BaseModel):
    """로드한 판 목록(로드한 순서)."""

    # 로드한 판들 · 로드할 수 있는 최대 수
    items: list[LoadedRead]
    max_loaded: int


class ServerSpecRead(BaseModel):
    """관리 프로세스가 띄울 판 서버 하나."""

    # 로드한 번호 · 포트 · 장치 · 모델 폴더(절대 경로) · 최대 토큰 길이 · 화면에 보일 이름
    loaded_id: int
    port: int
    device: str
    folder: str
    max_len: int
    name: str


class UnloadedRead(BaseModel):
    """판 언로드 결과."""

    # 로드되어 있었는지(False면 이미 언로드되어 있었음)
    unloaded: bool


class PredictCreate(BaseModel):
    """로드한 판으로 예측하기 입력."""

    # 문장들. 앞뒤 공백은 그대로 둔다(학습한 글과 같게).
    texts: list[Annotated[str, Field(min_length=1, max_length=PREDICT_TEXT_MAX_LENGTH)]] = Field(
        min_length=1, max_length=PREDICT_MAX_TEXTS
    )


class PredictLabelRead(BaseModel):
    """라벨 하나의 logit · 확률."""

    # 라벨 이름 · logit · 확률(softmax)
    name: str
    logit: float
    prob: float


class PredictRowRead(BaseModel):
    """문장 하나의 예측."""

    # 넣은 문장 · 토큰(특수 토큰 포함, 잘린 뒤) · 잘린 토큰 수
    text: str
    tokens: list[str]
    cut: int

    # 라벨마다 logit · 확률(확률이 높은 것부터, 맨 앞이 예측)
    labels: list[PredictLabelRead]


class PredictRead(BaseModel):
    """예측 한 번의 결과."""

    # 문장마다 예측 · 모델 서버의 계산 시간(밀리초) · 학습 때의 최대 토큰 길이
    rows: list[PredictRowRead]
    ms: float
    max_len: int


class GraphVersionRead(TrainedVersionRead):
    """그래프의 판 하나: 판 자세히에 판 번호 · 부모 · 데이터셋을 더한 것."""

    # 판 번호(모든 데이터셋에서 하나) · 가중치를 이어받은 부모 판 번호(처음부터면 None)
    id: int
    parent_id: int | None

    # 데이터셋 번호 · 이름 · 모듈
    dataset_id: int
    dataset_name: str
    module: str


class GraphRootRead(BaseModel):
    """베이스 모델(나무) 하나."""

    # 바탕 모델 이름
    name: str

    # 출처: default(기본 kcbert-large) · other(허깅페이스에서 받은 모델)
    source: Literal["default", "other"]


class GraphRead(BaseModel):
    """판 그래프."""

    # 베이스 모델들(가장 먼저 쓴 것부터) · 판들(만든 차례대로)
    roots: list[GraphRootRead]
    versions: list[GraphVersionRead]

    # 학습이 기다리거나 도는 데이터셋(그 판들은 바꾸거나 지우지 않는다)
    busy_dataset_ids: list[int]
