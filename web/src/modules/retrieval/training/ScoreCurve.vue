<!--
  검증 nDCG@10 곡선 (검색 버전 페이지의 학습 칸): 학습 전(베이스) · 에폭마다의 검증 질의 nDCG@10(보라), 고른 에폭에 점.
  세로는 값들의 범위에 맞춰 넓힌다(0.9 근처의 작은 차이가 보이게). svg 하나, 색은 globals.css 변수.
-->
<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  // 처음 값(학습 전) + 에폭마다 값. 없는 값(null)은 건너뛴다
  values: (number | null)[]
  // 고른 에폭(1부터). 없으면 점 없음
  bestEpoch: number | null
}>()

const WIDTH = 520
const HEIGHT = 160
const PAD = { left: 40, right: 18, top: 12, bottom: 22 }
// 세로 범위 여백(값 차이의 몫)
const MARGIN_SHARE = 0.25
// 값이 모두 같을 때의 세로 폭
const MIN_SPAN = 0.02

const known = computed(() => props.values.filter((value): value is number => value !== null))
const range = computed(() => {
  const low = Math.min(...known.value)
  const high = Math.max(...known.value)
  const span = Math.max(MIN_SPAN, high - low)
  return { low: Math.max(0, low - span * MARGIN_SHARE), high: Math.min(1, high + span * MARGIN_SHARE) }
})

function x(index: number): number {
  const span = Math.max(1, props.values.length - 1)
  return PAD.left + ((WIDTH - PAD.left - PAD.right) * index) / span
}
function y(value: number): number {
  const { low, high } = range.value
  return PAD.top + (HEIGHT - PAD.top - PAD.bottom) * (1 - (value - low) / Math.max(1e-6, high - low))
}
const points = computed(() =>
  props.values
    .map((value, index) => (value === null ? null : `${x(index).toFixed(1)},${y(value).toFixed(1)}`))
    .filter(Boolean)
    .join(' '),
)
const ticks = computed(() => [0, 0.5, 1].map((share) => range.value.low + (range.value.high - range.value.low) * share))
</script>

<template>
  <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" width="100%" class="block" role="img" aria-label="검증 nDCG@10 곡선">
    <g v-for="tick in ticks" :key="tick">
      <line :x1="PAD.left" :x2="WIDTH - PAD.right" :y1="y(tick)" :y2="y(tick)" stroke="var(--grid)" />
      <text :x="PAD.left - 6" :y="y(tick) + 3.5" text-anchor="end" font-size="10" fill="var(--subtle-foreground)">
        {{ tick.toFixed(3) }}
      </text>
    </g>
    <text
      v-for="(_, index) in values"
      :key="`x${index}`"
      :x="x(index)"
      :y="HEIGHT - 6"
      text-anchor="middle"
      font-size="10"
      fill="var(--subtle-foreground)"
    >
      {{ index === 0 ? '베이스' : index }}
    </text>
    <polyline :points="points" fill="none" stroke="var(--primary)" stroke-width="2" stroke-linejoin="round" />
    <circle
      v-if="bestEpoch !== null && values[bestEpoch] !== null && values[bestEpoch] !== undefined"
      :cx="x(bestEpoch)"
      :cy="y(values[bestEpoch] as number)"
      r="4"
      fill="var(--primary)"
      stroke="var(--card)"
      stroke-width="2"
    />
  </svg>
</template>
