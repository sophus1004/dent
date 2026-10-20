<!--
  학습 모드 · 모델 탭 (#/classification/<id>/training/models): 판을 골라 자세히 본다.
    왼쪽   모델 판 목록 (진행 탭과 같다)
    오른쪽 머리(F1 · 가장 좋은 판과의 차 · 학습 − 평가) → 손실 곡선(첫 폴드, 폴드들이 고른 에폭) · 헷갈린 쌍(라벨 → 예측)
           → 라벨별(평가셋: 정밀 · 재현 · F1 · 틀림, F1 0.9 아래는 호박) · 설정(학습 도우미가 정한 값, 사람이 직접 정한 칸은 '직접')
-->
<script setup lang="ts">
import { ArrowRight, ChartLine, Repeat2, SlidersHorizontal, Tags } from '@lucide/vue'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { errorMessage } from '@/system/http'
import { Skeleton } from '@/system/ui/skeleton'

import { setUsedModel } from '@/modules/classification/api'
import LossCurve from '@/modules/classification/training/LossCurve.vue'
import ModelHead from '@/modules/classification/training/ModelHead.vue'
import ModelList from '@/modules/classification/training/ModelList.vue'
import { useTraining } from '@/modules/classification/training/useTraining'
import { settingText } from '@/modules/classification/training/words'
import type { DatasetRead, TrainingSettingKey } from '@/modules/classification/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

// 라벨별 F1이 이보다 낮으면 호박(약한 라벨)
const WEAK_F1 = 0.9

const route = useRoute()
const router = useRouter()
const { state, refresh } = useTraining(() => props.dataset.id)
const busy = ref(false)
const actionError = ref<string | null>(null)

const models = computed(() => state.value?.models ?? [])
const selectedNumber = computed<number | null>(() => {
  const asked = Number(route.query.model)
  if (asked && models.value.some((model) => model.number === asked)) return asked
  return state.value?.used ?? state.value?.best ?? models.value[0]?.number ?? null
})
const selected = computed(() => models.value.find((model) => model.number === selectedNumber.value) ?? null)
const metrics = computed(() => selected.value?.metrics ?? {})
const bestEpoch = computed(() => metrics.value.best_epochs?.[0] ?? null)
// 설정 찾기의 결과 (판의 settings.search): 후보마다 첫 폴드 · 더 잰 폴드의 교차 검증 F1과 고른 학습률
interface SearchResult {
  lr: Record<string, { first: number; final?: number }>
  picked: number
}
const search = computed(() => (selected.value?.settings.search as SearchResult | undefined) ?? null)
// 학습률 줄: 값 · 찾았으면 '찾음 · 후보 점수'
const lrText = computed(() => {
  const value = selected.value?.settings.lr
  const rate = typeof value === 'number' ? settingText('lr', value) : '—'
  if (!search.value) return rate
  const scores = Object.entries(search.value.lr)
    .map(([candidate, score]) => `${candidate} ${(score.final ?? score.first).toFixed(3)}`)
    .join(' · ')
  return `${rate} · 찾음(${scores})`
})
// 메모리 확인의 결과 (판의 settings.memory): 배치 · 최대 메모리 · 배치를 줄인 횟수
const memoryText = computed(() => {
  const memory = selected.value?.settings.memory as
    | { batch: number; tokens: number; peak_bytes: number; halved: number }
    | undefined
  if (!memory) return '—'
  const peak = memory.peak_bytes ? `최대 ${(memory.peak_bytes / 1024 ** 3).toFixed(1)}GB` : 'CPU'
  const halved = memory.halved ? ` · 배치 ${memory.halved}번 줄임` : ''
  return `가장 긴 ${memory.batch}문장 · ${memory.tokens}토큰 · ${peak}${halved}`
})
// 사람이 직접 정한 칸 (판의 settings.manual)
const manualKeys = computed(() => new Set((selected.value?.settings.manual as string[] | undefined) ?? []))
const settingRows = computed(() => {
  const settings = selected.value?.settings ?? {}
  const value = (key: TrainingSettingKey) => (typeof settings[key] === 'number' ? (settings[key] as number) : null)
  const text = (key: TrainingSettingKey) => {
    const number = value(key)
    return number === null ? '—' : settingText(key, number)
  }
  const isManual = (...keys: TrainingSettingKey[]) => keys.some((key) => manualKeys.value.has(key))
  return [
    { name: '학습하는 층', value: `전체 ${settings.unfreeze ?? '—'}층 + 분류 머리`, manual: false },
    { name: '학습률', value: lrText.value, manual: isManual('lr') },
    {
      name: '에폭',
      value: `최대 ${text('epochs')} · 마지막 ${metrics.value.final_epochs ?? '—'}`,
      manual: isManual('epochs'),
    },
    { name: '배치 · 길이', value: `${text('batch')} · ${settings.max_len ?? '—'}토큰`, manual: isManual('batch') },
    { name: '메모리 확인', value: memoryText.value, manual: false },
    {
      name: '나누기',
      value: `${text('folds')} · 평가셋 ${settings.eval_share ?? '—'}% · 씨앗 ${settings.seed ?? '—'}`,
      manual: isManual('folds'),
    },
  ]
})

function select(number: number): void {
  void router.replace({ query: { ...route.query, model: String(number) } })
}

async function use(): Promise<void> {
  const model = selected.value
  if (!model) return
  busy.value = true
  actionError.value = null
  try {
    await setUsedModel(props.dataset.id, model.number)
    await refresh()
  } catch (failure) {
    actionError.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="max-w-[1320px] space-y-3 px-6 py-6 xl:px-8" data-training-models>
    <Skeleton v-if="!state" class="h-72 w-full rounded-xl" />
    <section v-else-if="!models.length" class="card px-6 py-10 text-center text-ui text-muted-foreground">모델 없음 · 진행 탭에서 학습</section>
    <div v-else class="@container">
      <div class="grid items-start gap-3 @min-[56rem]:grid-cols-[290px_minmax(0,1fr)]">
        <ModelList :models="models" :selected="selectedNumber" :percent="null" @select="select" />
        <div v-if="selected" class="grid content-start gap-3">
          <ModelHead :model="selected" :models="models" :busy="busy" @use="use" />
          <p v-if="actionError" class="text-ui text-danger-ink">{{ actionError }}</p>
          <div class="grid gap-3 @min-[62.5rem]:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
            <section class="card overflow-hidden" aria-label="손실 곡선">
              <div class="flex min-h-11 items-center gap-2 border-b py-2 pr-3.5 pl-[18px]">
                <h2 class="inline-flex items-center gap-2 text-body font-semibold"><ChartLine class="size-4 text-muted-foreground" />손실 곡선</h2>
                <span class="text-meta text-muted-foreground">첫 폴드 · 에폭</span>
                <span class="ml-auto flex items-center gap-3 text-meta text-muted-foreground">
                  <span class="inline-flex items-center gap-1.5"><span class="w-3.5 border-t-2 border-(--chart-bar)" />학습</span>
                  <span class="inline-flex items-center gap-1.5"><span class="w-3.5 border-t-2 border-primary" />검증</span>
                </span>
              </div>
              <div class="px-[18px] pt-3 pb-2">
                <LossCurve
                  v-if="metrics.curve?.train?.length"
                  :train="metrics.curve.train ?? []"
                  :valid="metrics.curve.valid ?? []"
                  :best-epoch="bestEpoch"
                />
                <p v-else class="py-8 text-center text-ui text-muted-foreground">—</p>
              </div>
            </section>
            <section class="card overflow-hidden" aria-label="헷갈린 쌍">
              <div class="flex min-h-11 items-center gap-2 border-b py-2 pr-3.5 pl-[18px]">
                <h2 class="inline-flex items-center gap-2 text-body font-semibold"><Repeat2 class="size-4 text-muted-foreground" />헷갈린 쌍</h2>
                <span class="text-meta text-muted-foreground">라벨 → 예측 · 교차 검증</span>
              </div>
              <div
                v-for="pair in metrics.confusions ?? []"
                :key="`${pair.label}-${pair.predicted}`"
                class="flex items-center gap-2 border-b px-[18px] py-2 text-ui last:border-b-0"
              >
                <span class="font-medium">{{ pair.label }}</span><ArrowRight class="size-3 text-subtle-foreground" /><span class="font-medium">{{ pair.predicted }}</span>
                <b class="ml-auto font-semibold">{{ pair.count }}</b><span class="text-meta text-muted-foreground">건</span>
              </div>
              <p v-if="!metrics.confusions?.length" class="px-[18px] py-6 text-center text-ui text-muted-foreground">없음</p>
            </section>
          </div>
          <section class="card overflow-hidden" aria-label="라벨별">
            <div class="flex min-h-11 items-center gap-2 border-b py-2 pr-3.5 pl-[18px]">
              <h2 class="inline-flex items-center gap-2 text-body font-semibold"><Tags class="size-4 text-muted-foreground" />라벨별</h2>
              <span class="text-meta text-muted-foreground">평가셋 {{ selected.eval_count }}</span>
            </div>
            <div class="grid grid-cols-[minmax(0,1fr)_72px_72px_72px_64px] border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] py-2 text-meta font-semibold text-muted-foreground">
              <span>라벨</span><span class="text-right">정밀</span><span class="text-right">재현</span><span class="text-right">F1</span><span class="text-right">틀림</span>
            </div>
            <div
              v-for="row in metrics.per_label ?? []"
              :key="row.label_id"
              class="grid grid-cols-[minmax(0,1fr)_72px_72px_72px_64px] items-center border-b px-[18px] py-2 text-ui tabular-nums last:border-b-0"
            >
              <span class="truncate font-medium">{{ row.name }}</span>
              <span class="text-right">{{ row.precision.toFixed(2) }}</span>
              <span class="text-right">{{ row.recall.toFixed(2) }}</span>
              <b class="text-right font-semibold" :class="row.support && row.f1 < WEAK_F1 ? 'text-warning-ink' : ''">{{ row.support ? row.f1.toFixed(2) : '—' }}</b>
              <span class="text-right" :class="row.wrong ? '' : 'text-subtle-foreground'">{{ row.wrong }}</span>
            </div>
          </section>
          <section class="card overflow-hidden" aria-label="설정">
            <div class="flex min-h-11 items-center gap-2 border-b py-2 pr-3.5 pl-[18px]">
              <h2 class="inline-flex items-center gap-2 text-body font-semibold"><SlidersHorizontal class="size-4 text-muted-foreground" />설정</h2>
              <span class="text-meta text-muted-foreground">
                {{ manualKeys.size ? `직접 ${manualKeys.size}칸 · 나머지 학습 도우미` : '학습 도우미가 정함' }}
              </span>
            </div>
            <dl class="m-0 grid grid-cols-[96px_minmax(0,1fr)] gap-x-3 gap-y-1 px-[18px] py-3 text-ui">
              <template v-for="row in settingRows" :key="row.name">
                <dt class="text-muted-foreground">{{ row.name }}</dt>
                <dd class="m-0 flex flex-wrap items-center gap-1.5 font-semibold" :data-setting-manual="row.manual || undefined">
                  {{ row.value }}
                  <span
                    v-if="row.manual"
                    class="inline-flex h-[18px] items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground"
                  >직접</span>
                </dd>
              </template>
            </dl>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>
