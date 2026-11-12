<!--
  고르기 상자 하나(모델 화면의 선택 모드): 모두 고름(✓) · 일부(−) · 안 고름(빈 칸) · 못 고름(흐림).
  누르기는 상자를 둔 줄 · 머리가 받는다(이 부품은 모양만).
-->
<script setup lang="ts">
import { Check } from '@lucide/vue'

defineProps<{
  // all: 모두 고름 · some: 일부 · none: 안 고름
  state: 'all' | 'some' | 'none'
  // 못 고르는 줄(잠김)
  disabled?: boolean
}>()
</script>

<template>
  <span
    class="grid size-[15px] shrink-0 place-items-center rounded-[4px]"
    :class="[
      state === 'none' ? 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]' : 'bg-primary text-primary-foreground',
      { 'opacity-40': disabled },
    ]"
    aria-hidden="true"
  >
    <Check v-if="state === 'all'" class="size-3" :stroke-width="3" />
    <span v-else-if="state === 'some'" class="h-0.5 w-2 rounded bg-primary-foreground" />
  </span>
</template>
