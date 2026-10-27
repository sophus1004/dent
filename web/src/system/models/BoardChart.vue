<!--
  리더보드의 그림 한 장: [점수 × 시간 | 에폭마다]. 같은 데이터로 학습한 판들.
    점수 × 시간  가로 = 다시 학습하는 시간(이어 학습은 부모까지 더함), 세로 = 주 지표(분류는 F1).
                 점 모양 = 베이스 모델(색을 더 쓰지 않는다) · 빈 점 = 1위보다 나쁨(1위와 견줘 우연이 아님) · 보라 = 쓰는 판 · 고른 판 ·
                 보라 점선 = 더 빠르면서 더 좋은 판이 없는 판들(앞선 판, 그 밖은 흐리게) · 가는 선 = 이어 학습(부모 점 → 자식 점) ·
                 실패한 판은 가로축의 빨간 눈금
    에폭마다     첫 폴드의 에폭마다 검증 손실. 선 모양 = 베이스 모델 · 동그라미 = 멈춘 에폭(검증 손실이 가장 낮음) ·
                 보이는 선 [위 5 | 고른 판 | 모두] · 선 이름은 오른쪽 끝에 세로로 벌려 놓고 점선으로 잇는다(색 대신).
                 이어 학습한 판은 부모가 멈춘 에폭에서 이어 그린다.
  점에 올리면 판 · 값 · 시간, 에폭 그림에 올리면 그 에폭의 손실들. 점이나 선을 누르면 pick.
-->
<script setup lang="ts">
import { useElementSize } from '@vueuse/core'
import { computed, ref } from 'vue'

import { boardColumns, type DataGroup, defaultSort, shortBase, totalSeconds, valueOf } from '@/system/models/board'
import { scoreText, secondsText } from '@/system/models/words'
import type { GraphVersionRead } from '@/system/types'
import { Segmented } from '@/system/ui/segmented'

const props = defineProps<{
  group: DataGroup
  byId: Map<number, GraphVersionRead>
  // 판마다 1위와 비슷한지(useAgreement). 판정이 없는 판은 빈 점으로 그리지 않는다
  verdicts: Map<number, boolean> | null
  picked: number | null
}>()

const emit = defineEmits<{
  pick: [id: number]
}>()

const VIEW_OPTIONS = [
  { value: 'score', label: '점수 × 시간' },
  { value: 'epoch', label: '에폭마다' },
]
const LINE_OPTIONS = [
  { value: 'top', label: '위 5' },
  { value: 'picked', label: '고른 판' },
  { value: 'all', label: '모두' },
]

// 그림 틀(px). 폭은 놓인 칸을 재서 1:1로 그린다(글자가 늘어나지 않게)
const MIN_WIDTH = 520
const HEIGHT = 260
const LEFT = 52
const RIGHT = 24
const TOP = 16
const BOTTOM = 36
// 에폭 그림의 선 이름 자리
const LABEL_SPACE = 120
// 선 이름끼리 세로로 띄우는 거리
const LABEL_GAP = 14
// '위 5'의 선 수
const TOP_LINES = 5
// 점 반지름(지름 10px: 눈에 띄는 가장 작은 점)과 고른 점 고리
const DOT = 5
const RING = 11
// 점 이름 한 글자의 어림 폭 · 높이(겹침 피하기)
const CHAR_WIDTH = 6.6
const LABEL_HEIGHT = 12
// 베이스 모델마다 점 모양 · 선 모양(넷이 넘으면 되풀이, 범례에 함께 적는다)
const SHAPES = ['circle', 'square', 'diamond', 'triangle'] as const
const DASHES = ['', '6 3', '2 3', '8 3 2 3']

type Shape = (typeof SHAPES)[number]

const box = ref<HTMLElement | null>(null)
const { width: boxWidth } = useElementSize(box)
const chartWidth = computed(() => Math.max(MIN_WIDTH, Math.round(boxWidth.value) || MIN_WIDTH))

const view = ref('score')
const lines = ref('top')
const hover = ref<{ x: number; y: number; title: string; rows: string[] } | null>(null)
const crossEpoch = ref<number | null>(null)

