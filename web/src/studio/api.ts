// 스튜디오 API 호출(/api/v1/studio). 워크플로우는 LLM이 짜므로 화면은 말로 쓴 요청 · 답만 보낸다.
import { request } from '@/system/http'

import type { CandidateRead, FlowDetailRead, FlowRead } from '@/studio/types'

const BASE = '/api/v1/studio'

/** LLM이 고르는 버전 후보(점수가 높은 것부터). */
export function listCandidates(signal?: AbortSignal): Promise<CandidateRead[]> {
  return request('GET', `${BASE}/candidates`, { signal })
}

/** 워크플로우들(바뀐 것부터). */
export function listFlows(signal?: AbortSignal): Promise<FlowRead[]> {
  return request('GET', `${BASE}/flows`, { signal })
}

/** 워크플로우 하나와 버전들(새것부터). 없으면 404. */
export function getFlow(flowId: number, signal?: AbortSignal): Promise<FlowDetailRead> {
  return request('GET', `${BASE}/flows/${flowId}`, { signal })
}

/** 새 워크플로우 요청(LLM이 짜기 시작). LLM 연결이 없으면 422. */
export function createFlow(text: string): Promise<FlowDetailRead> {
  return request('POST', `${BASE}/flows`, { body: { request: text } })
}

/** 고치기 요청. 짜는 중이거나 짠 것이 없으면 409. */
export function requestChange(flowId: number, text: string): Promise<FlowDetailRead> {
  return request('POST', `${BASE}/flows/${flowId}/change`, { body: { text } })
}

/** 물음에 답하기. 묻고 있지 않으면 409. */
export function answerFlow(flowId: number, text: string): Promise<FlowDetailRead> {
  return request('POST', `${BASE}/flows/${flowId}/answer`, { body: { text } })
}
