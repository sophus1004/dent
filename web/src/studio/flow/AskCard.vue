<!--
  물어볼 것(LLM이 지어낼 수 없는 값): 물음마다 칸 하나, 표를 묻는 물음은 표를 함께 보인다.
    웹훅 주소  주소 칸
    표가 맞나  라벨 → 값 표 · 고칠 곳만 쓰는 칸 · [맞음]
    그 밖     답 칸
  [답하기]는 채운 칸을 '물음: 답' 줄로 모아 보낸다(LLM이 읽고 다시 짠다).
-->
<script setup lang="ts">
import { Check, CornerDownLeft, LoaderCircle } from '@lucide/vue'
import { computed, reactive } from 'vue'

import { Button } from '@/system/ui/button'

import type { FlowStep } from '@/studio/types'

const props = defineProps<{
  // 물을 것
  questions: { key: string; question: string }[]
  // 바꾸기 단계(표를 보일 때)
  mapping: FlowStep | null
  // 보내는 중 · 실패 까닭
  busy: boolean
  error: string | null
}>()

const emit = defineEmits<{ answer: [text: string] }>()

// 물음 열쇠: 웹훅 주소 · 표 확인 · 값 없는 라벨(백엔드 spec.py와 같다)
const ASK_WEBHOOK = 'webhook_url'
const MAP_KEYS = ['map_check', 'map_missing']
// 표를 맞다고 할 때의 답
const AGREE = '맞음'

const answers = reactive<Record<string, string>>({})
const filled = computed(() =>
  props.questions.filter((item) => (answers[item.key] ?? '').trim()).map((item) => `${item.question}: ${answers[item.key].trim()}`),
)
const tableRows = computed(() => Object.entries(props.mapping?.table ?? {}))

function send(): void {
  if (filled.value.length) emit('answer', filled.value.join('\n'))
}
</script>

<template>
  <section class="grid gap-3 rounded-lg border border-warning/50 px-3.5 py-3" aria-label="물어볼 것" data-studio-ask>
    <div class="flex flex-wrap items-baseline gap-x-2">
      <b class="text-ui font-semibold">물어볼 것 {{ questions.length }}</b>
      <span class="text-meta text-muted-foreground">LLM이 지어낼 수 없는 값</span>
    </div>
    <div v-for="(item, index) in questions" :key="item.key" class="grid gap-2" :data-question="item.key">
      <div class="flex items-center gap-2">
        <span class="grid size-5 place-items-center rounded-full bg-muted text-[11px] font-semibold tabular-nums">{{ index + 1 }}</span>
        <b class="text-ui font-semibold">{{ item.question }}</b>
      </div>
      <dl
        v-if="MAP_KEYS.includes(item.key) && tableRows.length"
        class="m-0 grid grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-x-4 gap-y-1 rounded-md bg-muted/70 px-3 py-2 text-ui"
      >
        <div v-for="[label, value] in tableRows" :key="label" class="grid grid-cols-[minmax(0,6rem)_minmax(0,1fr)] gap-2">
          <dt class="truncate">{{ label }}</dt>
          <dd class="m-0 truncate font-semibold">→ {{ value }}</dd>
        </div>
      </dl>
      <div class="flex flex-wrap items-center gap-2">
        <input
          v-model="answers[item.key]"
          :type="item.key === ASK_WEBHOOK ? 'url' : 'text'"
          :placeholder="item.key === ASK_WEBHOOK ? 'https://…' : MAP_KEYS.includes(item.key) ? '고칠 곳만' : '답'"
          class="h-8 min-w-0 flex-1 rounded-lg border border-input bg-card px-3 text-ui outline-none placeholder:text-subtle-foreground focus:border-ring focus:ring-3 focus:ring-ring/22"
          :aria-label="item.question"
          :data-field="`answer-${item.key}`"
          @keydown.enter="send"
        />
        <Button
          v-if="MAP_KEYS.includes(item.key)"
          variant="outline"
          size="sm"
          :aria-pressed="answers[item.key] === AGREE"
          @click="answers[item.key] = AGREE"
        >
          <Check />맞음
        </Button>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <Button size="sm" :disabled="busy || !filled.length" data-action="studio-answer" @click="send">
        <LoaderCircle v-if="busy" class="animate-spin" /><CornerDownLeft v-else />답하기
      </Button>
      <span class="text-meta text-muted-foreground">답 {{ filled.length }} / {{ questions.length }}</span>
      <span v-if="error" class="text-meta text-danger-ink">{{ error }}</span>
    </div>
  </section>
</template>