const column = computed(() => defaultSort(boardColumns(props.group.versions)).column)
const bases = computed(() => [...new Set(props.group.versions.map((version) => version.base_model))].sort())
const usedId = computed(() => props.group.versions.find((version) => version.is_used)?.id ?? null)

function shapeOf(version: GraphVersionRead): Shape {
  return SHAPES[bases.value.indexOf(version.base_model) % SHAPES.length] as Shape
}

function dashOf(name: string): string {
  return DASHES[bases.value.indexOf(name) % DASHES.length] ?? ''
}

function isMarked(version: GraphVersionRead): boolean {
  return version.id === props.picked || version.id === usedId.value
}

/** 보기 좋은 눈금: 1 · 2 · 2.5 · 5 × 10^k 간격으로 count개 안팎. */
function niceTicks(min: number, max: number, count: number): number[] {
  const span = max - min || Math.abs(max) || 1
  const raw = span / count
  const power = 10 ** Math.floor(Math.log10(raw))
  const step = ([1, 2, 2.5, 5, 10].find((factor) => factor * power >= raw) ?? 10) * power
  const ticks: number[] = []
  for (let value = Math.ceil(min / step) * step; value <= max + step * 1e-9; value += step) ticks.push(Number(value.toFixed(10)))
  return ticks
}

function markPath(shape: Shape, cx: number, cy: number, size: number): string {
  if (shape === 'square') return `M ${cx - size} ${cy - size} H ${cx + size} V ${cy + size} H ${cx - size} Z`
  if (shape === 'diamond') return `M ${cx} ${cy - size - 1} L ${cx + size + 1} ${cy} L ${cx} ${cy + size + 1} L ${cx - size - 1} ${cy} Z`
  if (shape === 'triangle') return `M ${cx} ${cy - size - 1} L ${cx + size + 1} ${cy + size} L ${cx - size - 1} ${cy + size} Z`
  return `M ${cx - size} ${cy} a ${size} ${size} 0 1 0 ${size * 2} 0 a ${size} ${size} 0 1 0 ${-size * 2} 0`
}

// ---------- 점수 × 시간 ----------

const scored = computed(() =>
  props.group.versions.flatMap((version) => {
    const value = valueOf(version, column.value)
    const seconds = totalSeconds(version, props.byId)
    return version.status === 'done' && value !== null && seconds !== null ? [{ version, value, seconds }] : []
  }),
)
const failed = computed(() => props.group.versions.filter((version) => version.status === 'failed'))

