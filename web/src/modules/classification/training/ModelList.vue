<!--
  모델 버전 목록 (학습 모드 · 진행 탭의 왼쪽): 새 버전이 위.
  줄마다 번호 · 평가셋 F1 · 앞 버전과의 차(▲ 초록 · ▼ 호박) · 데이터 되돌림 · 실패 · 멈춤 · 도는 버전은 진행 막대.
  줄을 누르면 select로 그 버전을 고른다(부모가 주소의 ?model=로 둔다).
-->
<script setup lang="ts">
import { Boxes } from '@lucide/vue'

import { fmt } from '@/system/format'

import { clock, deltaOf, scoreText } from '@/modules/classification/training/words'
import type { TrainedModelRead } from '@/modules/classification/types'

const props = defineProps<{
  models: TrainedModelRead[]
  selected: number | null
  // 도는 버전의 진행(%)
  percent: number | null
}>()

const emit = defineEmits<{
  select: [number: number]
}>()

function deltaText(model: TrainedModelRead): { text: string; tone: string } | null {
  const delta = deltaOf(model, props.models)
  if (delta === null) return null
  const up = delta >= 0
  return { text: `${up ? '▲' : '▼'} ${Math.abs(delta).toFixed(3)}`, tone: up ? 'text-success-ink' : 'text-warning-ink' }
}
</script>

<template>
  <section class="card overflow-hidden" aria-label="모델" data-model-list>
    <div class="flex min-h-11 items-center gap-2.5 border-b py-2 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold"><Boxes class="size-4 text-muted-foreground" />모델</h2>
      <span class="text-meta text-muted-foreground"><b class="font-semibold text-foreground">{{ fmt(models.length) }}</b>개 · 평가셋 F1</span>
    </div>
    <button
      v-for="model in models"
      :key="model.number"
      type="button"
      class="grid w-full gap-0.5 border-b px-3.5 py-2.5 text-left text-ui"
      :class="model.number === selected ? 'bg-accent shadow-[inset_3px_0_0_var(--primary)]' : 'hover:bg-muted'"
      :data-model="model.number"
      @click="emit('select', model.number)"
    >
      <span class="flex items-center gap-2">
        <b class="w-10 font-semibold">#{{ model.number }}</b>
        <template v-if="model.status === 'running' || model.status === 'queued'">
          <span class="relative block h-1.5 w-20 overflow-hidden rounded-full bg-muted">
            <span class="absolute inset-y-0 left-0 rounded-full bg-primary" :style="{ width: `${percent ?? 5}%` }" />
          </span>
          <span class="text-meta text-muted-foreground">{{ percent ?? 0 }}%</span>
        </template>
        <template v-else-if="model.status === 'done'">
          <b class="text-[15px] font-[650]">{{ scoreText(model.score) }}</b>
          <span v-if="deltaText(model)" class="text-meta font-semibold" :class="deltaText(model)?.tone">{{ deltaText(model)?.text }}</span>
        </template>
        <span v-else class="text-meta font-semibold" :class="model.status === 'failed' ? 'text-danger-ink' : 'text-muted-foreground'">
          {{ model.status === 'failed' ? '실패' : '멈춤' }}
        </span>
        <span class="ml-auto flex gap-1">
          <span
            v-if="model.kept === false"
            class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold text-warning-ink shadow-[inset_0_0_0_1px_var(--border-strong)]"
          >데이터 되돌림</span>
        </span>
      </span>
      <span class="pl-12 text-meta text-muted-foreground">
        문장 {{ fmt(model.train_count) }} · {{ model.device }}
        <template v-if="model.metrics.seconds"> · {{ clock(model.metrics.seconds) }}</template>
        <template v-if="model.fixes.relabel"> · 뒤에 고침 {{ model.fixes.relabel }}</template>
      </span>
    </button>
  </section>
</template>
