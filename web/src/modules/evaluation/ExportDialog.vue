<!--
  평가 내보내기 창. 상단 바 [내보내기]로 연다(생성 내보내기 창과 같은 틀). 파일이 세 갈래로 나간다.
    평가셋        평가셋 · jsonl(과제 · messages · tools · 사람 정답 · do_not_train): 학습하지 않고 모델을 바꿀 때마다 다시 잰다
                  · 신뢰도 보고 · md(네 수 · 질문마다 · 혼동 표 · 넘길 범위 · 검사)
    채점기 학습   단계 판정 · jsonl(판정 모델 모양: state · questions · answer, 사람 정답에서 끌어낸 단계 답 · LLM 합의 · 만든 실패)
                  · 판정기 SFT · jsonl(실행 → 까닭 + 판정, 생성형 판정기)
    에이전트 학습 에이전트 SFT · jsonl(사람이 성공으로 본 실행) · 단계 쌍 DPO · jsonl(만든 실패의 같은 앞 메시지에서 맞는 · 틀린 메시지)
    미리 보기     처음 고른 모양의 첫 줄 · 파일마다 줄 수(실행 · 단계 · 쌍) · 잠김(시험지의 심각, 보고는 막지 않음) · 남은 주의
  모든 줄에 묶음 칸 group(같은 과제 · 근접 중복 과제의 대표 번호)과 출처 칸 source(사람 · 만든 실패 · LLM)를 넣는다.
  [파일 만들기] → 고른 모양마다 작업("evaluation", "export") 하나. 만드는 동안 이 창에서 파일마다 대기 · 단계를 보고
  (system/exports/ExportFiles), 끝나면 [내려받기](7일 보관).
-->
<script setup lang="ts">
import { Check, Download, FileDown, LoaderCircle, TriangleAlert } from '@lucide/vue'
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'

