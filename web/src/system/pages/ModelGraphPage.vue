<!--
  모델 그래프 (#/models/graph?tree=…&pick=…): 베이스 모델(나무) 하나에서 가중치를 이어받은 판들을 깃 그래프처럼 넓게 본다.
  깃에서 저장소를 고르듯 나무를 하나 골라 본다(모든 나무를 한꺼번에 보지 않는다). 곁 패널의 [그래프 보기]로 들어온다.
  머리의 [베이스 모델 | 데이터셋]으로 기준을 바꾼다. 데이터셋 기준(?view=data&dataset=…&data=…)은 같은 데이터로 학습한 판들의
  리더보드(BoardTable)다: 판정 · 모델로 묶지 않고 지표 순서대로 한 줄씩, 줄을 누르면 같은 자세히(GraphDetail).
  위에 결론(BoardSummary: 1위 · 권함), [그림]을 켜면 그림 한 장(BoardChart: 점수 × 시간 · 에폭마다),
  [견주기]로 두 판을 골라 오른쪽에 견주기(ComparePanel, ?compare=<앞 판>,<뒤 판>).
  [판 | 문장]의 문장(?by=items)은 판 N개가 문장마다 맞혔는지(ItemBoard: k/N · 라벨 의심 · 흔들림)와 오른쪽 문장 패널(ItemPanel: 정답 바꾸기).
  견주기 · 권함은 판의 모듈이 준다(DentModule.versions). 없는 모듈은 리더보드만.
    틀      열려 있는 동안 사이드바는 아이콘 줄로 접힌다(넓게 쓰는 화면, layout/rail.ts의 useWideScreen)
    위      [← 모델] 그래프 · [베이스 모델 ▾](저장소 고르기처럼: 나무마다 판 · 데이터셋 · 이어 학습) · 판 n · 이어 학습 n · 데이터셋 n · 쓰는 판 n
    거르기  데이터셋 · 찾기 · [초점](고른 판의 조상 · 자손만) · [접기](처음부터 학습한 끝 판을 데이터셋마다 한 줄로) · [견주기]
    본문    깃 그래프 표(GraphTable) + 오른쪽 자세히(GraphDetail, 고른 줄이 있을 때) + 알림 줄
  보는 나무는 ?tree=, 없으면 고른 판의 나무, 그것도 없으면 판이 가장 많은 나무. 고른 줄은 ?pick=(v:<판 번호> · r:<베이스 모델>).
  접힌 줄을 누르면 펼치고 그 가운데 가장 새 판을 고른다. Esc는 고르기를 푼다.
  GET /api/v1/models/graph. 판 기록 지우기는 이 화면의 자세히에만 있다.
-->
<script setup lang="ts">
import { ArrowLeft, Box, ChartScatter, Check, ChevronDown, Crosshair, FoldVertical, GitCompareArrows, GitFork, Search } from '@lucide/vue'
import { useEventListener } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { getGraph } from '@/system/api'
import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import TopBar from '@/system/layout/TopBar.vue'
import { useWideScreen } from '@/system/layout/rail'
import { type BoardSort, boardColumns, dataGroups, datasetChoices, defaultSort, topOf, valueOf } from '@/system/models/board'
import BoardChart from '@/system/models/BoardChart.vue'
import BoardSummary from '@/system/models/BoardSummary.vue'
import BoardTable from '@/system/models/BoardTable.vue'
import ComparePanel from '@/system/models/ComparePanel.vue'
import {
  ancestorsOf,
  assignLanes,
  buildRows,
  descendantsOf,
  rowMap,
  treeSummaries,
  versionKey,
  visibleRows,
} from '@/system/models/graph'
import GraphDetail from '@/system/models/GraphDetail.vue'
import GraphTable from '@/system/models/GraphTable.vue'
import ItemBoard from '@/system/models/ItemBoard.vue'
import ItemPanel from '@/system/models/ItemPanel.vue'
import { useAgreement } from '@/system/models/useAgreement'
import { useModules } from '@/system/module'
import type { GraphRead, VersionItemRead, VersionItemsRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from '@/system/ui/dropdown-menu'
import { Input } from '@/system/ui/input'
import { NativeSelect } from '@/system/ui/native-select'
import { Segmented } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

useWideScreen()

const route = useRoute()
const router = useRouter()

const data = ref<GraphRead | null>(null)
const error = ref<string | null>(null)
const datasetId = ref<string | null>(null)
const query = ref('')
const focusing = ref(false)
const folding = ref(true)
const expanded = ref<Set<string>>(new Set())
let controller: AbortController | null = null

const picked = computed(() => (typeof route.query.pick === 'string' ? route.query.pick : null))

// 기준: graph(베이스 모델, 깃 그래프) · data(데이터셋, 리더보드)
const VIEW_OPTIONS = [
  { value: 'graph', label: '베이스 모델' },
  { value: 'data', label: '데이터셋' },
]
const view = computed({
  get: () => (route.query.view === 'data' ? 'data' : 'graph'),
  set: (value: string) => {
    void router.replace({ query: { ...route.query, view: value === 'data' ? 'data' : undefined } })
  },
})

const rows = computed(() => (data.value ? buildRows(data.value, picked.value, expanded.value, folding.value) : []))
const byKey = computed(() => rowMap(rows.value))
// 주소의 고른 줄. 보는 나무에 든 것만 고른 줄로 친다(다른 나무의 판이면 고르지 않은 것으로).
const pickCandidate = computed(() => (picked.value ? byKey.value.get(picked.value) ?? null : null))
// 나무마다 수(판이 많은 나무부터) · 보는 나무: ?tree= → 고른 판의 나무 → 판이 가장 많은 나무
const trees = computed(() => (data.value ? treeSummaries(data.value) : []))
const tree = computed(() => {
  const asked = typeof route.query.tree === 'string' ? route.query.tree : null
  if (asked && trees.value.some((item) => item.name === asked)) return asked
  return pickCandidate.value?.root ?? trees.value[0]?.name ?? null
})
const pickedRow = computed(() => (pickCandidate.value?.root === tree.value ? pickCandidate.value : null))
const treeInfo = computed(() => trees.value.find((item) => item.name === tree.value) ?? null)

const shown = computed(() =>
  visibleRows(rows.value, {
    root: tree.value,
    datasetId: datasetId.value === null ? null : Number(datasetId.value),
    query: query.value,
    focus: focusing.value && pickedRow.value ? pickedRow.value.key : null,
  }),
)
const layout = computed(() => assignLanes(shown.value))
const path = computed(() => new Set(pickedRow.value ? ancestorsOf(pickedRow.value.key, byKey.value) : []))
const down = computed(() => (pickedRow.value ? descendantsOf(pickedRow.value.key, rows.value) : new Set<string>()))

function treeText(item: { versions: number; continued: number; datasets: number }): string {
  return [`판 ${fmt(item.versions)}`, `이어 학습 ${fmt(item.continued)}`, `데이터셋 ${fmt(item.datasets)}`].join(' · ')
}

// 이 나무의 데이터셋(거르기)
const datasets = computed(() => {
  const seen = new Map<number, string>()
  for (const row of rows.value) {
    if (row.root !== tree.value) continue
    for (const version of row.version ? [row.version] : row.members) seen.set(version.dataset_id, version.dataset_name)
  }
  return [...seen].sort((a, b) => a[1].localeCompare(b[1]))
})

const backLink = computed(() => {
  const version = pickedRow.value?.version
  return version ? { path: '/models', query: { model: `trained:${version.dataset_id}` } } : { path: '/models' }
})

function pick(key: string | null): void {
  void router.replace({ query: { ...route.query, tree: tree.value ?? undefined, pick: key ?? undefined } })
  if (key === null) focusing.value = false
}

// 나무를 바꾸면 고르기 · 거르기를 비우고 그 나무의 베이스 모델에서 본다
function chooseTree(name: string): void {
  datasetId.value = null
  query.value = ''
  focusing.value = false
  void router.replace({ query: { tree: name, pick: undefined } })
}

// 접힌 줄을 누르면 펼치고 그 가운데 가장 새 판을 고른다(접힌 줄 열쇠는 펼치면 없어진다).
function expand(key: string): void {
  const group = byKey.value.get(key)
  expanded.value = new Set([...expanded.value, key])
  const latest = group?.members.reduce((a, b) => (Date.parse(a.finished_at ?? a.created_at) >= Date.parse(b.finished_at ?? b.created_at) ? a : b))
  pick(latest ? versionKey(latest.id) : null)
}

function onPick(key: string): void {
  if (byKey.value.get(key)?.kind === 'group') return
  pick(key === picked.value ? null : key)
}

function toggleFolding(): void {
  folding.value = !folding.value
  expanded.value = new Set()
}

// ---------- 데이터셋 기준(리더보드) ----------

// 자세히는 접지 않은 모든 판의 줄에서 찾는다(그래프의 접힌 줄과 상관없이)
const allRows = computed(() => (data.value ? buildRows(data.value, picked.value, new Set(), false) : []))
const allByKey = computed(() => rowMap(allRows.value))
const byId = computed(() => new Map((data.value?.versions ?? []).map((version) => [version.id, version])))
const choices = computed(() => (data.value ? datasetChoices(data.value) : []))
// 보는 데이터셋: ?dataset= → 고른 판의 데이터셋 → 가장 최근에 학습한 데이터셋
const boardDatasetId = computed(() => {
  const asked = Number(route.query.dataset)
  if (choices.value.some((choice) => choice.id === asked)) return asked
  return allByKey.value.get(picked.value ?? '')?.version?.dataset_id ?? choices.value[0]?.id ?? null
})
const boardChoice = computed(() => choices.value.find((choice) => choice.id === boardDatasetId.value) ?? null)
const groups = computed(() => dataGroups((data.value?.versions ?? []).filter((version) => version.dataset_id === boardDatasetId.value)))
// 보는 데이터 묶음: ?data= → 고른 판의 묶음 → 가장 최근 묶음
const group = computed(() => {
  const asked = typeof route.query.data === 'string' ? route.query.data : null
  const pickedId = allByKey.value.get(picked.value ?? '')?.version?.id
  return (
    groups.value.find((item) => item.key === asked) ??
    groups.value.find((item) => item.versions.some((version) => version.id === pickedId)) ??
    groups.value[0] ??
    null
  )
})
const sort = ref<BoardSort>({ column: '', dir: 'desc' })
const fold = ref(false)
const extras = ref<string[]>([])
const base = ref<string | null>(null)
// 데이터셋 · 데이터를 바꾸면 정렬은 그 데이터의 주 지표로, 베이스 모델 거르기는 비운다
watch(
  () => group.value?.key,
  () => {
    const columns = group.value ? boardColumns(group.value.versions) : []
    if (!columns.includes(sort.value.column)) sort.value = defaultSort(columns)
    base.value = null
  },
  { immediate: true },
)
const boardPicked = computed(() => {
  const row = allByKey.value.get(picked.value ?? '')
  return row?.version && row.version.dataset_id === boardDatasetId.value ? row : null
})

// 견주기 · 권함: 이 데이터셋 판의 모듈이 준다
const modules = useModules()
const tools = computed(() => {
  const module = group.value?.versions[0]?.module
  return modules.find((item) => item.id === module)?.versions ?? null
})
const boardTop = computed(() => (group.value ? topOf(group.value, byId.value) : null))
const { verdicts, error: agreementError } = useAgreement(group, boardTop, tools)
const showChart = ref(false)

// [판 | 문장]: 판(리더보드) · 문장(판 N개가 항목마다 맞혔는지, 견주기가 있는 모듈만)
const BY_OPTIONS = computed(() => [
  { value: 'versions', label: '판' },
  { value: 'items', label: tools.value?.itemName ?? '항목' },
])
const by = computed({
  get: () => (route.query.by === 'items' && tools.value ? 'items' : 'versions'),
  set: (value: string) => {
    pickedItem.value = null
    void router.replace({ query: { ...route.query, by: value === 'items' ? 'items' : undefined, pick: undefined, compare: undefined } })
  },
})
const itemKind = ref('wrong')
const itemSet = ref('eval')
const itemReload = ref(0)
const pickedItem = ref<{ item: VersionItemRead; labels: VersionItemsRead['labels'] } | null>(null)
// 칸이 될 판들: 이 데이터의 다 학습한 판, 리더보드 순위 차례(주 지표 큰 것부터)
const rankedVersions = computed(() => {
  const versions = group.value?.versions ?? []
  const column = defaultSort(boardColumns(versions)).column
  return versions
    .filter((version) => version.status === 'done' && valueOf(version, column) !== null)
    .sort((a, b) => (valueOf(b, column) as number) - (valueOf(a, column) as number) || a.number - b.number)
})
watch(
  () => [boardDatasetId.value, group.value?.key, itemSet.value],
  () => {
    pickedItem.value = null
  },
)

function pickItem(item: VersionItemRead, labels: VersionItemsRead['labels']): void {
  pickedItem.value = pickedItem.value?.item.record_id === item.record_id ? null : { item, labels }
}

function relabeled(label: string): void {
  if (pickedItem.value) pickedItem.value = { ...pickedItem.value, item: { ...pickedItem.value.item, current_label: label } }
  itemReload.value += 1
}
const comparing = ref(false)
const chosen = ref<number[]>([])
// 견주는 두 판: ?compare=<앞 판 번호>,<뒤 판 번호> (이 데이터 묶음의 다 학습한 판만)
const comparePair = computed(() => {
  const asked = typeof route.query.compare === 'string' ? route.query.compare.split(',').map(Number) : []
  const find = (number: number | undefined) => group.value?.versions.find((version) => version.number === number && version.status === 'done')
  const [first, second] = [find(asked[0]), find(asked[1])]
  return first && second && first.id !== second.id ? { a: first, b: second } : null
})
// 자세히의 [#n와 견주기]: 같은 데이터의 쓰는 판과
const usedInGroup = computed(() => group.value?.versions.find((version) => version.is_used && version.status === 'done') ?? null)
const compareWith = computed(() => {
  const version = boardPicked.value?.version
  const used = usedInGroup.value
  const canCompare = tools.value !== null && version?.status === 'done' && used !== null && used.id !== version.id
  return canCompare ? used : null
})

watch(
  () => [boardDatasetId.value, group.value?.key],
  () => {
    comparing.value = false
    chosen.value = []
  },
)

function setComparing(on: boolean): void {
  comparing.value = on
  chosen.value = []
}

// 둘까지 고른다. 셋째를 고르면 가장 먼저 고른 판이 빠진다.
function choose(id: number): void {
  if (chosen.value.includes(id)) chosen.value = chosen.value.filter((item) => item !== id)
  else chosen.value = [...chosen.value, id].slice(-2)
}

// 앞 판은 쓰는 판 · 점수가 높은 판(네 칸의 '앞 판만 맞힘'이 그 판 기준)
function openCompare(first: number, second: number): void {
  const versions = [first, second].map((id) => byId.value.get(id)).filter((item) => item !== undefined)
  versions.sort((x, y) => Number(y.is_used) - Number(x.is_used) || (y.score ?? 0) - (x.score ?? 0) || x.number - y.number)
  if (versions.length !== 2) return
  void router.replace({ query: { ...route.query, compare: versions.map((version) => version.number).join(','), pick: undefined } })
  setComparing(false)
}

function runCompare(): void {
  const [first, second] = chosen.value
  if (first !== undefined && second !== undefined) openCompare(first, second)
}

function closeCompare(): void {
  void router.replace({ query: { ...route.query, compare: undefined } })
}

function boardText(choice: { versions: number }): string {
  const versions = (data.value?.versions ?? []).filter((version) => version.dataset_id === boardDatasetId.value)
  const used = versions.find((version) => version.is_used)
  return [
    `판 ${fmt(choice.versions)}`,
    `데이터 ${fmt(groups.value.length)}`,
    `베이스 모델 ${fmt(new Set(versions.map((version) => version.base_model)).size)}`,
    used ? `쓰는 판 #${used.number}` : '',
  ]
    .filter(Boolean)
    .join(' · ')
}

function chooseDataset(id: number): void {
  void router.replace({ query: { view: 'data', dataset: String(id), pick: undefined, compare: undefined } })
}

function chooseGroup(key: string): void {
  void router.replace({ query: { ...route.query, data: key, pick: undefined, compare: undefined } })
}

function pickOnBoard(id: number): void {
  if (route.query.compare) void router.replace({ query: { ...route.query, compare: undefined } }).then(() => onPick(versionKey(id)))
  else onPick(versionKey(id))
}

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    data.value = await getGraph(controller.signal)
    error.value = null
    // 지운 판을 고르고 있었으면 고르기를 푼다
    if (picked.value && !allRows.value.some((row) => row.key === picked.value)) pick(null)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

onMounted(load)
onBeforeUnmount(() => controller?.abort())
useEventListener(window, 'keydown', (event: KeyboardEvent) => {
  if (event.key === 'Escape' && picked.value) pick(null)
})
</script>

<template>
  <TopBar :crumbs="[{ label: '모델', icon: Box, to: '/models' }, { label: '그래프' }]">
    <span class="text-meta text-muted-foreground">{{ view === 'data' ? '같은 데이터로 학습한 판 · 지표 순' : '선 = 가중치를 이어받음 · 합쳐지는 선 없음' }}</span>
  </TopBar>

  <div class="flex flex-1 items-start">
    <div class="min-w-0 flex-1 space-y-3 px-6 py-5">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2" data-graph-summary>
        <Button variant="quiet" size="sm" as-child>
          <RouterLink :to="backLink"><ArrowLeft />모델</RouterLink>
        </Button>
        <b class="text-title font-semibold">그래프</b>
        <Segmented v-model="view" :options="VIEW_OPTIONS" label="그래프 기준" data-action="graph-view" />
        <template v-if="view === 'data'">
          <DropdownMenu v-if="boardChoice">
            <DropdownMenuTrigger as-child>
              <Button variant="outline" class="max-w-full" data-action="board-dataset" aria-label="데이터셋 고르기">
                <span class="text-muted-foreground">데이터셋</span>
                <b class="truncate font-semibold">{{ boardChoice.name }}</b>
                <ChevronDown class="text-muted-foreground" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" class="max-h-80 min-w-64 overflow-y-auto">
              <DropdownMenuLabel>데이터셋</DropdownMenuLabel>
              <DropdownMenuItem v-for="choice in choices" :key="choice.id" class="h-auto items-start py-1.5" :data-dataset="choice.id" @select="chooseDataset(choice.id)">
                <Check class="mt-0.5 size-3.5 shrink-0" :class="choice.id === boardDatasetId ? 'text-primary' : 'invisible'" />
                <span class="grid min-w-0 gap-0.5">
                  <b class="truncate font-semibold">{{ choice.name }}</b>
                  <span class="text-meta text-muted-foreground">판 {{ fmt(choice.versions) }}</span>
                </span>
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <span v-if="boardChoice" class="text-ui text-muted-foreground">{{ boardText(boardChoice) }}</span>
          <span class="ml-auto" />
          <Segmented v-if="tools" v-model="by" :options="BY_OPTIONS" label="판 · 문장" data-action="board-by" />
          <Button
            v-if="by === 'versions'"
            variant="outline"
            :class="{ 'border-primary bg-accent text-accent-foreground hover:bg-accent': showChart }"
            :aria-pressed="showChart"
            data-action="board-chart"
            @click="showChart = !showChart"
          >
            <ChartScatter />그림
          </Button>
        </template>
        <DropdownMenu v-else-if="tree">
          <DropdownMenuTrigger as-child>
            <Button variant="outline" class="max-w-full" data-action="graph-tree" aria-label="베이스 모델 고르기">
              <span class="text-muted-foreground">베이스</span>
              <b class="truncate font-mono text-[12.5px] font-semibold">{{ tree }}</b>
              <ChevronDown class="text-muted-foreground" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" class="max-h-80 min-w-72 overflow-y-auto">
            <DropdownMenuLabel>베이스 모델</DropdownMenuLabel>
            <DropdownMenuItem v-for="item in trees" :key="item.name" class="h-auto items-start py-1.5" :data-tree="item.name" @select="chooseTree(item.name)">
              <Check class="mt-0.5 size-3.5 shrink-0" :class="item.name === tree ? 'text-primary' : 'invisible'" />
              <span class="grid min-w-0 gap-0.5">
                <span class="flex items-center gap-1.5">
                  <b class="truncate font-mono text-[12.5px] font-semibold">{{ item.name }}</b>
                  <span v-if="item.source === 'builtin'" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground">내장</span>
                </span>
                <span class="text-meta text-muted-foreground">{{ treeText(item) }}</span>
              </span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <span v-if="treeInfo && view === 'graph'" class="text-ui text-muted-foreground">{{ treeText(treeInfo) }} · 쓰는 판 {{ fmt(treeInfo.used) }}</span>
      </div>

      <div v-if="view === 'graph'" class="flex flex-wrap items-center gap-2" data-graph-filters>
        <NativeSelect v-model="datasetId" class="w-48" aria-label="데이터셋">
          <option :value="null">데이터셋 전체</option>
          <option v-for="[id, name] in datasets" :key="id" :value="String(id)">{{ name }}</option>
        </NativeSelect>
        <span class="ml-auto flex flex-wrap items-center gap-2">
          <span class="relative">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input v-model="query" placeholder="판 · 데이터셋 찾기" class="w-52 pl-8" aria-label="판 찾기" />
          </span>
          <Button
            variant="outline"
            :class="{ 'border-primary bg-accent text-accent-foreground hover:bg-accent': focusing }"
            :disabled="!pickedRow"
            :aria-pressed="focusing"
            data-action="graph-focus"
            @click="focusing = !focusing"
          >
            <Crosshair />초점
          </Button>
          <Button
            variant="outline"
            :class="{ 'border-primary bg-accent text-accent-foreground hover:bg-accent': folding }"
            :aria-pressed="folding"
            data-action="graph-fold"
            @click="toggleFolding"
          >
            <FoldVertical />접기
          </Button>
          <!-- 기능 미구현: 사용자와 함께 구현 -->
          <Button variant="outline" data-todo="graph-compare"><GitCompareArrows />견주기</Button>
        </span>
      </div>

      <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!data" class="space-y-2"><Skeleton class="h-10 w-full" /><Skeleton class="h-64 w-full" /></div>
      <div v-else-if="data.versions.length === 0" class="card flex items-center gap-2.5 px-[18px] py-5 text-ui" data-graph-empty>
        <GitFork class="size-5 text-muted-foreground" /><b class="font-semibold">학습한 판 없음</b>
      </div>
      <template v-else-if="view === 'data' && by === 'items' && tools && boardDatasetId !== null">
        <ItemBoard
          v-model:kind="itemKind"
          v-model:set="itemSet"
          :tools="tools"
          :dataset-id="boardDatasetId"
          :versions="rankedVersions"
          :picked="pickedItem?.item.record_id ?? null"
          :reload-key="itemReload"
          @pick="pickItem"
        />
      </template>
      <template v-else-if="view === 'data'">
        <BoardSummary
          v-if="group"
          :group="group"
          :by-id="byId"
          :can-compare="tools !== null"
          :verdicts="verdicts"
          :error="agreementError"
          @pick="pickOnBoard"
        />
        <BoardChart
          v-if="group && showChart"
          :group="group"
          :by-id="byId"
          :verdicts="verdicts"
          :picked="comparePair ? null : boardPicked?.version?.id ?? null"
          @pick="pickOnBoard"
        />
        <BoardTable
          v-if="group"
          v-model:sort="sort"
          v-model:fold="fold"
          v-model:extras="extras"
          v-model:base="base"
          :group="group"
          :groups="groups"
          :by-id="byId"
          :picked="comparePair ? null : boardPicked?.version?.id ?? null"
          :can-compare="tools !== null"
          :comparing="comparing"
          :chosen="comparePair && !comparing ? [comparePair.a.id, comparePair.b.id] : chosen"
          @pick="pickOnBoard"
          @group="chooseGroup"
          @comparing="setComparing"
          @choose="choose"
          @compare="runCompare"
        />
      </template>
      <template v-else>
        <div v-if="shown.length === 0" class="card p-6 text-center text-ui text-muted-foreground">맞는 판 없음</div>
        <GraphTable
          v-else
          :rows="shown"
          :lanes="layout.lanes"
          :lane-count="layout.count"
          :by-key="byKey"
          :picked="pickedRow?.key ?? null"
          :path="path"
          :down="down"
          @pick="onPick"
          @expand="expand"
        />
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-meta text-muted-foreground" data-graph-legend>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><rect x="1.5" y="1.5" width="9" height="9" rx="2" class="fill-card stroke-muted-foreground" stroke-width="1.5" /></svg>베이스 모델</span>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" class="fill-muted-foreground" /></svg>판</span>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><circle cx="6" cy="6" r="4" class="fill-card stroke-muted-foreground" stroke-width="1.5" stroke-dasharray="2 2" /></svg>파일 지운 · 끝나지 못한 판</span>
          <span class="inline-flex items-center gap-1.5"><svg width="16" height="12"><rect x="1" y="2" width="14" height="8" rx="4" class="fill-card stroke-muted-foreground" stroke-width="1.5" /></svg>처음부터 여러 번(접힘)</span>
          <span class="inline-flex items-center gap-1.5"><svg width="18" height="12"><line x1="1" y1="6" x2="17" y2="6" class="stroke-primary" stroke-width="2.5" /></svg>고른 판까지</span>
          <span class="inline-flex items-center gap-1.5"><svg width="18" height="12"><line x1="1" y1="6" x2="17" y2="6" class="stroke-primary" stroke-width="1.5" opacity="0.55" /></svg>고른 판의 자손</span>
        </div>
      </template>
    </div>

    <ItemPanel
      v-if="view === 'data' && by === 'items' && pickedItem && tools && boardDatasetId !== null"
      :key="`item-${pickedItem.item.record_id}`"
      :item="pickedItem.item"
      :labels="pickedItem.labels"
      :versions="rankedVersions"
      :tools="tools"
      :dataset-id="boardDatasetId"
      :is-eval="itemSet === 'eval'"
      @close="pickedItem = null"
      @changed="relabeled"
    />
    <ComparePanel
      v-else-if="view === 'data' && by === 'versions' && comparePair && tools && data"
      :key="`compare-${comparePair.a.id}-${comparePair.b.id}`"
      :a="comparePair.a"
      :b="comparePair.b"
      :by-id="byId"
      :tools="tools"
      :busy="data.busy_dataset_ids.includes(comparePair.a.dataset_id)"
      @close="closeCompare"
      @changed="load"
    />
    <GraphDetail
      v-else-if="view === 'data' && by === 'versions' && boardPicked && data"
      :key="`board-${boardPicked.key}`"
      :row="boardPicked"
      :rows="allRows"
      :by-key="allByKey"
      :roots="data.roots"
      :busy="boardPicked.version !== null && data.busy_dataset_ids.includes(boardPicked.version.dataset_id)"
      :compare-with="compareWith"
      @close="pick(null)"
      @changed="load"
      @pick="pick"
      @compare="compareWith && boardPicked.version && openCompare(compareWith.id, boardPicked.version.id)"
    />
    <GraphDetail
      v-else-if="view === 'graph' && pickedRow && data && pickedRow.kind !== 'group'"
      :key="pickedRow.key"
      :row="pickedRow"
      :rows="rows"
      :by-key="byKey"
      :roots="data.roots"
      :busy="pickedRow.version !== null && data.busy_dataset_ids.includes(pickedRow.version.dataset_id)"
      @close="pick(null)"
      @changed="load"
      @pick="pick"
    />
  </div>
</template>
