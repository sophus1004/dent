<!--
  모델 그래프 (#/models/graph?tree=…&pick=…): 베이스 모델(나무) 하나에서 가중치를 이어받은 버전들을 깃 그래프처럼 넓게 본다.
  깃에서 저장소를 고르듯 나무를 하나 골라 본다(모든 나무를 한꺼번에 보지 않는다). 곁 패널의 [그래프 보기]로 들어온다.
  같은 데이터로 학습한 버전들의 순위(리더보드)는 데이터셋 화면이 보인다(분류: 모델 모드의 버전 탭).
    틀      열려 있는 동안 사이드바는 아이콘 줄로 접힌다(넓게 쓰는 화면, layout/rail.ts의 useWideScreen)
    위      [← 모델] 그래프 · [베이스 모델 ▾](저장소 고르기처럼: 나무마다 버전 · 데이터셋 · 이어 학습) · 버전 n · 이어 학습 n · 데이터셋 n
    거르기  데이터셋 · 찾기 · [초점](고른 버전의 조상 · 자손만) · [접기](처음부터 학습한 끝 버전을 데이터셋마다 한 줄로) · [견주기]
    본문    깃 그래프 표(GraphTable) + 오른쪽 자세히(GraphDetail, 고른 줄이 있을 때) + 알림 줄
  보는 나무는 ?tree=, 없으면 고른 버전의 나무, 그것도 없으면 버전이 가장 많은 나무. 고른 줄은 ?pick=(v:<버전 번호> · r:<베이스 모델>).
  접힌 줄을 누르면 펼치고 그 가운데 가장 새 버전을 고른다. Esc는 고르기를 푼다.
  GET /api/v1/models/graph. 버전 기록 지우기는 이 화면의 자세히에만 있다.
-->
<script setup lang="ts">
import { ArrowLeft, Box, Check, ChevronDown, Crosshair, FoldVertical, GitCompareArrows, GitFork, Search } from '@lucide/vue'
import { useEventListener } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { getGraph } from '@/system/api'
import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import TopBar from '@/system/layout/TopBar.vue'
import { useWideScreen } from '@/system/layout/rail'
import {
  ancestorsOf,
  assignLanes,
  buildRows,
  descendantsOf,
  rowMap,
  treeSummaries,
  versionKey,
  visibleRows,
} from '@/system/models/graph'
import GraphDetail from '@/system/models/GraphDetail.vue'
import GraphTable from '@/system/models/GraphTable.vue'
import type { GraphRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuTrigger } from '@/system/ui/dropdown-menu'
import { Input } from '@/system/ui/input'
import { NativeSelect } from '@/system/ui/native-select'
import { Skeleton } from '@/system/ui/skeleton'

useWideScreen()

const route = useRoute()
const router = useRouter()

const data = ref<GraphRead | null>(null)
const error = ref<string | null>(null)
const datasetId = ref<string | null>(null)
const query = ref('')
const focusing = ref(false)
const folding = ref(true)
const expanded = ref<Set<string>>(new Set())
let controller: AbortController | null = null

const picked = computed(() => (typeof route.query.pick === 'string' ? route.query.pick : null))

const rows = computed(() => (data.value ? buildRows(data.value, picked.value, expanded.value, folding.value) : []))
const byKey = computed(() => rowMap(rows.value))
// 주소의 고른 줄. 보는 나무에 든 것만 고른 줄로 친다(다른 나무의 버전이면 고르지 않은 것으로).
const pickCandidate = computed(() => (picked.value ? byKey.value.get(picked.value) ?? null : null))
// 나무마다 수(버전이 많은 나무부터) · 보는 나무: ?tree= → 고른 버전의 나무 → 버전이 가장 많은 나무
const trees = computed(() => (data.value ? treeSummaries(data.value) : []))
const tree = computed(() => {
  const asked = typeof route.query.tree === 'string' ? route.query.tree : null
  if (asked && trees.value.some((item) => item.name === asked)) return asked
  return pickCandidate.value?.root ?? trees.value[0]?.name ?? null
})
const pickedRow = computed(() => (pickCandidate.value?.root === tree.value ? pickCandidate.value : null))
const treeInfo = computed(() => trees.value.find((item) => item.name === tree.value) ?? null)

const shown = computed(() =>
  visibleRows(rows.value, {
    root: tree.value,
    datasetId: datasetId.value === null ? null : Number(datasetId.value),
    query: query.value,
    focus: focusing.value && pickedRow.value ? pickedRow.value.key : null,
  }),
)
const layout = computed(() => assignLanes(shown.value))
const path = computed(() => new Set(pickedRow.value ? ancestorsOf(pickedRow.value.key, byKey.value) : []))
const down = computed(() => (pickedRow.value ? descendantsOf(pickedRow.value.key, rows.value) : new Set<string>()))

function treeText(item: { versions: number; continued: number; datasets: number }): string {
  return [`버전 ${fmt(item.versions)}`, `이어 학습 ${fmt(item.continued)}`, `데이터셋 ${fmt(item.datasets)}`].join(' · ')
}

// 이 나무의 데이터셋(거르기)
const datasets = computed(() => {
  const seen = new Map<number, string>()
  for (const row of rows.value) {
    if (row.root !== tree.value) continue
    for (const version of row.version ? [row.version] : row.members) seen.set(version.dataset_id, version.dataset_name)
  }
  return [...seen].sort((a, b) => a[1].localeCompare(b[1]))
})

const backLink = computed(() => {
  const version = pickedRow.value?.version
  return version ? { path: '/models', query: { model: `trained:${version.dataset_id}` } } : { path: '/models' }
})

function pick(key: string | null): void {
  void router.replace({ query: { ...route.query, tree: tree.value ?? undefined, pick: key ?? undefined } })
  if (key === null) focusing.value = false
}

// 나무를 바꾸면 고르기 · 거르기를 비우고 그 나무의 베이스 모델에서 본다
function chooseTree(name: string): void {
  datasetId.value = null
  query.value = ''
  focusing.value = false
  void router.replace({ query: { tree: name, pick: undefined } })
}

// 접힌 줄을 누르면 펼치고 그 가운데 가장 새 버전을 고른다(접힌 줄 열쇠는 펼치면 없어진다).
function expand(key: string): void {
  const group = byKey.value.get(key)
  expanded.value = new Set([...expanded.value, key])
  const latest = group?.members.reduce((a, b) => (Date.parse(a.finished_at ?? a.created_at) >= Date.parse(b.finished_at ?? b.created_at) ? a : b))
  pick(latest ? versionKey(latest.id) : null)
}

function onPick(key: string): void {
  if (byKey.value.get(key)?.kind === 'group') return
  pick(key === picked.value ? null : key)
}

function toggleFolding(): void {
  folding.value = !folding.value
  expanded.value = new Set()
}

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    data.value = await getGraph(controller.signal)
    error.value = null
    // 지운 버전을 고르고 있었으면 고르기를 푼다
    if (picked.value && !rows.value.some((row) => row.key === picked.value)) pick(null)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

onMounted(load)
onBeforeUnmount(() => controller?.abort())
useEventListener(window, 'keydown', (event: KeyboardEvent) => {
  if (event.key === 'Escape' && picked.value) pick(null)
})
</script>

<template>
  <TopBar :crumbs="[{ label: '모델', icon: Box, to: '/models' }, { label: '그래프' }]">
    <span class="text-meta text-muted-foreground">선 = 가중치를 이어받음 · 합쳐지는 선 없음</span>
  </TopBar>

  <div class="flex flex-1 items-start">
    <div class="min-w-0 flex-1 space-y-3 px-6 py-5">
      <h1 class="work-title">모델 그래프</h1>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2" data-graph-summary>
        <Button variant="quiet" size="sm" as-child>
          <RouterLink :to="backLink"><ArrowLeft />모델</RouterLink>
        </Button>
        <b class="text-title font-semibold">그래프</b>
        <DropdownMenu v-if="tree">
          <DropdownMenuTrigger as-child>
            <Button variant="outline" class="max-w-full" data-action="graph-tree" aria-label="베이스 모델 고르기">
              <span class="text-muted-foreground">베이스</span>
              <b class="truncate font-mono text-[12.5px] font-semibold">{{ tree }}</b>
              <ChevronDown class="text-muted-foreground" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" class="max-h-80 min-w-72 overflow-y-auto">
            <DropdownMenuLabel>베이스 모델</DropdownMenuLabel>
            <DropdownMenuItem v-for="item in trees" :key="item.name" class="h-auto items-start py-1.5" :data-tree="item.name" @select="chooseTree(item.name)">
              <Check class="mt-0.5 size-3.5 shrink-0" :class="item.name === tree ? 'text-primary' : 'invisible'" />
              <span class="grid min-w-0 gap-0.5">
                <span class="flex items-center gap-1.5">
                  <b class="truncate font-mono text-[12.5px] font-semibold">{{ item.name }}</b>
                  <span v-if="item.source === 'default'" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground">기본</span>
                </span>
                <span class="text-meta text-muted-foreground">{{ treeText(item) }}</span>
              </span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <span v-if="treeInfo" class="text-ui text-muted-foreground">{{ treeText(treeInfo) }}</span>
      </div>

      <div class="flex flex-wrap items-center gap-2" data-graph-filters>
        <NativeSelect v-model="datasetId" class="w-48" aria-label="데이터셋">
          <option :value="null">데이터셋 전체</option>
          <option v-for="[id, name] in datasets" :key="id" :value="String(id)">{{ name }}</option>
        </NativeSelect>
        <span class="ml-auto flex flex-wrap items-center gap-2">
          <span class="relative">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input v-model="query" placeholder="버전 · 데이터셋 찾기" class="w-52 pl-8" aria-label="버전 찾기" />
          </span>
          <Button
            variant="outline"
            :class="{ 'border-primary bg-accent text-accent-foreground hover:bg-accent': focusing }"
            :disabled="!pickedRow"
            :aria-pressed="focusing"
            data-action="graph-focus"
            @click="focusing = !focusing"
          >
            <Crosshair />초점
          </Button>
          <Button
            variant="outline"
            :class="{ 'border-primary bg-accent text-accent-foreground hover:bg-accent': folding }"
            :aria-pressed="folding"
            data-action="graph-fold"
            @click="toggleFolding"
          >
            <FoldVertical />접기
          </Button>
          <!-- 기능 미구현: 사용자와 함께 구현 -->
          <Button variant="outline" data-todo="graph-compare"><GitCompareArrows />견주기</Button>
        </span>
      </div>

      <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!data" class="space-y-2"><Skeleton class="h-10 w-full" /><Skeleton class="h-64 w-full" /></div>
      <div v-else-if="data.versions.length === 0" class="card flex items-center gap-2.5 px-[18px] py-5 text-ui" data-graph-empty>
        <GitFork class="size-5 text-muted-foreground" /><b class="font-semibold">학습한 버전 없음</b>
      </div>
      <template v-else>
        <div v-if="shown.length === 0" class="card p-6 text-center text-ui text-muted-foreground">맞는 버전 없음</div>
        <GraphTable
          v-else
          :rows="shown"
          :lanes="layout.lanes"
          :lane-count="layout.count"
          :by-key="byKey"
          :picked="pickedRow?.key ?? null"
          :path="path"
          :down="down"
          @pick="onPick"
          @expand="expand"
        />
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-meta text-muted-foreground" data-graph-legend>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><rect x="1.5" y="1.5" width="9" height="9" rx="2" class="fill-card stroke-muted-foreground" stroke-width="1.5" /></svg>베이스 모델</span>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" class="fill-muted-foreground" /></svg>버전</span>
          <span class="inline-flex items-center gap-1.5"><svg width="12" height="12"><circle cx="6" cy="6" r="4" class="fill-card stroke-muted-foreground" stroke-width="1.5" stroke-dasharray="2 2" /></svg>파일 지운 · 끝나지 못한 버전</span>
          <span class="inline-flex items-center gap-1.5"><svg width="16" height="12"><rect x="1" y="2" width="14" height="8" rx="4" class="fill-card stroke-muted-foreground" stroke-width="1.5" /></svg>처음부터 여러 번(접힘)</span>
          <span class="inline-flex items-center gap-1.5"><svg width="18" height="12"><line x1="1" y1="6" x2="17" y2="6" class="stroke-primary" stroke-width="2.5" /></svg>고른 버전까지</span>
          <span class="inline-flex items-center gap-1.5"><svg width="18" height="12"><line x1="1" y1="6" x2="17" y2="6" class="stroke-primary" stroke-width="1.5" opacity="0.55" /></svg>고른 버전의 자손</span>
        </div>
      </template>
    </div>

    <GraphDetail
      v-if="pickedRow && data && pickedRow.kind !== 'group'"
      :key="pickedRow.key"
      :row="pickedRow"
      :rows="rows"
      :by-key="byKey"
      :roots="data.roots"
      :busy="pickedRow.version !== null && data.busy_dataset_ids.includes(pickedRow.version.dataset_id)"
      @close="pick(null)"
      @changed="load"
      @pick="pick"
    />
  </div>
</template>
