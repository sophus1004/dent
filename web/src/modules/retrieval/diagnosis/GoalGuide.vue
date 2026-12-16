<!-- 사용자가 선택한 목적에 맞춰 현재 데이터와 학습 계획에서 바로 할 수 있는 한 가지 작업을 안내한다. -->
<script setup lang="ts">
import { ArrowRight } from '@lucide/vue'
import { computed, inject } from 'vue'
import { useRouter } from 'vue-router'

import type { Check } from '@/system/diagnosis/grades'
import { fmt } from '@/system/format'
import { setHelperOpen } from '@/system/helper/helperSignals'
import { isConnected } from '@/system/readiness'
import { Button } from '@/system/ui/button'

import { RETRIEVAL_GUIDE } from '@/modules/retrieval/datasetRefresh'
import { checkWords } from '@/modules/retrieval/diagnosis/checks'
import { GOALS, nextStep, type Goal } from '@/modules/retrieval/diagnosis/guidance'
import type { OverviewRead } from '@/modules/retrieval/types'

const props = defineProps<{
  overview: OverviewRead
  checks: Check[]
  goal: Goal
}>()
const emit = defineEmits<{ choose: [goal: Goal]; select: [stage: number] }>()
const router = useRouter()
const guide = inject(RETRIEVAL_GUIDE)!
const plan = computed(() => guide.training.value?.plan)
const llm = computed(() => isConnected('llm'))
const embedding = computed(() => isConnected('embedding'))
const next = computed(() =>
  nextStep({
    goal: props.goal,
    documents: props.overview.document_count,
    queries: props.overview.query_count,
    leaks: props.overview.split.leak_groups,
    checks: props.overview.checks,
    training: guide.training.value,
    llm: llm.value,
    embedding: embedding.value,
  }),
)
const stepLabel = computed(() => {
  const issue = next.value.issue
  if (!issue) return next.value.button
  const count = issue.view_count ? ` ${fmt(issue.view_count)}건` : ''
  return `${checkWords(issue.key).name}${count} 확인`
})

function go(name: string) {
  void router.push({ name, params: { datasetId: props.overview.dataset_id } })
}

function proceed() {
  const step = next.value
  switch (step.action) {
    case 'review': {
      const target = props.checks.find((check) => check.key === step.issue?.key)?.view
      if (target) void router.push(target.to)
      else emit('select', step.issue?.stage ?? 1)
      return
    }
    case 'helper':
      return setHelperOpen(true)
    case 'add':
      return go('retrieval-add')
    case 'split':
      return go('retrieval-splits')
    case 'train':
      return go('retrieval-training')
    case 'evaluate':
      return go('retrieval-models-eval')
    case 'corpus':
    case 'beir':
      return guide.openExport(step.action)
    case 'mine':
      return emit('select', 3)
  }
}
</script>

<template>
  <div class="space-y-3 border-b px-6 py-4" data-goal-guide>
    <div class="flex flex-wrap items-center gap-1.5" role="group" aria-label="작업 목적">
      <span class="mr-2 text-ui font-semibold">작업 목적</span>
      <button
        v-for="(label, key) in GOALS"
        :key="key"
        type="button"
        class="rounded-lg border px-3 py-1.5 text-ui font-semibold transition-colors"
        :class="
          goal === key ? 'border-primary bg-accent text-accent-foreground' : 'text-muted-foreground hover:bg-muted'
        "
        :aria-pressed="goal === key"
        :data-goal="key"
        @click="emit('choose', key)"
      >
        {{ label }}
      </button>
    </div>
    <div class="flex flex-wrap items-center gap-3">
      <div class="min-w-0 flex-[1_1_21rem] space-y-1" aria-live="polite">
        <p class="text-body font-semibold" data-next-title>{{ next.title }}</p>
        <p class="text-ui text-muted-foreground">
          문서 {{ fmt(overview.document_count) }}개
          <template v-if="goal === 'index'">
            · 질문이나 AI 연결 없이도 문서를 직접 정리하고 내보낼 수 있습니다.</template
          >
          <template v-else-if="overview.query_count">
            · 질문 {{ fmt(overview.query_count) }}개
            <template v-if="plan">
              · 학습 {{ fmt(plan.train_queries) }}개 · 검증 {{ fmt(plan.dev_queries) }}개 · 평가
              {{ fmt(plan.eval_queries) }}개</template
            >
            <template v-if="!embedding && plan?.short_negatives && goal === 'training'">
              · 오답이 부족하면 학습 시 무작위 문서로 채웁니다.</template
            >
          </template>
          <template v-else> · 질문 0개 · 문서 정리와 질문 파일 추가는 AI 연결 없이 가능합니다.</template>
        </p>
        <p v-if="goal !== 'index' && plan?.synthetic_eval" class="text-ui text-warning-ink">
          평가 질문 중 {{ fmt(plan.synthetic_eval) }}개는 AI가 만들었습니다. 실제 사용자 질문으로도 확인하세요.
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <Button
          v-if="goal !== 'index' && plan?.synthetic_eval && next.action !== 'add'"
          variant="outline"
          @click="go('retrieval-add')"
          >실제 질문 가져오기</Button
        >
        <Button
          v-if="goal === 'index' && next.action === 'review'"
          variant="outline"
          @click="guide.openExport('corpus')"
          >바로 내보내기</Button
        >
        <Button
          v-if="goal === 'evaluation' && next.action === 'evaluate'"
          variant="outline"
          @click="guide.openExport('beir')"
          >평가 파일 받기</Button
        >
        <Button v-if="next.action === 'helper'" variant="outline" @click="go('retrieval-add')">직접 가져오기</Button>
        <Button v-if="next.action === 'mine'" variant="outline" @click="go('retrieval-training')"
          >학습 계획 열기</Button
        >
        <Button type="button" data-view="primary" :data-next="next.action" @click="proceed"
          >{{ stepLabel }}<ArrowRight
        /></Button>
      </div>
    </div>
  </div>
</template>
