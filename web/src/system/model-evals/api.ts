// 모델 평가 탭이 쓰는 API. 모듈은 자기 API 앞머리(/api/v1/<모듈>)만 주고 같은 경로 모양을 쓴다.
import { request } from '@/system/http'
import type { ModelEvalApi } from '@/system/types'

/** 모듈 API 앞머리로 모델 평가 API를 만든다(분류 · 검색이 같은 경로 모양, 밖 열은 검색만). */
export function makeModelEvalApi(base: string): ModelEvalApi {
  const evals = (datasetId: number) => `${base}/datasets/${datasetId}/model-evals`
  return {
    board: (datasetId, signal) => request('GET', evals(datasetId), { signal }),
    plan: (datasetId, cells, signal) => request('POST', `${evals(datasetId)}/plan`, { body: { cells }, signal }),
    start: (datasetId, cells, device) => request('POST', evals(datasetId), { body: { cells, device } }),
    stop: (evalId) => request('POST', `${base}/model-evals/${evalId}/stop`),
    score: (scoreId, signal) => request('GET', `${base}/model-evals/scores/${scoreId}`, { signal }),
    options: (datasetId) => request('GET', `${evals(datasetId)}/options`),
    addColumn: (datasetId, target) => request('POST', `${evals(datasetId)}/columns`, { body: { target } }),
    removeColumn: (datasetId, target) => request('DELETE', `${evals(datasetId)}/columns/${encodeURIComponent(target)}`),
  }
}
