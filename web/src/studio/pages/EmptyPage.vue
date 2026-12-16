<!--
  스튜디오 · 아직 쌓인 것이 없는 화면(실행 기록 · 사람 확인 · 키): 결론 줄(이름 0) · 빈 칸(아이콘 · 없음 · 무엇이 쌓이나).
  배포 · 실행 · 사람 확인 · 키는 아직 없어 늘 비어 있다. 라우트가 이름 · 아이콘 · 글을 props로 준다.
-->
<script setup lang="ts">
import type { LucideIcon } from '@lucide/vue'

defineProps<{
  // 결론 줄의 이름(예: '실행 기록')
  title: string
  // 빈 칸의 아이콘
  icon: LucideIcon
  // 무엇이 여기에 쌓이나(낱말 · 짧은 줄)
  note: string
}>()
</script>

<template>
  <div class="space-y-3" :data-studio-empty-page="title">
    <div class="flex flex-wrap items-baseline gap-x-3 gap-y-2">
      <b class="text-title font-semibold">{{ title }}</b>
    </div>
    <section class="card grid place-items-center gap-2 px-6 py-12 text-center" :aria-label="title">
      <span class="grid size-10 place-items-center rounded-xl bg-muted text-muted-foreground"><component :is="icon" class="size-5" /></span>
      <b class="text-body font-semibold">{{ title }} 기능은 준비 중입니다</b>
      <span class="text-ui text-muted-foreground">{{ note }}</span>
    </section>
  </div>
</template>