const scatter = computed(() => {
  const items = scored.value
  const maxMinutes = Math.max(...items.map((item) => item.seconds / 60), ...failed.value.map((version) => (version.seconds ?? 0) / 60), 1)
  const xTicks = niceTicks(0, maxMinutes * 1.04, 6)
  const xMax = Math.max(xTicks[xTicks.length - 1] ?? 1, maxMinutes)
  const values = items.map((item) => item.value)
  const low = Math.min(...values)
  const high = Math.max(...values)
  const pad = Math.max((high - low) * 0.12, 0.004)
  const yTicks = niceTicks(low - pad, high + pad, 5)
  const yMin = Math.min(yTicks[0] ?? low - pad, low - pad)
  const yMax = Math.max(yTicks[yTicks.length - 1] ?? high + pad, high + pad)
  const x = (seconds: number): number => LEFT + (seconds / 60 / xMax) * (chartWidth.value - LEFT - RIGHT)
  const y = (value: number): number => HEIGHT - BOTTOM - ((value - yMin) / (yMax - yMin || 1)) * (HEIGHT - TOP - BOTTOM)

  // 앞선 판: 시간 순으로 지금까지보다 점수가 높은 판
  const front: typeof items = []
  let best = Number.NEGATIVE_INFINITY
  for (const item of [...items].sort((a, b) => a.seconds - b.seconds || b.value - a.value)) {
    if (item.value > best) {
      front.push(item)
      best = item.value
    }
  }
  const frontIds = new Set(front.map((item) => item.version.id))
  const points = items.map((item) => ({
    ...item,
    cx: x(item.seconds),
    cy: y(item.value),
    hollow: props.verdicts?.get(item.version.number) === false,
    dim: !frontIds.has(item.version.id) && !isMarked(item.version),
  }))

  // 점 이름: 오른쪽 → 왼쪽 → 위 → 아래 가운데 다른 점 · 이름과 겹치지 않는 자리, 없으면 이름 없이(올리면 보인다)
  const boxes = points.map((point) => ({ x0: point.cx - DOT, x1: point.cx + DOT, y0: point.cy - DOT, y1: point.cy + DOT }))
  const labels: { id: number; x: number; y: number; anchor: string; text: string; marked: boolean; dim: boolean }[] = []
  for (const point of [...points].sort((a, b) => Number(isMarked(b.version)) - Number(isMarked(a.version)) || b.value - a.value)) {
    const text = `#${point.version.number}`
    const width = text.length * CHAR_WIDTH
    const spots = [
      { x: point.cx + DOT + 4, y: point.cy + 4, anchor: 'start', x0: point.cx + DOT + 4 },
      { x: point.cx - DOT - 4, y: point.cy + 4, anchor: 'end', x0: point.cx - DOT - 4 - width },
      { x: point.cx, y: point.cy - DOT - 5, anchor: 'middle', x0: point.cx - width / 2 },
      { x: point.cx, y: point.cy + DOT + LABEL_HEIGHT + 1, anchor: 'middle', x0: point.cx - width / 2 },
    ]
    const spot = spots.find((candidate) => {
      const box = { x0: candidate.x0, x1: candidate.x0 + width, y0: candidate.y - LABEL_HEIGHT + 2, y1: candidate.y + 2 }
      const inside = box.x0 >= LEFT && box.x1 <= chartWidth.value - 4 && box.y0 >= 0
      return inside && boxes.every((other) => box.x1 < other.x0 || box.x0 > other.x1 || box.y1 < other.y0 || box.y0 > other.y1)
    })
    if (!spot) continue
    boxes.push({ x0: spot.x0, x1: spot.x0 + width, y0: spot.y - LABEL_HEIGHT + 2, y1: spot.y + 2 })
    labels.push({ id: point.version.id, x: spot.x, y: spot.y, anchor: spot.anchor, text, marked: isMarked(point.version), dim: point.dim })
  }

  const byVersion = new Map(points.map((point) => [point.version.id, point]))
  const links = points.flatMap((point) => {
    const parent = point.version.parent_id !== null ? byVersion.get(point.version.parent_id) : undefined
    return parent ? [{ id: point.version.id, x1: parent.cx, y1: parent.cy, x2: point.cx, y2: point.cy }] : []
  })
  return {
    points,
    labels,
    links,
    frontPath: front.length > 1 ? `M ${front.map((item) => `${x(item.seconds)} ${y(item.value)}`).join(' L ')}` : '',
    fails: failed.value.map((version) => ({ id: version.id, number: version.number, x: x(version.seconds ?? 0) })),
    xTicks: xTicks.map((tick) => ({ value: tick, x: (LEFT + (tick / xMax) * (chartWidth.value - LEFT - RIGHT)) })),
    yTicks: yTicks.filter((tick) => tick >= yMin && tick <= yMax).map((tick) => ({ value: tick, y: y(tick) })),
    decimals: Math.max(2, -Math.floor(Math.log10((yTicks[1] ?? 1) - (yTicks[0] ?? 0)))),
  }
})

function hoverPoint(point: { version: GraphVersionRead; value: number; seconds: number; cx: number; cy: number }): void {
  const version = point.version
  hover.value = {
    x: point.cx,
    y: point.cy,
    title: `${shortBase(version.base_model)} #${version.number}`,
    rows: [`${column.value} ${scoreText(point.value)}`, `시간 ${secondsText(point.seconds)}${version.parent_id !== null ? ' · 누적' : ''}`],
  }
}

// ---------- 에폭마다 ----------

