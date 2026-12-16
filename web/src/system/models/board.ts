// 리더보드(데이터셋 화면, 분류는 모델 모드의 버전 탭): 같은 데이터(지문)로 학습한 버전들을 지표 순서대로 한 줄씩 세운다.
// 판정이나 베이스 모델로 묶지 않는다. 다 학습하지 못한 버전(실패 · 멈춤 · 학습 중)은 순위 없이 맨 아래.
// 지문이 없는 버전(지문을 적기 전에 끝난 버전)은 그보다 먼저 만든 가장 가까운 버전의 데이터로 둔다.
import { rateText } from '@/system/format'
import type { GraphVersionRead } from '@/system/types'

export type SortDir = 'desc' | 'asc'

export interface BoardSort {
  // 정렬할 지표 이름(열 이름)
  column: string
  dir: SortDir
}

export interface DataGroup {
  // 데이터 지문(모르면 'none')
  key: string
  // 버전들, 만든 차례대로
  versions: GraphVersionRead[]
  // 첫 버전 · 마지막 버전의 때(ms)
  first: number
  last: number
  // 가장 좋은 점수(모듈의 주 지표)
  best: number | null
}

export interface BoardRow {
  version: GraphVersionRead
  // 순위(같은 값은 같은 순위). 다 학습하지 못했으면 null
  rank: number | null
  // 접어서 이 줄에 넣은 이어 학습 버전들
  folded: GraphVersionRead[]
}

export interface SettingPart {
  text: string
  // 자동과 다른 값(이어 학습이면 부모 버전과 다른 값)
  strong: boolean
}

// 지문을 모르는 데이터 묶음의 열쇠
const UNKNOWN_KEY = 'none'

// 모듈이 지표를 적지 않았을 때의 열(버전 점수 하나)
const SCORE_COLUMN = 'Score'

// 둘째 줄에 적는 설정: 열쇠 · 이름
const SETTING_NAMES: [string, string][] = [
  ['lr', '학습률'],
  ['epochs', '에폭'],
  ['batch', '배치'],
  ['negatives', '오답'],
]

// 주 지표가 버전 점수와 같은지 볼 때 허용하는 차(지표는 소수 넷째 자리까지 적는다)
const SCORE_TOLERANCE = 1e-6

function timeOf(version: GraphVersionRead): number {
  return Date.parse(version.created_at)
}

/** 데이터셋 하나의 버전을 데이터 지문으로 묶는다. 가장 최근 묶음부터. */
export function dataGroups(versions: GraphVersionRead[]): DataGroup[] {
  const ordered = [...versions].sort((a, b) => timeOf(a) - timeOf(b) || a.number - b.number)
  const groups = new Map<string, GraphVersionRead[]>()
  let previous: string | null = null
  for (const version of ordered) {
    const key: string = version.data_key ?? previous ?? UNKNOWN_KEY
    groups.set(key, [...(groups.get(key) ?? []), version])
    previous = key
  }
  return [...groups]
    .map(([key, members]) => {
      const scores = members.flatMap((member) => (member.score !== null && member.status === 'done' ? [member.score] : []))
      return {
        key,
        versions: members,
        first: timeOf(members[0] as GraphVersionRead),
        last: Math.max(...members.map(timeOf)),
        best: scores.length ? Math.max(...scores) : null,
      }
    })
    .sort((a, b) => b.last - a.last)
}

/** 열 이름들: 지표가 있는 버전에서 처음 나온 차례대로. 지표가 없으면 버전 점수 하나. */
export function boardColumns(versions: GraphVersionRead[]): string[] {
  const names: string[] = []
  for (const version of versions) {
    for (const item of version.board) if (!names.includes(item.name)) names.push(item.name)
  }
  return names.length ? names : [SCORE_COLUMN]
}

/** 버전 하나의 지표 값. 없으면 null. */
export function valueOf(version: GraphVersionRead, column: string): number | null {
  if (column === SCORE_COLUMN) return version.score
  return version.board.find((item) => item.name === column)?.value ?? null
}

/** 주 지표 열: 버전 점수(모듈의 주 지표: 분류 F1 · 검색 nDCG@10)와 값이 같은 열. 가를 수 없으면 마지막 열. */
export function mainColumn(versions: GraphVersionRead[]): string {
  const columns = boardColumns(versions)
  const scored = versions.filter((version) => version.status === 'done' && version.score !== null)
  const matched = columns.find(
    (column) =>
      scored.length > 0 &&
      scored.every((version) => {
        const value = valueOf(version, column)
        return value !== null && Math.abs(value - (version.score as number)) < SCORE_TOLERANCE
      }),
  )
  return matched ?? columns[columns.length - 1] ?? ''
}

/** 기본 정렬: 주 지표 큰 것부터. */
export function defaultSort(versions: GraphVersionRead[]): BoardSort {
  return { column: mainColumn(versions), dir: 'desc' }
}

