<!--
  리더보드의 [버전 | 문장]에서 문장(항목)으로 보기: 같은 데이터로 학습한 버전 N개가 항목마다 맞혔는지(k/N).
    위      모두 맞음 · 갈림(흔들림 포함) · 모두 틀림 · 같은 다른 답(라벨 의심) · 모두 틀림 · 제각각(애매)
    거르기  틀린 버전 있음 · 라벨 의심 · 애매 · 갈림 · 흔들림 · 모두 맞음 · [평가셋 | 학습 쪽](학습 쪽은 K-Fold 교차 검증 예측)
    표      항목 · 정답(그 뒤 고쳤으면 '학습 때 → 지금') · 맞힌 버전(칸 = 버전, 차례 = 리더보드 순위) · 버전들이 고른 답 · 칸
  틀린 버전이 많은 항목부터. 줄을 누르면 pick(오른쪽 패널에서 정답 바꾸기 · 데이터에서 열기). 버전마다 예측은 모듈이 준다(tools.items).
-->
<script setup lang="ts">
import { ChevronDown, ChevronRight } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import type { ModuleVersionTools } from '@/system/module'
import type { GraphVersionRead, VersionItemRead, VersionItemsRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Segmented } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  tools: ModuleVersionTools
  datasetId: number
  // 칸이 될 버전들(리더보드 순위 차례, 다 학습한 버전)
  versions: GraphVersionRead[]
  picked: number | null
  // 바뀌면 처음부터 다시 읽는다(정답을 바꾼 뒤)
  reloadKey: number
}>()

// 거르기 · 평가셋인지
const kind = defineModel<string>('kind', { required: true })
const set = defineModel<string>('set', { required: true })

const emit = defineEmits<{
  pick: [item: VersionItemRead, labels: VersionItemsRead['labels']]
}>()

// 한 번에 읽는 항목 수
const PAGE_SIZE = 50
// 맞힌 버전 칸 하나의 폭: 버전이 많으면 좁게
const CELL_WIDE = 9
const CELL_NARROW = 5
const NARROW_FROM = 20
// 맞힌 버전 칸의 가장 좁은 폭(머리 '맞힌 버전 · 순위 순'이 한 줄에 들게)
const STRIP_MIN = 120

const SET_OPTIONS = [
  { value: 'eval', label: '평가셋' },
  { value: 'train', label: '학습 쪽' },
]

const data = ref<VersionItemsRead | null>(null)
const items = ref<VersionItemRead[]>([])
const error = ref<string | null>(null)
const loading = ref(false)
let controller: AbortController | null = null

const numbers = computed(() => props.versions.map((version) => version.number))
const cell = computed(() => (props.versions.length > NARROW_FROM ? CELL_NARROW : CELL_WIDE))
const stripWidth = computed(() => Math.max(STRIP_MIN, props.versions.length * (cell.value + 2) + 44))
const gridColumns = computed(() => `minmax(0,1fr) 92px ${stripWidth.value}px minmax(0,0.7fr) 64px 14px`)

// 모두 같은 다른 답을 고른 항목의 이름(모듈이 정함, 기본 '라벨 의심') · 학습 쪽 예측이 있는지
const suspectName = computed(() => props.tools.suspectName ?? '라벨 의심')
const hasTrainSet = computed(() => props.tools.hasTrainSet !== false)
const counts = computed(() => data.value?.counts ?? {})
const wrongCount = computed(() => (data.value ? data.value.total - (counts.value.all_right ?? 0) : 0))
const filters = computed(() => [
  { key: 'wrong', label: '틀린 버전 있음', count: wrongCount.value },
  { key: 'suspect', label: suspectName.value, count: counts.value.suspect ?? 0 },
  { key: 'mixed', label: '애매', count: counts.value.mixed ?? 0 },
  { key: 'split', label: '갈림', count: counts.value.split ?? 0 },
  { key: 'shaky', label: '흔들림', count: counts.value.shaky ?? 0 },
  { key: 'all_right', label: '모두 맞음', count: counts.value.all_right ?? 0 },
])

