<!--
  계보 화면의 깃 그래프 표: 줄마다 판 하나(또는 접힌 판들 · 출발 모델), 새것이 위.
    칸      이어짐(줄기와 점) · 판 · 한 일 · F1 · 부모 대비 · 학습 · 파일
    줄기    가중치를 이어받은 사슬. 고른 판까지의 길은 보라, 고른 판의 자손은 옅은 보라, 나머지는 회색(줄기마다 색을 칠하지 않는다)
    점      출발 모델 네모 · 판 동그라미(파일을 지웠거나 끝나지 못한 판은 빈 점선) · 접힌 판들 알약
  줄을 누르면 pick, 접힌 줄을 누르면 expand도 함께 알린다.
  놓인 칸이 51.25rem보다 좁으면(자세히가 열린 좁은 창) 학습 · 파일 칸을 뺀다.
-->
<script setup lang="ts">
import { useElementSize } from '@vueuse/core'
import { computed, ref } from 'vue'

import { fileSize } from '@/system/format'
import { remPx } from '@/system/layout/rem'
import {
  deltaOf,
  deltaText,
  howText,
  isActive,
  type LineageRow,
  rowName,
} from '@/system/models/lineage'
import { scoreText } from '@/system/models/words'

const props = defineProps<{
  rows: LineageRow[]
  lanes: Map<string, number>
  laneCount: number
  byKey: Map<string, LineageRow>
  picked: string | null
  path: Set<string>
  down: Set<string>
}>()

const emit = defineEmits<{
  pick: [key: string]
  expand: [key: string]
}>()

// 줄 높이 · 줄기 사이 · 줄기 칸 여백(px)
const ROW = 34
const LANE = 16
const PAD = 14

// 굽는 선이 부모 줄 위 얼마에서 휘는지(줄 높이에 대한 몫)
const BEND = 0.7

// 줄기 칸의 가장 작은 폭(px): 머리 '이어짐'이 한 줄에 들게
const GRAPH_MIN_WIDTH = 64

// 이보다 좁은 칸이면 학습 · 파일 칸을 뺀다(데이터 탭 표와 같은 경계)
const NARROW_REM = 51.25

const section = ref<HTMLElement | null>(null)
const { width } = useElementSize(section)
const isNarrow = computed(() => width.value > 0 && width.value < NARROW_REM * remPx())

const graphWidth = computed(() => Math.max(GRAPH_MIN_WIDTH, PAD * 2 + LANE * (props.laneCount - 1)))
const columns = computed(() =>
  isNarrow.value
    ? `${graphWidth.value}px minmax(0,1.5fr) minmax(0,1fr) 52px 64px`
    : `${graphWidth.value}px minmax(0,1.25fr) minmax(0,1.35fr) 52px 64px 88px 64px`,
)
const indexOf = computed(() => new Map(props.rows.map((row, index) => [row.key, index])))

const x = (key: string): number => PAD + (props.lanes.get(key) ?? 0) * LANE
const y = (key: string): number => (indexOf.value.get(key) ?? 0) * ROW + ROW / 2

const edges = computed(() =>
  props.rows.flatMap((row) => {
    if (row.parent === null || !indexOf.value.has(row.parent)) return []
    const cx = x(row.key)
    const cy = y(row.key)
    const px = x(row.parent)
    const py = y(row.parent)
    const onPath = props.path.has(row.key) && props.path.has(row.parent)
    const isDown = props.down.has(row.key)
    const tone = onPath ? 'path' : isDown ? 'down' : 'plain'
    const bend = py - ROW * BEND
    const d = cx === px ? `M ${cx} ${cy} L ${px} ${py}` : `M ${cx} ${cy} L ${cx} ${bend} C ${cx} ${py - 4}, ${px} ${bend + 4}, ${px} ${py}`
    return [{ key: row.key, d, tone }]
  }),
)

function isHollow(row: LineageRow): boolean {
  const version = row.version
  if (!version) return false
  return version.status === 'failed' || version.status === 'stopped' || (version.status === 'done' && !version.has_files)
}

function whenText(row: LineageRow): string {
  if (row.kind === 'root') return ''
  const stamp = new Date(row.time)
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `${pad(stamp.getMonth() + 1)}-${pad(stamp.getDate())} ${pad(stamp.getHours())}:${pad(stamp.getMinutes())}`
}

function filesText(row: LineageRow): string {
  if (row.kind === 'root') return ''
  const versions = row.version ? [row.version] : row.members
  const bytes = versions.reduce((sum, version) => sum + version.size_bytes, 0)
  return bytes > 0 ? fileSize(bytes) : '지움'
}

function scoreOf(row: LineageRow): number | null {
  if (row.version) return row.version.score
  const scores = row.members.map((member) => member.score).filter((score): score is number => score !== null)
  return scores.length ? Math.max(...scores) : null
}

