<!--
  보고(다 짠 버전): LLM 두 줄(배포해도 되나 · 무엇을 하면 나아지나) → 바뀐 단계 → 문턱 표(규칙이 고른 줄) → 시험 → 규칙 검사 → 비용
  → 과정(접힘, 만든 단계 줄). 수는 모두 규칙이 잰 것이고 LLM은 두 줄만 쓴다.
-->
<script setup lang="ts">
import { ChevronDown, ChevronRight, CircleAlert, CircleCheck } from '@lucide/vue'
import { computed, ref } from 'vue'

import { fmt } from '@/system/format'

import BuildSteps from '@/studio/flow/BuildSteps.vue'
import type { FlowVersionRead } from '@/studio/types'
import { STEP_KEY_WORDS } from '@/studio/words'

const props = defineProps<{
  // 보이는 버전
  version: FlowVersionRead
}>()

const showSteps = ref(false)
const report = computed(() => props.version.report)
const thresholds = computed(() => report.value.thresholds ?? [])
const hasGate = computed(() => (props.version.spec.steps ?? []).some((step) => step.key === 'gate'))
const tests = computed(() => report.value.tests ?? { skipped: null, rows: [] })
const autoCount = computed(() => tests.value.rows.filter((row) => row.route === 'auto').length)
const changed = computed(() => report.value.changed ?? [])
// 평가셋 수(문턱 표의 자동 수 ÷ 자동 몫)
const evalCount = computed(() => {
  const row = thresholds.value.find((item) => item.share > 0)
  return row ? Math.round(row.auto / row.share) : null
})

function percent(value: number | null | undefined): string {
  return value == null ? '—' : `${(value * 100).toFixed(1)}%`
}
</script>

<template>
  <div class="grid gap-4 px-[18px] py-4" data-studio-report>
    <dl v-if="report.say?.length" class="m-0 grid gap-3 pl-6">
      <div v-for="(line, index) in report.say" :key="index" class="grid gap-0.5 text-ui">
        <dt class="text-muted-foreground"><b class="font-semibold">Q</b> {{ line.q }}</dt>
        <dd class="m-0"><b class="font-semibold">A</b> {{ line.a }}</dd>
      </div>
    </dl>

    <div v-if="changed.length" class="grid gap-1.5" data-studio-changed>
      <span class="text-ui"><b class="font-semibold">바뀐 단계 {{ changed.length }}</b></span>
      <span class="flex flex-wrap gap-1">
        <span
          v-for="key in changed"
          :key="key"
          class="inline-flex h-5 items-center rounded-md bg-accent px-[7px] text-meta font-semibold text-accent-foreground"
        >{{ STEP_KEY_WORDS[key] ?? key }}</span>
      </span>
    </div>

    <div v-if="hasGate && thresholds.length" class="grid gap-2" data-studio-thresholds>
      <span class="text-ui">
        <b class="font-semibold">문턱</b>
        <span class="text-meta text-muted-foreground">
          · 목표 자동 정확도 ≥ {{ percent(report.target) }}<template v-if="evalCount"> · 평가셋 {{ fmt(evalCount) }}</template> · 맞는 가장 낮은 문턱
        </span>
      </span>
      <div class="overflow-hidden rounded-lg border">
        <table class="w-full border-collapse text-ui tabular-nums">
          <thead>
            <tr class="bg-muted/70 text-meta text-muted-foreground">
              <th class="px-3 py-1.5 text-left font-semibold">문턱</th>
              <th class="px-3 py-1.5 text-right font-semibold">자동</th>
              <th class="px-3 py-1.5 text-right font-semibold">자동 정확도</th>
              <th class="px-3 py-1.5 text-right font-semibold">사람 확인</th>
              <th class="w-14 px-3 py-1.5" />
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="row in thresholds"
              :key="row.th"
              class="border-t"
              :class="row.th === report.threshold ? 'bg-accent/60' : ''"
              :data-threshold="row.th"
            >
              <td class="px-3 py-1.5">{{ row.th.toFixed(2) }}</td>
              <td class="px-3 py-1.5 text-right">{{ percent(row.share) }}</td>
              <td class="px-3 py-1.5 text-right">{{ percent(row.accuracy) }}</td>
              <td class="px-3 py-1.5 text-right">{{ percent(1 - row.share) }}</td>
              <td class="px-3 py-1.5 text-right">
                <span
                  v-if="row.th === report.threshold"
                  class="inline-flex h-[18px] items-center rounded-[5px] bg-primary px-1.5 text-[11px] font-semibold text-primary-foreground"
                >고름</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="grid gap-1 text-ui" data-studio-tests>
      <b class="font-semibold">시험</b>
      <span v-if="tests.skipped" class="text-meta text-muted-foreground">{{ tests.skipped }}</span>
      <span v-else class="text-meta text-muted-foreground">
        예시 {{ tests.rows.length }} · 자동 {{ autoCount }} · 사람 확인 {{ tests.rows.length - autoCount }}<template v-if="tests.ms != null"> · {{ Math.round(tests.ms) }}ms</template>
      </span>
    </div>

    <div v-if="report.checks?.length" class="grid gap-1.5" data-studio-checks>
      <b class="text-ui font-semibold">규칙 검사</b>
      <span class="flex flex-wrap gap-x-3 gap-y-1">
        <span v-for="check in report.checks" :key="check.name" class="inline-flex items-center gap-1 text-meta">
          <CircleCheck v-if="check.ok" class="size-3.5 text-success" />
          <CircleAlert v-else class="size-3.5 text-warning" />
          {{ check.name }}
        </span>
      </span>
    </div>

    <span class="text-ui">
      <b class="font-semibold">비용</b>
      <span class="text-meta text-muted-foreground">
        · LLM 토큰 {{ fmt(version.tokens) }}<template v-if="report.seconds != null"> · {{ report.seconds }}초</template>
      </span>
    </span>

    <div class="-mx-[18px] -mb-4 border-t">
      <button
        type="button"
        class="flex w-full items-center gap-1.5 px-[18px] py-2.5 text-meta font-semibold text-muted-foreground hover:text-foreground"
        :aria-expanded="showSteps"
        data-action="studio-steps"
        @click="showSteps = !showSteps"
      >
        <component :is="showSteps ? ChevronDown : ChevronRight" class="size-3.5" />과정 · 단계 {{ version.steps.length }}
      </button>
      <div v-if="showSteps" class="border-t">
        <BuildSteps :steps="version.steps" :building="false" />
      </div>
    </div>
  </div>
</template>