async function load(append: boolean): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = null
  if (!append) items.value = []
  try {
    const result = await props.tools.items(
      props.datasetId,
      numbers.value,
      { eval: set.value === 'eval', kind: kind.value, limit: PAGE_SIZE, offset: append ? items.value.length : 0 },
      controller.signal,
    )
    data.value = result
    items.value = append ? [...items.value, ...result.items] : result.items
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  } finally {
    loading.value = false
  }
}

function rightCount(item: VersionItemRead): number {
  return item.picks.filter((pick) => pick === item.label).length
}

// 버전들이 고른 답: 많은 것부터 '역사 7 · 사회 3'(정답이 아닌 답은 진하게)
function chosenParts(item: VersionItemRead): { text: string; strong: boolean }[] {
  const counts = new Map<string, number>()
  for (const pick of item.picks) counts.set(pick ?? '—', (counts.get(pick ?? '—') ?? 0) + 1)
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .map(([name, count]) => ({ text: `${name} ${count}`, strong: name !== item.label }))
}

function tagOf(item: VersionItemRead): { text: string; warn: boolean } | null {
  if (item.kind === 'suspect') return { text: suspectName.value, warn: true }
  if (item.kind === 'mixed') return { text: '애매', warn: false }
  if (item.kind === 'split') return { text: item.shaky ? '흔들림' : '갈림', warn: false }
  return null
}

