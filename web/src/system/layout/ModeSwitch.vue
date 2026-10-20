<!--
  머리 줄 오른쪽 끝의 모드 바꾸기 [데이터 | 학습]: 누르면 같은 데이터셋의 페이지째 다른 모드로 간다.
  어느 모듈이든 쓴다. 칸마다 이름 · 아이콘 · 갈 곳, 그리고 그 모드에서 도는 일이 있으면 짧은 글(예: '12분')을 돌아가는 점과 함께 보인다.
-->
<script setup lang="ts">
import { LoaderCircle } from '@lucide/vue'
import type { Component } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'

export interface ModeItem {
  key: string
  label: string
  icon: Component
  to: RouteLocationRaw
  active: boolean
  // 그 모드에서 도는 일의 짧은 글. 없으면 안 보인다.
  busy?: string | null
}

defineProps<{
  modes: ModeItem[]
}>()
</script>

<template>
  <nav
    class="ml-1 inline-flex h-8 items-center gap-0.5 rounded-lg border border-border-strong bg-card p-[3px] shadow-(--shadow-xs)"
    aria-label="모드"
    data-mode-switch
  >
    <RouterLink
      v-for="mode in modes"
      :key="mode.key"
      :to="mode.to"
      class="inline-flex h-6 items-center gap-1.5 rounded-md px-2.5 text-ui font-[550] transition-colors"
      :class="
        mode.active
          ? 'bg-accent text-accent-foreground shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--primary)_35%,transparent)]'
          : 'text-muted-foreground hover:text-foreground'
      "
      :aria-current="mode.active ? 'page' : undefined"
      :data-mode="mode.key"
    >
      <component :is="mode.icon" class="size-3.5" />{{ mode.label }}
      <span v-if="mode.busy" class="inline-flex items-center gap-1 text-meta font-semibold text-primary" data-mode-busy>
        <LoaderCircle class="size-3 animate-spin" />{{ mode.busy }}
      </span>
    </RouterLink>
  </nav>
</template>