const withCurves = computed(() => props.group.versions.filter((version) => (version.curve?.valid.length ?? 0) > 0))
const shownCurves = computed(() => {
  if (lines.value === 'all') return withCurves.value
  if (lines.value === 'picked') return withCurves.value.filter(isMarked)
  return [...withCurves.value]
    .filter((version) => version.status === 'done')
    .sort((a, b) => (valueOf(b, column.value) ?? 0) - (valueOf(a, column.value) ?? 0) || a.number - b.number)
    .slice(0, TOP_LINES)
})

function offsetOf(version: GraphVersionRead): number {
  const parent = version.parent_id !== null ? props.byId.get(version.parent_id) : undefined
  if (!parent?.curve) return 0
  return parent.curve.best_epoch ?? parent.curve.valid.length
}

const epochs = computed(() => {
  const series = shownCurves.value.map((version) => {
    const offset = offsetOf(version)
    const valid = version.curve?.valid ?? []
    return { version, offset, values: valid.map((loss, index) => ({ epoch: offset + index + 1, loss })) }
  })
  const maxEpoch = Math.max(2, ...series.flatMap((item) => item.values.map((value) => value.epoch)))
  const maxLoss = Math.max(0.1, ...series.flatMap((item) => item.values.map((value) => value.loss)))
  const yTicks = niceTicks(0, maxLoss, 5)
  const yMax = Math.max(yTicks[yTicks.length - 1] ?? maxLoss, maxLoss)
  const right = chartWidth.value - LABEL_SPACE
  const x = (epoch: number): number => LEFT + ((epoch - 1) / (maxEpoch - 1)) * (right - LEFT)
  const y = (loss: number): number => HEIGHT - BOTTOM - (loss / yMax) * (HEIGHT - TOP - BOTTOM)
  const drawn = series.map((item) => {
    const marked = isMarked(item.version)
    const parentValues = item.offset > 0 ? props.byId.get(item.version.parent_id ?? -1)?.curve?.valid : undefined
    const join = parentValues ? { x: x(item.offset), y: y(parentValues[item.offset - 1] ?? 0) } : null
    const points = [...(join ? [join] : []), ...item.values.map((value) => ({ x: x(value.epoch), y: y(value.loss) }))]
    const best = item.version.curve?.best_epoch
    const stop = best ? item.values[best - 1] : undefined
    const last = points[points.length - 1] ?? { x: LEFT, y: HEIGHT - BOTTOM }
    return {
      version: item.version,
      values: item.values,
      path: `M ${points.map((point) => `${point.x.toFixed(1)} ${point.y.toFixed(1)}`).join(' L ')}`,
      join,
      stop: stop ? { x: x(stop.epoch), y: y(stop.loss) } : null,
      end: last,
      marked,
      picked: item.version.id === props.picked,
    }
  })
  // 선 이름: 끝점이 아래인 것부터 놓고, 위로 LABEL_GAP씩 띄운다
  const labelY = new Map<number, number>()
  let previous: number | null = null
  for (const line of [...drawn].sort((a, b) => b.end.y - a.end.y)) {
    const place: number = previous === null ? Math.min(line.end.y, HEIGHT - BOTTOM - 2) : Math.min(line.end.y, previous - LABEL_GAP)
    labelY.set(line.version.id, Math.max(place, TOP + 4))
    previous = place
  }
  const xTicks = niceTicks(1, maxEpoch, Math.min(8, maxEpoch - 1)).filter((tick) => Number.isInteger(tick) && tick >= 1)
  return {
    lines: drawn.map((line) => ({ ...line, labelY: labelY.get(line.version.id) ?? line.end.y })),
    xTicks: xTicks.map((tick) => ({ value: tick, x: x(tick) })),
    yTicks: yTicks.map((tick) => ({ value: tick, y: y(tick) })),
    right,
    x,
    maxEpoch,
  }
})

