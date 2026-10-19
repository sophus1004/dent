// 데이터 탭의 거르기 · 쪽 · 연 실행. 모두 주소 뒤 ?에 둔다(?q=&problem=&status=&source=&page=&run=).
// 그래서 새로고침해도, 뒤로·앞으로 가도 같은 화면이 나온다. 기본값(첫 쪽, 평가에 쓰는 것, 원본)은 주소에 쓰지 않는다.
import type { LocationQuery, LocationQueryRaw } from 'vue-router'

import { CHECK_WORDS, SHAPE_KEYS } from '@/modules/evaluation/checks'
import type { CheckKey, RunQuery } from '@/modules/evaluation/types'

// 한 쪽에 보이는 실행 수
export const PAGE_SIZE = 50

// 상태 거르기: 평가에 쓰는 것(기본) · 휴지통(평가에서 뺀 과제의 실행)
export type RunStatus = 'active' | 'trash'
export const STATUSES: RunStatus[] = ['active', 'trash']
export const DEFAULT_STATUS: RunStatus = 'active'
export const STATUS_NAMES: Record<RunStatus, string> = { active: '전체', trash: '휴지통' }

// 출처 거르기: 원본(기본) · 만든 실패 · 모두
export type RunSource = 'original' | 'synthetic' | 'all'
export const SOURCES: RunSource[] = ['original', 'synthetic', 'all']
export const DEFAULT_SOURCE: RunSource = 'original'
export const SOURCE_NAMES: Record<RunSource, string> = { original: '원본', synthetic: '만든 실패', all: '모두' }

// 문제 거르기: 검사 이름 하나 · 문제 있음(any) · 문제 없음(none). 데이터셋의 모양인 검사는 실행을 거르지 않는다.
export type ProblemFilter = CheckKey | 'any' | 'none'
export const PROBLEM_KEYS = (Object.keys(CHECK_WORDS) as CheckKey[]).filter((key) => !SHAPE_KEYS.includes(key))
export const PROBLEM_GROUP_NAMES: Record<'any' | 'none', string> = { any: '문제 있음', none: '문제 없음' }

// 주소에서 읽은 거르기
export interface DataFilters {
  // 과제 글 찾기. 없으면 ''
  q: string
  problem: ProblemFilter | null
  status: RunStatus
  source: RunSource
}

// 주소에서 읽은 데이터 탭의 모든 값
export interface DataQuery extends DataFilters {
  // 1부터
  page: number
  // 오른쪽 패널에 연 실행 번호. 닫혀 있으면 null
  runId: number | null
}

// 아무것도 거르지 않은 상태
export const NO_FILTERS: DataFilters = { q: '', problem: null, status: DEFAULT_STATUS, source: DEFAULT_SOURCE }

/** 주소 뒤 ?를 읽는다. 모르는 값은 없는 것으로 본다. */
export function readDataQuery(query: LocationQuery): DataQuery {
  const status = text(query.status) as RunStatus
  const source = text(query.source) as RunSource
  const problem = text(query.problem) as ProblemFilter
  const isProblem = problem === 'any' || problem === 'none' || PROBLEM_KEYS.includes(problem as CheckKey)
  return {
    q: text(query.q).trim(),
    problem: isProblem ? problem : null,
    status: STATUSES.includes(status) ? status : DEFAULT_STATUS,
    source: SOURCES.includes(source) ? source : DEFAULT_SOURCE,
    page: positiveInt(query.page) ?? 1,
    runId: positiveInt(query.run),
  }
}

/** 주소 뒤 ?로 쓴다. 기본값은 빼서 주소를 짧게 둔다. */
export function writeDataQuery(value: DataQuery): LocationQueryRaw {
  const query: LocationQueryRaw = {}
  if (value.q) query.q = value.q
  if (value.problem) query.problem = value.problem
  if (value.status !== DEFAULT_STATUS) query.status = value.status
  if (value.source !== DEFAULT_SOURCE) query.source = value.source
  if (value.page > 1) query.page = String(value.page)
  if (value.runId !== null) query.run = String(value.runId)
  return query
}

/** 실행 목록 API에 보낼 거르기와 쪽. */
export function toRunQuery(value: DataQuery): RunQuery {
  return {
    status: value.status,
    problem: value.problem,
    source: value.source,
    q: value.q || null,
    limit: PAGE_SIZE,
    offset: (value.page - 1) * PAGE_SIZE,
  }
}

/** 거르기가 하나라도 걸려 있는지. */
export function hasFilters(value: DataFilters): boolean {
  return Boolean(value.q) || value.problem !== null || value.status !== DEFAULT_STATUS || value.source !== DEFAULT_SOURCE
}

// ?a=1&a=2처럼 여러 번 오면 첫 값만 쓴다.
function text(value: LocationQuery[string]): string {
  const first = Array.isArray(value) ? value[0] : value
  return first ?? ''
}

function positiveInt(value: LocationQuery[string]): number | null {
  const raw = text(value)
  const number = /^\d+$/.test(raw) ? Number(raw) : 0
  return number >= 1 ? number : null
}
