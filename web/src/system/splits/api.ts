// 분할 탭 · 나누기 · 패널이 쓰는 API. 모듈은 자기 API 앞머리(/api/v1/<모듈>)만 주고 같은 모양을 쓴다.
import { request } from '@/system/http'
import type { SplitApi } from '@/system/types'

/** 모듈 API 앞머리로 분할 API를 만든다(분류 · 검색이 같은 경로 모양). */
export function makeSplitApi(base: string): SplitApi {
  const splits = (datasetId: number) => `${base}/datasets/${datasetId}/splits`
  return {
    get: (datasetId, signal) => request('GET', splits(datasetId), { signal }),
    create: (datasetId, body) => request('POST', splits(datasetId), { body }),
    update: (datasetId, splitId, body) => request('PATCH', `${splits(datasetId)}/${splitId}`, { body }),
    remove: (datasetId, splitId, mergeInto) =>
      request('DELETE', `${splits(datasetId)}/${splitId}`, {
        query: mergeInto ? { merge_into: mergeInto } : {},
      }),
    preview: (datasetId, body, signal) => request('POST', `${splits(datasetId)}/preview`, { body, signal }),
    apply: (datasetId, body) => request('POST', `${splits(datasetId)}/apply`, { body }),
    previewFix:
      base === '/api/v1/retrieval'
        ? (datasetId, protectEval) =>
            request('GET', `${splits(datasetId)}/fix-leaks/preview`, { query: { protect_eval: String(protectEval) } })
        : undefined,
    fixLeaks: (datasetId, protectEval) =>
      request('POST', `${splits(datasetId)}/fix-leaks`, {
        query: protectEval === undefined ? {} : { protect_eval: String(protectEval) },
      }),
    undo: (datasetId, logId) => request('POST', `${splits(datasetId)}/logs/${logId}/undo`),
  }
}
