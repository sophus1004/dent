<!--
  모델 모드 · 평가 탭의 본문: 줄(버전 · 베이스) × 열(대상) 표. 칸 = 그 버전을 그 대상으로 잰 가장 최근 점수.
    머리   대상 n · 버전 n(+ 베이스) · 지표 고르기 · [+ 다른 데이터셋](검색) · 밖을 못 더하는 까닭(분류 '라벨 고정')
    표     열 묶음 데이터셋 안(이 데이터셋 분할) | 데이터셋 밖(다른 데이터셋 분할 × 그 코퍼스) · 평균(잰 칸)
           줄 이름 = 그 버전의 모든 칸 고르기 · 열 이름 = 그 대상의 모든 버전 고르기(안 잰 칸 먼저, 모두 잰 줄 · 열은 모두)
           칸: 값(학습 때 평가 자리였던 분할이면 '학습 때' 점수) · 대기 · 도는 중(단계 %) · 실패 · 멈춤 · 못 잼 · —
           잰 칸을 누르면 곁 패널(ScorePanel), 안 잰 칸 · 고르는 중 · ⇧를 누른 채면 고르기
    진행   기다리거나 도는 평가마다 한 줄: 버전 · 로드할 곳 · 로드 → 대상 · 단계 → 언로드 · [멈추기]
    아래   고른 칸이 있으면: 고른 칸 · 버전 · 대상 · 항목 → 평가 n번 · 로드할 곳(장치마다 맞음 · 시간) · 차례 · [취소] [평가 · 칸 n]
  평가 한 번 = 버전 하나 · 로드할 곳 하나 · 대상 여럿(작업 하나: 로드 → 대상마다 재기 → 언로드). 버전이 둘이면 평가 둘이다.
  도는 평가가 있으면 1.5초, 없으면 10초마다 표를 다시 읽는다. 값을 만드는 일은 모듈 API(api)가 한다.
