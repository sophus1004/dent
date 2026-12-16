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
  <main class="page space-y-5">
    <h1 class="work-title">시스템 설정</h1>
    <nav class="work-tabs" aria-label="설정 칸">
      <RouterLink
        v-for="item in SETTINGS_SECTIONS"
        :key="item.id"
        :to="settingsPath(item.id)"
        :aria-current="item.id === section ? 'page' : undefined"
        :data-settings-section="item.id"
      >
        <component :is="item.icon" class="size-4 shrink-0" />{{ item.label }}
      </RouterLink>
    </nav>
    <component :is="SECTION_COMPONENTS[section]" :key="section" />
  </main>
</template>