import { activeExports } from '@/system/exports/activeExports'
import ExportFiles from '@/system/exports/ExportFiles.vue'
import { fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import type { ExportRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import ExportPurpose from '@/system/exports/ExportPurpose.vue'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'

import { createExport, previewExport } from '@/modules/evaluation/api'
import { checkWords } from '@/modules/evaluation/checks'
import type { DatasetRead, ExportCreate, ExportFormat, ExportPreviewRead } from '@/modules/evaluation/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const open = defineModel<boolean>('open', { required: true })

// 파일 모양: 갈래 · 이름 · 칸 · 쓰는 곳
const PURPOSES: { name: string; formats: ExportFormat[] }[] = [
  { name: '성능 평가', formats: ['eval_jsonl', 'report_md'] },
  { name: '채점기 학습', formats: ['steps_jsonl', 'judge_sft_jsonl'] },
  { name: '에이전트 학습', formats: ['agent_sft_jsonl', 'agent_dpo_jsonl'] },
]

const FORMATS: { key: ExportFormat; group: string; name: string; columns: string[]; note: string }[] = [
  {
    key: 'eval_jsonl',
    group: '평가셋',
    name: '평가셋 · jsonl',
    columns: ['task', 'messages', 'gold'],
    note: '학습 금지 · 다시 재기',
  },
  {
    key: 'report_md',
    group: '평가셋',
    name: '신뢰도 보고 · md',
    columns: ['네 수', '질문마다'],
    note: '채점기를 믿어도 되나',
  },
  {
    key: 'steps_jsonl',
    group: '채점기 학습',
    name: '단계 판정 · jsonl',
    columns: ['state', 'questions', 'answer'],
    note: '판정 모델 학습 모양',
  },
  {
    key: 'judge_sft_jsonl',
    group: '채점기 학습',
    name: '판정기 SFT · jsonl',
    columns: ['messages', 'source'],
    note: '까닭 + 판정 · 생성형',
  },
  {
    key: 'agent_sft_jsonl',
    group: '에이전트 학습',
    name: '에이전트 SFT · jsonl',
    columns: ['messages', 'tools'],
    note: '성공 실행 · TRL SFTTrainer',
  },
  {
    key: 'agent_dpo_jsonl',
    group: '에이전트 학습',
    name: '단계 쌍 DPO · jsonl',
    columns: ['prompt', 'chosen', 'rejected'],
    note: '만든 실패에서 · TRL DPOTrainer',
  },
]

// 줄의 단위 낱말
const UNIT_WORDS = { run: '실행', step: '단계', pair: '쌍', report: '보고' } as const

// 미리 보기를 다시 묻기까지 기다리는 시간(밀리초). 여러 칸을 잇달아 누르는 동안 여러 번 묻지 않게.
const PREVIEW_DELAY_MS = 300

const choice = reactive<ExportCreate>({ formats: [] })
const preview = ref<ExportPreviewRead | null>(null)
const previewError = ref<string | null>(null)
const creating = ref(false)
const createError = ref<string | null>(null)
// 만든(만드는 중인) 내보내기들. 비어 있으면 고르는 화면
const made = ref<ExportRead[]>([])
let previewTimer: ReturnType<typeof setTimeout> | undefined

const blocked = computed(() => preview.value?.checks.filter((check) => check.grade === 'bad') ?? [])
const warnings = computed(() => preview.value?.checks.filter((check) => check.grade === 'warn') ?? [])
// 고른 파일마다 넣을 줄이 있는지 (없으면 서버가 422)
const hasRows = computed(() => (preview.value?.files ?? []).every((file) => file.rows > 0))
const canCreate = computed(
  () =>
    choice.formats.length > 0 && !creating.value && preview.value !== null && !preview.value.blocked && hasRows.value,
)

watch(open, (isOpen) => {
  if (!isOpen) return
  made.value = []
  void showActive()
  createError.value = null
  // 처음엔 평가셋과 신뢰도 보고
  if (!choice.formats.length) choice.formats.push('eval_jsonl', 'report_md')
  schedulePreview()
})
watch(choice, schedulePreview, { deep: true })
onBeforeUnmount(() => clearTimeout(previewTimer))

function toggle<T>(list: T[], value: T): void {
  const index = list.indexOf(value)
  if (index >= 0) list.splice(index, 1)
  else list.push(value)
}

function schedulePreview(): void {
  if (!open.value) return
  clearTimeout(previewTimer)
  previewTimer = setTimeout(loadPreview, PREVIEW_DELAY_MS)
}

async function loadPreview(): Promise<void> {
  if (!choice.formats.length) return
  try {
    preview.value = await previewExport(props.dataset.id, { ...choice })
    previewError.value = null
  } catch (error) {
    previewError.value = errorMessage(error)
  }
}

/** 만드는 중인 파일이 있으면 고르는 화면 대신 그 진행을 보인다(창을 다시 열었을 때). */
async function showActive(): Promise<void> {
  const active = await activeExports(props.dataset.id)
  if (open.value && !made.value.length && active.length) made.value = active
}

async function create(): Promise<void> {
  creating.value = true
  createError.value = null
  try {
    made.value = await createExport(props.dataset.id, { ...choice })
  } catch (error) {
    createError.value = errorMessage(error)
  } finally {
    creating.value = false
  }
}

const ROW = 'grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 gap-y-1 border-b px-[18px] py-3'
const LABEL = 'pt-1 text-ui font-semibold text-muted-foreground'
const COLUMN_CHIP = 'rounded-[5px] bg-muted px-1.5 font-mono text-[11px] text-muted-foreground'
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent
      class="max-h-[calc(100vh-48px)] w-[min(760px,calc(100vw-32px))] max-w-none gap-0 overflow-auto bg-card p-0 shadow-(--shadow-pop) sm:max-w-none"
      data-dialog="evaluation-export"
    >
      <DialogHeader class="flex-row items-center gap-2 border-b px-[18px] py-3.5 pr-12 text-left">
        <Download class="size-4 text-muted-foreground" />
        <DialogTitle class="text-[19px] font-bold">내보내기</DialogTitle>
        <span class="truncate text-ui text-muted-foreground">{{ dataset.name }}</span>
        <DialogDescription class="sr-only">평가셋 · 채점기 학습 · 에이전트 학습 파일 만들기</DialogDescription>
      </DialogHeader>

      <template v-if="!made.length">
        <ExportPurpose v-model="choice.formats" :presets="PURPOSES">
          <div :class="ROW">
            <span :class="LABEL">파일 모양</span>
            <div class="grid gap-2 sm:grid-cols-2">
              <button
                v-for="format in FORMATS"
                :key="format.key"
                type="button"
                class="grid gap-1.5 rounded-[10px] border p-2.5 text-left text-ui transition-shadow"
                :class="
                  choice.formats.includes(format.key)
                    ? 'border-primary shadow-[0_0_0_3px_color-mix(in_oklab,var(--primary)_16%,transparent)]'
                    : 'hover:border-border-strong'
                "
                :aria-pressed="choice.formats.includes(format.key)"
                :data-format="format.key"
                @click="toggle(choice.formats, format.key)"
              >
                <span class="flex items-center gap-1.5 font-[650]">
                  <span
                    class="grid size-[15px] place-items-center rounded-[4px]"
                    :class="
                      choice.formats.includes(format.key)
                        ? 'bg-primary text-primary-foreground'
                        : 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]'
                    "
                  >
                    <Check v-if="choice.formats.includes(format.key)" class="size-[11px]" :stroke-width="3" />
                  </span>
                  {{ format.name }}
                  <span class="ml-auto text-meta font-medium text-muted-foreground">{{ format.group }}</span>
                </span>
                <span class="flex flex-wrap gap-1">
                  <span v-for="column in format.columns" :key="column" :class="COLUMN_CHIP">{{ column }}</span>
                </span>
                <span class="text-meta text-muted-foreground">{{ format.note }}</span>
              </button>
            </div>
          </div>
        </ExportPurpose>
        <p class="border-b px-5 py-3 text-ui text-muted-foreground" aria-live="polite">
          선택한 파일
          <b class="ml-2 font-semibold text-foreground">{{
            FORMATS.filter((f) => choice.formats.includes(f.key))
              .map((f) => f.name)
              .join(' / ') || '없음'
          }}</b>
        </p>

        <div :class="ROW">
          <span :class="LABEL">넣지 않음</span>
          <span class="pt-1 text-ui text-muted-foreground" data-export-left-out>
            휴지통 과제 <b class="font-semibold text-foreground">{{ fmt(dataset.trash_count) }}</b>
            · 만든 실패는 채점기 학습 · 단계 쌍에만
          </span>
        </div>

        <div :class="ROW">
          <span :class="LABEL">한 줄</span>
          <pre
            class="max-h-40 overflow-auto rounded-lg bg-[color-mix(in_oklab,var(--muted)_70%,var(--card))] px-3 py-2 font-mono text-[11.5px] leading-[1.55] break-all whitespace-pre-wrap"
            data-export-line
            >{{ preview?.line || '—' }}</pre
          >
        </div>

        <div :class="ROW">
          <span :class="LABEL">파일</span>
          <div class="grid gap-2 sm:grid-cols-2">
            <div
              v-for="file in preview?.files ?? []"
              :key="file.file_name"
              class="grid gap-0.5 rounded-[10px] border px-3 py-2"
              :class="file.blocked || !file.rows ? 'border-dashed' : ''"
              :data-export-file="file.format"
            >
              <b class="truncate text-ui font-semibold">{{ file.file_name }}</b>
              <span class="text-meta text-muted-foreground">
                {{ UNIT_WORDS[file.unit] }} {{ file.unit === 'report' ? '' : fmt(file.rows) }}
                <span v-if="file.blocked" class="font-semibold text-danger-ink"> · 잠김</span>
                <span v-else-if="!file.rows" class="font-semibold text-warning-ink"> · 넣을 것 없음</span>
              </span>
            </div>
            <span v-if="!preview" class="pt-1 text-ui text-subtle-foreground">—</span>
          </div>
        </div>

        <div v-if="blocked.length" :class="ROW" data-export-blocked>
          <span :class="LABEL">잠김</span>
          <span class="flex flex-wrap items-center gap-1.5 pt-0.5 text-ui">
            <span
              v-for="check in blocked"
              :key="check.key"
              class="inline-flex h-6 items-center gap-1 rounded-md px-2 font-semibold text-danger-ink shadow-[inset_0_0_0_1px_var(--border-strong)]"
              :data-check="check.key"
            >
              <component :is="checkWords(check.key).icon" class="size-3.5" />{{ checkWords(check.key).name }}
              {{ fmt(check.count) }}
            </span>
            <span class="text-muted-foreground">시험지 심각 · 고친 뒤 내보냄 · 보고는 그대로</span>
          </span>
        </div>

        <div v-if="warnings.length" :class="ROW" data-export-checks>
          <span :class="LABEL">남은 주의</span>
          <span class="flex flex-wrap items-center gap-1.5 pt-0.5 text-ui">
            <span
              v-for="check in warnings"
              :key="check.key"
              class="inline-flex h-6 items-center gap-1 rounded-md px-2 font-semibold text-warning-ink shadow-[inset_0_0_0_1px_var(--border-strong)]"
              :data-check="check.key"
            >
              <component :is="checkWords(check.key).icon" class="size-3.5" />{{ checkWords(check.key).name }}
              {{ fmt(check.count) }}
            </span>
            <span class="text-muted-foreground">그대로 넣음</span>
          </span>
        </div>

        <div
          v-if="previewError || createError"
          class="flex items-start gap-2 border-b px-[18px] py-3 text-ui"
          role="alert"
        >
          <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
          <span class="font-semibold text-danger-ink">실패</span>
          <span class="text-muted-foreground">{{ createError ?? previewError }}</span>
        </div>

        <div class="flex items-center gap-2 px-[18px] py-3">
          <span class="text-meta text-muted-foreground">작업으로 만듦 · 끝나면 알림 · 7일 보관</span>
          <Button type="button" variant="outline" class="ml-auto" @click="open = false">취소</Button>
          <Button type="button" :disabled="!canCreate" data-action="create-export" @click="create">
            <LoaderCircle v-if="creating" class="animate-spin" /><FileDown v-else />파일 만들기
          </Button>
        </div>
      </template>

      <template v-else>
        <ExportFiles :items="made" />
        <div class="flex items-center gap-2 border-t px-[18px] py-3">
          <span class="text-meta text-muted-foreground">7일 보관</span>
          <Button type="button" variant="quiet" class="ml-auto" data-action="export-again" @click="made = []"
            >다른 파일 만들기</Button
          >
          <Button type="button" variant="outline" @click="open = false">닫기</Button>
        </div>
      </template>
    </DialogContent>
  </Dialog>
</template>
