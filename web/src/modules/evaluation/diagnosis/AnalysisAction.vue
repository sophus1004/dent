<!--
  분석 만들기 칸: 진단 탭의 검사 카드 머리와 채점기 검증 탭이 같이 쓴다. 상태마다 보이는 것이 다르다(생성과 같은 모양).
  분석 한 번이 같은 과제(임베딩) · 학습 데이터 대조(8-gram · 임베딩 · LLM) · 판정 모델 두 순서 판정을 함께 만든다.
    없음             [분석 만들기]
    만드는 중        판정 모델 판정 1,234 / 9,107 · 진행 막대 · 남은 약 3분 · [취소]
    다 만듦          과제 n · 임베딩 · 판정 모델 · 대조 · 만든 시각   (facts를 주면)
    분석 이후 변경   태그 '분석 이후 변경' · [다시 만들기]
    실패             태그 '실패'(올리면 까닭) · [다시 만들기]
    최신             rebuild를 주면 흐린 [다시 만들기]
  할 수 있는 일(임베딩 · 판정 모델 연결 · 학습 데이터)이 없으면 만들기 버튼을 그리지 않는다(부모가 [연결 설정]을 둔다).
-->
<script setup lang="ts">
import { LoaderCircle, RefreshCw, Sparkles, X } from '@lucide/vue'
import { computed } from 'vue'

import { dateTimeText, fmt } from '@/system/format'
import { Button } from '@/system/ui/button'
import { Progress } from '@/system/ui/progress'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/system/ui/tooltip'

import { ANALYSIS_PHASE_NAMES, remainingText, type AnalysisProgress } from '@/modules/evaluation/analysis'
import type { AnalysisStateRead } from '@/modules/evaluation/types'

const props = defineProps<{
  state: AnalysisStateRead | null
  progress: AnalysisProgress | null
  sending: boolean
  actionError: string | null
  // 분석으로 할 수 있는 일이 있는지 (임베딩 · 판정 모델 연결 또는 학습 데이터)
  connected: boolean
  // 다 만든 분석의 사실을 보일지
  facts?: boolean
  // 최신이어도 흐린 [다시 만들기]를 둘지
  rebuild?: boolean
}>()

const emit = defineEmits<{
  start: []
  cancel: []
}>()

const TAG_CLASS =
  'inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold whitespace-nowrap shadow-[inset_0_0_0_1px_var(--border-strong)]'

// 연결 상태의 낱말
const STATUS_WORDS: Record<string, string> = {
  judged: '판정',
  done: '함',
  not_connected: '미연결',
  failed: '실패',
}
// 대조 방법의 낱말
const BY_WORDS: Record<string, string> = { ngram: '8-gram', embedding: '8-gram · 임베딩', llm: '8-gram · 임베딩 · LLM' }

const done = computed(() => props.state?.done ?? null)
const failed = computed(() => (props.state?.run?.status === 'failed' ? props.state.run : null))
const outdated = computed(() => done.value !== null && props.state?.outdated === true)
const canBuild = computed(() => props.connected && props.state !== null)
const needsRebuild = computed(() => outdated.value || failed.value !== null)
const decision_model = computed(() => done.value?.checks.decision_model ?? null)
const embedding = computed(() => done.value?.checks.embedding ?? null)
const contamination = computed(() => done.value?.checks.contamination ?? null)
</script>

<template>
  <span class="inline-flex flex-wrap items-center gap-x-3 gap-y-2" data-analysis-action>
    <template v-if="progress">
      <span class="inline-flex items-center gap-1.5 text-ui whitespace-nowrap text-muted-foreground" data-analysis-phase>
        <LoaderCircle class="size-3.5 animate-spin" />
        <b class="font-semibold text-foreground">{{ ANALYSIS_PHASE_NAMES[progress.phase] }}</b>
        <span v-if="progress.total !== null">{{ fmt(progress.done) }} / {{ fmt(progress.total) }}</span>
      </span>
      <span class="w-28 shrink-0"><Progress :value="progress.ratio" label="분석 만들기" /></span>
      <span v-if="progress.remainingSeconds !== null" class="text-ui whitespace-nowrap text-muted-foreground">
        남은 <b class="font-semibold text-foreground">{{ remainingText(progress.remainingSeconds) }}</b>
      </span>
      <Button type="button" variant="outline" size="sm" :disabled="sending" data-action="analysis-cancel" @click="emit('cancel')">
        <X />취소
      </Button>
    </template>

    <template v-else>
      <template v-if="facts && done">
        <span class="text-ui whitespace-nowrap text-muted-foreground">
          과제 <b class="font-semibold text-foreground">{{ fmt(done.task_count) }}</b>
        </span>
        <span v-if="embedding" class="max-w-[220px] truncate text-ui whitespace-nowrap text-muted-foreground" :title="embedding.detail ?? embedding.model ?? ''">
          임베딩 <b class="font-semibold" :class="embedding.status === 'done' ? 'text-foreground' : 'text-warning-ink'">{{ STATUS_WORDS[embedding.status] }}</b>
        </span>
        <span v-if="decision_model" class="text-ui whitespace-nowrap text-muted-foreground" :title="decision_model.detail ?? decision_model.model ?? ''" data-analysis-decision_model>
          판정 모델 <b class="font-semibold" :class="decision_model.status === 'judged' ? 'text-foreground' : 'text-warning-ink'">{{ STATUS_WORDS[decision_model.status] }}</b>
        </span>
        <span v-if="contamination?.done && contamination.by" class="text-ui whitespace-nowrap text-muted-foreground">
          대조 <b class="font-semibold text-foreground">{{ BY_WORDS[contamination.by] }}</b>
        </span>
        <span class="text-ui whitespace-nowrap text-muted-foreground">
          만듦 <b class="font-semibold text-foreground">{{ dateTimeText(done.finished_at) }}</b>
        </span>
      </template>
      <span v-if="outdated" :class="[TAG_CLASS, 'text-warning-ink']" data-analysis-outdated>분석 이후 변경</span>
      <Tooltip v-if="failed">
        <TooltipTrigger as-child>
          <span :class="[TAG_CLASS, 'cursor-default text-danger-ink']" tabindex="0">실패</span>
        </TooltipTrigger>
        <TooltipContent class="max-w-[320px]">{{ failed.error }}</TooltipContent>
      </Tooltip>
      <template v-if="canBuild">
        <Button v-if="!done" type="button" size="sm" :disabled="sending" data-action="analysis-build" @click="emit('start')">
          <Sparkles />분석 만들기
        </Button>
        <Button
          v-else-if="needsRebuild || rebuild"
          type="button"
          :variant="needsRebuild ? 'outline' : 'quiet'"
          size="sm"
          :disabled="sending"
          data-action="analysis-rebuild"
          @click="emit('start')"
        >
          <RefreshCw />다시 만들기
        </Button>
      </template>
    </template>
    <span v-if="actionError" class="text-ui text-danger-ink">{{ actionError }}</span>
  </span>
</template>