function onEpochMove(event: MouseEvent): void {
  const svg = event.currentTarget as SVGSVGElement
  const rect = svg.getBoundingClientRect()
  const px = ((event.clientX - rect.left) / rect.width) * chartWidth.value
  const chart = epochs.value
  if (px < LEFT - 8 || px > chart.right + 8) {
    leaveEpoch()
    return
  }
  const epoch = Math.min(chart.maxEpoch, Math.max(1, Math.round(1 + ((px - LEFT) / (chart.right - LEFT)) * (chart.maxEpoch - 1))))
  crossEpoch.value = epoch
  const rows = chart.lines
    .flatMap((line) => {
      const value = line.values.find((item) => item.epoch === epoch)
      return value ? [{ text: `#${line.version.number} ${value.loss.toFixed(3)}`, loss: value.loss }] : []
    })
    .sort((a, b) => a.loss - b.loss)
    .map((row) => row.text)
  hover.value = rows.length ? { x: chart.x(epoch), y: TOP + 8, title: `에폭 ${epoch} · 검증 손실`, rows } : null
}

function leaveEpoch(): void {
  crossEpoch.value = null
  hover.value = null
}

function lineLabel(version: GraphVersionRead): string {
  const parent = version.parent_id !== null ? props.byId.get(version.parent_id) : undefined
  const stop = version.curve?.best_epoch
  if (parent) return `#${version.number} · #${parent.number}에서${stop ? ` +${stop}` : ''}`
  return `#${version.number}${stop ? ` · 멈춤 ${stop}` : ''}`
}

function setView(value: string): void {
  view.value = value
  leaveEpoch()
}
</script>

