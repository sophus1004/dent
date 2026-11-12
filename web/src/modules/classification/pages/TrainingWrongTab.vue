<!--
  모델 모드 · 틀린 것 탭 (#/classification/<id>/models/wrong) · 학습 모드 · 평가셋 탭 (…/training/eval):
    틀린 것  판(?model=, 없으면 쓰는 모델)이 평가셋 밖에서 틀린 문장. 칸(?bucket=: 데이터 탓 · 모델 탓 · 애매)으로 거르고,
             확신이 큰 것부터. 줄마다 지금 라벨 · 모델 · 확률 · 판정 모델 · 누가 고칠지. [데이터에서 열기]는 쓰는 모델이면
             데이터 모드의 '모델' 거르기로 간다(문장을 고치는 곳).
    평가셋   데이터 쪽에서 나눈 평가셋 문장(학습 도우미는 고치지 않는다, 데이터 쪽은 고친다)과 그 판의 예측 · 맞음. [틀린 것만]으로 거른다.
             평가셋은 판정 모델에 묻지 않으므로 판정 모델 칸이 없다.
  같은 부품이 mode(wrong · eval)로 둘을 그린다. 판의 예측은 GET …/training/models/{n}/rows로 쪽마다 읽는다.
-->
<script setup lang="ts">
import { ArrowRight, ChevronLeft, ChevronRight, CircleCheck, Database, GraduationCap, Lock, Split, X } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

import { listModelRows } from '@/modules/classification/api'
import { useTraining } from '@/modules/classification/training/useTraining'
import { BUCKETS } from '@/modules/classification/training/words'
import type { DatasetRead, ModelBucket, ModelRowPageRead } from '@/modules/classification/types'

const props = defineProps<{
  dataset: DatasetRead
  // wrong(틀린 것) · eval(평가셋)
  mode: 'wrong' | 'eval'
}>()

// 한 쪽에 보이는 문장 수
const PAGE_SIZE = 50

type BucketChoice = ModelBucket | 'all'

const route = useRoute()
const router = useRouter()
const { state } = useTraining(() => props.dataset.id)

const page = ref<ModelRowPageRead | null>(null)
const loadError = ref<string | null>(null)
const offset = ref(0)
const wrongOnly = ref(false)
let controller: AbortController | null = null

const models = computed(() => (state.value?.models ?? []).filter((model) => model.status === 'done'))
const number = computed<number | null>(() => {
  const asked = Number(route.query.model)
  if (asked && models.value.some((model) => model.number === asked)) return asked
  return state.value?.used ?? models.value[0]?.number ?? null
})
const model = computed(() => models.value.find((item) => item.number === number.value) ?? null)
const bucket = computed<BucketChoice>(() => {
  const asked = String(route.query.bucket ?? '')
  return (['data', 'model', 'unsure'] as string[]).includes(asked) ? (asked as ModelBucket) : 'all'
})
const counts = computed(() => model.value?.metrics.counts ?? { data: 0, model: 0, unsure: 0 })
const bucketOptions = computed<SegmentedOption<BucketChoice>[]>(() => [
  { value: 'all', label: `전체 ${fmt(counts.value.data + counts.value.model + counts.value.unsure)}` },
  ...BUCKETS.map((item) => ({ value: item.key as BucketChoice, label: `${item.name} ${fmt(counts.value[item.key])}` })),
])
const loadKey = computed(() => `${props.mode}:${number.value}:${bucket.value}:${offset.value}:${wrongOnly.value}`)

watch([() => props.mode, number, bucket, wrongOnly], () => (offset.value = 0))
watch(loadKey, load, { immediate: true })

async function load(): Promise<void> {
  controller?.abort()
  if (number.value === null) {
    page.value = null
    return
  }
  const current = new AbortController()
  controller = current
  loadError.value = null
  try {
    page.value = await listModelRows(
      props.dataset.id,
      number.value,
      props.mode === 'eval'
        ? { eval: true, wrong: wrongOnly.value, limit: PAGE_SIZE, offset: offset.value }
        : { bucket: bucket.value === 'all' ? null : bucket.value, limit: PAGE_SIZE, offset: offset.value },
      current.signal,
    )
  } catch (failure) {
    if (!isAbortError(failure)) loadError.value = errorMessage(failure)
  }
}

function setBucket(value: BucketChoice): void {
  void router.replace({ query: { ...route.query, bucket: value === 'all' ? undefined : value } })
}

const whoOf = (value: ModelBucket | null) => BUCKETS.find((item) => item.key === value)
const dataRoute = computed(() => ({
  name: 'classification-data',
  params: { datasetId: props.dataset.id },
  query: bucket.value === 'all' ? { model: 'data' } : { model: bucket.value },
}))
const accuracy = computed(() => model.value?.metrics.accuracy ?? null)
</script>

<template>
  <div class="max-w-[1320px] space-y-3 px-6 py-6 xl:px-8" :data-training-rows="mode">
    <Skeleton v-if="!state" class="h-72 w-full rounded-xl" />
    <section v-else-if="!model" class="card px-6 py-10 text-center text-ui text-muted-foreground">모델 없음 · 진행 탭에서 학습</section>
    <section v-else class="card overflow-hidden" :aria-label="mode === 'eval' ? '평가셋' : '틀린 것'">
      <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
        <h2 class="inline-flex items-center gap-2 text-body font-semibold">
          <component :is="mode === 'eval' ? Lock : Split" class="size-4 text-muted-foreground" />
          {{ mode === 'eval' ? '평가셋' : `#${model.number}가 틀린 것` }}
        </h2>
        <span v-if="mode === 'eval'" class="text-meta text-muted-foreground">
          {{ fmt(model.eval_count) }} · 데이터의 분할 · 학습 도우미는 고치지 않음 · #{{ model.number }} 정확도
          <b class="font-semibold text-foreground">{{ accuracy !== null ? `${(accuracy * 100).toFixed(1)}%` : '—' }}</b>
        </span>
        <span v-else class="text-meta text-muted-foreground">평가셋 밖 · 교차 검증 · 확신이 큰 것부터</span>
        <span class="ml-auto flex flex-wrap items-center gap-2">
          <select
            class="h-7 rounded-md border border-border-strong bg-card px-2 text-ui"
            aria-label="모델"
            :value="model.number"
            @change="router.replace({ query: { ...route.query, model: ($event.target as HTMLSelectElement).value } })"
          >
            <option v-for="item in models" :key="item.number" :value="item.number">#{{ item.number }}{{ item.is_used ? ' · 쓰는 중' : '' }}</option>
          </select>
        </span>
      </div>
      <div class="flex flex-wrap items-center gap-2 border-b px-[18px] py-2.5">
        <Segmented v-if="mode === 'wrong'" :model-value="bucket" :options="bucketOptions" label="칸" @update:model-value="setBucket" />
        <Button
          v-else
          variant="outline"
          size="sm"
          :aria-pressed="wrongOnly"
          :class="wrongOnly ? 'border-primary/40 bg-accent text-accent-foreground hover:bg-accent' : ''"
          data-action="eval-wrong-only"
          @click="wrongOnly = !wrongOnly"
        >
          <X />틀린 것만
        </Button>
        <span class="ml-auto flex gap-2">
          <Button v-if="mode === 'wrong' && model.is_used" variant="outline" size="sm" as-child>
            <RouterLink :to="dataRoute" data-action="open-in-data">데이터에서 열기<ArrowRight /></RouterLink>
          </Button>
        </span>
      </div>
      <p v-if="loadError" class="px-[18px] py-4 text-ui text-danger-ink">{{ loadError }}</p>
      <div v-else-if="page" class="overflow-x-auto">
        <table class="w-full min-w-[760px] table-fixed border-separate border-spacing-0 text-ui">
          <colgroup>
            <col />
            <col class="w-[110px]" />
            <col class="w-[110px]" />
            <col class="w-[64px]" />
            <col v-if="mode === 'wrong'" class="w-[110px]" />
            <col :class="mode === 'eval' ? 'w-[64px]' : 'w-[130px]'" />
          </colgroup>
          <thead>
            <tr class="text-meta font-semibold text-muted-foreground">
              <th class="h-[34px] border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] pl-[18px] text-left">문장</th>
              <th class="border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 text-left">라벨</th>
              <th class="border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 text-left">모델</th>
              <th class="border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 text-right">확률</th>
              <th v-if="mode === 'wrong'" class="border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 text-left">판정 모델</th>
              <th class="border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 pr-4 text-left">{{ mode === 'eval' ? '맞음' : '누가' }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in page.items" :key="row.record_id" class="[&>td]:border-b" :data-record="row.record_id">
              <td class="h-10 py-1.5 pl-[18px]"><span class="line-clamp-2">{{ row.text }}</span></td>
              <td class="px-3">
                <span class="inline-flex h-6 max-w-full items-center rounded-md bg-card px-2 font-medium shadow-[inset_0_0_0_1px_var(--border-strong)]">
                  <span class="truncate">{{ row.label ?? '—' }}</span>
                </span>
              </td>
              <td class="px-3"><b class="font-semibold" :class="row.correct ? '' : 'text-warning-ink'">{{ row.predicted ?? '—' }}</b></td>
              <td class="px-3 text-right tabular-nums">{{ row.predicted_prob.toFixed(2) }}</td>
              <td v-if="mode === 'wrong'" class="px-3 text-muted-foreground">
                {{ row.decision_model_label ? `${row.decision_model_label} ${row.decision_model_prob?.toFixed(2)}` : '—' }}
              </td>
              <td class="px-3 pr-4">
                <template v-if="mode === 'eval'">
                  <CircleCheck v-if="row.correct" class="size-4 text-success" />
                  <X v-else class="size-4 text-warning" />
                </template>
                <span
                  v-else-if="whoOf(row.bucket)"
                  class="inline-flex h-[18px] items-center gap-[3px] rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold whitespace-nowrap text-accent-foreground"
                >
                  <component :is="whoOf(row.bucket)?.who === '데이터' ? Database : GraduationCap" class="size-[11px]" />
                  {{ whoOf(row.bucket)?.name }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!page.items.length" class="px-[18px] py-8 text-center text-ui text-muted-foreground">없음</p>
        <div class="flex h-11 items-center gap-2 border-t bg-muted/30 px-4 text-ui text-muted-foreground">
          <span>{{ fmt(page.total ? offset + 1 : 0) }}–{{ fmt(Math.min(offset + PAGE_SIZE, page.total)) }} / {{ fmt(page.total) }}</span>
          <span class="ml-auto flex gap-1">
            <Button variant="quiet" size="icon-sm" aria-label="이전 쪽" :disabled="offset === 0" @click="offset = Math.max(0, offset - PAGE_SIZE)"><ChevronLeft /></Button>
            <Button variant="quiet" size="icon-sm" aria-label="다음 쪽" :disabled="offset + PAGE_SIZE >= page.total" @click="offset += PAGE_SIZE"><ChevronRight /></Button>
          </span>
        </div>
      </div>
      <Skeleton v-else class="m-4 h-40" />
    </section>
  </div>
</template>
