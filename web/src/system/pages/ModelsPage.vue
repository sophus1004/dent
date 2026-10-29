<!--
  모델 (#/models): 이 PC의 모델을 한 곳에서 본다 — 학습한 모델(데이터셋마다 한 줄) · 내장 모델 · 받은 토크나이저.
    결론    모델 n · 모두 n GB · 여유 n GB · 정리할 수 있음 n GB [정리]
    올라감  메모리에 올린 판마다 한 줄(이름 · 베이스 모델 · 장치 · 단계 · [써 보기] [내리기]). 올린 판이 없으면 없다. 목록 줄에도 '올라감'.
    거르기  어디에 쓰나(전체 · 학습한 모델이 있는 모듈) · 찾기. 내장 모델은 모든 모듈이 쓰므로 늘 보인다.
    목록    출처 묶음(DENT에서 학습 · 내장 · 허깅페이스 토크나이저), 한 줄 = 이름 + 기본 하나(쓰는 판 · 점수) · 쓸 곳 · 크기 · 마지막
    곁 패널 줄을 누르면 ModelPanel(판 버튼 · 이름: 값 · 파일 · 할 일 · 지우기). 연 줄은 주소 뒤 ?model=에 둔다. Esc로 닫는다.
            패널에서 바꾸거나 지우면 목록을 다시 읽고, 줄이 없어졌으면(마지막 판 기록 · 토크나이저를 지움) 패널을 닫는다.
-->
<script setup lang="ts">
import { Box, Cpu, Download, GraduationCap, Package, Plus, Search, Sparkles } from '@lucide/vue'
import { useEventListener } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { getCatalog } from '@/system/api'
import { fileSize, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import TopBar from '@/system/layout/TopBar.vue'
import { useModules } from '@/system/module'
import LoadBar from '@/system/models/LoadBar.vue'
import { loadedItems, startLoadedPolling } from '@/system/models/loaded'
import ModelPanel from '@/system/models/ModelPanel.vue'
import { builtinState, entryLine, sizeText } from '@/system/models/words'
import type { ModelCatalogRead, ModelEntryRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'
import { Skeleton } from '@/system/ui/skeleton'

// 출처 묶음: 차례대로 위에서 아래로
const SECTIONS = [
  { source: 'trained', title: 'DENT에서 학습', icon: GraduationCap },
  { source: 'builtin', title: '내장', icon: Package },
  { source: 'tokenizer', title: '허깅페이스 · 토크나이저', icon: Download },
] as const

// 줄 칸: 이름 + 기본 하나 · 쓸 곳 · 크기 · 마지막(상태)
const ROW_GRID = 'grid grid-cols-[minmax(0,1fr)_96px_80px_96px] items-center gap-x-4'

const ALL = 'all'

const route = useRoute()
const router = useRouter()
const modules = useModules()

const catalog = ref<ModelCatalogRead | null>(null)
const error = ref<string | null>(null)
const filter = ref<string>(ALL)
const query = ref('')
let controller: AbortController | null = null

const entries = computed(() => catalog.value?.entries ?? [])
const moduleName = (id: string | null): string => modules.find((module) => module.id === id)?.name ?? id ?? ''

// 거르기: 전체 + 학습한 모델이 있는 모듈
const filterOptions = computed<SegmentedOption<string>[]>(() => {
  const ids = [...new Set(entries.value.filter((entry) => entry.module !== null).map((entry) => entry.module as string))]
  return [{ value: ALL, label: '전체' }, ...ids.map((id) => ({ value: id, label: moduleName(id) }))]
})

function visible(entry: ModelEntryRead): boolean {
  const text = query.value.trim().toLowerCase()
  if (text && !entry.name.toLowerCase().includes(text)) return false
  if (filter.value === ALL) return true
  // 내장 모델(임베딩 · 판정 모델)은 모든 모듈이 쓴다. 토크나이저는 '전체'에서만.
  if (entry.source === 'builtin') return true
  return entry.module === filter.value
}

const sections = computed(() =>
  SECTIONS.map((section) => ({
    ...section,
    rows: entries.value.filter((entry) => entry.source === section.source && visible(entry)),
  })).filter((section) => section.rows.length > 0),
)

// 올린 판이 있는 데이터셋(목록 줄의 '올라감')
const loadedDatasets = computed(() => new Set(loadedItems.value.map((item) => item.dataset_id)))
onMounted(startLoadedPolling)

const selectedKey = computed(() => (typeof route.query.model === 'string' ? route.query.model : null))
const selected = computed(() => entries.value.find((entry) => entry.key === selectedKey.value) ?? null)

function select(entry: ModelEntryRead | null): void {
  void router.replace({ query: { ...route.query, model: entry?.key ?? undefined } })
}

function useText(entry: ModelEntryRead): string {
  if (entry.source === 'trained') return moduleName(entry.module)
  if (entry.source === 'builtin') return '모든 모듈'
  return '길이 세기'
}

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    catalog.value = await getCatalog(controller.signal)
    error.value = null
    const isGone = selectedKey.value !== null && !catalog.value.entries.some((entry) => entry.key === selectedKey.value)
    if (isGone) select(null)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

onMounted(load)
onBeforeUnmount(() => controller?.abort())
useEventListener(window, 'keydown', (event: KeyboardEvent) => {
  if (event.key === 'Escape' && selected.value) select(null)
})
</script>

<template>
  <TopBar :crumbs="[{ label: '모델', icon: Box }]">
    <span class="text-meta text-muted-foreground">storage/models</span>
  </TopBar>

  <div class="flex flex-1 items-start">
    <div class="min-w-0 flex-1 space-y-3 px-6 py-5 xl:px-8">
      <!-- 결론 -->
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2" data-models-summary>
        <span class="flex items-baseline gap-2">
          <b class="text-title font-semibold">모델 {{ catalog ? fmt(catalog.entries.length) : '' }}</b>
          <span v-if="catalog" class="text-ui text-muted-foreground">{{ fileSize(catalog.total_bytes) }} · 여유 {{ fileSize(catalog.free_bytes) }}</span>
        </span>
        <span v-if="catalog" class="ml-auto flex items-center gap-2">
          <template v-if="catalog.cleanable_bytes > 0">
            <span class="text-ui text-muted-foreground">정리할 수 있음</span>
            <b class="text-ui font-semibold">{{ fileSize(catalog.cleanable_bytes) }}</b>
          </template>
          <span v-else class="text-ui text-muted-foreground">정리할 것 없음</span>
          <Button variant="outline" size="sm" as-child>
            <RouterLink to="/models/cleanup" data-action="models-cleanup"><Sparkles />정리</RouterLink>
          </Button>
        </span>
      </div>

      <!-- 올라감 -->
      <section v-if="loadedItems.length" class="card overflow-hidden" aria-label="올라감" data-models-loaded>
        <div class="flex h-9 items-center gap-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground">
          <Cpu class="size-3.5" />올라감<span class="font-normal">{{ loadedItems.length }}</span>
        </div>
        <div
          v-for="item in loadedItems"
          :key="item.model_id"
          class="grid grid-cols-[minmax(0,1fr)_minmax(0,auto)] items-center gap-x-4 border-b px-[18px] py-2 last:border-b-0"
          :data-loaded="`${item.dataset_id}:${item.number}`"
        >
          <span class="grid min-w-0">
            <span class="truncate text-ui font-semibold">{{ item.dataset_name }} #{{ item.number }}</span>
            <span class="truncate text-meta text-muted-foreground">{{ item.base_model.split('/').pop() }} · {{ moduleName(item.module) }} · {{ item.device }}</span>
          </span>
          <LoadBar compact :dataset-id="item.dataset_id" :number="item.number" :module="item.module" has-files done />
        </div>
      </section>

      <!-- 거르기 -->
      <div class="flex flex-wrap items-center gap-2">
        <Segmented v-model="filter" :options="filterOptions" label="어디에 쓰나" />
        <span class="ml-auto flex items-center gap-2">
          <span class="relative">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input v-model="query" placeholder="찾기" class="w-48 pl-8" aria-label="모델 찾기" />
          </span>
          <!-- 기능 미구현: 사용자와 함께 구현 -->
          <Button variant="outline" data-todo="model-add"><Plus />더하기</Button>
        </span>
      </div>

      <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!catalog" class="space-y-3"><Skeleton class="h-28 w-full" /><Skeleton class="h-20 w-full" /></div>
      <div v-else-if="sections.length === 0" class="card p-6 text-center text-ui text-muted-foreground">없음</div>

      <!-- 목록 -->
      <section v-for="section in sections" :key="section.source" class="card overflow-hidden" :data-models-section="section.source">
        <div class="flex h-9 items-center gap-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground">
          <component :is="section.icon" class="size-3.5" />{{ section.title }}<span class="font-normal">{{ section.rows.length }}</span>
        </div>
        <button
          v-for="entry in section.rows"
          :key="entry.key"
          type="button"
          class="w-full border-b px-[18px] py-2.5 text-left transition-colors last:border-b-0 hover:bg-muted/60"
          :class="[ROW_GRID, entry.key === selectedKey ? 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]' : '']"
          :data-model="entry.key"
          @click="select(entry.key === selectedKey ? null : entry)"
        >
          <span class="grid min-w-0">
            <span class="truncate text-ui font-semibold" :class="{ 'font-mono text-[12.5px]': entry.source !== 'trained' }">{{ entry.name }}</span>
            <span class="flex min-w-0 items-center gap-1.5">
              <span class="truncate text-meta text-muted-foreground">{{ entryLine(entry) }}</span>
              <span
                v-if="entry.dataset_id !== null && loadedDatasets.has(entry.dataset_id)"
                class="inline-flex h-[18px] shrink-0 items-center gap-1 rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground"
                data-row-loaded
              ><span class="size-1.5 rounded-full bg-success" />올라감</span>
            </span>
          </span>
          <span class="truncate text-meta text-muted-foreground">{{ useText(entry) }}</span>
          <span class="text-right text-meta tabular-nums text-muted-foreground">{{ sizeText(entry) }}</span>
          <span class="text-right text-meta">
            <span v-if="entry.running" class="font-semibold text-accent-foreground">{{ entry.source === 'trained' ? '학습 중' : '실행 중' }}</span>
            <span v-else-if="entry.source === 'builtin'" :class="entry.state === 'missing' ? 'text-subtle-foreground' : 'text-success-ink'">{{ builtinState(entry) }}</span>
            <span v-else class="text-muted-foreground">{{ relativeTime(entry.last_at) }}</span>
          </span>
        </button>
      </section>
    </div>

    <ModelPanel v-if="selected" :key="selected.key" :entry="selected" @close="select(null)" @changed="load" />
  </div>
</template>