<template>
  <section class="card px-4 pt-3 pb-2" data-board-chart>
    <div class="mb-1 flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <Segmented :model-value="view" :options="VIEW_OPTIONS" label="그림" @update:model-value="setView" />
      <span class="flex flex-wrap items-center gap-x-3 gap-y-1 text-meta text-muted-foreground" data-chart-legend>
        <template v-if="view === 'score'">
          <span v-for="name in bases" :key="name" class="inline-flex items-center gap-1.5">
            <svg width="12" height="12" aria-hidden="true"><path :d="markPath(SHAPES[bases.indexOf(name) % SHAPES.length] as Shape, 6, 6, 4)" class="fill-muted-foreground" /></svg>{{ shortBase(name) }}
          </span>
          <span v-if="verdicts" class="inline-flex items-center gap-1.5">
            <svg width="12" height="12" aria-hidden="true"><path :d="markPath('circle', 6, 6, 4)" class="fill-card stroke-muted-foreground" stroke-width="1.75" /></svg>빔 = 1위보다 나쁨
          </span>
          <span class="inline-flex items-center gap-1.5">
            <svg width="18" height="10" aria-hidden="true"><line x1="1" y1="5" x2="17" y2="5" class="stroke-primary" stroke-width="2" stroke-dasharray="4 3" /></svg>앞선 판
          </span>
          <span v-if="scatter.links.length" class="inline-flex items-center gap-1.5">
            <svg width="18" height="10" aria-hidden="true"><line x1="1" y1="5" x2="17" y2="5" class="stroke-muted-foreground" stroke-width="1.5" /></svg>이어 학습
          </span>
        </template>
        <template v-else>
          <span v-for="name in bases" :key="name" class="inline-flex items-center gap-1.5">
            <svg width="20" height="10" aria-hidden="true"><line x1="1" y1="5" x2="19" y2="5" class="stroke-muted-foreground" stroke-width="2" :stroke-dasharray="dashOf(name) || undefined" /></svg>{{ shortBase(name) }}
          </span>
          <span class="inline-flex items-center gap-1">
            <svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="3.5" class="fill-card stroke-muted-foreground" stroke-width="1.75" /></svg>멈춤
          </span>
          <span>첫 폴드</span>
        </template>
      </span>
      <span v-if="view === 'epoch'" class="ml-auto flex items-center gap-2 text-meta text-muted-foreground">
        보이는 선<Segmented v-model="lines" :options="LINE_OPTIONS" label="보이는 선" />
      </span>
    </div>

    <div ref="box" class="relative">
      <!-- 점수 × 시간 -->
      <svg v-if="view === 'score'" :viewBox="`0 0 ${chartWidth} ${HEIGHT}`" class="block w-full" role="img" aria-label="점수와 시간" data-chart="score" @mouseleave="hover = null">
        <g v-for="tick in scatter.xTicks" :key="`x${tick.value}`">
          <line :x1="tick.x" :y1="TOP" :x2="tick.x" :y2="HEIGHT - BOTTOM" class="stroke-border" />
          <text :x="tick.x" :y="HEIGHT - BOTTOM + 17" text-anchor="middle" class="fill-muted-foreground text-[11px]">{{ tick.value }}분</text>
        </g>
        <g v-for="tick in scatter.yTicks" :key="`y${tick.value}`">
          <line :x1="LEFT" :y1="tick.y" :x2="chartWidth - RIGHT" :y2="tick.y" class="stroke-border" />
          <text :x="LEFT - 8" :y="tick.y + 4" text-anchor="end" class="fill-muted-foreground text-[11px] tabular-nums">{{ tick.value.toFixed(scatter.decimals) }}</text>
        </g>
        <text :x="LEFT" :y="TOP - 4" class="fill-muted-foreground text-[11px]">{{ column }}</text>
        <text :x="chartWidth - RIGHT" :y="HEIGHT - 4" text-anchor="end" class="fill-muted-foreground text-[11px]">시간 · 이어 학습은 누적</text>
        <path v-if="scatter.frontPath" :d="scatter.frontPath" fill="none" class="stroke-primary" stroke-width="1.75" stroke-dasharray="5 4" opacity="0.75" />
        <line
          v-for="link in scatter.links"
          :key="`l${link.id}`"
          :x1="link.x1" :y1="link.y1" :x2="link.x2" :y2="link.y2"
          class="stroke-muted-foreground" stroke-width="1.5" opacity="0.7"
        />
        <g v-for="fail in scatter.fails" :key="`f${fail.id}`">
          <line :x1="fail.x" :y1="HEIGHT - BOTTOM - 6" :x2="fail.x" :y2="HEIGHT - BOTTOM" stroke="var(--danger)" stroke-width="2" />
          <text :x="fail.x + 5" :y="HEIGHT - BOTTOM - 4" fill="var(--danger-ink)" class="text-[10.5px]">#{{ fail.number }} 실패</text>
        </g>
        <g
          v-for="point in scatter.points"
          :key="point.version.id"
          class="cursor-pointer"
          :opacity="point.dim ? 0.45 : 1"
          :data-chart-point="point.version.number"
          @mouseenter="hoverPoint(point)"
          @mouseleave="hover = null"
          @click="emit('pick', point.version.id)"
        >
          <circle :cx="point.cx" :cy="point.cy" :r="RING + 2" fill="transparent" />
          <circle v-if="point.version.id === picked" :cx="point.cx" :cy="point.cy" :r="RING" fill="none" class="stroke-primary" stroke-width="2" opacity="0.35" />
          <path
            :d="markPath(shapeOf(point.version), point.cx, point.cy, DOT)"
            stroke-width="1.75"
            :class="[
              isMarked(point.version) ? 'stroke-primary' : 'stroke-muted-foreground',
              point.hollow ? 'fill-card' : isMarked(point.version) ? 'fill-primary' : 'fill-muted-foreground',
            ]"
          />
        </g>
        <text
          v-for="label in scatter.labels"
          :key="`t${label.id}`"
          :x="label.x" :y="label.y" :text-anchor="label.anchor"
          class="pointer-events-none text-[11.5px] font-semibold"
          :class="label.marked ? 'fill-accent-foreground' : 'fill-foreground'"
          :opacity="label.dim ? 0.5 : 1"
        >{{ label.text }}</text>
      </svg>

      <!-- 에폭마다 -->
      <template v-else>
        <div v-if="epochs.lines.length === 0" class="py-10 text-center text-ui text-muted-foreground">에폭마다 손실을 남긴 판 없음</div>
        <svg
          v-else
          :viewBox="`0 0 ${chartWidth} ${HEIGHT}`"
          class="block w-full"
          role="img"
          aria-label="에폭마다 검증 손실"
          data-chart="epoch"
          @mousemove="onEpochMove"
          @mouseleave="leaveEpoch"
        >
          <g v-for="tick in epochs.xTicks" :key="`x${tick.value}`">
            <line :x1="tick.x" :y1="TOP" :x2="tick.x" :y2="HEIGHT - BOTTOM" class="stroke-border" />
            <text :x="tick.x" :y="HEIGHT - BOTTOM + 17" text-anchor="middle" class="fill-muted-foreground text-[11px] tabular-nums">{{ tick.value }}</text>
          </g>
          <g v-for="tick in epochs.yTicks" :key="`y${tick.value}`">
            <line :x1="LEFT" :y1="tick.y" :x2="epochs.right" :y2="tick.y" class="stroke-border" />
            <text :x="LEFT - 8" :y="tick.y + 4" text-anchor="end" class="fill-muted-foreground text-[11px] tabular-nums">{{ tick.value }}</text>
          </g>
          <text :x="LEFT" :y="TOP - 4" class="fill-muted-foreground text-[11px]">검증 손실</text>
          <text :x="epochs.right" :y="HEIGHT - 4" text-anchor="end" class="fill-muted-foreground text-[11px]">에폭</text>
          <line
            v-if="crossEpoch !== null"
            :x1="epochs.x(crossEpoch)" :y1="TOP" :x2="epochs.x(crossEpoch)" :y2="HEIGHT - BOTTOM"
            class="stroke-border-strong" stroke-width="1"
          />
          <g
            v-for="line in [...epochs.lines].sort((a, b) => Number(a.marked) - Number(b.marked))"
            :key="line.version.id"
            class="cursor-pointer"
            :data-chart-line="line.version.number"
            @click="emit('pick', line.version.id)"
          >
            <path :d="line.path" fill="none" stroke="transparent" stroke-width="10" />
            <path
              :d="line.path"
              fill="none"
              :class="line.marked ? 'stroke-primary' : 'stroke-muted-foreground'"
              :stroke-width="line.picked ? 2.5 : line.marked ? 1.75 : 1.5"
              :opacity="line.picked ? 1 : line.marked ? 0.6 : 0.65"
              :stroke-dasharray="dashOf(line.version.base_model) || undefined"
            />
            <circle v-if="line.join" :cx="line.join.x" :cy="line.join.y" r="2.75" :class="line.marked ? 'fill-primary' : 'fill-muted-foreground'" />
            <circle
              v-if="line.stop"
              :cx="line.stop.x" :cy="line.stop.y" r="3.5"
              class="fill-card" :class="line.marked ? 'stroke-primary' : 'stroke-muted-foreground'" stroke-width="1.75"
            />
            <path
              :d="`M ${(line.end.x + 3).toFixed(1)} ${line.end.y.toFixed(1)} L ${epochs.right + 6} ${line.labelY.toFixed(1)}`"
              fill="none" :class="line.marked ? 'stroke-primary' : 'stroke-muted-foreground'" stroke-width="1" stroke-dasharray="1.5 2.5" opacity="0.7"
            />
            <text
              :x="epochs.right + 10" :y="line.labelY + 4"
              class="text-[11px] font-semibold"
              :class="line.marked ? 'fill-accent-foreground' : 'fill-foreground'"
            >{{ lineLabel(line.version) }}</text>
          </g>
        </svg>
      </template>

      <div
        v-if="hover"
        class="pointer-events-none absolute z-10 min-w-28 rounded-md border bg-card px-2.5 py-1.5 text-meta shadow-(--shadow-pop)"
        :style="{
          left: `${(hover.x / chartWidth) * 100}%`,
          top: `${(hover.y / HEIGHT) * 100}%`,
          transform: hover.x / chartWidth > 0.6 ? 'translate(calc(-100% - 12px), 8px)' : 'translate(12px, 8px)',
        }"
        data-chart-tooltip
      >
        <b class="block font-semibold text-foreground">{{ hover.title }}</b>
        <span v-for="row in hover.rows" :key="row" class="block tabular-nums text-muted-foreground">{{ row }}</span>
      </div>
    </div>
  </section>
</template>
