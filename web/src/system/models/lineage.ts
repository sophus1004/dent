// 계보 화면의 줄과 줄기. 판 · 접힌 판들 · 출발 모델을 새것부터 줄로 두고(출발 모델은 그 나무의 맨 아래),
// 깃 그래프처럼 줄기(lane)를 매긴다. 선은 '가중치를 이어받음' 하나만이고 부모는 하나뿐이라 갈라지기만 한다.
// 나무는 베이스 모델(출발 모델)마다 하나이고, 화면은 깃에서 저장소를 고르듯 나무 하나를 골라 본다.
// 판이 든 나무는 부모를 따라 올라간 맨 위 판의 베이스 모델이다.
// 처음부터 학습한 끝 판이 한 데이터셋에 여럿이면 한 줄로 접는다(쓰는 판 · 가장 좋은 판 · 고른 판 · 학습 중인 판은 접지 않는다).
import type { LineageRead, LineageVersionRead } from '@/system/types'

export type RowKind = 'root' | 'version' | 'group'

export interface LineageRow {
  // 줄 열쇠: v:<판 번호> · g:<출발 모델>:<데이터셋> · r:<출발 모델>
  key: string
  kind: RowKind
  // 부모 줄 열쇠(출발 모델은 없음)
  parent: string | null
  // 출발 모델 이름
  root: string
  // 판 줄이면 그 판, 접힌 줄이면 그 판들
  version: LineageVersionRead | null
  members: LineageVersionRead[]
  // 차례를 정하는 때(ms)
  time: number
}

export interface LineageFilter {
  // 보는 나무(출발 모델)
  root: string | null
  // 데이터셋 하나만
  datasetId: number | null
  // 판 · 데이터셋 이름에 든 글
  query: string
  // 초점: 이 줄의 조상 · 자손만
  focus: string | null
}

// 학습이 기다리거나 도는 판
const ACTIVE_STATUSES = new Set(['queued', 'running'])

// 처음부터 학습한 끝 판이 이 수 이상이면 접는다
const GROUP_MIN = 2

// 접힌 줄 이름에 판 번호를 이만큼까지 적고 나머지는 '외 n'
const GROUP_NAME_NUMBERS = 4

export const versionKey = (id: number): string => `v:${id}`
export const rootKey = (name: string): string => `r:${name}`
const groupKey = (root: string, datasetId: number): string => `g:${root}:${datasetId}`

function timeOf(version: LineageVersionRead): number {
  return Date.parse(version.finished_at ?? version.created_at)
}

export interface TreeSummary {
  // 출발 모델 이름 · 출처(builtin · other)
  name: string
  source: string
  // 이 나무의 판 · 이어 학습한 판 · 데이터셋 · 쓰는 판 수
  versions: number
  continued: number
  datasets: number
  used: number
}

/** 판이 든 나무(출발 모델): 부모를 따라 올라간 맨 위 판의 베이스 모델. */
export function treeOf(version: LineageVersionRead, byId: Map<number, LineageVersionRead>): string {
  let current = version
  const seen = new Set<number>([version.id])
  while (current.parent_id !== null && byId.has(current.parent_id) && !seen.has(current.parent_id)) {
    seen.add(current.parent_id)
    current = byId.get(current.parent_id) as LineageVersionRead
  }
  return current.base_model
}

/** 나무마다 수, 판이 많은 나무부터(같으면 이름 순). 판이 없는 출발 모델은 뺀다. */
export function treeSummaries(data: LineageRead): TreeSummary[] {
  const byId = new Map(data.versions.map((version) => [version.id, version]))
  const groups = new Map<string, LineageVersionRead[]>()
  for (const version of data.versions) {
    const tree = treeOf(version, byId)
    groups.set(tree, [...(groups.get(tree) ?? []), version])
  }
  return [...groups]
    .map(([name, versions]) => ({
      name,
      source: data.roots.find((root) => root.name === name)?.source ?? 'other',
      versions: versions.length,
      continued: versions.filter((version) => version.parent_id !== null).length,
      datasets: new Set(versions.map((version) => version.dataset_id)).size,
      used: versions.filter((version) => version.is_used).length,
    }))
    .sort((a, b) => b.versions - a.versions || a.name.localeCompare(b.name))
}

