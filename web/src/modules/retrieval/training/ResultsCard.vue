<!--
  평가 결과 (검색 버전 페이지): 평가 질의마다 첫 정답 순위 · 베이스 순위 · 위 1 문서, 나쁜 순(순위가 큰 것부터) 50씩.
    머리    평가 질의 n · 1위 n · 위 10 안 n · 놓침 n · [전체 | 1위 아님 | 놓침]
    줄      질의 · 정답 순위(베이스보다 ↑ 초록 · ↓ 빨강, 10위 밖 빨강) · 베이스 · 위 1 문서(판정 칩 · 글) · →
            표가 놓인 칸이 51.25rem보다 좁으면 위 1 문서 칸을 뺀다(@container).
  줄을 누르면 pick(부모가 오른쪽 패널에 그 질의의 위 10을 연다). GET …/training/models/{n}/results?result=
-->
<script setup lang="ts">
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, ListChecks } from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

import { listModelResults } from '@/modules/retrieval/api'
import GradeChip from '@/modules/retrieval/GradeChip.vue'
import type { ResultFilter, ResultPageRead, ResultRowRead } from '@/modules/retrieval/types'

const props = defineProps<{
  datasetId: number
  number: number
  // 평가 질의 수 · 정답 순위 칸(1위 · 위 10 안 · 놓침을 머리에 보인다)
  evalCount: number
  firstCount: number | null
  missCount: number | null
  // 오른쪽 패널에 연 질의
  picked: number | null
}>()

const emit = defineEmits<{
  pick: [queryId: number]
}>()

// 한 번에 읽는 줄 수 · 위 10(놓침의 경계)
const PAGE_SIZE = 50
const RANK_AT = 10

const misses = useRoute().query.result === 'miss'
const filter = ref<ResultFilter>(misses ? 'miss' : 'all')
const results = ref<HTMLElement | null>(null)
onMounted(() => {
  if (misses) results.value?.scrollIntoView({ block: 'start' })
})
const page = ref<ResultPageRead | null>(null)
const rows = ref<ResultRowRead[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
let controller: AbortController | null = null

const options = computed<SegmentedOption<ResultFilter>[]>(() => {
  const counts = page.value?.counts
  const count = (key: ResultFilter) => (counts ? ` ${fmt(counts[key])}` : '')
  return [
    { value: 'all', label: `전체${count('all')}` },
    { value: 'not_first', label: `1위 아님${count('not_first')}` },
    { value: 'miss', label: `놓침${count('miss')}` },
  ]
})

async function load(append: boolean): Promise<void> {
  controller?.abort()
  const current = new AbortController()
  controller = current
  loading.value = true
  error.value = null
  try {
    const result = await listModelResults(
      props.datasetId,
      props.number,
      { result: filter.value, limit: PAGE_SIZE, offset: append ? rows.value.length : 0 },
      current.signal,
    )
    page.value = result
    rows.value = append ? [...rows.value, ...result.rows] : result.rows
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  } finally {
    loading.value = false
  }
}

watch([() => props.datasetId, () => props.number, filter], () => void load(false), { immediate: true })
onBeforeUnmount(() => controller?.abort())

/** 베이스보다 오른 · 내린 칸 수. 베이스를 모르면 null */
function changeOf(row: ResultRowRead): { up: boolean; by: number } | null {
  if (row.base_rank === null || row.base_rank === row.rank) return null
  return { up: row.rank < row.base_rank, by: Math.abs(row.base_rank - row.rank) }
}
</script>

<template>
  <section ref="results" class="@container card scroll-mt-16 overflow-hidden" aria-label="평가 결과" data-model-results>
    <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold">
        <ListChecks class="size-4 text-muted-foreground" />평가 결과
      </h2>
      <span class="text-meta tabular-nums text-muted-foreground">
        평가 질의 {{ fmt(evalCount) }}<template v-if="firstCount !== null"> · 1위 {{ fmt(firstCount) }}</template
        ><template v-if="missCount !== null">
          · 위 10 안 {{ fmt(evalCount - missCount) }} · 놓침 {{ fmt(missCount) }}</template
        >
      </span>
      <span class="ml-auto"><Segmented v-model="filter" :options="options" label="평가 결과 거르기" /></span>
    </div>
    <div
      class="grid grid-cols-[minmax(0,1.2fr)_96px_64px_minmax(0,2fr)_20px] items-center gap-x-3 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground @max-[51.25rem]:grid-cols-[minmax(0,1fr)_96px_64px_20px]"
      style="height: 32px"
    >
      <span>질의</span><span>정답 순위</span><span class="text-right">베이스</span
      ><span class="@max-[51.25rem]:hidden">위 1 문서</span><span />
    </div>
    <div v-if="error" class="px-[18px] py-5 text-ui text-danger-ink">{{ error }}</div>
    <div v-else-if="!page && loading" class="space-y-2 p-4">
      <Skeleton class="h-8 w-full" /><Skeleton class="h-8 w-full" />
    </div>
    <button
      v-for="row in rows"
      :key="row.query_id"
      type="button"
      class="grid w-full grid-cols-[minmax(0,1.2fr)_96px_64px_minmax(0,2fr)_20px] items-center gap-x-3 border-b px-[18px] py-1.5 text-left text-ui hover:bg-muted/50 @max-[51.25rem]:grid-cols-[minmax(0,1fr)_96px_64px_20px]"
      :class="row.query_id === picked ? 'bg-accent/70 shadow-[inset_3px_0_0_var(--primary)]' : ''"
      style="min-height: 40px"
      :data-result-row="row.query_id"
      @click="emit('pick', row.query_id)"
    >
      <span class="truncate font-[550]" :title="row.text">{{ row.text }}</span>
      <span class="inline-flex items-center gap-1.5 tabular-nums">
        <b class="font-semibold" :class="row.rank > RANK_AT ? 'text-danger-ink' : ''">{{ fmt(row.rank) }}</b>
        <span
          v-if="changeOf(row)"
          class="inline-flex items-center text-meta"
          :class="changeOf(row)?.up ? 'text-success-ink' : 'text-danger-ink'"
        >
          <ArrowUp v-if="changeOf(row)?.up" class="size-3" /><ArrowDown v-else class="size-3" />{{
            fmt(changeOf(row)?.by ?? 0)
          }}
        </span>
        <span v-else-if="row.base_rank !== null" class="text-meta text-subtle-foreground">=</span>
      </span>
      <span class="text-right tabular-nums text-muted-foreground">{{
        row.base_rank === null ? '—' : fmt(row.base_rank)
      }}</span>
      <span class="flex min-w-0 items-center gap-2 @max-[51.25rem]:hidden">
        <GradeChip :grade="row.top_grade" />
        <span class="truncate text-muted-foreground" :title="row.top_text">{{ row.top_text }}</span>
      </span>
      <ChevronRight class="size-3.5 text-subtle-foreground" />
    </button>
    <div v-if="page && rows.length === 0 && !loading" class="px-[18px] py-5 text-center text-ui text-muted-foreground">
      맞는 질의 없음
    </div>
    <div
      v-if="page && rows.length"
      class="flex items-center gap-2 px-[18px] text-meta text-muted-foreground"
      style="height: 34px"
    >
      <span class="tabular-nums">{{ fmt(page.total) }} 중 {{ fmt(rows.length) }} · 나쁜 순</span>
      <Button
        v-if="rows.length < page.total"
        variant="quiet"
        size="xs"
        class="ml-auto"
        :disabled="loading"
        data-action="results-more"
        @click="load(true)"
      >
        더 보기<ChevronDown />
      </Button>
    </div>
  </section>
</template>
