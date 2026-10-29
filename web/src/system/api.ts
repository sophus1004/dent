// 시스템 API를 부르는 함수: 올린 파일, 허깅페이스 미리 보기, 데이터셋 목록, 가져오기 기록, 작업, 작업 실행기, 내보낸 파일,
// 외부 모델 연결, 모델 목록, 판 올리기 · 내리기 · 예측, 학습 베이스 모델.
// 주소 하나에 함수 하나이고, 이름은 백엔드 라우터 함수와 같다. 모두 /api/v1 아래에 있다.
// 실패하면 http.ts의 ApiError(한국어 문장)를 던진다. 모듈만의 API는 각 모듈의 api.ts에 있다.
import { request, upload, type UploadOptions } from '@/system/http'
import type {
  BaseDownloadRead,
  BaseModelRead,
  RepoPlanRead,
  CleanupPlanRead,
  CleanupResultRead,
  ConnectionCheckRead,
  ConnectionRead,
  ConnectionRole,
  ConnectionUpdate,
  DatasetRead,
  DatasetUpdate,
  DeviceRead,
  ExportRead,
  FilePreviewRead,
  HelperEventRead,
  HelperRunRead,
  HuggingFacePreviewRead,
  HuggingFacePreviewRequest,
  ImportRead,
  JobPageRead,
  JobQuery,
  JobRead,
  GraphRead,
  LoadedListRead,
  LoadedRead,
  ModelCatalogRead,
  ModelRemovedRead,
  PredictRead,
  TrainedLineRead,
  WorkersRead,
} from '@/system/types'

const BASE = '/api/v1'

// ---------- 올린 파일 ----------

/** 파일(.csv·.tsv·.xlsx·.jsonl)을 올리고 처음 20줄을 미리 본다. 진행률은 options.onProgress로 받는다. */
export function uploadFile(file: File, options: UploadOptions = {}): Promise<FilePreviewRead> {
  const form = new FormData()
  form.append('file', file)
  return upload(`${BASE}/uploads`, form, options)
}

/** 올린 파일의 다른 시트를 미리 본다. 올린 파일이 없으면 404. */
export function previewUpload(
  uploadId: string,
  sheet: string | null,
  signal?: AbortSignal,
): Promise<FilePreviewRead> {
  return request('GET', `${BASE}/uploads/${uploadId}/preview`, { query: { sheet }, signal })
}

// ---------- 허깅페이스 ----------

/** 허깅페이스 데이터셋을 미리 본다. 없으면 404, 인터넷이 안 되면 502. */
export function previewHuggingFace(
  data: HuggingFacePreviewRequest,
  signal?: AbortSignal,
): Promise<HuggingFacePreviewRead> {
  return request('POST', `${BASE}/huggingface/preview`, { body: data, signal })
}

// ---------- 데이터셋 목록 ----------

/** 모든 모듈의 데이터셋 목록. 최근에 고친 것부터. */
export function listDatasets(signal?: AbortSignal): Promise<DatasetRead[]> {
  return request('GET', `${BASE}/datasets`, { signal })
}

/** 데이터셋 이름·설명을 바꾼다. 같은 모듈에 같은 이름이 있으면 409. */
export function updateDataset(datasetId: number, data: DatasetUpdate): Promise<DatasetRead> {
  return request('PATCH', `${BASE}/datasets/${datasetId}`, { body: data })
}

/** 데이터셋의 가져오기 기록. 최근 것부터. */
export function listImports(datasetId: number, signal?: AbortSignal): Promise<ImportRead[]> {
  return request('GET', `${BASE}/datasets/${datasetId}/imports`, { signal })
}

// ---------- 가져오기 기록 · 작업 ----------

/** 가져오기 하나의 결과. */
export function getImport(importId: number, signal?: AbortSignal): Promise<ImportRead> {
  return request('GET', `${BASE}/imports/${importId}`, { signal })
}

/** 작업 하나를 읽는다. 없으면 ApiError(404). */
/** 학습 베이스 모델들(내장 bge-m3가 먼저) */
export function listBaseModels(signal?: AbortSignal): Promise<BaseModelRead[]> {
  return request('GET', `${BASE}/base-models`, { signal })
}

/** 받기 전에 허깅페이스 저장소를 살핀다(판 · 모양 · 받을 파일) */
export function inspectBaseModel(name: string, signal?: AbortSignal): Promise<RepoPlanRead> {
  return request('POST', `${BASE}/base-models/inspect`, { body: { name }, signal })
}

