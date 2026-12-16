<!--
  코퍼스 탭의 그림: 고른 원문 · 질의 둘레만 세 열로 그린다(원문 → 조각 → 같은 글).
    원문     원문 하나가 그 조각 줄들을 감싸는 칸. 누르면 그 원문을 고른다(pickOrigin).
    조각     코퍼스 문서 한 줄(원문 안 차례 · 본문 앞부분). 누르면 문서 패널(openDocument). 그리지 않은 조각은 '외 n' 줄.
    같은 글  본문 하나에 한 칸. 본문이 같은 조각들은 같은 칸으로 모인다(점선). 칸은 그 본문의 첫 조각 줄에 둔다.
  질의 그림은 판정한 정답 조각을 칠하고(보라), 판정 없이 정답과 같은 글인 조각은 점선 테두리로 보인다.
  원문 그림은 고른 원문을 칠하고, 같은 글이 다른 문서에도 있는 조각과 그 잇기를 보라로 보인다.
  그림 크기는 고른 것에 묶인다(서버가 원문 · 조각 · 같은 글 문서 수를 자른다). 폭은 놓인 칸을 재서 맞춘다.
-->
<script setup lang="ts">
import { useElementSize } from '@vueuse/core'
import { computed, useTemplateRef } from 'vue'

import { fmt } from '@/system/format'

import type { GraphBodyRead, GraphChunkRead, GraphOriginRead, OriginGraphRead } from '@/modules/retrieval/types'

const props = defineProps<{
  graph: OriginGraphRead
  // origin: 원문을 고른 그림 · query: 질의를 고른 그림
  mode: 'origin' | 'query'
  // 문서 패널에 연 문서 (그 조각 칸에 고리를 두른다)
  activeDocument?: number | null
}>()

const emit = defineEmits<{
  pickOrigin: [origin: number]
  openDocument: [documentId: number]
}>()

// 줄 한 칸의 높이 · 줄 사이 · 원문 사이 · 열 이름 줄 (px)
const ROW_HEIGHT = 30
const ROW_PITCH = 36
const BLOCK_GAP = 14
const HEAD_HEIGHT = 26
// 열 사이(잇는 선이 지나는 자리)의 폭: 놓인 칸 폭의 몫 · 가장 좁게 · 가장 넓게
const GAP_SHARE = 0.06
const GAP_MIN = 28
const GAP_MAX = 72
// 세 열의 몫 (원문 · 조각, 나머지가 같은 글)
const ORIGIN_SHARE = 0.3
const CHUNK_SHARE = 0.44
// 원문 칸에 두 줄(이름 · 정한 방법)을 쓰는 가장 낮은 높이
const TWO_LINE_HEIGHT = 44
// 폭을 아직 재지 못했을 때 쓰는 폭
const FALLBACK_WIDTH = 720

interface Row {
  top: number
  chunk: GraphChunkRead | null
  // 그리지 않은 조각 수 ('외 n' 줄)
  hidden: number
}

interface Block {
  origin: GraphOriginRead
  top: number
  height: number
  rows: Row[]
  tone: 'selected' | 'hit' | 'same' | 'plain'
}

const root = useTemplateRef<HTMLElement>('root')
const { width } = useElementSize(root)

const bodies = computed(() => new Map<number, GraphBodyRead>(props.graph.bodies.map((body) => [body.id, body])))

function isShared(chunk: GraphChunkRead): boolean {
  return (bodies.value.get(chunk.body)?.documents ?? 1) > 1
}

// 잇는 선과 조각 칸을 보라로 보일지: 질의 그림은 정답 · 같은 글 조각, 원문 그림은 같은 글이 다른 문서에도 있는 조각
function isMarked(chunk: GraphChunkRead): boolean {
  return props.mode === 'query' ? chunk.mark !== null : isShared(chunk)
}

