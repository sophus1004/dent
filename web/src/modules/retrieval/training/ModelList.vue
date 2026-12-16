<!--
  검색 버전 목록 (학습 모드 · 진행 탭의 왼쪽): 새 버전이 위.
  줄마다 번호 · nDCG@10 · 베이스와의 차(같은 데이터 · 학습 없이, ▲ 초록 · ▼ 호박) · 실패 · 멈춤 · 도는 버전은 진행 막대.
  줄을 누르면 select로 그 버전을 고른다(부모가 주소의 ?model=로 둔다).
-->
<script setup lang="ts">
import { Boxes } from '@lucide/vue'

import { fmt } from '@/system/format'
import { shortBase } from '@/system/models/board'

import { clock, deltaText, scoreText } from '@/modules/retrieval/training/words'
import type { TrainedModelRead } from '@/modules/retrieval/types'

defineProps<{
  models: TrainedModelRead[]
  selected: number | null
}>()

const emit = defineEmits<{
  select: [number: number]
}>()

function gainOf(model: TrainedModelRead): { text: string; tone: string } | null {
  const base = model.metrics.base?.ndcg_at_10
  if (model.score === null || base === undefined) return null
  const delta = deltaText(model.score, base)
  if (!delta || delta === '=') return { text: '변화 없음', tone: 'text-muted-foreground' }
  return { text: delta, tone: delta.startsWith('+') ? 'text-success-ink' : 'text-warning-ink' }
}
</script>

<template>
  <section class="card overflow-hidden" aria-label="버전" data-model-list>
    <div class="flex min-h-11 items-center gap-2.5 border-b py-2 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold">
        <Boxes class="size-4 text-muted-foreground" />버전
      </h2>
      <span class="text-meta text-muted-foreground"
        ><b class="font-semibold text-foreground">{{ fmt(models.length) }}</b
        >개 · nDCG@10 · 베이스 대비</span
      >
    </div>
    <button
      v-for="model in models"
      :key="model.number"
      type="button"
      class="grid w-full gap-0.5 border-b px-3.5 py-2.5 text-left text-ui last:border-b-0"
      :class="model.number === selected ? 'bg-accent shadow-[inset_3px_0_0_var(--primary)]' : 'hover:bg-muted'"
      :data-model="model.number"
      @click="emit('select', model.number)"
    >
      <span class="flex items-center gap-2">
        <b class="w-10 font-semibold">#{{ model.number }}</b>
        <template v-if="model.status === 'running' || model.status === 'queued'">
          <span class="text-meta text-accent-foreground">{{ model.status === 'queued' ? '대기 중' : '학습 중' }}</span>
        </template>
        <template v-else-if="model.status === 'done'">
          <b class="text-[15px] font-[650]">{{ scoreText(model.score) }}</b>
          <span v-if="gainOf(model)" class="text-meta font-semibold" :class="gainOf(model)?.tone">{{
            gainOf(model)?.text
          }}</span>
        </template>
        <span
          v-else
          class="text-meta font-semibold"
          :class="model.status === 'failed' ? 'text-danger-ink' : 'text-muted-foreground'"
        >
          {{ model.status === 'failed' ? '실패' : '멈춤' }}
        </span>
      </span>
      <span class="pl-12 text-meta text-muted-foreground">
        {{ shortBase(model.base_model) }} · 학습
        {{ fmt(model.train_count - Number(model.settings.dev_queries ?? 0)) }} · 검증
        {{ fmt(Number(model.settings.dev_queries ?? 0)) }} · {{ model.device }}
        <template v-if="model.metrics.seconds"> · {{ clock(model.metrics.seconds) }}</template>
      </span>
    </button>
  </section>
</template>
