<!--
  실행 상세 패널: 표에서 실행을 누르면 오른쪽에 열린다(생성 대화 패널과 같은 틀). 넓은 화면에서는 표 옆에, 좁으면 표 위에 뜬다.
    머리     실행 #번호 · 이전(K) · 다음(J) · 닫기(Esc)
    몸       과제 · 상태 · 출처 · 문제 · 도구 · 판정(RunVerdicts: 사람 정답 · 평가자 · 채점기 · LLM) · 고치기
             · 실행(RunView, 단계마다 판정 칩) · 메타데이터
    바닥     단축키
  고치기는 [검토](그 검사의 큐) · [과제 빼기] · [과제 되살리기](POST tasks/bulk)다. 바꾸면 changed를 알려 부모가 다시 읽는다.
  사람 판정은 검토 화면에서 한다(단계를 고르고 숫자 키로 결정).
-->
<script setup lang="ts">
import { ArchiveRestore, ChevronDown, ChevronUp, FileQuestion, ListChecks, LoaderCircle, Trash2, TriangleAlert, X } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { GRADES } from '@/system/diagnosis/grades'
import { showValue } from '@/system/format'
import { errorMessage } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/system/ui/tooltip'

import { bulkUpdateTasks } from '@/modules/evaluation/api'
import { SOURCE_WORDS, checkWords } from '@/modules/evaluation/checks'
import RunVerdicts from '@/modules/evaluation/RunVerdicts.vue'
import RunView from '@/modules/evaluation/RunView.vue'
import type { CheckKey, Grade, RunRead } from '@/modules/evaluation/types'

const props = defineProps<{
  datasetId: number
  runId: number
  // 연 실행. 찾는 중이면 null
  run: RunRead | null
  // 찾아봤는데 없는 실행인지
  missing: boolean
  canPrev: boolean
  canNext: boolean
  grades: Partial<Record<CheckKey, Grade>>
}>()

const emit = defineEmits<{
  close: []
  // -1 이전 줄, +1 다음 줄
  step: [delta: number]
  // 이 실행의 과제를 평가에서 뺐거나 되살렸다
  changed: [runId: number]
}>()

const FIELD_LABEL_CLASS = 'mb-1.5 flex items-center gap-1.5 text-ui font-[550]'

const moving = ref(false)
const moveError = ref<string | null>(null)

const toolNames = computed(() =>
  (props.run?.tools ?? []).map((tool) => {
    const body = (tool.function ?? tool) as { name?: unknown }
    return String(body.name ?? '?')
  }),
)
// 메타데이터 (만든 실패의 짝 정보는 뺀다)
const extraFields = computed(() => Object.entries(props.run?.extra ?? {}).filter(([key]) => key !== 'pair'))

watch(
  () => props.run?.id,
  () => (moveError.value = null),
)

/** 이 실행의 과제를 평가에서 뺀다(휴지통). 휴지통이면 되살린다. */
async function moveTask(): Promise<void> {
  const run = props.run
  if (!run || moving.value) return
  moving.value = true
  moveError.value = null
  try {
    await bulkUpdateTasks(props.datasetId, { ids: [run.task_id], action: run.trashed ? 'restore' : 'exclude' })
    emit('changed', run.id)
  } catch (error) {
    moveError.value = errorMessage(error)
  } finally {
    moving.value = false
  }
}

function tone(key: CheckKey): string {
  return GRADES[props.grades[key] === 'bad' ? 'bad' : 'warn'].textClass
}
</script>