const layout = computed(() => {
  const byOrigin = new Map<number, GraphChunkRead[]>()
  for (const chunk of props.graph.chunks) {
    const list = byOrigin.get(chunk.origin) ?? []
    list.push(chunk)
    byOrigin.set(chunk.origin, list)
  }
  const blocks: Block[] = []
  const bodyTop = new Map<number, number>()
  let y = HEAD_HEIGHT
  for (const origin of props.graph.origins) {
    const top = y
    const rows: Row[] = []
    for (const chunk of byOrigin.get(origin.id) ?? []) {
      rows.push({ top: y, chunk, hidden: 0 })
      if (!bodyTop.has(chunk.body)) bodyTop.set(chunk.body, y)
      y += ROW_PITCH
    }
    if (origin.hidden > 0 || rows.length === 0) {
      rows.push({ top: y, chunk: null, hidden: origin.hidden || origin.parts })
      y += ROW_PITCH
    }
    const chunks = byOrigin.get(origin.id) ?? []
    let tone: Block['tone'] = 'plain'
    if (origin.selected) tone = 'selected'
    else if (props.mode === 'query' && chunks.some((chunk) => chunk.mark === 'positive')) tone = 'hit'
    else if (props.mode === 'query' && chunks.some((chunk) => chunk.mark === 'same')) tone = 'same'
    blocks.push({ origin, top, height: y - top - (ROW_PITCH - ROW_HEIGHT), rows, tone })
    y += BLOCK_GAP
  }
  return { blocks, bodyTop, height: Math.max(y - BLOCK_GAP, HEAD_HEIGHT + ROW_HEIGHT) }
})

const columns = computed(() => {
  const total = width.value > 0 ? width.value : FALLBACK_WIDTH
  const gap = Math.min(GAP_MAX, Math.max(GAP_MIN, total * GAP_SHARE))
  const inner = Math.max(total - gap * 2, 0)
  const originWidth = inner * ORIGIN_SHARE
  const chunkWidth = inner * CHUNK_SHARE
  const chunkX = originWidth + gap
  const bodyX = chunkX + chunkWidth + gap
  return { total, originWidth, chunkX, chunkWidth, bodyX, bodyWidth: total - bodyX }
})

interface Line {
  key: string
  d: string
  marked: boolean
  dashed: boolean
}

function curve(x1: number, y1: number, x2: number, y2: number): string {
  const middle = (x1 + x2) / 2
  return `M${x1} ${y1} C${middle} ${y1}, ${middle} ${y2}, ${x2} ${y2}`
}

const lines = computed<Line[]>(() => {
  const { originWidth, chunkX, chunkWidth, bodyX } = columns.value
  const half = ROW_HEIGHT / 2
  const result: Line[] = []
  for (const block of layout.value.blocks) {
    const originY = block.top + block.height / 2
    for (const row of block.rows) {
      const rowY = row.top + half
      const chunk = row.chunk
      const marked = chunk !== null && isMarked(chunk)
      result.push({
        key: `o${block.origin.id}-${row.top}`,
        d: curve(originWidth, originY, chunkX, rowY),
        marked,
        dashed: chunk === null,
      })
      if (!chunk) continue
      const bodyY = (layout.value.bodyTop.get(chunk.body) ?? row.top) + half
      result.push({
        key: `b${chunk.document.id}`,
        d: curve(chunkX + chunkWidth, rowY, bodyX, bodyY),
        marked,
        dashed: bodyY !== rowY,
      })
    }
  }
  // 보라 선을 회색 선 위에 그린다.
  return result.sort((a, b) => Number(a.marked) - Number(b.marked))
})

const bodyNodes = computed(() =>
  props.graph.bodies
    .filter((body) => layout.value.bodyTop.has(body.id))
    .map((body) => ({ body, top: layout.value.bodyTop.get(body.id) ?? 0 })),
)

const drawnChunks = computed(() => props.graph.chunks.length)

function originName(origin: GraphOriginRead): string {
  return origin.title || origin.snippet || `#${origin.id}`
}