/** 리더보드 줄: 정렬한 지표 순서대로, 순위가 없는 버전은 맨 아래(새것부터). fold면 이어 학습 버전을 부모 줄에 접는다. */
export function boardRows(group: DataGroup, sort: BoardSort, fold: boolean): BoardRow[] {
  const inGroup = new Map(group.versions.map((version) => [version.id, version]))
  // 접을 때는 같은 데이터 안의 가장 위 조상 줄에 넣는다
  const topOf = (version: GraphVersionRead): GraphVersionRead => {
    let current = version
    const seen = new Set([version.id])
    while (current.parent_id !== null && inGroup.has(current.parent_id) && !seen.has(current.parent_id)) {
      seen.add(current.parent_id)
      current = inGroup.get(current.parent_id) as GraphVersionRead
    }
    return current
  }
  const folded = new Map<number, GraphVersionRead[]>()
  const shown = group.versions.filter((version) => {
    const top = fold ? topOf(version) : version
    if (top.id === version.id) return true
    folded.set(top.id, [...(folded.get(top.id) ?? []), version])
    return false
  })
  const sign = sort.dir === 'desc' ? 1 : -1
  const ranked = shown
    .filter((version) => version.status === 'done' && valueOf(version, sort.column) !== null)
    .sort((a, b) => sign * ((valueOf(b, sort.column) as number) - (valueOf(a, sort.column) as number)) || a.number - b.number)
  const rest = shown.filter((version) => !ranked.includes(version)).sort((a, b) => b.number - a.number)
  return [
    ...ranked.map((version) => {
      const value = valueOf(version, sort.column) as number
      const better = ranked.filter((other) => sign * ((valueOf(other, sort.column) as number) - value) > 0).length
      return { version, rank: better + 1, folded: folded.get(version.id) ?? [] }
    }),
    ...rest.map((version) => ({ version, rank: null, folded: folded.get(version.id) ?? [] })),
  ]
}

function settingValue(key: string, value: unknown): string {
  if (typeof value !== 'number') return '—'
  // 학습률은 학습 준비 화면과 같은 지수 모양(2e-5)
  return key === 'lr' ? rateText(value) : String(value)
}

/** 둘째 줄의 설정 값들. 진하게: 이어 학습이면 부모 버전과 다른 값, 처음부터면 사람이 직접 정한 값(자동과 다름). */
export function settingParts(version: GraphVersionRead, parent: GraphVersionRead | null): SettingPart[] {
  const manual = Array.isArray(version.settings.manual) ? (version.settings.manual as unknown[]) : []
  return SETTING_NAMES.filter(([key]) => key in version.settings).map(([key, name]) => ({
    text: `${name} ${settingValue(key, version.settings[key])}`,
    strong: parent ? parent.settings[key] !== version.settings[key] : manual.includes(key),
  }))
}

/** 모든 버전이 같은 설정 한 줄: '최대 길이 48토큰 · 5폴드' (버전마다 다른 칸은 뺀다). */
export function commonSettings(versions: GraphVersionRead[]): string {
  const same = (key: string): number | null => {
    const values = new Set(versions.map((version) => version.settings[key]))
    const [only] = [...values]
    return values.size === 1 && typeof only === 'number' ? only : null
  }
  const parts: string[] = []
  const maxLen = same('max_len')
  const docLen = same('doc_max_len')
  // 검색 임베딩은 질의 · 문서 길이가 따로다(max_len은 질의)
  if (docLen !== null) parts.push(`질의 ${maxLen ?? '—'} · 문서 ${docLen}토큰`)
  else if (maxLen !== null) parts.push(`최대 길이 ${maxLen}토큰`)
  const folds = same('folds')
  if (folds !== null) parts.push(`K-Fold ${folds}폴드`)
  return parts.join(' · ')
}

/** 베이스 모델 짧은 이름: 'BAAI/bge-m3' → 'bge-m3'. */
export function shortBase(name: string): string {
  return name.split('/').pop() ?? name
}

/** 다시 만들 때 드는 시간(초): 이어 학습이면 부모 버전까지 더한다. 하나라도 모르면 null. */
export function totalSeconds(version: GraphVersionRead, byId: Map<number, GraphVersionRead>): number | null {
  let sum = 0
  let current: GraphVersionRead | undefined = version
  const seen = new Set<number>()
  while (current) {
    if (current.seconds === null) return null
    sum += current.seconds
    seen.add(current.id)
    current = current.parent_id !== null && !seen.has(current.parent_id) ? byId.get(current.parent_id) : undefined
  }
  return sum
}

function fasterFirst(a: GraphVersionRead, b: GraphVersionRead, byId: Map<number, GraphVersionRead>): number {
  const left = totalSeconds(a, byId) ?? Number.POSITIVE_INFINITY
  const right = totalSeconds(b, byId) ?? Number.POSITIVE_INFINITY
  return left - right || a.number - b.number
}

/** 1위: 주 지표(기본 정렬 열)가 가장 큰 다 학습한 버전. 같으면 빠른 버전. */
export function topOf(group: DataGroup, byId: Map<number, GraphVersionRead>): GraphVersionRead | null {
  const column = mainColumn(group.versions)
  const done = group.versions.filter((version) => version.status === 'done' && valueOf(version, column) !== null)
  return (
    [...done].sort((a, b) => (valueOf(b, column) as number) - (valueOf(a, column) as number) || fasterFirst(a, b, byId))[0] ?? null
  )
}

/** 권함: 1위와 우연과 가를 수 없는 버전(1위 포함) 가운데 다시 만드는 시간이 가장 짧은 버전. */
export function recommendOf(
  top: GraphVersionRead,
  sameNumbers: Set<number>,
  group: DataGroup,
  byId: Map<number, GraphVersionRead>,
): GraphVersionRead {
  const candidates = group.versions.filter((version) => version.id === top.id || sameNumbers.has(version.number))
  return [...candidates].sort((a, b) => fasterFirst(a, b, byId))[0] ?? top
}
