<!--
  고른 모델 판의 머리 (학습 모드 · 진행 · 모델 탭의 오른쪽 위):
    수     평가셋 F1(학습 전보다) · 지금까지 가장 좋은 판과의 차(나아짐 · 나빠짐, 새로 맞힘 · 새로 틀림) · 학습 − 평가 정확도
    오른쪽 바탕 모델 · 데이터(문장 · 평가셋) · 뒤에 고친 것 · 시간 · 장치
    머리   쓰는 중 배지 또는 [쓰는 모델로], 모델 파일이 남아 있는지
-->
<script setup lang="ts">
import { Box, Plug, Scale, Target, TrendingUp } from '@lucide/vue'
import { computed } from 'vue'

import { dateTimeText, fmt } from '@/system/format'
import { Button } from '@/system/ui/button'

import { baselineOf, clock, scoreText } from '@/modules/classification/training/words'
import type { TrainedModelRead } from '@/modules/classification/types'

const props = defineProps<{
  model: TrainedModelRead
  models: TrainedModelRead[]
  busy: boolean
}>()

const emit = defineEmits<{
  use: []
  openWrong: [bucket: 'data' | 'model']
}>()

const baseline = computed(() => baselineOf(props.models))
const newly = computed(() => props.model.metrics.newly ?? null)
const against = computed(() => props.models.find((other) => other.number === newly.value?.against) ?? null)
const gain = computed(() =>
  props.model.score !== null && against.value?.score != null ? props.model.score - against.value.score : null,
)
const gap = computed(() => {
  const value = props.model.metrics.train_minus_eval
  return value === undefined ? null : value * 100
})
const verdict = computed(() => {
  if (props.model.kept === false) return { word: '나빠짐 · 되돌림', tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]' }
  if (gain.value !== null && gain.value >= 0.003) return { word: '나아짐', tone: 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_38%,transparent)]' }
  if (gain.value !== null) return { word: '비슷함', tone: 'text-muted-foreground shadow-[inset_0_0_0_1px_var(--border-strong)]' }
  return null
})
</script>

<template>
  <section class="card overflow-hidden" aria-label="고른 모델" data-model-head>
    <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-1.5 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold"><Box class="size-4 text-muted-foreground" />#{{ model.number }}</h2>
      <span class="text-meta text-muted-foreground">{{ dateTimeText(model.finished_at ?? model.created_at) }}</span>
      <span v-if="!model.has_files && model.status === 'done'" class="text-meta text-muted-foreground">· 파일 지움 · 기록만</span>
      <span class="ml-auto flex items-center gap-2">
        <span v-if="model.is_used" class="inline-flex h-5 items-center rounded-md bg-primary px-1.5 text-meta font-semibold text-primary-foreground">쓰는 중</span>
        <Button
          v-else-if="model.status === 'done'"
          variant="outline"
          size="sm"
          :disabled="busy"
          data-action="model-use"
          @click="emit('use')"
        >
          <Plug />쓰는 모델로
        </Button>
      </span>
    </div>
    <div class="flex flex-wrap items-start gap-x-6 gap-y-3 px-[18px] py-4">
      <div>
        <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><Target class="size-3.5" />F1 · 평가셋</div>
        <div class="text-kpi font-semibold tracking-[-0.02em]" data-model-score>{{ scoreText(model.score) }}</div>
        <div class="text-meta text-muted-foreground">
          학습 전보다
          <template v-if="baseline !== null && model.score !== null">{{ model.score - baseline >= 0 ? '+' : '' }}{{ (model.score - baseline).toFixed(3) }}</template>
          <template v-else>—</template>
        </div>
      </div>
      <div v-if="against">
        <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><TrendingUp class="size-3.5" />#{{ against.number }}보다</div>
        <div class="flex items-center gap-2">
          <span class="text-kpi font-semibold tracking-[-0.02em]" :class="gain !== null && gain < 0 ? 'text-warning-ink' : 'text-success-ink'">
            {{ gain !== null ? `${gain >= 0 ? '+' : ''}${gain.toFixed(3)}` : '—' }}
          </span>
          <span v-if="verdict" class="inline-flex h-5 items-center rounded-md px-1.5 text-meta font-semibold" :class="verdict.tone">{{ verdict.word }}</span>
        </div>
        <div class="text-meta">
          <span class="font-semibold text-success-ink">새로 맞힘 {{ newly?.right ?? 0 }}</span>
          <span class="text-muted-foreground"> · </span>
          <span class="font-semibold text-warning-ink">새로 틀림 {{ newly?.wrong ?? 0 }}</span>
        </div>
      </div>
      <div>
        <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><Scale class="size-3.5" />학습 − 평가</div>
        <div class="text-kpi font-semibold tracking-[-0.02em]">{{ gap !== null ? `${gap.toFixed(1)}%p` : '—' }}</div>
        <div class="text-meta text-muted-foreground">{{ gap !== null && gap > 10 ? '넘침 의심' : '과적합 아님' }}</div>
      </div>
      <dl class="ml-auto grid grid-cols-[auto_auto] gap-x-3 gap-y-0.5 text-ui">
        <dt class="text-muted-foreground">모델</dt>
        <dd class="font-mono text-[12.5px] font-semibold">{{ model.base_model }}</dd>
        <dt class="text-muted-foreground">데이터</dt>
        <dd class="font-semibold">문장 {{ fmt(model.train_count) }} · 평가셋 {{ fmt(model.eval_count) }}</dd>
        <dt class="text-muted-foreground">뒤에 고침</dt>
        <dd class="font-semibold">
          <template v-if="model.fixes.relabel">라벨 {{ model.fixes.relabel }}<template v-if="model.fixes.reverted"> · 되돌림 {{ model.fixes.reverted }}</template></template>
          <template v-else>—</template>
        </dd>
        <dt class="text-muted-foreground">시간</dt>
        <dd class="font-semibold">{{ clock(model.metrics.seconds) }} · {{ model.device }}</dd>
      </dl>
    </div>
  </section>
</template>