/** 베이스 모델 받기 작업을 넣는다 */
export function downloadBaseModel(name: string): Promise<BaseDownloadRead> {
  return request('POST', `${BASE}/base-models`, { body: { name } })
}

export function getJob(jobId: number, signal?: AbortSignal): Promise<JobRead> {
  return request('GET', `${BASE}/jobs/${jobId}`, { signal })
}

/** 작업 목록 한 쪽(최근에 넣은 것부터)과 상태별 수. status는 여러 개를 함께 거를 수 있다. */
export function listJobs(query: JobQuery, signal?: AbortSignal): Promise<JobPageRead> {
  // 같은 이름(status)을 여러 번 보내야 해서 주소 뒤를 직접 만든다.
  const params = new URLSearchParams()
  for (const status of query.status ?? []) params.append('status', status)
  for (const [key, value] of Object.entries(query)) {
    const isSimple = key !== 'status' && value !== undefined && value !== null && value !== ''
    if (isSimple) params.set(key, String(value))
  }
  const search = params.toString()
  return request('GET', `${BASE}/jobs${search ? `?${search}` : ''}`, { signal })
}

// ---------- 작업 실행기 ----------

/** 정한 작업 실행기 수 · 번호마다 상태와 도는 작업 · 도는 작업과 대기 작업 수. */
export function getWorkers(signal?: AbortSignal): Promise<WorkersRead> {
  return request('GET', `${BASE}/workers`, { signal })
}

/** 작업 실행기 수를 바꾼다. 관리 프로세스가 몇 초 안에 늘리거나 줄인다. */
export function updateWorkers(count: number): Promise<WorkersRead> {
  return request('PUT', `${BASE}/workers`, { body: { count } })
}

// ---------- 내보낸 파일 ----------

/** 데이터셋의 내보내기 기록(최근 것부터). */
export function listExports(datasetId: number, signal?: AbortSignal): Promise<ExportRead[]> {
  return request('GET', `${BASE}/exports`, { query: { dataset_id: datasetId }, signal })
}

/** 내보내기 한 번. 없으면 404. */
export function getExport(exportId: number, signal?: AbortSignal): Promise<ExportRead> {
  return request('GET', `${BASE}/exports/${exportId}`, { signal })
}

/** 내보낸 파일을 내려받는 주소. <a href download>로 쓴다. */
export function exportFileUrl(exportId: number): string {
  return `${BASE}/exports/${exportId}/file`
}

// ---------- 외부 모델 연결 ----------

/** 세 역할(임베딩 · 판정 모델 · LLM)의 연결과 마지막 확인 결과. */
export function listConnections(signal?: AbortSignal): Promise<ConnectionRead[]> {
  return request('GET', `${BASE}/connections`, { signal })
}

/** 저장하지 않고 연결만 확인한다. 주소 모양이 틀리면 422. */
export function checkConnection(role: ConnectionRole, data: ConnectionUpdate): Promise<ConnectionCheckRead> {
  return request('POST', `${BASE}/connections/${role}/check`, { body: data })
}

/** 연결을 저장하고 바로 확인한 결과를 받는다. 주소 모양이 틀리면 422. */
export function saveConnection(role: ConnectionRole, data: ConnectionUpdate): Promise<ConnectionRead> {
  return request('PUT', `${BASE}/connections/${role}`, { body: data })
}

/** 연결을 끊는다(저장한 연결을 지운다). 없으면 404. */
export function deleteConnection(role: ConnectionRole): Promise<void> {
  return request('DELETE', `${BASE}/connections/${role}`)
}

// ---------- LLM 도우미 ----------

/** 도우미 실행 한 번의 상태 · 단계 줄 · 사용량. 없으면 404. */
export function getHelperRun(runId: number, signal?: AbortSignal): Promise<HelperRunRead> {
  return request('GET', `${BASE}/helper/runs/${runId}`, { signal })
}

/** after 번호 다음 사건들(번호 순서). 도우미 창이 1초마다 이어 읽는다. */
export function listHelperEvents(runId: number, after: number, signal?: AbortSignal): Promise<HelperEventRead[]> {
  return request('GET', `${BASE}/helper/runs/${runId}/events`, { query: { after }, signal })
}

/** [멈추기]. 도우미는 다음 도구를 부르기 전에 멈춘다. 도는 중이 아니면 409. */
export function stopHelperRun(runId: number): Promise<HelperRunRead> {
  return request('POST', `${BASE}/helper/runs/${runId}/stop`)
}