<template>
  <aside
    class="flex h-[calc(100vh-52px)] w-[32rem] flex-col border-l bg-card shadow-(--shadow-panel) duration-200 animate-in fade-in-0 slide-in-from-right-4 max-xl:fixed max-xl:top-[52px] max-xl:right-0 max-xl:bottom-0 max-xl:z-30 max-xl:h-auto max-xl:w-[28rem]"
    aria-label="실행 상세"
  >
    <div class="flex h-12 shrink-0 items-center gap-2 border-b px-4">
      <span class="text-body font-semibold">실행</span>
      <span class="font-mono text-ui text-subtle-foreground">#{{ runId }}</span>
      <div class="ml-auto flex items-center gap-0.5">
        <Tooltip>
          <TooltipTrigger as-child>
            <Button variant="quiet" size="icon-sm" :disabled="!canPrev" aria-label="이전 실행" @click="emit('step', -1)"><ChevronUp /></Button>
          </TooltipTrigger>
          <TooltipContent>이전 · K</TooltipContent>
        </Tooltip>
        <Tooltip>
          <TooltipTrigger as-child>
            <Button variant="quiet" size="icon-sm" :disabled="!canNext" aria-label="다음 실행" @click="emit('step', 1)"><ChevronDown /></Button>
          </TooltipTrigger>
          <TooltipContent>다음 · J</TooltipContent>
        </Tooltip>
        <span class="mx-1 h-4 w-px bg-border" />
        <Tooltip>
          <TooltipTrigger as-child>
            <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><X /></Button>
          </TooltipTrigger>
          <TooltipContent>닫기 · Esc</TooltipContent>
        </Tooltip>
      </div>
    </div>

    <div v-if="missing" class="flex flex-1 flex-col items-center justify-center gap-2 text-center">
      <span class="grid size-10 place-items-center rounded-lg bg-muted"><FileQuestion class="size-5 text-muted-foreground" /></span>
      <span class="text-body font-semibold">없는 실행</span>
      <span class="font-mono text-meta text-muted-foreground">#{{ runId }}</span>
    </div>

    <div v-else-if="!run" class="flex-1 space-y-5 p-4" aria-busy="true">
      <Skeleton class="h-32 w-full rounded-lg" />
      <div class="space-y-2.5">
        <Skeleton class="h-4 w-40" />
        <Skeleton class="h-4 w-28" />
      </div>
    </div>

    <div v-else class="flex-1 space-y-5 overflow-y-auto p-4">
      <dl class="grid grid-cols-[72px_minmax(0,1fr)] items-center gap-x-2.5 gap-y-2 text-ui">
        <dt class="text-muted-foreground">과제</dt>
        <dd class="min-w-0">
          <span class="line-clamp-3">{{ run.task_text }}</span>
          <span class="font-mono text-meta text-subtle-foreground">#{{ run.task_id }}{{ run.task_key ? ` · ${run.task_key}` : '' }}</span>
        </dd>
        <dt class="text-muted-foreground">상태</dt>
        <dd>{{ run.trashed ? '휴지통' : '평가에 씀' }}</dd>
        <dt class="text-muted-foreground">출처</dt>
        <dd>
          {{ SOURCE_WORDS[run.source] ?? run.source }}
          <span v-if="run.synthetic_of" class="font-mono text-meta text-subtle-foreground"> · 원래 #{{ run.synthetic_of }}</span>
        </dd>
        <dt class="text-muted-foreground">문제</dt>
        <dd class="flex flex-wrap items-center gap-1">
          <template v-if="run.problems.length">
            <RouterLink
              v-for="key in run.problems"
              :key="key"
              :to="{ name: 'evaluation-review', params: { datasetId }, query: { check: key } }"
              class="inline-flex h-[21px] items-center gap-1 rounded-md px-1.5 text-[11.5px] font-semibold shadow-[inset_0_0_0_1px_var(--border-strong)] hover:bg-muted"
              :class="tone(key)"
              :title="`${checkWords(key).name} 검토`"
            >
              <component :is="checkWords(key).icon" class="size-3" />{{ checkWords(key).name }}
            </RouterLink>
          </template>
          <span v-else class="text-subtle-foreground">—</span>
        </dd>
        <template v-if="toolNames.length">
          <dt class="text-muted-foreground">도구</dt>
          <dd class="flex flex-wrap items-center gap-1 font-mono text-meta">
            <span v-for="(name, index) in toolNames" :key="index" class="rounded bg-muted px-1">{{ name }}</span>
          </dd>
        </template>
      </dl>

      <section>
        <div :class="FIELD_LABEL_CLASS">판정</div>
        <RunVerdicts :run="run" />
      </section>

      <section>
        <div :class="FIELD_LABEL_CLASS">고치기</div>
        <div class="grid grid-cols-2 gap-1.5 [&>*]:justify-start">
          <Button v-if="run.problems.length && !run.trashed" variant="outline" size="sm" as-child>
            <RouterLink :to="{ name: 'evaluation-review', params: { datasetId }, query: { check: run.problems[0] } }">
              <ListChecks />검토
            </RouterLink>
          </Button>
          <Button v-if="run.trashed" type="button" variant="outline" size="sm" :disabled="moving" data-action="task-restore" @click="moveTask">
            <LoaderCircle v-if="moving" class="animate-spin" /><ArchiveRestore v-else />과제 되살리기
          </Button>
          <Button
            v-else-if="run.source !== 'synthetic'"
            type="button"
            variant="outline"
            size="sm"
            class="hover:text-danger-ink"
            :disabled="moving"
            data-action="task-exclude"
            @click="moveTask"
          >
            <LoaderCircle v-if="moving" class="animate-spin" /><Trash2 v-else />과제 빼기
          </Button>
        </div>
        <div v-if="moveError" class="mt-2 flex items-start gap-1.5 text-ui" role="alert">
          <TriangleAlert class="mt-0.5 size-3.5 shrink-0 text-danger" />
          <span class="font-semibold text-danger-ink">실패</span>
          <span class="text-muted-foreground">{{ moveError }}</span>
        </div>
      </section>

      <section>
        <div :class="FIELD_LABEL_CLASS">
          실행<span class="ml-auto font-normal text-muted-foreground">메시지 {{ run.messages.length }}</span>
        </div>
        <div class="rounded-lg border">
          <RunView :run="run" />
        </div>
      </section>

      <section>
        <div :class="FIELD_LABEL_CLASS">메타데이터</div>
        <dl v-if="extraFields.length" class="grid grid-cols-[84px_minmax(0,1fr)] gap-x-2.5 gap-y-2 text-ui">
          <template v-for="[key, value] in extraFields" :key="key">
            <dt class="truncate text-muted-foreground" :title="key">{{ key }}</dt>
            <dd class="min-w-0 break-words">{{ showValue(value) || '—' }}</dd>
          </template>
        </dl>
        <span v-else class="text-ui text-subtle-foreground">없음</span>
      </section>
    </div>

    <div class="flex h-11 shrink-0 items-center gap-3 overflow-hidden border-t bg-muted/30 px-4 text-ui whitespace-nowrap text-muted-foreground">
      <span class="inline-flex items-center gap-1"><span class="kbd">J</span><span class="kbd">K</span>이동</span>
      <span class="inline-flex items-center gap-1"><span class="kbd">Esc</span>닫기</span>
    </div>
  </aside>
</template>
