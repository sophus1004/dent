<!--
  스튜디오의 틀: DENT와 따로 된 페이지(#/studio). DENT 사이드바 · ⌘K 없이 자기 머리만 둔다.
    머리  DENT 스튜디오 · 길잡이(워크플로우 · 실행 기록 · 사람 확인 · 모델 · 키) · LLM 연결 상태 · DENT ↗(새 탭)
    본문  고른 화면(RouterView)
  모델 정보(판 · 점수 · 파일)는 DENT와 같은 API에서 읽는다. 브라우저 탭 이름은 'DENT 스튜디오'.
-->
<script setup lang="ts">
import { ArrowUpRight, Workflow } from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'

import { openConnectionSettings } from '@/system/connections/connections'
import { checkedOnce, isConnected } from '@/system/readiness'
import { Button } from '@/system/ui/button'

// 길잡이 칸: 이름 · 갈 주소 · 이 칸이 켜지는 화면들
const TABS = [
  { label: '워크플로우', to: { name: 'studio-flows' }, names: ['studio-flows', 'studio-request'] },
  { label: '실행 기록', to: { name: 'studio-runs' }, names: ['studio-runs'] },
  { label: '사람 확인', to: { name: 'studio-review' }, names: ['studio-review'] },
  { label: '모델', to: { name: 'studio-models' }, names: ['studio-models'] },
  { label: '키', to: { name: 'studio-keys' }, names: ['studio-keys'] },
]
// 브라우저 탭 이름
const TITLE = 'DENT 스튜디오'

const route = useRoute()
const activeTab = computed(() => TABS.find((tab) => tab.names.includes(String(route.name)))?.label ?? null)
// 워크플로우는 LLM이 만들므로 LLM 연결이 있어야 만들 수 있다.
const isLlmOn = computed(() => isConnected('llm'))

let previousTitle = ''
onMounted(() => {
  previousTitle = document.title
  document.title = TITLE
})
onBeforeUnmount(() => {
  document.title = previousTitle
})
</script>

<template>
  <div class="flex min-h-screen flex-col" data-studio>
    <header class="sticky top-0 z-30 flex h-[52px] shrink-0 items-center gap-5 border-b bg-card px-5">
      <RouterLink :to="{ name: 'studio-flows' }" class="flex items-center gap-2 whitespace-nowrap" aria-label="DENT 스튜디오">
        <span class="grid size-[26px] place-items-center rounded-[7px] bg-primary text-primary-foreground"><Workflow class="size-4" /></span>
        <b class="text-body font-extrabold tracking-[-0.01em]">DENT</b>
        <span class="text-body font-semibold text-muted-foreground">스튜디오</span>
      </RouterLink>
      <nav class="flex h-full min-w-0 gap-0.5 overflow-x-auto" aria-label="스튜디오">
        <RouterLink
          v-for="tab in TABS"
          :key="tab.label"
          :to="tab.to"
          class="relative inline-flex h-full items-center px-2.5 text-body font-[550] whitespace-nowrap transition-colors"
          :class="
            activeTab === tab.label
              ? 'text-foreground after:absolute after:inset-x-2 after:-bottom-px after:h-0.5 after:rounded-full after:bg-primary'
              : 'text-muted-foreground hover:text-foreground'
          "
          :aria-current="activeTab === tab.label ? 'page' : undefined"
          :data-studio-tab="tab.label"
        >
          {{ tab.label }}
        </RouterLink>
      </nav>
      <span class="ml-auto flex shrink-0 items-center gap-3">
        <button
          v-if="checkedOnce"
          type="button"
          class="inline-flex items-center gap-1.5 text-meta whitespace-nowrap text-muted-foreground hover:text-foreground"
          data-studio-llm
          @click="openConnectionSettings()"
        >
          <span class="size-1.5 rounded-full" :class="isLlmOn ? 'bg-success' : 'ring-[1.5px] ring-subtle-foreground ring-inset'" />
          LLM {{ isLlmOn ? '연결됨' : '미연결' }}
        </button>
        <Button variant="outline" size="sm" as-child>
          <a href="#/" target="_blank" rel="noopener" data-action="studio-dent">DENT<ArrowUpRight /></a>
        </Button>
      </span>
    </header>
    <main class="@container mx-auto w-full max-w-[1400px] flex-1 px-6 py-5">
      <RouterView />
    </main>
  </div>
</template>
