<!--
  앱의 틀: 왼쪽 사이드바, 오른쪽 지금 화면, 그리고 ⌘K 팔레트와 연결 설정 · 작업 실행기 대화상자, 오른쪽 아래 알림.
  화면은 저마다 맨 위에 상단 바를 둔다.
  켤 때 /readyz 묻기를 시작하고, 파일을 받는 칸 밖에 끌어 놓은 파일을 브라우저가 열지 않게 막는다.
  따로 된 페이지(라우트 meta.shell = 'bare', 스튜디오)는 사이드바 · ⌘K 없이 그 화면이 자기 틀을 그린다.
  작업 결과 살피기(끝난 작업 알림 · 확인 안 한 실패 수)는 DENT 화면을 처음 열 때 시작한다(따로 된 페이지에 DENT 작업 알림이 뜨지 않게).
-->
<script setup lang="ts">
import { setLucideProps } from '@lucide/vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'

import ConnectionDialog from '@/system/connections/ConnectionDialog.vue'
import { useJobAnnouncer } from '@/system/jobAnnounce'
import { startJobFeed } from '@/system/jobFeed'
import AppSidebar from '@/system/layout/AppSidebar.vue'
import CommandPalette from '@/system/layout/CommandPalette.vue'
import Toaster from '@/system/layout/Toaster.vue'
import { startReadinessPolling } from '@/system/readiness'
import { preventFileDropOutsideZones } from '@/system/sources/fileDrop'
import { TooltipProvider } from '@/system/ui/tooltip'
import WorkersDialog from '@/system/workers/WorkersDialog.vue'

// 툴팁이 뜨기까지 기다리는 시간(밀리초)
const TOOLTIP_DELAY_MS = 200

// 아이콘 선 굵기
setLucideProps({ strokeWidth: 1.75 })

const isPaletteOpen = ref(false)
const { announce } = useJobAnnouncer()
const route = useRoute()
const router = useRouter()
// 지금 화면이 DENT 틀 없이 그리는 따로 된 페이지인지
const isBare = computed(() => route.meta.shell === 'bare')
let isFeedStarted = false
// 첫 주소를 읽었는지. 그 전에 그리면 따로 된 페이지에서도 DENT 사이드바가 잠깐 보인다.
const isRouteReady = ref(false)

onMounted(async () => {
  startReadinessPolling()
  preventFileDropOutsideZones()
  // 처음 주소를 읽기 전에는 meta가 비어 있어, 주소가 정해진 뒤에 본다.
  await router.isReady()
  isRouteReady.value = true
  watch(
    isBare,
    (bare) => {
      if (bare || isFeedStarted) return
      isFeedStarted = true
      startJobFeed(announce)
    },
    { immediate: true },
  )
})
</script>

<template>
  <TooltipProvider :delay-duration="TOOLTIP_DELAY_MS">
    <template v-if="isRouteReady">
      <RouterView v-if="isBare" />
      <div v-else class="flex min-h-screen">
        <AppSidebar @open-palette="isPaletteOpen = true" />
        <div class="flex min-w-0 flex-1 flex-col">
          <RouterView />
        </div>
      </div>
      <CommandPalette v-if="!isBare" v-model:open="isPaletteOpen" />
    </template>
    <ConnectionDialog />
    <WorkersDialog />
    <Toaster />
  </TooltipProvider>
</template>