function originBy(origin: GraphOriginRead): string {
  if (origin.origin_by === 'group') return `원문 칸 ${origin.group_key ?? ''}`
  return origin.origin_by === 'split' ? '나누기' : '문서 하나'
}

function chunkText(chunk: GraphChunkRead): string {
  return chunk.document.snippet || chunk.document.title || `#${chunk.document.id}`
}

const BLOCK_TONES: Record<Block['tone'], string> = {
  selected: 'border-primary bg-accent border-[1.5px]',
  hit: 'border-primary bg-accent border-[1.5px]',
  same: 'border-primary border-dashed border-[1.5px] bg-card',
  plain: 'border-border-strong bg-card',
}

function chunkTone(chunk: GraphChunkRead): string {
  if (props.mode === 'query') {
    if (chunk.mark === 'positive') return 'border-primary bg-primary text-primary-foreground'
    if (chunk.mark === 'same') return 'border-primary border-dashed border-[1.5px] bg-card'
    return 'border-border bg-card'
  }
  return isShared(chunk) ? 'border-primary bg-card' : 'border-border bg-card'
}

function bodyTone(body: GraphBodyRead): string {
  if (props.mode === 'query' && body.piece !== null) return 'border-primary bg-accent text-accent-foreground'
  return body.documents > 1
    ? 'border-primary bg-accent text-accent-foreground'
    : 'border-border bg-card text-muted-foreground'
}
</script>

