<!--
  모델 평가 칸 자세히(오른쪽 곁 패널, #dataset-side): 평가 표에서 잰 칸 하나(줄 × 열).
    머리   버전 × 대상 · 안 · 밖 태그 · 닫기
    지표   이름 · 값 · 베이스와 차이(검색: 같은 대상을 베이스 모델로 잰 점수가 있을 때)
    사실   잰 것 · 수 · 뺀 것 · 장치 · 시각
    칸     검색 정답 순위(1위 · 2~3 · 4~10 · 11~100 · 밖) · 분류 라벨마다 틀림 (이름은 모듈의 words)
    항목   틀린 것 먼저(검색 질의 · 첫 정답 순위 · 베이스 순위 / 분류 문장 · 예측 · 정답)
    바닥   [다시 재기](이 칸을 고른 칸에 더함)
  값을 만드는 일은 모듈이 한다(api.score). 패널은 받은 이름: 값을 그대로 보인다.
-->
<script setup lang="ts">
import { PanelRightClose, RotateCcw, Sigma } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { deltaText } from '@/system/model-evals/words'
import type { ModelEvalApi, ModelEvalScoreRead, ModelEvalWords } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  api: ModelEvalApi
  scoreId: number
  // 안 · 밖 (태그)
  group: 'in' | 'out'
  words: ModelEvalWords
}>()

const emit = defineEmits<{
  close: []
  remeasure: [row: string, column: string]
}>()

const data = ref<ModelEvalScoreRead | null>(null)
const error = ref<string | null>(null)
let controller: AbortController | null = null

const wrong = computed(() => data.value?.items.filter((item) => !item.ok).length ?? 0)

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  data.value = null
  error.value = null
  try {
    data.value = await props.api.score(props.scoreId, controller.signal)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

watch(() => props.scoreId, load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[380px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    :aria-label="data?.title ?? '평가 칸'"
    data-panel="model-eval-score"
  >
    <div class="flex shrink-0 items-center gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"
        ><Sigma class="size-4"
      /></span>
      <span class="grid min-w-0 flex-1">
        <b class="truncate text-body font-semibold">{{ data?.title ?? '평가 칸' }}</b>
        <span class="truncate text-meta text-muted-foreground">{{
          group === 'in' ? '데이터셋 안' : '데이터셋 밖'
        }}</span>
      </span>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><PanelRightClose /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <div v-if="error" class="px-4 py-3 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!data" class="space-y-2 px-4 py-3">
        <Skeleton class="h-20 w-full" /><Skeleton class="h-40 w-full" />
      </div>
      <template v-else>
        <div v-if="data.status === 'skipped'" class="border-b px-4 py-3 text-ui">
          <span class="text-muted-foreground">못 잼 · </span>{{ data.error ?? '—' }}
        </div>

        <dl
          v-if="data.metrics.length"
          class="m-0 grid grid-cols-[88px_minmax(0,1fr)] gap-x-3 gap-y-1.5 border-b px-4 py-3 text-ui"
          data-score-metrics
        >
          <template v-for="metric in data.metrics" :key="metric.name">
            <dt class="text-muted-foreground">{{ metric.name }}</dt>
            <dd class="m-0 tabular-nums">
              <b class="font-semibold">{{ metric.value }}</b>
              <span v-if="metric.base" class="text-muted-foreground">
                · 베이스 {{ metric.base
                }}<template v-if="deltaText(metric.value, metric.base)">
                  · {{ deltaText(metric.value, metric.base) }}</template
                >
              </span>
            </dd>
          </template>
        </dl>

        <dl
          class="m-0 grid grid-cols-[88px_minmax(0,1fr)] gap-x-3 gap-y-1.5 border-b px-4 py-3 text-ui"
          data-score-facts
        >
          <template v-for="fact in data.facts" :key="fact.name">
            <dt class="text-muted-foreground">{{ fact.name }}</dt>
            <dd class="m-0 min-w-0 truncate tabular-nums">{{ fact.value }}</dd>
          </template>
        </dl>

        <div v-if="data.buckets.length" class="border-b px-4 py-3" data-score-buckets>
          <div class="mb-2 text-meta font-semibold text-muted-foreground">{{ words.buckets }}</div>
          <div class="flex flex-wrap gap-1.5">
            <span
              v-for="bucket in data.buckets"
              :key="bucket.name"
              class="inline-flex h-6 items-center gap-1.5 rounded-md border px-2 text-ui tabular-nums"
            >
              <span class="text-muted-foreground">{{ bucket.name }}</span
              ><b class="font-semibold">{{ bucket.value }}</b>
            </span>
          </div>
        </div>

        <div v-if="data.items.length" class="px-4 py-3" data-score-items>
          <div class="mb-2 flex items-center gap-2 text-meta font-semibold text-muted-foreground">
            <span>틀린 것 먼저 · {{ words.itemHead }}</span>
            <span class="ml-auto tabular-nums"
              >틀림 {{ fmt(wrong) }} · {{ words.item }} {{ fmt(data.total_items) }}</span
            >
          </div>
          <ul class="m-0 grid list-none gap-0 p-0">
            <li
              v-for="(item, index) in data.items"
              :key="index"
              class="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 border-b py-1.5 text-ui last:border-b-0"
              :data-ok="item.ok"
            >
              <span class="min-w-0 truncate" :title="item.text">{{ item.text }}</span>
              <span class="flex items-baseline gap-2 tabular-nums whitespace-nowrap">
                <b class="font-semibold" :class="item.ok ? '' : 'text-danger-ink'">{{ item.main }}</b>
                <span v-if="item.sub" class="text-meta text-muted-foreground">{{ item.sub }}</span>
              </span>
            </li>
          </ul>
          <div v-if="data.total_items > data.items.length" class="pt-2 text-meta text-muted-foreground tabular-nums">
            {{ fmt(data.items.length) }} / {{ fmt(data.total_items) }}
          </div>
        </div>
      </template>
    </div>

    <div v-if="data" class="flex shrink-0 items-center gap-2 border-t px-4 py-2.5">
      <Button variant="outline" size="sm" data-score-remeasure @click="emit('remeasure', data.row, data.column)">
        <RotateCcw />다시 재기
      </Button>
    </div>
  </aside>
</template>
