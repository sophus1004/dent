<!--
  손실 곡선 (검색 버전 페이지의 학습 칸): 에폭마다 학습 손실(회색) · 검증 손실(보라), 고른 에폭(검증 nDCG@10이 가장 높음)에 점선.
  svg 하나로 그리고 색은 globals.css 변수(--chart-bar · --primary · --grid)를 쓴다.
-->
<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  train: number[]
  valid: number[]
  // 고른 에폭(1부터). 없으면 점선 없음
  bestEpoch: number | null
}>()

const WIDTH = 520
const HEIGHT = 160
const PAD = { left: 34, right: 18, top: 10, bottom: 22 }

const top = computed(() => Math.max(0.1, ...props.train, ...props.valid) * 1.1)
const count = computed(() => Math.max(props.train.length, props.valid.length))

function x(index: number): number {
  const span = Math.max(1, count.value - 1)
  return PAD.left + ((WIDTH - PAD.left - PAD.right) * index) / span
}
function y(value: number): number {
  return PAD.top + (HEIGHT - PAD.top - PAD.bottom) * (1 - value / top.value)
}
function points(values: number[]): string {
  return values.map((value, index) => `${x(index).toFixed(1)},${y(value).toFixed(1)}`).join(' ')
}
const ticks = computed(() => [0, 0.25, 0.5, 0.75, 1].map((share) => top.value * share))
// 눈금 글의 소수 자리: 검색 대조 학습의 손실은 0.1 아래로 내려가 두 자리가 있어야 눈금이 겹치지 않는다
const tickDigits = computed(() => (top.value < 1 ? 2 : 1))
</script>

<template>
  <svg :viewBox="`0 0 ${WIDTH} ${HEIGHT}`" width="100%" class="block" role="img" aria-label="손실 곡선">
    <g v-for="tick in ticks" :key="tick">
      <line :x1="PAD.left" :x2="WIDTH - PAD.right" :y1="y(tick)" :y2="y(tick)" stroke="var(--grid)" />
      <text :x="PAD.left - 6" :y="y(tick) + 3.5" text-anchor="end" font-size="10" fill="var(--subtle-foreground)">
        {{ tick.toFixed(tickDigits) }}
      </text>
    </g>
    <text
      v-for="index in count"
      :key="`x${index}`"
      :x="x(index - 1)"
      :y="HEIGHT - 6"
      text-anchor="middle"
      font-size="10"
      fill="var(--subtle-foreground)"
    >
      {{ index }}
    </text>
    <line
      v-if="bestEpoch && bestEpoch <= count"
      :x1="x(bestEpoch - 1)"
      :x2="x(bestEpoch - 1)"
      :y1="PAD.top"
      :y2="HEIGHT - PAD.bottom"
      stroke="var(--primary)"
      stroke-dasharray="3 3"
    />
    <polyline :points="points(train)" fill="none" stroke="var(--chart-bar)" stroke-width="2" stroke-linejoin="round" />
    <polyline :points="points(valid)" fill="none" stroke="var(--primary)" stroke-width="2" stroke-linejoin="round" />
  </svg>
</template>