<template>
  <div ref="root" class="relative w-full select-none" :style="{ height: `${layout.height}px` }" data-graph>
    <svg class="pointer-events-none absolute inset-0" :width="columns.total" :height="layout.height" aria-hidden="true">
      <path
        v-for="line in lines"
        :key="line.key"
        :d="line.d"
        fill="none"
        :stroke="line.marked ? 'var(--primary)' : 'var(--border-strong)'"
        :stroke-width="line.marked ? 1.6 : 1"
        :stroke-dasharray="line.dashed ? '4 3' : undefined"
        :opacity="line.marked ? 1 : 0.8"
      />
    </svg>

    <div
      class="absolute top-0 flex h-[18px] items-center text-meta font-semibold text-muted-foreground"
      :style="{ left: '0px' }"
    >
      원문 {{ fmt(graph.origins.length) }}
    </div>
    <div
      class="absolute top-0 flex h-[18px] items-center text-meta font-semibold text-muted-foreground"
      :style="{ left: `${columns.chunkX}px` }"
    >
      조각 {{ fmt(drawnChunks) }}
    </div>
    <div
      class="absolute top-0 flex h-[18px] items-center text-meta font-semibold text-muted-foreground"
      :style="{ left: `${columns.bodyX}px` }"
    >
      같은 글 {{ fmt(bodyNodes.length) }}
    </div>

    <template v-for="block in layout.blocks" :key="block.origin.id">
      <button
        type="button"
        class="absolute flex min-w-0 flex-col justify-center rounded-lg border px-3 text-left transition-colors"
        :class="[BLOCK_TONES[block.tone], block.origin.selected ? 'cursor-default' : 'hover:border-primary']"
        :style="{ top: `${block.top}px`, left: '0px', width: `${columns.originWidth}px`, height: `${block.height}px` }"
        :aria-label="`원문 #${block.origin.id} ${originName(block.origin)}`"
        :aria-current="block.origin.selected ? 'true' : undefined"
        :data-graph-origin="block.origin.id"
        @click="!block.origin.selected && emit('pickOrigin', block.origin.id)"
      >
        <template v-if="block.height >= TWO_LINE_HEIGHT">
          <span class="flex min-w-0 items-baseline gap-1.5">
            <span class="truncate text-ui font-semibold text-foreground">{{ originName(block.origin) }}</span>
            <span class="shrink-0 font-mono text-meta text-muted-foreground">#{{ block.origin.id }}</span>
          </span>
          <span class="mt-0.5 truncate text-meta text-muted-foreground">
            {{ originBy(block.origin) }} · 조각 {{ fmt(block.origin.parts) }}
          </span>
        </template>
        <!-- 한 줄이면 이름을 지키고 정한 방법이 먼저 줄어든다 -->
        <span v-else class="flex min-w-0 items-baseline gap-1.5">
          <span class="min-w-[3em] truncate text-ui font-semibold text-foreground">{{ originName(block.origin) }}</span>
          <span class="shrink-0 font-mono text-meta text-muted-foreground">#{{ block.origin.id }}</span>
          <span class="ml-auto min-w-0 shrink-[100] truncate pl-1 text-meta text-muted-foreground">{{
            originBy(block.origin)
          }}</span>
        </span>
      </button>

      <template v-for="row in block.rows" :key="`${block.origin.id}-${row.top}`">
        <button
          v-if="row.chunk"
          type="button"
          class="absolute flex min-w-0 items-center gap-2 rounded-md border px-2 text-left transition-[filter] hover:brightness-95"
          :class="[
            chunkTone(row.chunk),
            row.chunk.document.id === activeDocument ? 'ring-2 ring-ring ring-offset-1 ring-offset-card' : '',
          ]"
          :aria-current="row.chunk.document.id === activeDocument ? 'true' : undefined"
          :style="{
            top: `${row.top}px`,
            left: `${columns.chunkX}px`,
            width: `${columns.chunkWidth}px`,
            height: `${ROW_HEIGHT}px`,
          }"
          :aria-label="`문서 #${row.chunk.document.id} 열기`"
          :data-graph-chunk="row.chunk.document.id"
          :data-mark="row.chunk.mark ?? undefined"
          @click="emit('openDocument', row.chunk.document.id)"
        >
          <span class="w-5 shrink-0 text-center text-meta font-bold tabular-nums opacity-80">{{
            row.chunk.order + 1
          }}</span>
          <span class="min-w-0 flex-1 truncate text-ui">{{ chunkText(row.chunk) }}</span>
          <span v-if="mode === 'query' && row.chunk.piece !== null" class="shrink-0 text-meta font-semibold"
            >조각 {{ row.chunk.piece }}</span
          >
          <span v-else-if="mode === 'origin' && row.chunk.positives" class="shrink-0 text-meta text-muted-foreground">
            정답 {{ fmt(row.chunk.positives) }}
          </span>
        </button>
        <div
          v-else
          class="absolute flex items-center rounded-md border border-dashed border-border-strong px-2 text-meta text-muted-foreground"
          :style="{
            top: `${row.top}px`,
            left: `${columns.chunkX}px`,
            width: `${columns.chunkWidth}px`,
            height: `${ROW_HEIGHT}px`,
          }"
          data-graph-more
        >
          외 {{ fmt(row.hidden) }}
        </div>
      </template>
    </template>

    <button
      v-for="node in bodyNodes"
      :key="node.body.id"
      type="button"
      class="absolute flex min-w-0 items-center gap-1.5 rounded-md border px-2 text-left text-ui transition-[filter] hover:brightness-95"
      :class="bodyTone(node.body)"
      :style="{
        top: `${node.top}px`,
        left: `${columns.bodyX}px`,
        width: `${columns.bodyWidth}px`,
        height: `${ROW_HEIGHT}px`,
      }"
      :aria-label="`같은 글 #${node.body.id} 열기`"
      :data-graph-body="node.body.id"
      @click="emit('openDocument', node.body.id)"
    >
      <span class="shrink-0 font-mono text-meta">#{{ node.body.id }}</span>
      <span v-if="node.body.documents > 1" class="min-w-0 truncate text-meta font-semibold"
        >문서 {{ fmt(node.body.documents) }}</span
      >
      <span v-if="mode === 'query' && node.body.piece !== null" class="ml-auto shrink-0 text-meta font-semibold"
        >조각 {{ node.body.piece }}</span
      >
    </button>
  </div>
</template>
