<!--
  실행 보기 (검토 · 데이터 탭 패널): 사용자 말 → 도구 호출 → 도구 결과 → 답이 위에서 아래로 단계마다 한 덩어리로 펼쳐진다.
    번호 칸   [n] 메시지 번호(1부터, 단계 번호와 같다) · 역할(사용자 · 응답 · 도구 결과 · 시스템)
    글        글 그대로(HTML로 그리지 않는다). 길면 앞부분만 보이고 [전체 보기]로 편다.
    도구      응답이 부른 도구는 '→ 이름(인자)' 고정폭 줄, 도구 결과는 그 호출 번호.
    칩        규칙 문제(도구 호출 형식: 빨강) · 단계 판정(판정 모델 · LLM · 사람이 그 단계의 질문에 '아니오'로 본 것: 호박,
              순서를 바꾸면 답이 달라진 판정은 ⇄) · 사람 정답이 그 단계를 틀린 단계로 본 것(빨강 테두리 줄).
  selectable이면 응답 단계를 눌러 고를 수 있다(select: 검토에서 틀린 단계 고르기). 고른 단계는 보라 테두리.
-->
<script setup lang="ts">
import { ArrowLeftRight } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { fmt } from '@/system/format'

import { CHOICE_WORDS, JUDGE_WORDS, QUESTION_NAMES } from '@/modules/evaluation/checks'
import type { MessageRead, RunRead, ToolCall, VerdictRead } from '@/modules/evaluation/types'

const props = defineProps<{
  run: RunRead
  // 고른 단계 (메시지 자리, 0부터). 없으면 null
  selected?: number | null
  // 응답 단계를 눌러 고를 수 있는지
  selectable?: boolean
}>()

const emit = defineEmits<{
  select: [step: number]
}>()

// 이보다 긴 글은 접는다(글자 수) · 접을 때 남기는 앞 글자 수
const FOLD_LENGTH = 1_200
const FOLD_HEAD = 480

// 도구 호출 인자를 한 줄로 보일 때의 최대 글자 수
const CALL_ARGS_LENGTH = 160

// 단계 칩에 보이는 판정한 쪽 (가져온 점수는 과제 성공에만 있다)
const STEP_JUDGES = ['decision_model', 'llm', 'human', 'rule']

const ROLE_WORDS = { system: '시스템', user: '사용자', assistant: '응답', tool: '도구 결과' } as const

// 편 메시지 자리들
const expanded = ref(new Set<number>())
watch(
  () => props.run.id,
  () => (expanded.value = new Set()),
)

/** 호출 한 줄: 이름(인자). 인자가 JSON 글이면 그대로, 사전이면 JSON으로. */
function callText(call: ToolCall): string {
  const name = call.function?.name ?? ''
  const raw = call.function?.arguments
  const args = typeof raw === 'string' ? raw : JSON.stringify(raw ?? {})
  const shown = args.length > CALL_ARGS_LENGTH ? `${args.slice(0, CALL_ARGS_LENGTH)}…` : args
  return `${name}(${shown})`
}

interface StepChip {
  key: string
  text: string
  // 순서를 바꾸면 답이 달라졌는지
  flipped: boolean
  tone: 'warn' | 'bad'
}

interface Turn {
  index: number
  message: MessageRead
  text: string
  length: number
  folded: boolean
  calls: string[]
  chips: StepChip[]
  // 사람 정답이 이 단계를 틀린 단계로 봤는지
  isGoldStep: boolean
  // 고를 수 있는 단계(응답)인지
  isStep: boolean
}

// 단계 판정 가운데 '아니오'이거나 순서에 따라 뒤집힌 것 (메시지 자리마다)
const stepVerdicts = computed(() => {
  const found = new Map<number, VerdictRead[]>()
  for (const verdict of props.run.verdicts) {
    const isStepQuestion = verdict.question !== 'outcome' && verdict.step !== null
    if (!isStepQuestion || !STEP_JUDGES.includes(verdict.judge)) continue
    const isNotice = verdict.choice === 'no' || (verdict.flipped !== null && verdict.flipped !== verdict.choice)
    if (!isNotice) continue
    found.set(verdict.step!, [...(found.get(verdict.step!) ?? []), verdict])
  }
  return found
})

const turns = computed<Turn[]>(() =>
  props.run.messages.map((message, index) => {
    const content = message.content ?? ''
    const isFolded = content.length > FOLD_LENGTH && !expanded.value.has(index)
    const chips: StepChip[] = props.run.step_problems
      .filter((problem) => problem.turn === index)
      .map((problem, at) => ({ key: `rule-${at}`, text: `형식 · ${problem.text}`, flipped: false, tone: 'bad' }))
    for (const verdict of stepVerdicts.value.get(index) ?? []) {
      const flipped = verdict.flipped !== null && verdict.flipped !== verdict.choice
      const probability = verdict.probability !== null ? ` ${verdict.probability.toFixed(2)}` : ''
      chips.push({
        key: `v-${verdict.id}`,
        text: `${JUDGE_WORDS[verdict.judge] ?? verdict.judge} · ${QUESTION_NAMES[verdict.question]} ${CHOICE_WORDS[verdict.choice] ?? verdict.choice}${probability}`,
        flipped,
        tone: 'warn',
      })
    }
    return {
      index,
      message,
      text: isFolded ? content.slice(0, FOLD_HEAD) : content,
      length: content.length,
      folded: isFolded,
      calls: (message.tool_calls ?? []).map(callText),
      chips,
      isGoldStep: props.run.gold?.outcome === 'fail' && props.run.gold.step === index,
      isStep: message.role === 'assistant',
    }
  }),
)

