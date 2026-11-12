<!--
  설정 › 시스템 모델 줄의 상태: 점 + 낱말 + 값. 받는 중이면 아래에 진행 막대를 둔다.
-->
<script setup lang="ts">
import { DOT_CLASS, WORD_CLASS, type RowTone } from '@/system/connections/connections'

defineProps<{
  tone: RowTone
  word: string
  // 낱말 옆의 작은 글. 없으면 ''
  rest?: string
  // 0~1. 진행이 없으면 null
  progress?: number | null
}>()
</script>

<template>
  <span class="grid min-w-0 gap-1" :title="rest ? `${word} · ${rest}` : word" data-status>
    <span class="inline-flex min-w-0 items-center gap-1.5">
      <span class="size-1.5 shrink-0 rounded-full" :class="DOT_CLASS[tone]" />
      <b class="shrink-0 font-semibold" :class="WORD_CLASS[tone]">{{ word }}</b>
      <span v-if="rest" class="truncate text-meta text-muted-foreground">{{ rest }}</span>
    </span>
    <span v-if="progress !== null && progress !== undefined" class="block h-[3px] max-w-36 overflow-hidden rounded-full bg-muted">
      <span class="block h-full rounded-full bg-primary" :style="{ width: `${progress * 100}%` }" />
    </span>
  </span>
</template>
