<!--
  실행 한 건의 문제 표시(데이터 탭 표 · 휴지통 표): 남은 문제마다 아이콘 하나(진단 등급 색), 올리면 검사 이름.
  너무 많으면 앞의 것만 보이고 +n. 문제가 없으면 흐린 —.
-->
<script setup lang="ts">
import { GRADES } from '@/system/diagnosis/grades'

import { checkWords } from '@/modules/evaluation/checks'
import type { CheckKey, Grade } from '@/modules/evaluation/types'

const props = defineProps<{
  problems: CheckKey[]
  // 검사마다 등급 (색). 모르면 주의 색
  grades: Partial<Record<CheckKey, Grade>>
}>()

// 한 줄에 보이는 아이콘 수
const MAX_ICONS = 4

function tone(key: CheckKey): string {
  return GRADES[props.grades[key] === 'bad' ? 'bad' : 'warn'].textClass
}
</script>

<template>
  <span class="flex flex-wrap items-center gap-1" :aria-label="problems.map((key) => checkWords(key).name).join(' · ') || '문제 없음'">
    <span
      v-for="key in problems.slice(0, MAX_ICONS)"
      :key="key"
      class="inline-grid size-[22px] place-items-center rounded-md shadow-[inset_0_0_0_1px_var(--border-strong)]"
      :class="tone(key)"
      :title="checkWords(key).name"
      :data-problem="key"
    >
      <component :is="checkWords(key).icon" class="size-3.5" />
    </span>
    <span v-if="problems.length > MAX_ICONS" class="text-meta font-semibold text-muted-foreground">+{{ problems.length - MAX_ICONS }}</span>
    <span v-if="!problems.length" class="text-subtle-foreground">—</span>
  </span>
</template>