-->
<script setup lang="ts">
import { LoaderCircle, Lock, Play, Plus, Square, X } from '@lucide/vue'
import { RouterLink, useRoute } from 'vue-router'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { fileSize, fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import OutColumnsDialog from '@/system/model-evals/OutColumnsDialog.vue'
import ScorePanel from '@/system/model-evals/ScorePanel.vue'
import {
  CELL_WORDS,
  FIT_WORDS,
  cellKey,
  progressText,
  rowAverage,
  rowName,
  valueText,
} from '@/system/model-evals/words'
import { pushToast } from '@/system/toasts'
import type {
  ModelEvalApi,
  ModelEvalBoardRead,
  ModelEvalCellRead,
  ModelEvalColumnRead,
  ModelEvalPlanRead,
  ModelEvalRowRead,
  ModelEvalRunRead,
  ModelEvalWords,
} from '@/system/types'
import { Button } from '@/system/ui/button'
import { Segmented } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

const route = useRoute()
const datasetBase = computed(() => route.path.split('/models/')[0])
const props = defineProps<{
  api: ModelEvalApi
  datasetId: number
  words: ModelEvalWords
}>()

// 표를 다시 읽는 간격(밀리초): 도는 평가가 있을 때 · 없을 때 · 고른 칸의 어림을 묻기 전에 기다림
const BUSY_MS = 1500
const IDLE_MS = 10_000
const PLAN_WAIT_MS = 300
const SECONDS_PER_MINUTE = 60

const board = ref<ModelEvalBoardRead | null>(null)
const error = ref<string | null>(null)
const metric = ref<string>('')
const picks = ref<Set<string>>(new Set())
const plan = ref<ModelEvalPlanRead | null>(null)
const planError = ref<string | null>(null)
const device = ref('')
const starting = ref(false)
const stopping = ref<number | null>(null)
const opened = ref<{ scoreId: number; group: 'in' | 'out' } | null>(null)
const columnsOpen = ref(false)

let disposed = false
let generation = 0
let timer: ReturnType<typeof setTimeout> | null = null
let controller: AbortController | null = null
let planTimer: ReturnType<typeof setTimeout> | null = null
let planController: AbortController | null = null

const cells = computed(() => new Map((board.value?.cells ?? []).map((cell) => [cellKey(cell.row, cell.column), cell])))
const rowsByKey = computed(() => new Map((board.value?.rows ?? []).map((row) => [row.key, row])))
const columnsByKey = computed(() => new Map((board.value?.columns ?? []).map((column) => [column.key, column])))
const inColumns = computed(() => (board.value?.columns ?? []).filter((column) => column.group === 'in'))
const outColumns = computed(() => (board.value?.columns ?? []).filter((column) => column.group === 'out'))
const shownColumns = computed(() => [...inColumns.value, ...outColumns.value])
const versionCount = computed(() => (board.value?.rows ?? []).filter((row) => row.number !== null).length)
const baseCount = computed(() => (board.value?.rows ?? []).filter((row) => row.number === null).length)
const inDocuments = computed(() => inColumns.value.find((column) => column.documents !== null)?.documents ?? null)
const metricOptions = computed(() =>
  (board.value?.metrics ?? []).map((item) => ({ value: item.key, label: item.name })),
)

// 고른 칸을 줄마다 묶은 것 (줄 차례 = 표 차례): 평가 한 번 = 줄 하나
const pickedByRow = computed(() => {
  const groups: { row: ModelEvalRowRead; columns: ModelEvalColumnRead[] }[] = []
  for (const row of board.value?.rows ?? []) {
    const columns = shownColumns.value.filter((column) => picks.value.has(cellKey(row.key, column.key)))
    if (columns.length) groups.push({ row, columns })
  }
  return groups
})
const pickedCells = computed(() =>
  pickedByRow.value.flatMap((group) => group.columns.map((column) => ({ row: group.row.key, column: column.key }))),
)
const pickedTargets = computed(() => new Set(pickedCells.value.map((cell) => cell.column)).size)
const chosenDevice = computed(() => plan.value?.devices.find((row) => row.key === device.value) ?? null)
const canStart = computed(
  () =>
    pickedCells.value.length > 0 &&
    !starting.value &&
    plan.value !== null &&
    !plan.value.blocked &&
    chosenDevice.value !== null &&
    chosenDevice.value.fit !== 'no',
)
const order = computed(() =>
  pickedByRow.value
    .map(
      (group) =>
        `로드 ${group.row.number === null ? '베이스' : `#${group.row.number}`} → 대상 ${group.columns.length} → 언로드`,
    )
    .join(' → '),
)

function cellOf(row: string, column: string): ModelEvalCellRead | undefined {
  return cells.value.get(cellKey(row, column))
}

/** 고를 수 있는 칸: 잴 수 있는 줄 · 없어지지 않은 열 · 항목이 있음 · 기다리거나 도는 중이 아님 */
function pickable(row: ModelEvalRowRead, column: ModelEvalColumnRead): boolean {
  const status = cellOf(row.key, column.key)?.status
  return row.ready && !column.missing && column.items > 0 && status !== 'queued' && status !== 'running'
}

function setPicks(keys: string[], on: boolean): void {
  const next = new Set(picks.value)
  for (const key of keys) {
    if (on) next.add(key)
    else next.delete(key)
  }
  picks.value = next
}

/** 줄 · 열 이름으로 고르기: 안 잰 칸이 있으면 그것들, 모두 잰 것이면 모두. 이미 모두 골랐으면 뺀다. */
function pickLine(pairs: [ModelEvalRowRead, ModelEvalColumnRead][]): void {
  const candidates = pairs.filter(([row, column]) => pickable(row, column))
  const unmeasured = candidates.filter(([row, column]) => !cellOf(row.key, column.key)?.score_id)
  const chosen = (unmeasured.length ? unmeasured : candidates).map(([row, column]) => cellKey(row.key, column.key))
  if (!chosen.length) return
  setPicks(chosen, !chosen.every((key) => picks.value.has(key)))
}

function pickRow(row: ModelEvalRowRead): void {
  pickLine(shownColumns.value.map((column) => [row, column]))
}

function pickColumn(column: ModelEvalColumnRead): void {
  pickLine((board.value?.rows ?? []).map((row) => [row, column]))
}

/** 칸 누르기: 잰 칸은 곁 패널, 안 잰 칸 · 고르는 중 · ⇧(⌘)를 누른 채면 고르기. */
function pressCell(row: ModelEvalRowRead, column: ModelEvalColumnRead, event: MouseEvent): void {
  const cell = cellOf(row.key, column.key)
  const picking = picks.value.size > 0 || event.shiftKey || event.metaKey || event.ctrlKey
  if (cell?.score_id && !picking) {
    opened.value = { scoreId: cell.score_id, group: column.group }
    return
  }
  if (!pickable(row, column)) return
  const key = cellKey(row.key, column.key)
  setPicks([key], !picks.value.has(key))
}

function remeasure(row: string, column: string): void {
  const rowRead = rowsByKey.value.get(row)
  const columnRead = columnsByKey.value.get(column)
  if (rowRead && columnRead && pickable(rowRead, columnRead)) setPicks([cellKey(row, column)], true)
}

function clearPicks(): void {
  picks.value = new Set()
}

/** 잘못된 고르기(줄 · 열이 없어짐, 이제 도는 중)를 덜어 낸다. */
function prunePicks(): void {
  const kept = [...picks.value].filter((key) => {
    const [row, column] = key.split('|')
    const rowRead = rowsByKey.value.get(row ?? '')
    const columnRead = columnsByKey.value.get(column ?? '')
    return rowRead !== undefined && columnRead !== undefined && pickable(rowRead, columnRead)
  })
  if (kept.length !== picks.value.size) picks.value = new Set(kept)
}

function applyBoard(next: ModelEvalBoardRead): void {
  board.value = next
  if (!next.metrics.some((item) => item.key === metric.value)) metric.value = next.metrics[0]?.key ?? ''
  prunePicks()
}

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  const { signal } = controller
  try {
    const next = await props.api.board(props.datasetId, signal)
    if (signal.aborted) return
    applyBoard(next)
    error.value = null
  } catch (failure) {
    if (!signal.aborted && !isAbortError(failure)) error.value = errorMessage(failure)
  }
}

