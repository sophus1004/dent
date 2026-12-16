<!--
  스튜디오 · 워크플로우 목록(/studio/#/): 결론 줄(워크플로우 n · 상태마다 n) · [새 워크플로우 요청] · 목록(바뀐 것부터).
  워크플로우는 LLM이 요청을 읽고 만든다(손으로 단계를 만지는 편집기는 두지 않는다). 줄을 누르면 그 워크플로우.
  짜는 중인 워크플로우가 있으면 2초마다 다시 읽는다.
-->
<script setup lang="ts">
import { ChevronRight, Sparkles, Workflow } from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

import { listFlows } from '@/studio/api'
import type { FlowRead, FlowStatus } from '@/studio/types'
import { STATUS_WORDS, TONE_CLASS } from '@/studio/words'

// 짜는 중일 때 다시 읽는 간격
const POLL_MS = 2000
// 결론 줄에 보이는 상태 차례
const STATUS_ORDER: FlowStatus[] = ['ready', 'asking', 'building', 'failed']

const flows = ref<FlowRead[] | null>(null)
const error = ref<string | null>(null)
let controller: AbortController | null = null
let timer: number | null = null

const counts = computed(() =>
  STATUS_ORDER.map((status) => ({
    status,
    count: flows.value?.filter((flow) => flow.status === status).length ?? 0,
  })).filter((item) => item.count > 0),
)

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    flows.value = await listFlows(controller.signal)
    error.value = null
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
  const isBuilding = flows.value?.some((flow) => flow.status === 'building') ?? false
  timer = isBuilding ? window.setTimeout(() => void load(), POLL_MS) : null
}

onMounted(() => void load())
onBeforeUnmount(() => {
  controller?.abort()
  if (timer !== null) window.clearTimeout(timer)
})
</script>

<template>
  <div class="space-y-3" data-studio-flows>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <b class="text-title font-semibold">워크플로우 {{ flows?.length ?? 0 }}</b>
      <span v-if="counts.length" class="text-ui text-muted-foreground">
        <template v-for="(item, index) in counts" :key="item.status">
          <template v-if="index"> · </template>{{ STATUS_WORDS[item.status].label }} {{ item.count }}
        </template>
      </span>
      <Button size="sm" class="ml-auto" as-child>
        <RouterLink :to="{ name: 'studio-request' }" data-action="studio-new"><Sparkles />새 워크플로우 요청</RouterLink>
      </Button>
    </div>

    <section class="card overflow-hidden" aria-label="워크플로우">
      <div
        class="grid grid-cols-[minmax(0,1.4fr)_120px_minmax(0,1.2fr)_48px_88px_16px] items-center gap-3 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] py-2 text-meta font-semibold text-muted-foreground"
      >
        <span>이름</span><span>상태</span><span>분류 버전</span><span class="text-right">버전</span><span class="text-right">바뀐 때</span><span />
      </div>
      <div v-if="error" class="px-[18px] py-4 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!flows" class="grid gap-2 px-[18px] py-3">
        <Skeleton class="h-6 w-full" /><Skeleton class="h-6 w-full" />
      </div>
      <div v-else-if="flows.length === 0" class="grid place-items-center gap-2 px-6 py-12 text-center" data-studio-empty>
        <span class="grid size-10 place-items-center rounded-xl bg-accent text-accent-foreground"><Workflow class="size-5" /></span>
        <b class="text-body font-semibold">워크플로우 없음</b>
        <span class="text-ui text-muted-foreground">요청 → LLM이 짬 → 보고 → 배포</span>
      </div>
      <RouterLink
        v-for="flow in flows"
        v-else
        :key="flow.id"
        :to="{ name: 'studio-flow', params: { id: flow.id } }"
        class="grid grid-cols-[minmax(0,1.4fr)_120px_minmax(0,1.2fr)_48px_88px_16px] items-center gap-3 border-b px-[18px] py-2.5 text-ui last:border-b-0 hover:bg-muted/60"
        :data-flow="flow.id"
      >
        <b class="truncate font-semibold" :title="flow.name">{{ flow.name }}</b>
        <span>
          <span
            class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold"
            :class="TONE_CLASS[STATUS_WORDS[flow.status].tone]"
          >{{ STATUS_WORDS[flow.status].label }}</span>
        </span>
        <span class="truncate text-muted-foreground" :title="flow.model_name ?? ''">{{ flow.model_name ?? '—' }}</span>
        <span class="text-right tabular-nums">{{ flow.versions }}</span>
        <span class="text-right text-meta text-muted-foreground">{{ relativeTime(flow.updated_at) }}</span>
        <ChevronRight class="size-4 text-muted-foreground" />
      </RouterLink>
    </section>
  </div>
</template>
