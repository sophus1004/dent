<!--
  워크플로우 그림(읽기 전용): LLM과 규칙이 짠 단계를 위에서 아래로 그린다. 손으로 고치는 곳은 없다(고치기는 말로).
    줄기  입구 → 다듬기 → 분류 → 갈림
    갈래  갈림이 있으면 두 갈래: 문턱 이상 → 바꾸기 → 출구 | 문턱 아래 → 사람 확인 → 확인 출구. 없으면 줄기가 이어진다.
  바뀐 단계(고치기 · 답으로 바뀐 칸)는 보라 테두리, path가 오면(시험 줄에 올림) 그 길의 칸만 진하게 두고 나머지는 흐리게.
-->
<script setup lang="ts">
import { computed } from 'vue'

import FlowNode from '@/studio/flow/FlowNode.vue'
import type { FlowStep } from '@/studio/types'

const props = defineProps<{
  // 단계(그림의 칸)
  steps: FlowStep[]
  // 바뀐 단계 열쇠
  changed?: string[]
  // 진하게 둘 길(시험 줄의 path). 없으면 모두 보통
  path?: string[] | null
}>()

// 줄기에 오는 칸 · 문턱 이상 갈래 · 문턱 아래 갈래
const TRUNK = ['in', 'clean', 'cls', 'gate']
const PASS = ['map', 'out']
const HOLD = ['review', 'out2']

const byKey = computed(() => new Map(props.steps.map((step) => [step.key, step])))
const gate = computed(() => byKey.value.get('gate') ?? null)
const trunk = computed(() => pick(TRUNK))
const pass = computed(() => pick(PASS))
const hold = computed(() => pick(HOLD))
const branches = computed(() => [
  { mark: '≥', steps: pass.value },
  { mark: '<', steps: hold.value },
])
const thresholdText = computed(() => (gate.value?.threshold ?? 0).toFixed(2))

function pick(keys: string[]): FlowStep[] {
  return keys.map((key) => byKey.value.get(key)).filter((step): step is FlowStep => step !== undefined)
}

function isChanged(step: FlowStep): boolean {
  return props.changed?.includes(step.key) ?? false
}

function isDim(step: FlowStep): boolean {
  return props.path != null && !props.path.includes(step.key)
}
</script>

<template>
  <div class="grid justify-items-center px-3 py-5" data-studio-diagram>
    <template v-for="(step, index) in trunk" :key="step.key">
      <span v-if="index > 0" class="h-5 w-px bg-border" aria-hidden="true" />
      <FlowNode :step="step" :changed="isChanged(step)" :dim="isDim(step)" />
    </template>

    <template v-if="gate">
      <span class="h-4 w-px bg-border" aria-hidden="true" />
      <div class="relative grid w-full grid-cols-2 gap-3">
        <!-- 갈래 선: 두 갈래 가운데를 잇는 가로선과 내려가는 끝 -->
        <span class="absolute inset-x-1/4 top-0 h-3 rounded-t-md border-x border-t border-border" aria-hidden="true" />
        <div v-for="branch in branches" :key="branch.mark" class="grid content-start justify-items-center pt-3">
          <span class="inline-flex h-[18px] items-center rounded-[5px] border bg-card px-1.5 text-[10.5px] text-muted-foreground tabular-nums">
            {{ branch.mark }} {{ thresholdText }}
          </span>
          <template v-for="step in branch.steps" :key="step.key">
            <span class="h-4 w-px bg-border" aria-hidden="true" />
            <FlowNode :step="step" :changed="isChanged(step)" :dim="isDim(step)" />
          </template>
        </div>
      </div>
    </template>
    <template v-else>
      <template v-for="step in pass" :key="step.key">
        <span class="h-5 w-px bg-border" aria-hidden="true" />
        <FlowNode :step="step" :changed="isChanged(step)" :dim="isDim(step)" />
      </template>
    </template>
  </div>
</template>