function schedule(): void {
  if (disposed) return
  if (timer) clearTimeout(timer)
  timer = setTimeout(
    async () => {
      if (!document.hidden) await load()
      schedule()
    },
    board.value?.runs.length ? BUSY_MS : IDLE_MS,
  )
}

async function refreshPlan(): Promise<void> {
  planController?.abort()
  if (!pickedCells.value.length) {
    plan.value = null
    return
  }
  planController = new AbortController()
  const { signal } = planController
  try {
    const next = await props.api.plan(props.datasetId, pickedCells.value, signal)
    if (signal.aborted) return
    plan.value = next
    planError.value = null
    if (!next.devices.some((row) => row.key === device.value && row.fit !== 'no')) {
      device.value =
        (next.devices.find((row) => row.recommended) ?? next.devices.find((row) => row.fit !== 'no'))?.key ?? ''
    }
  } catch (failure) {
    if (!signal.aborted && !isAbortError(failure)) planError.value = errorMessage(failure)
  }
}

async function start(): Promise<void> {
  if (!canStart.value) return
  starting.value = true
  const current = generation
  try {
    const count = pickedByRow.value.length
    const cellCount = pickedCells.value.length
    const next = await props.api.start(props.datasetId, pickedCells.value, device.value)
    if (current !== generation) return
    controller?.abort()
    applyBoard(next)
    clearPicks()
    pushToast({
      tone: 'done',
      title: '평가 넣음',
      detail: `평가 ${count} · 칸 ${cellCount} · ${device.value}`,
      actions: [],
    })
    schedule()
  } catch (failure) {
    if (current !== generation) return
    planError.value = errorMessage(failure)
  } finally {
    if (current === generation) starting.value = false
  }
}

async function stop(run: ModelEvalRunRead): Promise<void> {
  stopping.value = run.id
  const current = generation
  try {
    const next = await props.api.stop(run.id)
    if (current !== generation) return
    controller?.abort()
    applyBoard(next)
  } catch (failure) {
    if (current !== generation) return
    error.value = errorMessage(failure)
  } finally {
    if (current === generation) stopping.value = null
  }
}

