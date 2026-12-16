// 코퍼스 탭의 주소 값 (?list=&q=&by=&sort=&shape=&page=&pick=&open=). 새로고침 · 뒤로 가기에도 같은 화면이 나온다.
//   list   목록: 원문(기본) · 질의(정답이 있는 질의)
//   q      검색어 (원문: 제목 · 원문 칸 · 원문 속성, 질의: 질의 글)
//   by     원문을 정한 방법 거르기 (원문 목록)
//   sort   원문 목록 정렬 (기본 조각 많은 순)
//   shape  정답 모양 거르기 (질의 목록)
//   pick   그림에 그릴 것: o<원문 번호> · q<질의 번호>. 없으면 목록의 첫 줄을 그린다.
//   open   곁 패널: d<문서 번호> · q<질의 번호>
import type { LocationQuery, LocationQueryRaw } from 'vue-router'

import { ANSWER_SHAPES } from '@/modules/retrieval/data/filters'
import type { AnswerShape, OriginBy, OriginSort } from '@/modules/retrieval/types'

export type CorpusList = 'origins' | 'queries'

export interface CorpusPick {
  kind: 'origin' | 'query'
  id: number
}

export interface CorpusOpen {
  kind: 'document' | 'query'
  id: number
}

export interface CorpusQuery {
  list: CorpusList
  q: string
  by: OriginBy | null
  sort: OriginSort
  shape: AnswerShape | null
  page: number
  pick: CorpusPick | null
  open: CorpusOpen | null
}

// 한 쪽의 줄 수
export const CORPUS_PAGE_SIZE = 50

export const ORIGIN_BYS: OriginBy[] = ['group', 'split', 'single']
export const ORIGIN_BY_NAMES: Record<OriginBy, string> = { group: '원문 칸', split: '나누기', single: '문서 하나' }

export const ORIGIN_SORTS: OriginSort[] = ['parts', 'queries', 'number']
export const ORIGIN_SORT_NAMES: Record<OriginSort, string> = {
  parts: '조각 많은 순',
  queries: '정답 질의 많은 순',
  number: '번호 순',
}

function one(value: LocationQuery[string]): string | null {
  const first = Array.isArray(value) ? value[0] : value
  return typeof first === 'string' ? first : null
}

function readPrefixed<K extends string>(
  value: string | null,
  kinds: Record<string, K>,
): { kind: K; id: number } | null {
  const match = value?.match(/^([a-z])(\d+)$/)
  if (!match) return null
  const kind = kinds[match[1]]
  const id = Number(match[2])
  return kind && Number.isSafeInteger(id) && id > 0 ? { kind, id } : null
}

export function readCorpusQuery(query: LocationQuery): CorpusQuery {
  const list = one(query.list) === 'queries' ? 'queries' : 'origins'
  const by = one(query.by) as OriginBy | null
  const sort = one(query.sort) as OriginSort | null
  const shape = one(query.shape) as AnswerShape | null
  const page = Number(one(query.page) ?? '1')
  return {
    list,
    q: one(query.q) ?? '',
    by: by && ORIGIN_BYS.includes(by) ? by : null,
    sort: sort && ORIGIN_SORTS.includes(sort) ? sort : 'parts',
    shape: shape && ANSWER_SHAPES.includes(shape) ? shape : null,
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
    pick: readPrefixed(one(query.pick), { o: 'origin', q: 'query' }),
    open: readPrefixed(one(query.open), { d: 'document', q: 'query' }),
  }
}

export function writeCorpusQuery(state: CorpusQuery): LocationQueryRaw {
  const query: LocationQueryRaw = {}
  if (state.list !== 'origins') query.list = state.list
  if (state.q) query.q = state.q
  if (state.by) query.by = state.by
  if (state.sort !== 'parts') query.sort = state.sort
  if (state.shape) query.shape = state.shape
  if (state.page > 1) query.page = String(state.page)
  if (state.pick) query.pick = `${state.pick.kind === 'origin' ? 'o' : 'q'}${state.pick.id}`
  if (state.open) query.open = `${state.open.kind === 'document' ? 'd' : 'q'}${state.open.id}`
  return query
}
