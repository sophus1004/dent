<!--
  모델 모드 · 판 탭 (#/classification/<id>/models): 이 데이터셋으로 학습한 판들의 리더보드.
  같은 데이터(지문)로 학습한 판끼리 지표 순서대로 한 줄씩 세운다(판정 · 베이스 모델로 묶지 않는다).
    위      데이터 n · 베이스 모델 n · [판 | 문장] · [그림] (판 수는 데이터셋 머리 · 탭 이름 옆에 있다)
    판      결론(BoardSummary: 1위 · 권함) → 그림(BoardChart: 점수 × 시간 · 에폭마다, [그림]을 켰을 때) → 리더보드 표(BoardTable:
            # · Model · 지표, 아래에 다른 데이터의 판 묶음)
    문장    판 N개가 문장마다 맞혔는지(ItemBoard: k/N · 라벨 의심 · 흔들림, ?by=items)
    오른쪽  (#dataset-side) 고른 판의 자세히(VersionPanel, ?model=<번호>) · 두 판 견주기(ComparePanel, ?compare=<앞 판>,<뒤 판>) ·
            문장 패널(ItemPanel: 정답 바꾸기 · 데이터에서 열기)
  보는 데이터 묶음은 ?data=, 없으면 고른 판의 묶음, 그것도 없으면 가장 최근 묶음. Esc는 오른쪽 패널을 닫는다.
  판은 모델 그래프(GET /api/v1/models/graph)에서, 곡선 · 라벨별 · 설정은 학습 상태(useTraining)에서 읽는다.
-->
<script setup lang="ts">
import { ChartScatter, GraduationCap } from '@lucide/vue'
import { useEventListener } from '@vueuse/core'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { fmt } from '@/system/format'
import { type BoardSort, boardColumns, defaultSort, topOf, valueOf } from '@/system/models/board'
import BoardChart from '@/system/models/BoardChart.vue'
import BoardSummary from '@/system/models/BoardSummary.vue'
import BoardTable from '@/system/models/BoardTable.vue'
import ComparePanel from '@/system/models/ComparePanel.vue'
import ItemBoard from '@/system/models/ItemBoard.vue'
import ItemPanel from '@/system/models/ItemPanel.vue'
import { useAgreement } from '@/system/models/useAgreement'
import type { VersionItemRead, VersionItemsRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Segmented } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

import { useDatasetRefresh } from '@/modules/classification/datasetRefresh'
import { useBoard } from '@/modules/classification/training/useBoard'
import { useTraining } from '@/modules/classification/training/useTraining'
import { versionTools } from '@/modules/classification/training/versionTools'
import VersionPanel from '@/modules/classification/training/VersionPanel.vue'
import type { DatasetRead } from '@/modules/classification/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const BY_OPTIONS = [
  { value: 'versions', label: '판' },
  { value: 'items', label: versionTools.itemName },
]

const route = useRoute()
const router = useRouter()
const refreshDataset = useDatasetRefresh()
const { state, refresh } = useTraining(() => props.dataset.id)
const { graph, error, versions, byId, groups, busy } = useBoard(() => props.dataset.id)
const tools = computed(() => versionTools)

const models = computed(() => state.value?.models ?? [])
// 고른 판: ?model=<번호>
const picked = computed(() => {
  const asked = Number(route.query.model)
  return versions.value.find((version) => version.number === asked) ?? null
})
const pickedModel = computed(() => models.value.find((model) => model.number === picked.value?.number) ?? null)

// 보는 데이터 묶음: ?data= → 고른 판의 묶음 → 가장 최근 묶음
const group = computed(() => {
  const asked = typeof route.query.data === 'string' ? route.query.data : null
  return (
    groups.value.find((item) => item.key === asked) ??
    groups.value.find((item) => item.versions.some((version) => version.id === picked.value?.id)) ??
    groups.value[0] ??
    null
  )
})
// 고른 판이 보는 묶음의 판일 때만 리더보드 표에서 고른 줄로 친다
const pickedInGroup = computed(() => (picked.value && group.value?.versions.some((version) => version.id === picked.value?.id) ? picked.value : null))

const sort = ref<BoardSort>({ column: '', dir: 'desc' })
const fold = ref(false)
const extras = ref<string[]>([])
const base = ref<string | null>(null)
const showChart = ref(false)
// 견주기: 고르는 중인지 · 고른 판들(판 번호가 아니라 id)
const comparing = ref(false)
const chosen = ref<number[]>([])
// 데이터 묶음을 바꾸면 정렬은 그 데이터의 주 지표로, 베이스 모델 거르기 · 견주기 고르기는 비운다
watch(
  () => group.value?.key,
  () => {
    const columns = group.value ? boardColumns(group.value.versions) : []
    if (!columns.includes(sort.value.column)) sort.value = defaultSort(columns)
    base.value = null
    comparing.value = false
    chosen.value = []
  },
  { immediate: true },
)

const top = computed(() => (group.value ? topOf(group.value, byId.value) : null))
const { verdicts, error: agreementError } = useAgreement(group, top, tools)

const headText = computed(() =>
  [`데이터 ${fmt(groups.value.length)}`, `베이스 모델 ${fmt(new Set(versions.value.map((version) => version.base_model)).size)}`].join(' · '),
)

// ---------- 견주기 ----------

// 견주는 두 판: ?compare=<앞 판 번호>,<뒤 판 번호> (이 데이터 묶음의 다 학습한 판만)
const comparePair = computed(() => {
  const asked = typeof route.query.compare === 'string' ? route.query.compare.split(',').map(Number) : []
  const find = (number: number | undefined) => group.value?.versions.find((version) => version.number === number && version.status === 'done')
  const [first, second] = [find(asked[0]), find(asked[1])]
  return first && second && first.id !== second.id ? { a: first, b: second } : null
})
// 자세히의 [#n와 견주기]: 같은 데이터의 쓰는 판과
const compareWith = computed(() => {
  const version = pickedInGroup.value
  const used = group.value?.versions.find((item) => item.is_used && item.status === 'done') ?? null
  return version?.status === 'done' && used !== null && used.id !== version.id ? used : null
})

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
  const pair = [first, second].map((id) => byId.value.get(id)).filter((item) => item !== undefined)
  pair.sort((x, y) => Number(y.is_used) - Number(x.is_used) || (y.score ?? 0) - (x.score ?? 0) || x.number - y.number)
  if (pair.length !== 2) return
  void router.replace({ query: { ...route.query, compare: pair.map((version) => version.number).join(','), model: undefined } })
  setComparing(false)
}

function runCompare(): void {
  const [first, second] = chosen.value
  if (first !== undefined && second !== undefined) openCompare(first, second)
}

// ---------- 고르기 ----------

// 줄 · 점을 누르면 그 판의 자세히(다시 누르면 닫음). 견주기를 보고 있었으면 닫는다.
function pick(id: number): void {
  const version = byId.value.get(id)
  const same = version !== undefined && version.id === picked.value?.id
  void router.replace({ query: { ...route.query, model: version && !same ? String(version.number) : undefined, compare: undefined } })
}

function chooseGroup(key: string): void {
  void router.replace({ query: { ...route.query, data: key, model: undefined, compare: undefined } })
}

// 판 자세히에서 지웠다: 학습 상태를 다시 읽고(판 표도 따라 바뀜), 기록까지 지웠으면 패널을 닫는다.
function onVersionDeleted(records: boolean): void {
  if (records) closePanel()
  void refresh()
}

function closePanel(): void {
  pickedItem.value = null
  void router.replace({ query: { ...route.query, model: undefined, compare: undefined } })
}

// ---------- 문장으로 보기 ----------

const by = computed({
  get: () => (route.query.by === 'items' ? 'items' : 'versions'),
  set: (value: string) => {
    pickedItem.value = null
    void router.replace({ query: { ...route.query, by: value === 'items' ? 'items' : undefined, model: undefined, compare: undefined } })
  },
})
const itemKind = ref('wrong')
const itemSet = ref('eval')
const itemReload = ref(0)
const pickedItem = ref<{ item: VersionItemRead; labels: VersionItemsRead['labels'] } | null>(null)
// 칸이 될 판들: 이 데이터의 다 학습한 판, 리더보드 순위 차례(주 지표 큰 것부터)
const rankedVersions = computed(() => {
  const members = group.value?.versions ?? []
  const column = defaultSort(boardColumns(members)).column
  return members
    .filter((version) => version.status === 'done' && valueOf(version, column) !== null)
    .sort((a, b) => (valueOf(b, column) as number) - (valueOf(a, column) as number) || a.number - b.number)
})
watch(
  () => [group.value?.key, itemSet.value],
  () => {
    pickedItem.value = null
  },
)

function pickItem(item: VersionItemRead, labels: VersionItemsRead['labels']): void {
  pickedItem.value = pickedItem.value?.item.record_id === item.record_id ? null : { item, labels }
}

// 정답을 바꾸면 데이터가 바뀌므로 머리(수정 시각)도 다시 읽는다
function relabeled(label: string): void {
  if (pickedItem.value) pickedItem.value = { ...pickedItem.value, item: { ...pickedItem.value.item, current_label: label } }
  itemReload.value += 1
  void refreshDataset()
}

useEventListener(window, 'keydown', (event: KeyboardEvent) => {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (pickedItem.value || picked.value || comparePair.value) closePanel()
})
</script>

<template>
  <div class="max-w-[1320px] space-y-3 px-6 py-6 xl:px-8" data-models-versions>
    <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
    <Skeleton v-else-if="!graph" class="h-72 w-full rounded-xl" />
    <section v-else-if="!versions.length" class="card flex flex-col items-center gap-3 px-6 py-10 text-center text-ui text-muted-foreground" data-models-empty>
      판 없음
      <Button variant="outline" size="sm" as-child>
        <RouterLink :to="{ name: 'classification-training', params: { datasetId: dataset.id } }"><GraduationCap />학습 모드에서 학습</RouterLink>
      </Button>
    </section>
    <template v-else>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2" data-board-head>
        <span class="text-ui text-muted-foreground">{{ headText }}</span>
        <span class="ml-auto" />
        <Segmented v-model="by" :options="BY_OPTIONS" label="판 · 문장" data-action="board-by" />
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
      </div>

      <ItemBoard
        v-if="by === 'items'"
        v-model:kind="itemKind"
        v-model:set="itemSet"
        :tools="versionTools"
        :dataset-id="dataset.id"
        :versions="rankedVersions"
        :picked="pickedItem?.item.record_id ?? null"
        :reload-key="itemReload"
        @pick="pickItem"
      />
      <template v-else-if="group">
        <BoardSummary :group="group" :by-id="byId" :can-compare="true" :verdicts="verdicts" :error="agreementError" @pick="pick" />
        <BoardChart
          v-if="showChart"
          :group="group"
          :by-id="byId"
          :verdicts="verdicts"
          :picked="comparePair ? null : pickedInGroup?.id ?? null"
          @pick="pick"
        />
        <BoardTable
          v-model:sort="sort"
          v-model:fold="fold"
          v-model:extras="extras"
          v-model:base="base"
          :group="group"
          :groups="groups"
          :by-id="byId"
          :picked="comparePair ? null : pickedInGroup?.id ?? null"
          :can-compare="true"
          :comparing="comparing"
          :chosen="comparePair && !comparing ? [comparePair.a.id, comparePair.b.id] : chosen"
          @pick="pick"
          @group="chooseGroup"
          @comparing="setComparing"
          @choose="choose"
          @compare="runCompare"
        />
      </template>
    </template>
  </div>

  <Teleport defer to="#dataset-side">
    <ItemPanel
      v-if="by === 'items' && pickedItem"
      :key="`item-${pickedItem.item.record_id}`"
      :item="pickedItem.item"
      :labels="pickedItem.labels"
      :versions="rankedVersions"
      :tools="versionTools"
      :dataset-id="dataset.id"
      :is-eval="itemSet === 'eval'"
      @close="pickedItem = null"
      @changed="relabeled"
    />
    <ComparePanel
      v-else-if="by === 'versions' && comparePair"
      :key="`compare-${comparePair.a.id}-${comparePair.b.id}`"
      :a="comparePair.a"
      :b="comparePair.b"
      :by-id="byId"
      :tools="versionTools"
      :busy="busy"
      @close="closePanel"
      @changed="refresh"
    />
    <VersionPanel
      v-else-if="by === 'versions' && picked"
      :key="`version-${picked.id}`"
      :version="picked"
      :model="pickedModel"
      :models="models"
      :by-id="byId"
      :compare-with="compareWith"
      :busy="busy"
      @close="closePanel"
      @used="refresh"
      @deleted="onVersionDeleted"
      @compare="compareWith && openCompare(compareWith.id, picked.id)"
    />
  </Teleport>
</template>