async function removeColumn(column: ModelEvalColumnRead): Promise<void> {
  const current = generation
  try {
    const next = await props.api.removeColumn(props.datasetId, column.key)
    if (current !== generation) return
    controller?.abort()
    applyBoard(next)
  } catch (failure) {
    if (current !== generation) return
    error.value = errorMessage(failure)
  }
}

/** 진행 줄의 차례: '로드 → test · 찾기 41% → 언로드' (도는 대상 · 단계, 기다리면 대상 수만). */
function runLine(run: ModelEvalRunRead): string {
  if (run.status === 'queued') return `대상 ${run.targets.length}`
  const current = run.current ? (columnsByKey.value.get(run.current)?.name ?? run.current) : null
  const step = current ? `${current} · ${progressText(run)}` : progressText(run)
  return `로드 → ${step} → 언로드`
}

function runDone(run: ModelEvalRunRead): string {
  if (run.status === 'queued' || !run.current) return ''
  const index = run.targets.indexOf(run.current)
  return index >= 0 ? `대상 ${index + 1} / ${run.targets.length}` : ''
}

function cellTitle(cell: ModelEvalCellRead | undefined): string | undefined {
  return cell?.error ?? undefined
}

/** 학습 때 평가 자리였던 분할 열이면 그때 점수(고른 지표). */
function trainedValue(row: ModelEvalRowRead, column: ModelEvalColumnRead): number | null {
  if (column.group !== 'in' || row.trained_eval.length !== 1 || row.trained_eval[0] !== column.name) return null
  const value = row.trained_metrics[metric.value]
  return typeof value === 'number' ? value : null
}

function minutesText(seconds: number): string {
  return seconds < SECONDS_PER_MINUTE
    ? `약 ${Math.max(1, seconds)}초`
    : `약 ${Math.ceil(seconds / SECONDS_PER_MINUTE)}분`
}

watch(
  () => props.datasetId,
  async () => {
    generation++
    starting.value = false
    stopping.value = null
    board.value = null
    opened.value = null
    clearPicks()
    await load()
    schedule()
  },
  { immediate: true },
)

watch(
  () => JSON.stringify([props.datasetId, pickedCells.value]),
  () => {
    if (planTimer) clearTimeout(planTimer)
    planController?.abort()
    plan.value = null
    planError.value = null
    if (pickedCells.value.length) planTimer = setTimeout(() => void refreshPlan(), PLAN_WAIT_MS)
  },
)

onBeforeUnmount(() => {
  disposed = true
  generation++
  if (timer) clearTimeout(timer)
  if (planTimer) clearTimeout(planTimer)
  controller?.abort()
  planController?.abort()
})
</script>

