<!--
  모델 (#/models): 이 PC의 학습 쪽 모델을 한 곳에서 본다 — 학습한 모델(모듈마다 묶음, 데이터셋마다 한 줄) · 학습 베이스 모델 · 받은 토크나이저.
    시스템 모델(임베딩 · 판정 모델)은 여기 두지 않는다: 받기 · 로드 · 지우기 모두 설정 › 시스템 모델에서 한다.
    결론    모델 n · 모두 n GB · 여유 n GB · 정리할 수 있음 n GB [정리]
    로드됨  메모리에 로드한 버전마다 한 줄(이름 · 베이스 모델 · 장치 · 단계 · [써 보기] [언로드]). 로드한 버전이 없으면 없다. 목록 줄에도 '로드됨'.
    찾기    이름으로 거른다. [선택]은 선택 모드로 바꾼다.
    선택    줄 · 묶음 머리 · [모두]로 고르고(학습 중 · 로드됨은 못 고름) 한꺼번에 지운다: 학습한 모델이 있으면 [체크포인트만] · [기록까지],
            없으면 [지우기](베이스 모델 · 토크나이저는 파일뿐). 확인 창을 거치고, 못 지운 줄은 고른 채 남긴다. [취소] · Esc로 끝낸다.
    목록    묶음(모듈마다 '<모듈> · 학습한 모델'(앱의 모듈 차례) · 베이스 모델 · 토크나이저), 한 줄 = 이름 + 기본 하나(가장 좋은 버전 · 점수) · 크기 · 마지막
    곁 패널 줄을 누르면 ModelPanel(버전 버튼 · 이름: 값 · 파일 · 할 일 · 지우기). 연 줄은 주소 뒤 ?model=에 둔다. Esc로 닫는다.
            패널에서 바꾸거나 지우면 목록을 다시 읽고, 줄이 없어졌으면(마지막 버전 기록 · 토크나이저를 지움) 패널을 닫는다.
-->
<script setup lang="ts">
import { Box, Cpu, Download, FileX, GraduationCap, Layers, ListChecks, Plus, Search, Sparkles, Trash2, X } from '@lucide/vue'
import { useEventListener } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { getCatalog } from '@/system/api'
import { fileSize, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import TopBar from '@/system/layout/TopBar.vue'
import { useModules } from '@/system/module'
import LoadBar from '@/system/models/LoadBar.vue'
import { type BulkMode, bulkDialog, removeEntries } from '@/system/models/bulkDelete'
import { loadedItems, startLoadedPolling } from '@/system/models/loaded'
import ModelDeleteDialog from '@/system/models/ModelDeleteDialog.vue'
import ModelPanel from '@/system/models/ModelPanel.vue'
import PickBox from '@/system/models/PickBox.vue'
import { entryLine, sizeText } from '@/system/models/words'
import { pushToast } from '@/system/toasts'
import type { ModelCatalogRead, ModelEntryRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'
import { Skeleton } from '@/system/ui/skeleton'

// 학습한 모델 밖의 묶음: 모듈 묶음들 아래에 차례대로
const OTHER_SECTIONS = [
  { source: 'base', title: '베이스 모델', icon: Layers },
  { source: 'tokenizer', title: '토크나이저', icon: Download },
] as const

// 줄 칸: 이름 + 기본 하나 · 크기 · 마지막(상태). 선택 모드면 앞에 고르기 상자 칸
const ROW_GRID = 'grid grid-cols-[minmax(0,1fr)_80px_96px] items-center gap-x-4'
const PICK_ROW_GRID = 'grid grid-cols-[15px_minmax(0,1fr)_80px_96px] items-center gap-x-4'

// 지우기 단추: 빨강 글자의 테두리 단추
const DELETE_BUTTON_CLASS = 'text-danger-ink hover:text-danger-ink'

// 지운 뒤 알림에 이름을 보일 수(넘으면 '외 n')
const NAMES_IN_TOAST = 3

const route = useRoute()
const router = useRouter()
const modules = useModules()

const catalog = ref<ModelCatalogRead | null>(null)
const error = ref<string | null>(null)
const query = ref('')
let controller: AbortController | null = null

const entries = computed(() => catalog.value?.entries ?? [])
const moduleName = (id: string | null): string => modules.find((module) => module.id === id)?.name ?? id ?? ''

function visible(entry: ModelEntryRead): boolean {
  const text = query.value.trim().toLowerCase()
  return !text || entry.name.toLowerCase().includes(text)
}

// 묶음: 학습한 모델은 모듈마다 하나(앱의 모듈 차례, 앱에 없는 모듈은 뒤에) → 베이스 모델 → 토크나이저. 줄이 없는 묶음은 뺀다.
const sections = computed(() => {
  const trained = entries.value.filter((entry) => entry.source === 'trained' && visible(entry))
  const order = modules.map((module) => module.id)
  const ids = [...new Set(trained.map((entry) => entry.module ?? ''))].sort((a, b) => {
    const rank = (id: string): number => (order.includes(id) ? order.indexOf(id) : order.length)
    return rank(a) - rank(b) || a.localeCompare(b)
  })
  const byModule = ids.map((id) => ({
    key: `module:${id}`,
    title: `${moduleName(id)} · 학습한 모델`,
    icon: GraduationCap,
    rows: trained.filter((entry) => (entry.module ?? '') === id),
  }))
  const others = OTHER_SECTIONS.map((section) => ({
    key: section.source,
    title: section.title,
    icon: section.icon,
    rows: entries.value.filter((entry) => entry.source === section.source && visible(entry)),
  }))
  return [...byModule, ...others].filter((section) => section.rows.length > 0)
})

// 로드한 버전이 있는 데이터셋(목록 줄의 '로드됨')
const loadedDatasets = computed(() => new Set(loadedItems.value.map((item) => item.dataset_id)))
onMounted(startLoadedPolling)

const selectedKey = computed(() => (typeof route.query.model === 'string' ? route.query.model : null))
const selected = computed(() => entries.value.find((entry) => entry.key === selectedKey.value) ?? null)

function select(entry: ModelEntryRead | null): void {
  void router.replace({ query: { ...route.query, model: entry?.key ?? undefined } })
}

// ---------- 선택 모드 ----------

const picking = ref(false)
const picked = ref<Set<string>>(new Set())
const bulkMode = ref<BulkMode>('files')
const bulkOpen = ref(false)

const anyTraining = computed(() => entries.value.some((entry) => entry.source === 'trained' && entry.running))

// 고를 수 없는 까닭(서버가 409로 막는 것과 같다). 없으면 null
function lockOf(entry: ModelEntryRead): string | null {
  if (entry.source === 'trained' && entry.running) return '학습 중'
  if (entry.source === 'trained' && entry.dataset_id !== null && loadedDatasets.value.has(entry.dataset_id)) return '로드됨'
  // 학습이 도는 동안은 베이스 모델 파일을 학습 프로세스가 읽는다
  if (entry.source === 'base' && anyTraining.value) return '학습 중'
  return null
}

// 고른 줄: 지금 목록에 있는 것만(그사이 사라진 줄은 빼고), 잠긴 줄도 뺀다
const pickedEntries = computed(() => entries.value.filter((entry) => picked.value.has(entry.key) && lockOf(entry) === null))
const pickedBytes = computed(() => pickedEntries.value.reduce((sum, entry) => sum + entry.size_bytes, 0))
const pickedHasTrained = computed(() => pickedEntries.value.some((entry) => entry.source === 'trained'))
const shownPickable = computed(() => sections.value.flatMap((section) => section.rows).filter((entry) => lockOf(entry) === null))
const bulk = computed(() => bulkDialog(pickedEntries.value, bulkMode.value))

function pickState(rows: ModelEntryRead[]): 'all' | 'some' | 'none' {
  const pickable = rows.filter((entry) => lockOf(entry) === null)
  const count = pickable.filter((entry) => picked.value.has(entry.key)).length
  if (count === 0) return 'none'
  return count === pickable.length ? 'all' : 'some'
}

function setPicked(rows: ModelEntryRead[], on: boolean): void {
  const next = new Set(picked.value)
  for (const entry of rows) {
    if (lockOf(entry) !== null) continue
    if (on) next.add(entry.key)
    else next.delete(entry.key)
  }
  picked.value = next
}

function toggleRows(rows: ModelEntryRead[]): void {
  setPicked(rows, pickState(rows) !== 'all')
}

function startPicking(): void {
  select(null)
  picked.value = new Set()
  picking.value = true
}

function stopPicking(): void {
  picking.value = false
  picked.value = new Set()
}

function askBulk(mode: BulkMode): void {
  bulkMode.value = mode
  bulkOpen.value = true
}

// 확인 창의 [지우기]: 차례로 지우고 알린다. 모두 막히면 창이 까닭을 보이고, 일부만 막히면 그 줄을 고른 채 남긴다.
async function removePicked(): Promise<void> {
  const result = await removeEntries(pickedEntries.value, bulkMode.value)
  const [first] = result.failures
  if (result.done === 0 && first) throw first.error
  const doneNames = pickedEntries.value.filter((entry) => !result.failures.some((failure) => failure.key === entry.key)).map((entry) => entry.name)
  const more = doneNames.length > NAMES_IN_TOAST ? ` 외 ${fmt(doneNames.length - NAMES_IN_TOAST)}` : ''
  pushToast({ tone: 'done', title: `지움 ${fmt(result.done)} · 비움 ${fileSize(result.freed)}`, detail: doneNames.slice(0, NAMES_IN_TOAST).join(' · ') + more, actions: [] })
  if (first) {
    const detail = result.failures.map((failure) => `${failure.name} · ${failure.reason}`).join(' / ')
    pushToast({ tone: 'fail', title: `못 지움 ${fmt(result.failures.length)}`, detail, actions: [] })
    picked.value = new Set(result.failures.map((failure) => failure.key))
  } else {
    stopPicking()
  }
  await load()
}

function clickRow(entry: ModelEntryRead): void {
  if (picking.value) {
    if (lockOf(entry) === null) toggleRows([entry])
    return
  }
  select(entry.key === selectedKey.value ? null : entry)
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
  if (event.key !== 'Escape' || bulkOpen.value) return
  if (picking.value) stopPicking()
  else if (selected.value) select(null)
})
</script>

<template>
  <TopBar :crumbs="[{ label: '모델', icon: Box }]">
    <span class="text-meta text-muted-foreground">storage/models</span>
  </TopBar>

  <div class="flex flex-1 items-start">
    <div class="min-w-0 flex-1 space-y-3 px-6 py-5 xl:px-8">
      <div class="space-y-1"><h1 class="work-title">모델 관리</h1>
        <p class="text-ui text-muted-foreground">이 컴퓨터에 저장된 모델을 확인하고, 사용할 버전을 메모리에 불러오세요.</p>
      </div>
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

      <!-- 로드됨 -->
      <section v-if="loadedItems.length" class="card overflow-hidden" aria-label="로드됨" data-models-loaded>
        <div class="flex h-9 items-center gap-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground">
          <Cpu class="size-3.5" />로드됨<span class="font-normal">{{ loadedItems.length }}</span>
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

      <!-- 찾기 · 선택 -->
      <div class="flex min-h-8 flex-wrap items-center gap-2" :data-models-picking="picking || undefined">
        <template v-if="picking">
          <button
            type="button"
            class="flex h-8 items-center gap-2 rounded-md px-1.5 text-ui hover:bg-muted/60"
            :disabled="shownPickable.length === 0"
            data-action="models-pick-all"
            @click="toggleRows(shownPickable)"
          >
            <PickBox :state="pickState(shownPickable)" :disabled="shownPickable.length === 0" />모두
          </button>
          <b class="text-ui font-semibold tabular-nums" data-picked-count>{{ fmt(pickedEntries.length) }} 선택</b>
          <span v-if="pickedEntries.length" class="text-ui tabular-nums text-muted-foreground">{{ fileSize(pickedBytes) }}</span>
        </template>
        <span class="ml-auto flex flex-wrap items-center gap-2">
          <span class="relative">
            <Search class="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input v-model="query" placeholder="찾기" class="w-48 pl-8" aria-label="모델 찾기" />
          </span>
          <template v-if="picking">
            <template v-if="pickedHasTrained">
              <Button variant="outline" :class="DELETE_BUTTON_CLASS" data-action="models-delete-files" @click="askBulk('files')">
                <FileX />체크포인트만
              </Button>
              <Button variant="outline" :class="DELETE_BUTTON_CLASS" data-action="models-delete-records" @click="askBulk('records')">
                <Trash2 />기록까지
              </Button>
            </template>
            <Button
              v-else
              variant="outline"
              :class="DELETE_BUTTON_CLASS"
              :disabled="pickedEntries.length === 0"
              data-action="models-delete"
              @click="askBulk('files')"
            >
              <Trash2 />지우기
            </Button>
            <Button variant="quiet" data-action="models-pick-cancel" @click="stopPicking"><X />취소</Button>
          </template>
          <template v-else>
            <Button variant="outline" :disabled="!catalog || catalog.entries.length === 0" data-action="models-pick" @click="startPicking">
              <ListChecks />선택
            </Button>
            <!-- 기능 미구현: 사용자와 함께 구현 -->
            <Button variant="outline" data-todo="model-add"><Plus />더하기</Button>
          </template>
        </span>
      </div>

      <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!catalog" class="space-y-3"><Skeleton class="h-28 w-full" /><Skeleton class="h-20 w-full" /></div>
      <div v-else-if="sections.length === 0" class="card space-y-3 p-8 text-center">
        <h2 class="text-[17px] font-bold">{{ query ? '검색 결과가 없습니다' : '저장된 모델이 없습니다' }}</h2>
        <Button v-if="query" variant="outline" @click="query=''">검색 초기화</Button>
        <Button v-else as-child><RouterLink to="/datasets">학습할 데이터셋 선택</RouterLink></Button>
      </div>

      <!-- 목록 -->
      <section v-for="section in sections" :key="section.key" class="card overflow-hidden" :data-models-section="section.key">
        <button
          v-if="picking"
          type="button"
          class="flex h-9 w-full items-center gap-4 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-left text-meta font-semibold text-muted-foreground"
          :data-pick-section="section.key"
          @click="toggleRows(section.rows)"
        >
          <PickBox :state="pickState(section.rows)" :disabled="section.rows.every((entry) => lockOf(entry) !== null)" />
          <span class="flex items-center gap-2"><component :is="section.icon" class="size-3.5" />{{ section.title }}<span class="font-normal">{{ section.rows.length }}</span></span>
        </button>
        <div v-else class="flex h-9 items-center gap-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-[18px] text-meta font-semibold text-muted-foreground">
          <component :is="section.icon" class="size-3.5" />{{ section.title }}<span class="font-normal">{{ section.rows.length }}</span>
        </div>
        <button
          v-for="entry in section.rows"
          :key="entry.key"
          type="button"
          class="w-full border-b px-[18px] py-2.5 text-left transition-colors last:border-b-0"
          :class="[
            picking ? PICK_ROW_GRID : ROW_GRID,
            picking && lockOf(entry) !== null ? 'cursor-not-allowed' : 'hover:bg-muted/60',
            !picking && entry.key === selectedKey ? 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]' : '',
            picking && picked.has(entry.key) && lockOf(entry) === null ? 'bg-accent/40' : '',
          ]"
          :title="picking ? (lockOf(entry) ?? undefined) : undefined"
          :aria-pressed="picking ? picked.has(entry.key) : undefined"
          :data-model="entry.key"
          @click="clickRow(entry)"
        >
          <PickBox v-if="picking" :state="picked.has(entry.key) && lockOf(entry) === null ? 'all' : 'none'" :disabled="lockOf(entry) !== null" />
          <span class="grid min-w-0">
            <span class="truncate text-ui font-semibold" :class="{ 'font-mono text-[12.5px]': entry.source !== 'trained' }">{{ entry.name }}</span>
            <span class="flex min-w-0 items-center gap-1.5">
              <span class="truncate text-meta text-muted-foreground">{{ entryLine(entry) }}</span>
              <span
                v-if="entry.dataset_id !== null && loadedDatasets.has(entry.dataset_id)"
                class="inline-flex h-[18px] shrink-0 items-center gap-1 rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground"
                data-row-loaded
              ><span class="size-1.5 rounded-full bg-success" />로드됨</span>
            </span>
          </span>
          <span class="text-right text-meta tabular-nums text-muted-foreground">{{ sizeText(entry) }}</span>
          <span class="text-right text-meta">
            <span v-if="entry.running" class="font-semibold text-accent-foreground">학습 중</span>
            <span v-else class="text-muted-foreground">{{ relativeTime(entry.last_at) }}</span>
          </span>
        </button>
      </section>
    </div>

    <ModelPanel v-if="selected && !picking" :key="selected.key" :entry="selected" @close="select(null)" @changed="load" />
  </div>

  <ModelDeleteDialog v-model:open="bulkOpen" :title="bulk.title" :rows="bulk.rows" :ack="bulk.ack" :remove="removePicked" />
</template>