function pick(row: LineageRow): void {
  if (row.kind === 'group') emit('expand', row.key)
  emit('pick', row.key)
}
</script>

<template>
  <section ref="section" class="card overflow-clip" data-lineage-graph>
    <div
      class="sticky top-[52px] z-10 grid items-center gap-x-3 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] pr-[18px] text-meta font-semibold text-muted-foreground"
      :style="{ gridTemplateColumns: columns, height: '32px' }"
    >
      <span class="pl-3.5 whitespace-nowrap">이어짐</span><span class="whitespace-nowrap">판 · 새것부터</span><span>한 일</span>
      <span class="text-right">F1</span><span class="text-right whitespace-nowrap">부모 대비</span>
      <template v-if="!isNarrow"><span class="text-right">학습</span><span class="text-right">파일</span></template>
    </div>
    <div class="relative">
      <svg
        :width="graphWidth"
        :height="rows.length * ROW"
        class="pointer-events-none absolute top-0 left-0 overflow-visible"
        aria-hidden="true"
      >
        <path
          v-for="edge in edges"
          :key="edge.key"
          :d="edge.d"
          fill="none"
          :class="edge.tone === 'plain' ? 'stroke-border-strong' : 'stroke-primary'"
          :stroke-width="edge.tone === 'path' ? 2.25 : 1.5"
          :opacity="edge.tone === 'down' ? 0.55 : 1"
        />
        <g v-for="row in rows" :key="row.key">
          <circle v-if="row.key === picked" :cx="x(row.key)" :cy="y(row.key)" r="9.5" fill="none" class="stroke-primary" stroke-width="2" opacity="0.35" />
          <rect
            v-if="row.kind === 'root'"
            :x="x(row.key) - 6" :y="y(row.key) - 6" width="12" height="12" rx="3"
            class="fill-card" :class="path.has(row.key) ? 'stroke-primary' : 'stroke-muted-foreground'" stroke-width="2"
          />
          <rect
            v-else-if="row.kind === 'group'"
            :x="x(row.key) - 8" :y="y(row.key) - 5" width="16" height="10" rx="5"
            class="fill-card" :class="down.has(row.key) ? 'stroke-primary' : 'stroke-muted-foreground'" stroke-width="2"
          />
          <circle
            v-else
            :cx="x(row.key)" :cy="y(row.key)" r="4.5" stroke-width="2"
            :stroke-dasharray="isHollow(row) ? '2 2' : undefined"
            :class="[
              path.has(row.key) || down.has(row.key) ? 'stroke-primary' : 'stroke-muted-foreground',
              isHollow(row) || (down.has(row.key) && !path.has(row.key)) ? 'fill-card' : path.has(row.key) ? 'fill-primary' : 'fill-muted-foreground',
            ]"
          />
        </g>
      </svg>
      <button
        v-for="row in rows"
        :key="row.key"
        type="button"
        class="grid w-full items-center gap-x-3 border-b pr-[18px] text-left text-ui transition-colors last:border-b-0 hover:bg-muted/50"
        :class="row.key === picked ? 'bg-accent/70' : ''"
        :style="{ gridTemplateColumns: columns, height: `${ROW}px` }"
        :data-lineage-row="row.key"
        @click="pick(row)"
      >
        <span />
        <span class="flex min-w-0 items-center gap-1.5">
          <span
            class="min-w-[5.5rem] truncate"
            :class="[
              row.kind === 'root' ? 'font-mono text-[12px] font-semibold' : path.has(row.key) || row.key === picked ? 'font-semibold' : 'font-[550]',
              isHollow(row) ? 'text-muted-foreground' : '',
            ]"
          >{{ rowName(row) }}</span>
          <span v-if="row.version?.is_used" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground">쓰는 중</span>
          <span v-else-if="row.version?.is_best" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground">가장 좋은</span>
          <span v-if="row.version && isActive(row.version)" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground">학습 중</span>
        </span>
        <span class="truncate text-meta text-muted-foreground">{{ howText(row, byKey) }}</span>
        <span class="text-right">
          <b v-if="scoreOf(row) !== null" class="font-semibold tabular-nums" :class="{ 'text-accent-foreground': path.has(row.key) }">{{ scoreText(scoreOf(row)) }}</b>
        </span>
        <span class="text-right">
          <span
            v-if="deltaOf(row, byKey) !== null"
            class="text-meta font-semibold tabular-nums"
            :class="(deltaOf(row, byKey) ?? 0) >= 0 ? 'text-success-ink' : 'text-warning-ink'"
          >{{ deltaText(deltaOf(row, byKey) ?? 0) }}</span>
        </span>
        <template v-if="!isNarrow">
          <span class="text-right text-meta tabular-nums text-muted-foreground">{{ whenText(row) }}</span>
          <span class="text-right text-meta tabular-nums text-muted-foreground">{{ filesText(row) }}</span>
        </template>
      </button>
    </div>
  </section>
</template>
