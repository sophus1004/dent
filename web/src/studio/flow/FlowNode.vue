<!--
  워크플로우 그림의 칸 하나: 종류 이름 · 아이콘 · 이름 · 사실 한 줄. 바뀐 칸은 보라 테두리, 길 밖의 칸은 흐리게.
-->
<script setup lang="ts">
import {
  ArrowLeftRight,
  FileOutput,
  Globe,
  Scissors,
  Send,
  Split,
  Tag,
  UserCheck,
  Webhook,
  type LucideIcon,
} from '@lucide/vue'

import type { FlowStep } from '@/studio/types'
import { STEP_KIND_WORDS } from '@/studio/words'

defineProps<{
  // 단계
  step: FlowStep
  // 고치기 · 답으로 바뀐 칸인지 · 진하게 둔 길 밖이라 흐리게 둘지
  changed: boolean
  dim: boolean
}>()

// 칸 종류마다 아이콘
const ICONS: Record<string, LucideIcon> = {
  entry: Webhook,
  clean: Scissors,
  classify: Tag,
  gate: Split,
  map: ArrowLeftRight,
  review: UserCheck,
  response: Send,
  webhook: Globe,
  file: FileOutput,
}
</script>

<template>
  <div
    class="grid w-full max-w-[15rem] grid-cols-[28px_minmax(0,1fr)] items-center gap-x-2.5 rounded-lg border bg-card px-2.5 py-2 transition-opacity"
    :class="[changed ? 'border-primary ring-3 ring-primary/18' : 'border-border', dim ? 'opacity-35' : '']"
    :data-node="step.key"
    :data-changed="changed || undefined"
  >
    <span class="col-span-2 text-[10.5px] text-muted-foreground">{{ STEP_KIND_WORDS[step.kind] ?? step.kind }}</span>
    <span class="grid size-7 place-items-center rounded-md bg-muted text-muted-foreground">
      <component :is="ICONS[step.kind] ?? Tag" class="size-3.5" />
    </span>
    <span class="grid min-w-0">
      <b class="truncate text-meta font-semibold" :title="step.title">{{ step.title }}</b>
      <span class="truncate text-[11px] text-muted-foreground" :title="step.facts">{{ step.facts }}</span>
    </span>
  </div>
</template>
