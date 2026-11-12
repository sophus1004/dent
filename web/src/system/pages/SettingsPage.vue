<!--
  설정 화면 (#/settings/<칸>): 왼쪽 칸 목록 · 오른쪽 그 칸.
    시스템 모델   임베딩 · 판정 모델 · LLM을 역할마다 여러 개 등록 · 기본 ★ (ModelsSection)
    작업 실행기   실행기 수 · 번호마다 상태 (WorkersSection)
    상태          /readyz: 준비 상태 · 시스템 · 모델 (StatusSection)
    화면          테마 (DisplaySection)
  칸은 주소에 둔다(다른 곳에서 openSettings('workers')로 바로 연다, 모르는 칸이면 시스템 모델).
  놓인 칸이 45rem보다 좁으면 칸 목록을 위의 한 줄로 바꾼다.
-->
<script setup lang="ts">
import { Settings } from '@lucide/vue'
import { computed, type Component } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import ModelsSection from '@/system/connections/ModelsSection.vue'
import TopBar from '@/system/layout/TopBar.vue'
import DisplaySection from '@/system/pages/DisplaySection.vue'
import StatusSection from '@/system/pages/StatusSection.vue'
import { SETTINGS_SECTIONS, settingsPath, settingsSection, type SettingsSection } from '@/system/settings'
import WorkersSection from '@/system/workers/WorkersSection.vue'

// 칸마다 그릴 부품
const SECTION_COMPONENTS: Record<SettingsSection, Component> = {
  models: ModelsSection,
  workers: WorkersSection,
  status: StatusSection,
  display: DisplaySection,
}

const route = useRoute()
const section = computed(() => settingsSection(route.params.section))
const current = computed(() => SETTINGS_SECTIONS.find((item) => item.id === section.value) ?? SETTINGS_SECTIONS[0])
</script>

<template>
  <TopBar :crumbs="[{ label: '설정', icon: Settings, to: settingsPath('models') }, { label: current.label }]" />

  <div class="@container mx-auto w-full max-w-[1080px] px-5 py-7 md:px-8">
    <div class="grid grid-cols-[11rem_minmax(0,1fr)] items-start gap-8 @max-[45rem]:grid-cols-1 @max-[45rem]:gap-4">
      <nav
        class="sticky top-[76px] flex flex-col gap-0.5 @max-[45rem]:static @max-[45rem]:flex-row @max-[45rem]:overflow-x-auto"
        aria-label="설정 칸"
      >
        <RouterLink
          v-for="item in SETTINGS_SECTIONS"
          :key="item.id"
          :to="settingsPath(item.id)"
          class="flex h-8 shrink-0 items-center gap-2.5 rounded-lg px-2.5 text-ui whitespace-nowrap transition-colors"
          :class="
            item.id === section
              ? 'bg-card font-semibold text-foreground shadow-[0_0_0_1px_var(--border)]'
              : 'text-muted-foreground hover:bg-muted hover:text-foreground'
          "
          :aria-current="item.id === section ? 'page' : undefined"
          :data-settings-section="item.id"
        >
          <component :is="item.icon" class="size-4 shrink-0" />{{ item.label }}
        </RouterLink>
      </nav>

      <div class="min-w-0">
        <h1 class="mb-4 text-title font-semibold">{{ current.label }}</h1>
        <component :is="SECTION_COMPONENTS[section]" :key="section" />
      </div>
    </div>
  </div>
</template>