<template>
  <div class="@container max-w-[1320px] space-y-3 px-6 py-6 xl:px-8" data-model-evals>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <b class="text-body font-semibold">평가</b>
      <span v-if="board" class="text-ui text-muted-foreground tabular-nums">
        대상 {{ fmt(board.columns.length) }} · 버전 {{ fmt(versionCount)
        }}<template v-if="baseCount"> + 베이스</template>
      </span>
      <Segmented v-if="metricOptions.length" v-model="metric" :options="metricOptions" label="지표" />
      <span class="ml-auto flex items-center gap-2">
        <span
          v-if="words.outLocked"
          class="inline-flex items-center gap-1 text-meta text-muted-foreground"
          data-out-locked
        >
          <Lock class="size-3.5" />{{ words.outLocked }}
        </span>
        <Button v-if="board?.can_add_out" variant="outline" size="sm" data-add-out @click="columnsOpen = true">
          <Plus />다른 데이터셋
        </Button>
      </span>
    </div>

    <div v-if="error" class="card px-4 py-3 text-ui text-danger-ink">{{ error }}</div>
    <div v-if="!board" class="card space-y-2 p-4"><Skeleton class="h-8 w-full" /><Skeleton class="h-24 w-full" /></div>
    <div v-else-if="!board.rows.length" class="card p-6 text-center text-ui text-muted-foreground">
      평가할 모델이 없습니다.
      <RouterLink :to="datasetBase + '/training'" class="ml-2 font-semibold text-primary hover:underline"
        >학습 계획 열기</RouterLink
      >
    </div>
    <div v-else-if="!board.columns.length" class="card p-6 text-center text-ui text-muted-foreground">
      평가할 데이터가 없습니다.
      <RouterLink :to="datasetBase + '/splits'" class="ml-2 font-semibold text-primary hover:underline"
        >데이터 분할하기</RouterLink
      ><template v-if="board.can_add_out"> · 다른 데이터셋</template>
    </div>

    <template v-else>
      <section class="card overflow-x-auto" aria-label="평가 표" data-eval-table>
        <table class="w-full min-w-max border-separate border-spacing-0 text-ui">
          <thead>
            <tr class="text-meta text-muted-foreground">
              <th class="sticky left-0 z-10 w-[15rem] border-b bg-card px-3 py-1.5 text-left font-semibold" rowspan="2">
                버전
              </th>
              <th
                v-if="inColumns.length"
                :colspan="inColumns.length"
                class="border-b border-l bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 py-1.5 text-left font-semibold"
              >
                데이터셋 안<template v-if="inDocuments !== null"> · 문서 {{ fmt(inDocuments) }}</template>
              </th>
              <th
                v-if="outColumns.length"
                :colspan="outColumns.length"
                class="border-b border-l bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 py-1.5 text-left font-semibold"
              >
                데이터셋 밖 · 그 코퍼스
              </th>
              <th class="w-[7rem] border-b border-l px-3 py-1.5 text-right font-semibold" rowspan="2">
                평균<br /><span class="font-normal">잰 칸</span>
              </th>
            </tr>
            <tr>
              <th
                v-for="(column, index) in shownColumns"
                :key="column.key"
                class="min-w-[7.5rem] border-b px-0 py-0 text-left align-top font-normal"
                :class="index === 0 || column.group !== shownColumns[index - 1]?.group ? 'border-l' : ''"
                :data-column="column.key"
              >
                <span class="flex items-start">
                  <button
                    type="button"
                    class="grid min-w-0 flex-1 gap-0.5 px-3 py-1.5 text-left hover:bg-muted/60"
                    :title="`${column.name} · 모든 버전 고르기`"
                    @click="pickColumn(column)"
                  >
                    <b class="truncate font-semibold">{{ column.name }}</b>
                    <span class="text-meta text-muted-foreground tabular-nums">
                      {{ words.item }} {{ fmt(column.items)
                      }}<template v-if="column.group === 'out' && column.documents !== null">
                        · 문서 {{ fmt(column.documents) }}</template
                      >
                      <template v-if="column.missing"> · 없어짐</template>
                    </span>
                  </button>
                  <button
                    v-if="column.removable"
                    type="button"
                    class="mt-1.5 mr-1 grid size-6 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
                    :aria-label="`${column.name} 빼기`"
                    data-remove-column
                    @click="removeColumn(column)"
                  >
                    <X class="size-3.5" />
                  </button>
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in board.rows" :key="row.key" :data-row="row.key" :class="row.ready ? '' : 'opacity-60'">
              <th class="sticky left-0 z-10 border-b bg-card p-0 text-left font-normal">
                <button
                  type="button"
                  class="grid w-full min-w-[12rem] gap-0.5 px-3 py-2 text-left hover:bg-muted/60 disabled:cursor-default disabled:hover:bg-transparent"
                  :disabled="!row.ready"
                  :title="row.ready ? `${rowName(row)} · 모든 대상 고르기` : (row.blocked ?? undefined)"
                  @click="pickRow(row)"
                >
                  <b class="truncate font-semibold">{{ rowName(row) }}</b>
                  <span class="truncate text-meta text-muted-foreground">
                    {{ row.sub || '—' }}<template v-if="row.blocked"> · {{ row.blocked }}</template>
                  </span>
                </button>
              </th>
              <td
                v-for="(column, index) in shownColumns"
                :key="column.key"
                class="border-b p-0"
                :class="index === 0 || column.group !== shownColumns[index - 1]?.group ? 'border-l' : ''"
              >
                <button
                  type="button"
                  class="grid h-full min-h-[3.25rem] w-full content-center gap-0.5 px-3 py-1.5 text-left tabular-nums transition-colors"
                  :class="[
                    picks.has(cellKey(row.key, column.key))
                      ? 'bg-accent/70 shadow-[inset_0_0_0_2px_var(--primary)]'
                      : opened && cellOf(row.key, column.key)?.score_id === opened.scoreId
                        ? 'bg-muted/70 shadow-[inset_0_0_0_1.5px_var(--border-strong)]'
                        : 'hover:bg-muted/60',
                  ]"
                  :title="cellTitle(cellOf(row.key, column.key))"
                  :aria-pressed="picks.has(cellKey(row.key, column.key))"
                  :data-cell="cellKey(row.key, column.key)"
                  :data-status="cellOf(row.key, column.key)?.status ?? 'empty'"
                  @click="pressCell(row, column, $event)"
                >
                  <template v-if="cellOf(row.key, column.key)?.status === 'done'">
                    <b class="font-semibold">{{ valueText(cellOf(row.key, column.key)?.metrics[metric]) }}</b>
                    <span v-if="trainedValue(row, column) !== null" class="text-meta text-muted-foreground">
                      학습 때 {{ valueText(trainedValue(row, column) ?? undefined) }}
                    </span>
                  </template>
                  <span
                    v-else-if="cellOf(row.key, column.key)?.status === 'running'"
                    class="inline-flex items-center gap-1 font-[550] text-primary"
                  >
                    <LoaderCircle class="size-3.5 animate-spin" />{{ progressText(cellOf(row.key, column.key)!) }}
                  </span>
                  <span
                    v-else-if="cellOf(row.key, column.key)"
                    :class="
                      cellOf(row.key, column.key)?.status === 'failed' ? 'text-danger-ink' : 'text-muted-foreground'
                    "
                  >
                    {{ CELL_WORDS[cellOf(row.key, column.key)!.status] }}
                  </span>
                  <span v-else class="text-muted-foreground">—</span>
                </button>
              </td>
              <td class="border-b border-l px-3 py-2 text-right tabular-nums">
                <template v-if="rowAverage(board, cells, row.key, metric)">
                  <b class="font-semibold">{{ valueText(rowAverage(board, cells, row.key, metric)?.value) }}</b>
                  <span class="ml-1.5 text-meta text-muted-foreground">{{
                    rowAverage(board, cells, row.key, metric)?.count
                  }}</span>
                </template>
                <span v-else class="text-muted-foreground">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      <div class="flex flex-wrap gap-x-3 gap-y-1 text-meta text-muted-foreground" data-eval-hint>
        <span>고르기: 칸 · 줄 이름 = 그 버전 모든 칸 · 열 이름 = 그 대상 모든 버전 · ⇧ = 잰 칸</span>
        <span>평가 한 번 = 버전 하나 · 로드 → 대상 → 언로드</span>
      </div>

      <section v-if="board.runs.length" class="card overflow-hidden" aria-label="도는 평가" data-eval-runs>
        <div
          v-for="run in board.runs"
          :key="run.id"
          class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b px-[18px] py-2 text-ui last:border-b-0"
          :data-run="run.id"
          :data-status="run.status"
        >
          <span
            class="inline-flex h-5 items-center gap-1 rounded-md px-[7px] text-meta font-semibold whitespace-nowrap"
            :class="
              run.status === 'running'
                ? 'bg-accent text-accent-foreground'
                : 'text-muted-foreground shadow-[inset_0_0_0_1px_var(--border-strong)]'
            "
          >
            <LoaderCircle v-if="run.status === 'running'" class="size-3 animate-spin" />{{
              run.status === 'running' ? '평가 중' : '대기'
            }}
          </span>
          <b class="font-semibold">{{ rowsByKey.get(run.row) ? rowName(rowsByKey.get(run.row)!) : run.row }}</b>
          <span class="text-muted-foreground">{{ run.device }}</span>
          <span class="min-w-0 truncate tabular-nums">{{ runLine(run) }}</span>
          <span v-if="runDone(run)" class="text-meta text-muted-foreground tabular-nums">{{ runDone(run) }}</span>
          <Button
            class="ml-auto"
            variant="outline"
            size="xs"
            :disabled="stopping === run.id"
            :data-stop="run.id"
            @click="stop(run)"
          >
            <Square />멈추기
          </Button>
        </div>
      </section>

      <section
        v-if="pickedCells.length"
        class="sticky bottom-3 z-20 grid gap-2.5 rounded-[11px] border bg-card px-[18px] py-3 text-ui shadow-(--shadow-pop)"
        aria-label="고른 칸 평가"
        data-eval-action
      >
        <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <b class="font-semibold">고른 칸 {{ fmt(pickedCells.length) }}</b>
          <span class="text-muted-foreground tabular-nums">
            버전 {{ fmt(pickedByRow.length) }} · 대상 {{ fmt(pickedTargets)
            }}<template v-if="plan"> · {{ words.item }} {{ fmt(plan.items) }}</template>
          </span>
          <span class="tabular-nums">→ 평가 {{ fmt(pickedByRow.length) }}번</span>
          <span class="min-w-0 truncate text-meta text-muted-foreground">{{ order }}</span>
        </div>

        <div v-if="plan" class="overflow-hidden rounded-[10px] border" role="radiogroup" aria-label="로드할 곳">
          <button
            v-for="row in plan.devices"
            :key="row.key"
            type="button"
            role="radio"
            :aria-checked="device === row.key"
            :disabled="row.fit === 'no'"
            class="grid w-full grid-cols-[22px_minmax(0,1fr)_76px_minmax(0,9.5rem)_64px] @max-[40rem]:grid-cols-[22px_minmax(0,1fr)_76px_64px] items-center gap-x-2 border-b px-3 py-1.5 text-left last:border-b-0 disabled:opacity-50"
            :class="device === row.key ? 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]' : 'hover:bg-muted/60'"
            :data-device="row.key"
            @click="device = row.key"
          >
            <span
              class="grid size-[15px] place-items-center rounded-full"
              :class="device === row.key ? 'bg-primary' : 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]'"
            >
              <span v-if="device === row.key" class="size-[5px] rounded-full bg-card" />
            </span>
            <span class="min-w-0 truncate"
              ><b class="font-semibold">{{ row.key }}</b> · {{ row.name || row.label }}</span
            >
            <span>
              <span
                class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold whitespace-nowrap"
                :class="FIT_WORDS[row.fit]?.tone"
              >
                {{ FIT_WORDS[row.fit]?.name ?? row.fit }}
              </span>
            </span>
            <span class="truncate text-meta text-muted-foreground tabular-nums @max-[40rem]:hidden">
              필요 {{ fileSize(row.need_bytes)
              }}<template v-if="row.free_bytes !== null"> · 여유 {{ fileSize(row.free_bytes) }}</template>
            </span>
            <span class="text-right tabular-nums">{{ minutesText(row.seconds) }}</span>
          </button>
        </div>
        <div v-else-if="!planError" class="text-meta text-muted-foreground">로드할 곳 어림 중</div>

        <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span v-if="plan?.blocked" class="text-ui text-danger-ink">{{ plan.blocked }}</span>
          <span v-else-if="planError" class="text-ui text-danger-ink">{{ planError }}</span>
          <span class="ml-auto flex items-center gap-2">
            <Button variant="outline" size="sm" data-eval-cancel @click="clearPicks">취소</Button>
            <Button size="sm" :disabled="!canStart" data-eval-start @click="start">
              <LoaderCircle v-if="starting" class="animate-spin" /><Play v-else />평가 · 칸
              {{ fmt(pickedCells.length) }}
            </Button>
          </span>
        </div>
      </section>
    </template>

    <OutColumnsDialog
      v-if="board?.can_add_out"
      v-model:open="columnsOpen"
      :api="api"
      :dataset-id="datasetId"
      :item-name="words.item"
      @changed="applyBoard"
    />
  </div>

  <Teleport defer to="#dataset-side">
    <ScorePanel
      v-if="opened"
      :key="opened.scoreId"
      :api="api"
      :score-id="opened.scoreId"
      :group="opened.group"
      :words="words"
      @close="opened = null"
      @remeasure="remeasure"
    />
  </Teleport>
</template>