/** 판 · 접힌 판들 · 출발 모델 줄(차례 없음). expanded에 든 접힌 줄은 펼친다. */
export function buildRows(data: LineageRead, picked: string | null, expanded: Set<string>, folding: boolean): LineageRow[] {
  const byId = new Map(data.versions.map((version) => [version.id, version]))
  const trees = new Map(data.versions.map((version) => [version.id, treeOf(version, byId)]))
  const treeName = (version: LineageVersionRead): string => trees.get(version.id) ?? version.base_model
  const parentKeyOf = (version: LineageVersionRead): string =>
    version.parent_id !== null && byId.has(version.parent_id) ? versionKey(version.parent_id) : rootKey(treeName(version))
  const withChildren = new Set(
    data.versions.filter((version) => version.parent_id !== null && byId.has(version.parent_id)).map((version) => version.parent_id as number),
  )

  const buckets = new Map<string, LineageVersionRead[]>()
  for (const version of data.versions) {
    if (!folding) break
    const isFromScratchEnd = parentKeyOf(version) === rootKey(treeName(version)) && !withChildren.has(version.id)
    const isPlain = !version.is_used && !version.is_best && !ACTIVE_STATUSES.has(version.status) && versionKey(version.id) !== picked
    const key = groupKey(treeName(version), version.dataset_id)
    if (!isFromScratchEnd || !isPlain || expanded.has(key)) continue
    buckets.set(key, [...(buckets.get(key) ?? []), version])
  }

  const rows: LineageRow[] = []
  const folded = new Set<number>()
  for (const [key, members] of buckets) {
    if (members.length < GROUP_MIN) continue
    for (const member of members) folded.add(member.id)
    const first = members[0] as LineageVersionRead
    rows.push({
      key,
      kind: 'group',
      parent: rootKey(treeName(first)),
      root: treeName(first),
      version: null,
      members: [...members].sort((a, b) => a.number - b.number),
      time: Math.max(...members.map(timeOf)),
    })
  }
  for (const version of data.versions) {
    if (folded.has(version.id)) continue
    rows.push({
      key: versionKey(version.id),
      kind: 'version',
      parent: parentKeyOf(version),
      root: treeName(version),
      version,
      members: [],
      time: timeOf(version),
    })
  }
  for (const name of new Set(rows.map((row) => row.root))) {
    const times = rows.filter((row) => row.root === name).map((row) => row.time)
    // 출발 모델은 그 나무의 가장 오래된 판 바로 아래
    rows.push({ key: rootKey(name), kind: 'root', parent: null, root: name, version: null, members: [], time: Math.min(...times) - 1 })
  }
  return rows
}

/** 줄 열쇠 → 줄 */
export function rowMap(rows: LineageRow[]): Map<string, LineageRow> {
  return new Map(rows.map((row) => [row.key, row]))
}

/** 조상 열쇠들(출발 모델까지, 자기 포함). */
export function ancestorsOf(key: string, byKey: Map<string, LineageRow>): string[] {
  const chain: string[] = []
  let current: string | null = key
  while (current !== null && byKey.has(current)) {
    chain.push(current)
    current = byKey.get(current)?.parent ?? null
  }
  return chain.reverse()
}

/** 자손 열쇠들(자기 빼고). */
export function descendantsOf(key: string, rows: LineageRow[]): Set<string> {
  const children = new Map<string, string[]>()
  for (const row of rows) {
    if (row.parent !== null) children.set(row.parent, [...(children.get(row.parent) ?? []), row.key])
  }
  const found = new Set<string>()
  const stack = [...(children.get(key) ?? [])]
  while (stack.length) {
    const next = stack.pop() as string
    found.add(next)
    stack.push(...(children.get(next) ?? []))
  }
  return found
}

/** 줄 이름: 판 '데이터셋 #n' · 접힌 판들 '데이터셋 #1 · #3' · 출발 모델 이름. */
export function rowName(row: LineageRow): string {
  if (row.kind === 'root') return row.root
  if (row.kind === 'version' && row.version) return `${row.version.dataset_name} #${row.version.number}`
  const numbers = row.members.map((member) => `#${member.number}`)
  const shown = numbers.slice(0, GROUP_NAME_NUMBERS).join(' · ')
  const rest = numbers.length - GROUP_NAME_NUMBERS
  return `${row.members[0]?.dataset_name ?? ''} ${shown}${rest > 0 ? ` 외 ${rest}` : ''}`
}