// ---------- 모델 목록 ----------

/** 이 PC의 모델 목록(학습한 모델 · 내장 모델 · 토크나이저)과 합계. */
export function getCatalog(signal?: AbortSignal): Promise<ModelCatalogRead> {
  return request('GET', `${BASE}/models`, { signal })
}

/** 데이터셋 하나의 판 줄(새것부터). 데이터셋이 없으면 404. */
export function getTrainedLine(datasetId: number, signal?: AbortSignal): Promise<TrainedLineRead> {
  return request('GET', `${BASE}/models/trained/${datasetId}`, { signal })
}

/** 정리할 수 있는 것(까닭별 묶음)과 지우지 않는 것. */
export function getCleanup(signal?: AbortSignal): Promise<CleanupPlanRead> {
  return request('GET', `${BASE}/models/cleanup`, { signal })
}

/** 고른 것의 파일을 지운다(기록은 남는다). 그사이 정리할 것이 아니게 된 것은 건너뛴다. */
export function runCleanup(keys: string[]): Promise<CleanupResultRead> {
  return request('POST', `${BASE}/models/cleanup`, { body: { keys } })
}

/** 판을 쓰는 모델로 둔다. 학습 중이거나 다 학습하지 않았으면 409. 바뀐 판 줄을 돌려준다. */
export function useVersion(datasetId: number, number: number): Promise<TrainedLineRead> {
  return request('POST', `${BASE}/models/trained/${datasetId}/${number}/use`)
}

/** 판의 모델 파일만 지운다(기록 · 점수 · 그래프는 남음, 판 기록을 지우는 API는 없다). 학습 중이거나 쓰는 판이면 409. */
export function deleteVersionFiles(datasetId: number, number: number): Promise<ModelRemovedRead> {
  return request('DELETE', `${BASE}/models/trained/${datasetId}/${number}/files`)
}

/** 판 기록까지 지운다(점수 · 예측 · 파일). 그래프 화면만 쓴다. 학습 중 · 쓰는 판 · 자식 판이 있으면 409. */
export function deleteVersion(datasetId: number, number: number): Promise<ModelRemovedRead> {
  return request('DELETE', `${BASE}/models/trained/${datasetId}/${number}`)
}

/** 판 그래프: 베이스 모델 · 판(부모 · 데이터셋 · 점수) · 학습 중인 데이터셋. */
export function getGraph(signal?: AbortSignal): Promise<GraphRead> {
  return request('GET', `${BASE}/models/graph`, { signal })
}

/** 이 PC의 장치(판을 올릴 곳): GPU 다음에 CPU. */
export function getDevices(signal?: AbortSignal): Promise<DeviceRead[]> {
  return request('GET', `${BASE}/models/devices`, { signal })
}

/** 올린 판과 지금 단계(띄우는 중 · 불러오는 중 · 올라감 · 실패 · 멈춤). */
export function getLoaded(signal?: AbortSignal): Promise<LoadedListRead> {
  return request('GET', `${BASE}/models/loaded`, { signal })
}

/** 판을 올린다(관리 프로세스가 몇 초 안에 띄움). 파일 · 라벨이 없거나 없는 장치면 422, 다른 장치 · 너무 많음 · 학습 중 GPU면 409. */
export function loadVersion(datasetId: number, number: number, device: string): Promise<LoadedRead> {
  return request('POST', `${BASE}/models/trained/${datasetId}/${number}/load`, { body: { device } })
}

/** 판을 내린다. */
export function unloadVersion(datasetId: number, number: number): Promise<{ unloaded: boolean }> {
  return request('DELETE', `${BASE}/models/trained/${datasetId}/${number}/load`)
}

/** 올린 판으로 예측한다. 올라가 있지 않거나 준비 전이면 409. */
export function predictVersion(datasetId: number, number: number, texts: string[]): Promise<PredictRead> {
  return request('POST', `${BASE}/models/trained/${datasetId}/${number}/predict`, { body: { texts } })
}

/** 받아 둔 내장 모델 파일을 지운다. 이번 실행에 올렸거나 학습이 쓰는 중이면 409. */
export function deleteBuiltin(key: string): Promise<ModelRemovedRead> {
  return request('DELETE', `${BASE}/models/builtin/${encodeURIComponent(key)}`)
}

/** 받은 토크나이저를 지운다. */
export function deleteTokenizer(name: string): Promise<ModelRemovedRead> {
  return request('DELETE', `${BASE}/models/tokenizers/${encodeURIComponent(name)}`)
}