function toggle(index: number): void {
  const next = new Set(expanded.value)
  if (next.has(index)) next.delete(index)
  else next.add(index)
  expanded.value = next
}

function pick(turn: Turn): void {
  if (props.selectable && turn.isStep) emit('select', turn.index)
}

function rowClass(turn: Turn): string {
  if (props.selected === turn.index) return 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]'
  if (turn.isGoldStep) return 'bg-[color-mix(in_oklab,var(--danger)_6%,var(--card))] shadow-[inset_3px_0_0_var(--danger)]'
  return ''
}
</script>

<template>
  <div class="grid" data-run>
    <div
      v-for="turn in turns"
      :key="turn.index"
      class="grid grid-cols-[76px_minmax(0,1fr)] gap-2.5 border-b py-2.5 last:border-b-0"
      :class="[rowClass(turn), selectable && turn.isStep ? 'cursor-pointer hover:bg-muted/40' : '']"
      :role="selectable && turn.isStep ? 'button' : undefined"
      :tabindex="selectable && turn.isStep ? 0 : undefined"
      :aria-pressed="selectable && turn.isStep ? selected === turn.index : undefined"
      :data-turn="turn.index"
      @click="pick(turn)"
      @keydown.enter.prevent="pick(turn)"
    >
      <div
        class="flex flex-col items-start gap-0.5 pl-1.5 text-meta font-[650]"
        :class="turn.message.role === 'assistant' ? 'text-accent-foreground' : turn.message.role === 'user' ? 'text-muted-foreground' : 'text-subtle-foreground'"
      >
        <span class="font-mono text-[11px] font-semibold text-subtle-foreground">[{{ turn.index + 1 }}]</span>
        {{ ROLE_WORDS[turn.message.role] }}
        <span v-if="turn.message.role === 'tool' && turn.message.tool_call_id" class="font-mono text-[11px] font-medium text-subtle-foreground">
          {{ turn.message.tool_call_id }}
        </span>
      </div>
      <div class="min-w-0 pr-2">
        <div class="text-[13.5px] leading-[1.65] break-words whitespace-pre-wrap" :class="turn.message.role === 'tool' ? 'font-mono text-[12.5px] text-muted-foreground' : turn.message.role === 'system' ? 'text-muted-foreground' : ''">
          {{ turn.text }}<span v-if="turn.folded" class="mx-1 text-subtle-foreground">⋯</span>
          <span v-if="!turn.length && !turn.calls.length" class="text-subtle-foreground">(비어 있음)</span>
        </div>
        <div v-if="turn.calls.length" class="mt-1 grid gap-1" data-tool-calls>
          <div v-for="(call, at) in turn.calls" :key="at" class="w-fit max-w-full truncate rounded-md bg-muted px-1.5 py-0.5 font-mono text-[12px] text-foreground">
            → {{ call }}
          </div>
        </div>
        <div v-if="turn.chips.length || turn.isGoldStep || turn.length > FOLD_LENGTH" class="mt-1.5 flex flex-wrap items-center gap-1.5">
          <span
            v-if="turn.isGoldStep && run.gold"
            class="inline-flex h-[21px] items-center gap-1 rounded-md px-1.5 text-[11.5px] font-semibold text-danger-ink shadow-[inset_0_0_0_1px_var(--danger)]"
            data-gold-step
          >
            사람 · 틀린 단계{{ run.gold.failure ? ` · ${QUESTION_NAMES[run.gold.failure]}` : '' }}
          </span>
          <span
            v-for="chip in turn.chips"
            :key="chip.key"
            class="inline-flex h-[21px] items-center gap-1 rounded-md px-1.5 text-[11.5px] font-semibold shadow-[inset_0_0_0_1px_var(--border-strong)]"
            :class="chip.tone === 'bad' ? 'text-danger-ink' : 'text-warning-ink'"
            :data-step-chip="chip.key"
          >
            {{ chip.text }}<ArrowLeftRight v-if="chip.flipped" class="size-3" aria-label="순서 바꾸면 뒤집힘" />
          </span>
          <button
            v-if="turn.length > FOLD_LENGTH"
            type="button"
            class="ml-auto text-meta font-semibold text-muted-foreground hover:text-foreground"
            @click.stop="toggle(turn.index)"
          >
            {{ turn.folded ? `전체 보기 · ${fmt(turn.length)}자` : '접기' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