/** 남길 줄(새것부터): 조건에 맞는 줄과 그 조상(나무가 끊기지 않게). 초점이면 그 줄의 조상 · 자손만. */
export function visibleRows(rows: LineageRow[], filter: LineageFilter): LineageRow[] {
  const byKey = rowMap(rows)
  const query = filter.query.trim().toLowerCase()
  const datasetsOf = (row: LineageRow): number[] =>
    row.version ? [row.version.dataset_id] : row.members.map((member) => member.dataset_id)
  const isMatch = (row: LineageRow): boolean => {
    if (row.kind === 'root') return false
    if (filter.root !== null && row.root !== filter.root) return false
    if (filter.datasetId !== null && !datasetsOf(row).includes(filter.datasetId)) return false
    return !query || rowName(row).toLowerCase().includes(query)
  }
  let keep = new Set<string>()
  for (const row of rows) {
    if (isMatch(row)) for (const key of ancestorsOf(row.key, byKey)) keep.add(key)
  }
  const isFiltering = filter.datasetId !== null || query !== ''
  if (!isFiltering) keep = new Set(rows.filter((row) => filter.root === null || row.root === filter.root).map((row) => row.key))
  if (filter.focus !== null && byKey.has(filter.focus)) {
    const focus = new Set([...ancestorsOf(filter.focus, byKey), ...descendantsOf(filter.focus, rows)])
    keep = new Set([...keep].filter((key) => focus.has(key)))
  }
  return rows.filter((row) => keep.has(row.key)).sort((a, b) => b.time - a.time || a.key.localeCompare(b.key))
}

/** 줄기 매기기(깃 로그처럼): 줄마다 자기를 기다리는 줄기 가운데 가장 왼쪽을 쓰고, 그 줄기는 부모를 기다린다. */
export function assignLanes(rows: LineageRow[]): { lanes: Map<string, number>; count: number } {
  const present = new Set(rows.map((row) => row.key))
  const waiting: (string | null)[] = []
  const lanes = new Map<string, number>()
  for (const row of rows) {
    const mine = waiting.flatMap((expect, index) => (expect === row.key ? [index] : []))
    let lane: number
    if (mine.length) {
      lane = mine[0] as number
      // 같은 부모를 기다리던 다른 줄기는 여기서 끝난다(갈라진 자리)
      for (const index of mine.slice(1)) waiting[index] = null
    } else {
      lane = waiting.indexOf(null)
      if (lane === -1) {
        lane = waiting.length
        waiting.push(null)
      }
    }
    lanes.set(row.key, lane)
    waiting[lane] = row.parent !== null && present.has(row.parent) ? row.parent : null
  }
  return { lanes, count: Math.max(1, waiting.length) }
}

/** 한 일 한 줄: '처음부터' · '#2에서 이어' · '고객 문의 #4에서 이어' + 상태. */
export function howText(row: LineageRow, byKey: Map<string, LineageRow>): string {
  if (row.kind === 'root') return '출발 모델'
  if (row.kind === 'group') {
    const allGone = row.members.every((member) => !member.has_files)
    return ['처음부터', `판 ${row.members.length}`, allGone ? '파일 지움' : ''].filter(Boolean).join(' · ')
  }
  const version = row.version as LineageVersionRead
  const parent = row.parent !== null ? byKey.get(row.parent)?.version : null
  const parts = [parent ? `${parent.dataset_id === version.dataset_id ? '' : `${parent.dataset_name} `}#${parent.number}에서 이어` : '처음부터']
  if (version.status === 'failed') parts.push('실패')
  else if (version.status === 'stopped') parts.push('멈춤')
  else if (ACTIVE_STATUSES.has(version.status)) parts.push('학습 중')
  else if (!version.has_files) parts.push('파일 지움')
  if (version.kept === false) parts.push('되돌림')
  return parts.join(' · ')
}

/** 부모 대비 점수 차. 부모가 다른 데이터셋이면(라벨이 다름) 견주지 않는다. */
export function deltaOf(row: LineageRow, byKey: Map<string, LineageRow>): number | null {
  const version = row.version
  const parent = row.parent !== null ? byKey.get(row.parent)?.version : null
  if (!version || !parent || version.score === null || parent.score === null) return null
  if (parent.dataset_id !== version.dataset_id) return null
  return version.score - parent.score
}

/** 점수 차 글: +0.007 · −0.005 */
export function deltaText(delta: number): string {
  return `${delta >= 0 ? '+' : '−'}${Math.abs(delta).toFixed(3)}`
}

/** 판 하나가 학습 중인지(기다리거나 도는 중) */
export function isActive(version: LineageVersionRead): boolean {
  return ACTIVE_STATUSES.has(version.status)
}
