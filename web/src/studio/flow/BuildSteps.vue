<!--
  만드는 단계 줄(LLM · 규칙): 계획 → 버전 고르기 → 단계 짜기 → 문턱 → 시험 → (물어볼 것) → 보고.
  줄마다 상태 아이콘 · 번호 · 이름 · 사실, 그 아래 스스로 묻고 답한 줄(Q · A). 아직 닿지 않은 단계는 흐린 줄로 미리 보인다.
  물어볼 것 줄 아래에는 부른 쪽이 물음 칸을 넣는다(slot ask, 답을 받을 때만 준다).
-->
<script setup lang="ts">
import { CircleCheck, CircleDashed, CircleMinus, CircleQuestionMark, LoaderCircle } from '@lucide/vue'
import { computed } from 'vue'

import type { FlowBuildStep } from '@/studio/types'
import { BUILD_STEPS } from '@/studio/words'

const props = defineProps<{
  // 서버가 적은 단계 줄
  steps: FlowBuildStep[]
  // 아직 짜는 중인지(닿지 않은 단계를 흐린 줄로 보일지)
  building: boolean
}>()

// 상태마다 아이콘 · 색
const ICONS = {
  done: { icon: CircleCheck, class: 'text-success' },
  running: { icon: LoaderCircle, class: 'animate-spin text-primary' },
  skipped: { icon: CircleMinus, class: 'text-subtle-foreground' },
  ask: { icon: CircleQuestionMark, class: 'text-warning' },
  pending: { icon: CircleDashed, class: 'text-subtle-foreground' },
} as const

type Row = Omit<FlowBuildStep, 'status'> & { status: FlowBuildStep['status'] | 'pending' }

const rows = computed<Row[]>(() => {
  const seen = new Set(props.steps.map((step) => step.key))
  const pending = props.building
    ? BUILD_STEPS.filter((step) => !seen.has(step.key)).map(
        (step): Row => ({ ...step, status: 'pending', facts: '', say: [] }),
      )
    : []
  return [...props.steps, ...pending]
})
</script>

<template>
  <ol class="m-0 list-none p-0" data-studio-build-steps>
    <li
      v-for="(row, index) in rows"
      :key="row.key"
      class="border-b px-[18px] py-3 last:border-b-0"
      :class="row.status === 'pending' ? 'text-muted-foreground' : ''"
      :data-build-step="row.key"
      :data-status="row.status"
    >
      <div class="flex flex-wrap items-center gap-x-2 gap-y-0.5">
        <component :is="ICONS[row.status].icon" class="size-4 shrink-0" :class="ICONS[row.status].class" />
        <span class="w-4 text-meta text-muted-foreground tabular-nums">{{ index }}</span>
        <b class="text-ui font-semibold">{{ row.title }}</b>
        <span v-if="row.facts" class="text-meta text-muted-foreground">{{ row.facts }}</span>
      </div>
      <dl v-if="row.say.length" class="m-0 mt-1.5 grid gap-1.5 pl-[50px]">
        <div v-for="(line, lineIndex) in row.say" :key="lineIndex" class="grid gap-0.5 text-ui">
          <dt class="text-muted-foreground"><b class="font-semibold">Q</b> {{ line.q }}</dt>
          <dd class="m-0"><b class="font-semibold">A</b> {{ line.a }}</dd>
        </div>
      </dl>
      <div v-if="row.status === 'ask' && $slots.ask" class="mt-2.5 pl-[26px]">
        <slot name="ask" />
      </div>
    </li>
  </ol>
</template>
