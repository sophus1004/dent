<!--
  스튜디오 · 워크플로우 목록(#/studio): 결론 줄(워크플로우 n · 배포 n · 초안 n) · [새 워크플로우 요청] · 목록.
  워크플로우는 LLM이 요청을 읽고 만든다(손으로 단계를 만지는 편집기는 두지 않는다). 아직 저장 · 만들기가 없어 늘 빈 목록이다.
-->
<script setup lang="ts">
import { Sparkles, Workflow } from '@lucide/vue'
import { RouterLink } from 'vue-router'

import { Button } from '@/system/ui/button'
</script>

<template>
  <div class="space-y-3" data-studio-flows>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <b class="text-title font-semibold">워크플로우 0</b>
      <span class="text-ui text-muted-foreground">배포 0 · 초안 0</span>
      <Button size="sm" class="ml-auto" as-child>
        <RouterLink :to="{ name: 'studio-request' }" data-action="studio-new"><Sparkles />새 워크플로우 요청</RouterLink>
      </Button>
    </div>

    <section class="card overflow-hidden" aria-label="워크플로우">
      <div class="grid grid-cols-[minmax(0,1.3fr)_110px_minmax(0,1.6fr)_130px_64px_72px] items-center gap-3 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] py-2 text-meta font-semibold text-muted-foreground">
        <span>이름</span><span>상태</span><span>분류 판</span><span>입구</span><span class="text-right">24시간</span><span class="text-right">확인 대기</span>
      </div>
      <div class="grid place-items-center gap-2 px-6 py-12 text-center" data-studio-empty>
        <span class="grid size-10 place-items-center rounded-xl bg-accent text-accent-foreground"><Workflow class="size-5" /></span>
        <b class="text-body font-semibold">워크플로우 없음</b>
        <span class="text-ui text-muted-foreground">요청 → LLM이 짬 → 보고 → 배포</span>
      </div>
    </section>
  </div>
</template>