watch(() => [numbers.value.join(','), kind.value, set.value, props.reloadKey], () => load(false), { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <section v-if="data" class="card grid grid-cols-4 overflow-hidden" data-items-summary>
    <div class="grid content-start gap-0.5 px-4 py-3">
      <span class="text-meta text-muted-foreground">모두 맞음</span>
      <b class="text-body font-semibold tabular-nums">{{ fmt(counts.all_right ?? 0) }}</b>
      <span class="text-meta text-muted-foreground">{{ set === 'eval' ? '평가' : '학습 쪽' }} {{ fmt(data.total) }} · 버전 {{ fmt(versions.length) }}</span>
    </div>
    <div class="grid content-start gap-0.5 border-l px-4 py-3">
      <span class="text-meta text-muted-foreground">갈림</span>
      <b class="text-body font-semibold tabular-nums">{{ fmt(counts.split ?? 0) }}</b>
      <span class="text-meta text-muted-foreground">버전마다 다름 · 흔들림 {{ fmt(counts.shaky ?? 0) }}</span>
    </div>
    <div class="grid content-start gap-0.5 border-l px-4 py-3">
      <span class="text-meta text-muted-foreground">모두 틀림 · 같은 다른 답</span>
      <b class="text-body font-semibold tabular-nums" :class="{ 'text-warning-ink': (counts.suspect ?? 0) > 0 }">{{ fmt(counts.suspect ?? 0) }}</b>
      <span class="text-meta text-muted-foreground">{{ suspectName }}</span>
    </div>
    <div class="grid content-start gap-0.5 border-l px-4 py-3">
      <span class="text-meta text-muted-foreground">모두 틀림 · 제각각</span>
      <b class="text-body font-semibold tabular-nums">{{ fmt(counts.mixed ?? 0) }}</b>
      <span class="text-meta text-muted-foreground">애매</span>
    </div>
  </section>

  <div class="flex flex-wrap items-center gap-1.5" data-items-filters>
    <button
      v-for="filter in filters"
      :key="filter.key"
      type="button"
      class="inline-flex h-7 items-center gap-1 rounded-md border px-2.5 text-ui tabular-nums"
      :class="kind === filter.key ? 'border-primary bg-accent font-semibold text-accent-foreground' : 'bg-card text-muted-foreground hover:text-foreground'"
      :data-items-filter="filter.key"
      @click="kind = filter.key"
    >
      {{ filter.label }} {{ data ? fmt(filter.count) : '' }}
    </button>
    <span v-if="hasTrainSet" class="ml-auto flex items-center gap-2 text-meta text-muted-foreground">
      <Segmented v-model="set" :options="SET_OPTIONS" label="평가셋 · 학습 쪽" />
    </span>
  </div>

  <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
  <section v-else class="card overflow-hidden" data-items-table>
    <div
      class="grid items-center gap-x-3 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground"
      :style="{ gridTemplateColumns: gridColumns, height: '32px' }"
    >
      <span>{{ tools.itemName }}</span><span>정답</span><span class="whitespace-nowrap">맞힌 버전 · 순위 순</span><span>버전들이 고른 답</span><span>칸</span><span />
    </div>
    <div v-if="!data && loading" class="space-y-2 p-4"><Skeleton class="h-8 w-full" /><Skeleton class="h-8 w-full" /></div>
    <button
      v-for="item in items"
      :key="item.record_id"
      type="button"
      class="grid w-full items-center gap-x-3 border-b px-[18px] py-1.5 text-left text-ui hover:bg-muted/50"
      :class="item.record_id === picked ? 'bg-accent/70 shadow-[inset_3px_0_0_var(--primary)]' : ''"
      :style="{ gridTemplateColumns: gridColumns, minHeight: '38px' }"
      :data-item-row="item.record_id"
      @click="data && emit('pick', item, data.labels)"
    >
      <span class="truncate" :title="item.text">{{ item.text }}</span>
      <span class="truncate text-meta">
        <template v-if="item.current_label !== item.label">
          <span class="text-muted-foreground line-through">{{ item.label ?? '—' }}</span> → <b class="font-semibold">{{ item.current_label ?? '—' }}</b>
        </template>
        <template v-else>{{ item.label ?? '—' }}</template>
      </span>
      <span class="flex items-center" style="gap: 2px">
        <span
          v-for="(pick, index) in item.picks"
          :key="index"
          class="inline-block shrink-0 rounded-[2px]"
          :style="{ width: `${cell}px`, height: '14px', background: pick === item.label ? 'var(--border-strong)' : 'var(--danger)' }"
          :title="`#${versions[index]?.number} ${pick ?? '—'}`"
        />
        <b class="ml-2 text-meta font-semibold tabular-nums">{{ rightCount(item) }}/{{ item.picks.length }}</b>
      </span>
      <span class="truncate text-meta text-muted-foreground">
        <template v-for="(part, index) in chosenParts(item)" :key="part.text">
          <span v-if="index > 0"> · </span><b v-if="part.strong" class="font-semibold text-foreground">{{ part.text }}</b><span v-else>{{ part.text }}</span>
        </template>
      </span>
      <span>
        <span
          v-if="tagOf(item)"
          class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold whitespace-nowrap"
          :class="tagOf(item)?.warn ? 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_55%,transparent)]' : 'bg-muted text-muted-foreground'"
        >{{ tagOf(item)?.text }}</span>
      </span>
      <ChevronRight class="size-3.5 text-subtle-foreground" />
    </button>
    <div v-if="data && items.length === 0 && !loading" class="px-[18px] py-5 text-center text-ui text-muted-foreground">맞는 {{ tools.itemName }} 없음</div>
    <div v-if="data && items.length > 0" class="flex items-center gap-2 px-[18px] text-meta text-muted-foreground" style="height: 34px">
      <span class="tabular-nums">{{ fmt(data.filtered_total) }} 중 {{ fmt(items.length) }}</span>
      <Button v-if="items.length < data.filtered_total" variant="quiet" size="xs" class="ml-auto" :disabled="loading" data-action="items-more" @click="load(true)">
        더 보기<ChevronDown />
      </Button>
    </div>
  </section>

  <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-meta text-muted-foreground" data-items-legend>
    <span class="inline-flex items-center gap-1.5"><span class="inline-block rounded-[2px]" style="width: 9px; height: 14px; background: var(--border-strong)" />맞음</span>
    <span class="inline-flex items-center gap-1.5"><span class="inline-block rounded-[2px]" style="width: 9px; height: 14px; background: var(--danger)" />틀림</span>
    <span>칸 차례 = 리더보드 순위 · {{ versions.map((version) => `#${version.number}`).join(' ') }}</span>
    <span>흔들림 = 같은 설정의 버전끼리 갈림</span>
  </div>
</template>
