<!-- 수정 방법을 고르는 화면. 자동 작업은 도우미 패널에서 범위와 허락을 확인한 뒤 시작한다. -->
<script setup lang="ts">
import { ArrowRight, ChevronRight, Sparkles } from '@lucide/vue'
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { setHelperOpen } from '@/system/helper/helperSignals'
import { isConnected, checkedOnce } from '@/system/readiness'
import { settingsPath } from '@/system/settings'
import { Button } from '@/system/ui/button'
const props = defineProps<{
  dataset: { id: number }
  steps: string
  tasks: { title: string; detail: string; path: string }[]
  offlineRules?: boolean
}>()
const route = useRoute()
const base = computed(() => route.path.slice(0, route.path.lastIndexOf('/')))
</script>
<template>
  <div class="space-y-5 px-6 py-5 xl:px-8">
    <section class="card overflow-hidden">
      <div class="space-y-3 bg-linear-to-r from-accent to-card p-6">
        <h2 class="flex items-center gap-2 text-[19px] font-bold">
          <Sparkles class="size-5 text-primary" />도우미와 함께 정리하기
        </h2>
        <p class="text-body">{{ props.steps }}</p>
        <p v-if="checkedOnce && !isConnected('llm')" class="text-ui text-muted-foreground">
          {{
            offlineRules
              ? 'AI 연결 없이 규칙으로 깨진 글자와 정답과 같은 오답을 정리할 수 있습니다.'
              : 'AI 작업을 시작하려면 모델을 연결하세요. 아래에서 직접 검토할 수도 있습니다.'
          }}
        </p>
        <p v-else class="text-ui text-muted-foreground">
          도우미를 열고 처리할 범위를 확인하세요. 이 화면을 여는 것만으로 데이터가 바뀌지 않습니다.
        </p>
        <div class="flex flex-wrap items-center gap-3">
          <Button size="lg" @click="setHelperOpen(true)"
            >{{ offlineRules && checkedOnce && !isConnected('llm') ? '규칙 정리 열기' : 'AI 도우미 열기' }}<ArrowRight
          /></Button>
          <RouterLink
            v-if="checkedOnce && !isConnected('llm')"
            class="text-ui font-semibold text-primary"
            :to="settingsPath('models')"
            >AI 연결 설정</RouterLink
          >
        </div>
      </div>
    </section>
    <section>
      <h2 class="mb-3 text-[18px] font-bold">직접 수정하고 검토하기</h2>
      <div class="card divide-y overflow-hidden">
        <RouterLink
          v-for="item in tasks"
          :key="item.title"
          :to="base + '/' + item.path"
          class="flex items-center gap-3 px-5 py-4 hover:bg-accent/40"
        >
          <div class="flex-1">
            <h3 class="text-[15px] font-semibold">{{ item.title }}</h3>
            <p class="mt-1 text-ui text-muted-foreground">{{ item.detail }}</p>
          </div>
          <ChevronRight class="size-4 text-muted-foreground" />
        </RouterLink>
      </div>
    </section>
  </div>
</template>
