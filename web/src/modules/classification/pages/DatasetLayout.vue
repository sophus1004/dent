<!--
  데이터셋 화면의 틀 (#/classification/<id>/…). 세 모드가 있고 상단 바 끝의 [데이터 | 학습 | 모델]로 페이지째 오간다
  (주소의 meta.mode, 모드마다 마지막에 본 탭으로 돌아간다). 데이터 = 데이터 고치기, 학습 = 학습 돌리기, 모델 = 학습한 결과(판):
  데이터 모드
    상단 바   분류 › 데이터셋 이름 › 지금 탭 · [데이터 도우미 ⌘J] · [+ 데이터 추가](#/classification/<id>/add) · [내보내기](ExportDialog)
              · [데이터 | 학습 | 모델](학습 칸에 도는 자동 개선의 시간)
    머리      이름 / 문장 n / 라벨 n / 수정 시각 / 모델 #k · F1(쓰는 모델이 있으면) · 오른쪽 끝 [⋯] → [분할](SplitDialog) · [데이터셋 지우기]
              머리 칸이 51.25rem보다 좁으면(도우미 창을 옆에 둘 때) 수는 이름 아래 줄로 내리고 [⋯]는 이름 줄 끝에 둔다(@container).
    탭        진단 · 데이터 · 제안 · 라벨 · 휴지통 · 가져온 기록. 이름 옆은 건수(데이터 · 라벨 · 휴지통),
              제안은 판단을 기다리는 오라벨 의심 수(보라 알약, 뜻 분석 상태에서 읽는다. 0이거나 분석이 없으면 없음).
  학습 모드 (머리는 옅은 보라 바탕 · 학습 태그)
    상단 바   분류 › 데이터셋 이름 › 학습 › 지금 탭 · [학습 도우미 ⌘J] · [데이터 | 학습 | 모델]
    머리      이름 / 모델 n / 쓰는 모델 #k · F1 / 평가셋 n(데이터 쪽 분할)
    탭        진행 · 평가셋. 건수는 학습 상태(useTraining)에서 읽는다.
    도우미    학습 도우미(trainingHelperApi). 데이터 모드는 데이터 도우미. 두 도우미는 같은 데이터셋에서 함께 돌지 않는다.
  모델 모드 (머리는 데이터 모드처럼 옅은 바탕 · 상자 아이콘 · '모델' 테두리 태그)
    상단 바   분류 › 데이터셋 이름 › 모델 › 지금 탭 · [데이터 | 학습 | 모델]. 도우미는 없다(데이터를 고치지 않는다, ⌘J도 쉼).
    머리      이름 / 판 n / 쓰는 모델 #k · F1 / 로드됨(써 보기 탭으로)
    탭        판(리더보드 · 판 자세히: 로드 · 지우기) · 틀린 것 · 써 보기. 건수는 모든 판 수 · 틀린 문장 수 · 이 데이터셋에서 로드한 판 수.
    본문      지금 탭(RouterView). 데이터셋을 읽은 뒤에 그리고, 읽은 데이터셋을 dataset으로 넘긴다.
              (없는 번호면 탭이 문장 목록을 괜히 묻지 않는다. 다른 데이터셋으로 가면 탭을 새로 그린다.)
  탭이 문장을 바꾸면 datasetRefresh로 머리를 다시 읽는다(보이는 것은 그대로 두고 건수만 바꿔 끼운다).
  제안 대기 수는 머리를 읽을 때와 뜻 분석이 끝났을 때(analysisEvents) 다시 읽는다.
  데이터셋을 지우면(DatasetDeleteDialog) 사이드바 목록을 다시 읽고 홈으로 간다.
  오른쪽 끝의 빈 자리(#dataset-side)는 탭이 문장 상세 패널을 그리는 곳이다. 머리 옆까지 세로로 꽉 찬다.
  그 오른쪽에 LLM 도우미 창(HelperPanel)이 붙는다. 상단 바 [도우미] 또는 ⌘J로 열고 닫는다(모든 탭에서).
  도우미가 데이터를 바꾸면(helperSignals) 머리 · 탭의 건수를 다시 읽는다.
  데이터셋은 GET /api/v1/classification/datasets/{id}로 읽고, 없는 번호면 '없는 데이터셋'을 보인다.
-->
<script setup lang="ts">
import {
  Box,
  Database,
  Download,
  Ellipsis,
  GraduationCap,
  House,
  Plus,
  SearchX,
  Sparkles,
  Split,
  Tags,
  Trash2,
  TriangleAlert,
} from '@lucide/vue'
import { useIntervalFn } from '@vueuse/core'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import { helperChanged, isHelperOpen, notifyHelperChanged, setHelperOpen, toggleHelper } from '@/system/helper/helperSignals'
import HelperPanel from '@/system/helper/HelperPanel.vue'
import { helperEnter, helperLeave } from '@/system/helper/helperMotion'
import { dateTimeText, fmt } from '@/system/format'
import { ApiError, errorMessage, isAbortError } from '@/system/http'
import DatasetJobs from '@/system/layout/DatasetJobs.vue'
import ModeSwitch, { type ModeItem } from '@/system/layout/ModeSwitch.vue'
import TopBar from '@/system/layout/TopBar.vue'
import { loadedItems, startLoadedPolling } from '@/system/models/loaded'
import { Button } from '@/system/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/system/ui/dropdown-menu'
import { Skeleton } from '@/system/ui/skeleton'

import { CLASSIFICATION_PLAN_STEPS, classificationHelperApi } from '@/modules/classification/helperApi'
import { analysisFinished } from '@/modules/classification/analysisEvents'
import { getDataset, getMap } from '@/modules/classification/api'
import DatasetDeleteDialog from '@/modules/classification/DatasetDeleteDialog.vue'
import SplitDialog from '@/modules/classification/SplitDialog.vue'
import ExportDialog from '@/modules/classification/ExportDialog.vue'
import { provideDatasetRefresh } from '@/modules/classification/datasetRefresh'
import { loadDatasets } from '@/modules/classification/datasets'
import { TRAINING_PLAN_STEPS, trainingHelperApi } from '@/modules/classification/training/trainingHelperApi'
import { trainingClock, useTraining } from '@/modules/classification/training/useTraining'
import { scoreText } from '@/modules/classification/training/words'
import type { DatasetRead } from '@/modules/classification/types'

// 데이터셋 화면의 탭. count는 탭 이름 옆의 건수
interface DatasetTab {
  key: string
  name: string
  routeName: string
  count?: (dataset: DatasetRead) => number
}

// 학습 · 모델 모드의 탭. 건수는 학습 상태에서 읽는다(modeCounts)
interface ModeTab {
  key: 'run' | 'wrong' | 'eval' | 'versions' | 'try'
  name: string
  routeName: string
}

// 데이터셋 화면의 모드(주소의 meta.mode, 없으면 데이터)
type DatasetMode = 'data' | 'training' | 'models'

const TABS: DatasetTab[] = [
  { key: 'diagnosis', name: '진단', routeName: 'classification-diagnosis' },
  {
    key: 'data',
    name: '데이터',
    routeName: 'classification-data',
    count: (dataset) => dataset.record_count,
  },
  { key: 'suggestions', name: '제안', routeName: 'classification-suggestions' },
  {
    key: 'labels',
    name: '라벨',
    routeName: 'classification-labels',
    count: (dataset) => dataset.label_count,
  },
  {
    key: 'trash',
    name: '휴지통',
    routeName: 'classification-trash',
    count: (dataset) => dataset.trash_count,
  },
  { key: 'imports', name: '가져온 기록', routeName: 'classification-imports' },
]

const TRAINING_TABS: ModeTab[] = [
  { key: 'run', name: '진행', routeName: 'classification-training' },
  { key: 'eval', name: '평가셋', routeName: 'classification-training-eval' },
]

const MODEL_TABS: ModeTab[] = [
  { key: 'versions', name: '판', routeName: 'classification-models' },
  { key: 'wrong', name: '틀린 것', routeName: 'classification-models-wrong' },
  { key: 'try', name: '써 보기', routeName: 'classification-models-try' },
]

// 모드 칸 머리 · 탭 줄 이름
const MODE_TABS: Record<Exclude<DatasetMode, 'data'>, { tabs: ModeTab[]; label: string; crumb: string; path: string }> = {
  training: { tabs: TRAINING_TABS, label: '학습 화면', crumb: '학습', path: 'training' },
  models: { tabs: MODEL_TABS, label: '모델 화면', crumb: '모델', path: 'models' },
}

// 모드 바꾸기의 학습 칸 시간을 다시 그리는 간격(밀리초)
const CLOCK_MS = 30_000

// 탭 한 칸의 모양. 지금 탭은 아래에 보라 줄
const TAB_CLASS =
  'relative inline-flex h-10 items-center gap-1.5 px-2.5 text-body font-[550] whitespace-nowrap transition-colors'
const ACTIVE_TAB_CLASS =
  'text-foreground after:absolute after:inset-x-2 after:-bottom-px after:h-0.5 after:rounded-full after:bg-primary'

const route = useRoute()
const router = useRouter()

const datasetId = computed(() => Number(route.params.datasetId))
const dataset = ref<DatasetRead | null>(null)
const notFound = ref(false)
const loadError = ref<string | null>(null)
const deleteOpen = ref(false)
const splitOpen = ref(false)
const exportOpen = ref(false)
// 제안 탭 이름 옆: 판단을 기다리는 오라벨 의심 수. 뜻 분석이 없거나 못 읽었으면 null
const openSuggestions = ref<number | null>(null)
let controller: AbortController | null = null

const mode = computed<DatasetMode>(() => (route.meta.mode === 'training' || route.meta.mode === 'models' ? route.meta.mode : 'data'))
const isTraining = computed(() => mode.value === 'training')
const isModels = computed(() => mode.value === 'models')
// 학습 · 모델 모드의 탭 줄(데이터 모드면 null)
const modeTabs = computed(() => (mode.value === 'data' ? null : MODE_TABS[mode.value]))
const training = useTraining(() => datasetId.value)
const now = ref(Date.now())
useIntervalFn(() => (now.value = Date.now()), CLOCK_MS)
// 모드마다 마지막에 본 탭(쪽 · 거르기 포함). 모드를 바꾸면 그 자리로 돌아간다.
const lastPath = ref<{ data: string | null; training: string | null; models: string | null; datasetId: number }>({
  data: null,
  training: null,
  models: null,
  datasetId: datasetId.value,
})

const currentTab = computed(
  () => [...TABS, ...TRAINING_TABS, ...MODEL_TABS].find((tab) => tab.routeName === route.name) ?? null,
)

const crumbs = computed(() => {
  const home = { label: '분류', icon: Tags, to: '/' }
  if (notFound.value) return [home, { label: '없는 데이터셋' }]
  const name = dataset.value?.name ?? '…'
  const tabName = currentTab.value?.name
  const datasetCrumb = { label: name, to: tabName ? `/classification/${datasetId.value}` : undefined }
  if (modeTabs.value) {
    const { crumb, path, tabs } = modeTabs.value
    const modeCrumb = { label: crumb, to: `/classification/${datasetId.value}/${path}` }
    return [home, datasetCrumb, modeCrumb, { label: tabName ?? tabs[0].name }]
  }
  return tabName ? [home, datasetCrumb, { label: tabName }] : [home, datasetCrumb]
})

const doneModels = computed(() => (training.state.value?.models ?? []).filter((model) => model.status === 'done'))
// 틀린 것 · 평가셋 탭이 먼저 보이는 판: 쓰는 모델 → 가장 최근에 끝난 판
const shownModel = computed(() => training.usedModel.value ?? doneModels.value[0] ?? null)
// 이 데이터셋에서 메모리에 로드한 판(머리의 '로드됨' · 써 보기 탭의 수)
const loadedHere = computed(() => loadedItems.value.filter((item) => item.dataset_id === datasetId.value))
const modeCounts = computed<Record<ModeTab['key'], number | null>>(() => {
  const counts = shownModel.value?.metrics.counts
  return {
    run: null,
    wrong: counts ? counts.data + counts.model + counts.unsure : null,
    eval: shownModel.value?.eval_count ?? training.state.value?.plan.eval_rows ?? null,
    // 판: 학습한 모든 판(멈춤 · 실패 포함, 판 표에 보이는 수)
    versions: training.state.value ? training.state.value.models.length : null,
    // 써 보기: 이 데이터셋에서 로드한 판 수(없으면 숨김)
    try: loadedHere.value.length || null,
  }
})

const modes = computed<ModeItem[]>(() => {
  const base = `/classification/${datasetId.value}`
  const sameDataset = lastPath.value.datasetId === datasetId.value
  return [
    {
      key: 'data',
      label: '데이터',
      icon: Database,
      to: (sameDataset && lastPath.value.data) || `${base}/diagnosis`,
      active: mode.value === 'data',
    },
    {
      key: 'training',
      label: '학습',
      icon: GraduationCap,
      to: (sameDataset && lastPath.value.training) || `${base}/training`,
      active: isTraining.value,
      busy: trainingClock(training.state.value, now.value),
    },
    {
      key: 'models',
      label: '모델',
      icon: Box,
      to: (sameDataset && lastPath.value.models) || `${base}/models`,
      active: isModels.value,
    },
  ]
})

const helperApi = computed(() => (isTraining.value ? trainingHelperApi : classificationHelperApi))
const helperSteps = computed(() => (isTraining.value ? TRAINING_PLAN_STEPS : CLASSIFICATION_PLAN_STEPS))
const helperTitle = computed(() => (isTraining.value ? '학습 도우미' : '데이터 도우미'))

watch(
  () => route.fullPath,
  (path) => {
    if (lastPath.value.datasetId !== datasetId.value) {
      lastPath.value = { data: null, training: null, models: null, datasetId: datasetId.value }
    }
    if (isTraining.value) lastPath.value.training = path
    else if (isModels.value) lastPath.value.models = path
    else if (currentTab.value) lastPath.value.data = path
  },
  { immediate: true },
)

watch(datasetId, loadDataset, { immediate: true })
watch([datasetId, () => analysisFinished(datasetId.value)], loadSuggestionCount, { immediate: true })
// 도우미가 데이터를 바꾸면 머리 · 탭의 건수와 제안 대기 수를 다시 읽는다.
watch(helperChanged, () => void refreshDataset())
onMounted(() => window.addEventListener('keydown', onKeydown))
onMounted(startLoadedPolling)
onBeforeUnmount(() => {
  controller?.abort()
  window.removeEventListener('keydown', onKeydown)
})

/** ⌘J(맥) · Ctrl+J: 도우미 창을 열고 닫는다. */
function onKeydown(event: KeyboardEvent): void {
  const isToggle = (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'j'
  // 모델 모드에는 도우미가 없다
  if (!isToggle || notFound.value || isModels.value) return
  event.preventDefault()
  toggleHelper()
}

/** 제안 대기 수를 뜻 분석 상태에서 읽는다. 못 읽으면 배지를 뗀다(탭은 그대로 쓸 수 있다). */
async function loadSuggestionCount(): Promise<void> {
  const id = datasetId.value
  try {
    const state = await getMap(id)
    if (id === datasetId.value) openSuggestions.value = state.checks?.suspects.open ?? null
  } catch {
    if (id === datasetId.value) openSuggestions.value = null
  }
}

async function loadDataset(): Promise<void> {
  controller?.abort()
  const current = new AbortController()
  controller = current
  dataset.value = null
  notFound.value = false
  loadError.value = null
  try {
    dataset.value = await getDataset(datasetId.value, current.signal)
  } catch (error) {
    if (isAbortError(error)) return
    const isMissing = error instanceof ApiError && error.status === 404
    if (isMissing) notFound.value = true
    else loadError.value = errorMessage(error)
  }
}

/** 머리 · 탭의 건수와 사이드바 목록을 다시 읽는다. 지금 보이는 것은 그대로 두고 바꿔 끼운다(탭을 다시 그리지 않게). */
async function refreshDataset(): Promise<void> {
  const id = datasetId.value
  void loadDatasets()
  try {
    const fresh = await getDataset(id)
    // 읽는 사이 다른 데이터셋으로 옮겼으면 버린다.
    if (id === datasetId.value) dataset.value = fresh
  } catch {
    // 건수만 못 바꾼다. 다음에 머리를 읽을 때 맞춰진다.
  }
  void loadSuggestionCount()
}

provideDatasetRefresh(refreshDataset)

/** 분할을 바꾸면 머리와 탭(진단 · 데이터)이 다시 읽게 데이터가 바뀌었다고 알린다. */
function onSplitChanged(): void {
  void refreshDataset()
  notifyHelperChanged()
}

function onDeleted(): void {
  void loadDatasets()
  void router.push('/')
}
</script>

<template>
  <TopBar :crumbs="crumbs">
    <Button
      v-if="!notFound && !isModels"
      type="button"
      variant="outline"
      size="sm"
      :aria-pressed="isHelperOpen"
      :class="isHelperOpen ? 'border-primary/40 bg-accent text-accent-foreground hover:bg-accent' : ''"
      data-action="helper-toggle"
      @click="toggleHelper"
    >
      <Sparkles />{{ helperTitle }}<span class="kbd ml-0.5">⌘J</span>
    </Button>
    <Button v-if="!notFound && mode === 'data'" variant="outline" size="sm" as-child>
      <RouterLink :to="`/classification/${datasetId}/add`" data-action="add-data"><Plus />데이터 추가</RouterLink>
    </Button>
    <Button
      v-if="dataset && mode === 'data'"
      type="button"
      variant="outline"
      size="sm"
      data-action="open-export"
      @click="exportOpen = true"
    >
      <Download />내보내기
    </Button>
    <ModeSwitch v-if="!notFound" :modes="modes" />
  </TopBar>

  <div v-if="notFound" class="page">
    <section class="card flex flex-col items-center px-6 py-12 text-center" aria-label="없는 데이터셋">
      <span class="grid size-11 place-items-center rounded-xl bg-muted">
        <SearchX class="size-5 text-muted-foreground" />
      </span>
      <div class="mt-3 text-title font-semibold">없는 데이터셋</div>
      <div class="mt-1 font-mono text-meta text-muted-foreground">#{{ route.params.datasetId }}</div>
      <Button variant="outline" class="mt-5" as-child>
        <RouterLink to="/"><House />홈으로</RouterLink>
      </Button>
    </section>
  </div>

  <div v-else-if="loadError" class="page">
    <section class="card flex h-28 items-center justify-center gap-3 text-ui" aria-label="데이터셋 오류">
      <TriangleAlert class="size-4 text-danger" />
      <span class="font-medium">데이터셋</span>
      <span class="font-semibold text-danger-ink">오류</span>
      <span class="text-muted-foreground">{{ loadError }}</span>
      <Button variant="outline" size="sm" @click="loadDataset">다시 불러오기</Button>
    </section>
  </div>

  <div v-else class="flex flex-1 items-start" data-helper-region>
    <div class="min-w-0 flex-1">
      <div
        class="border-b"
        :class="isTraining ? 'bg-[color-mix(in_oklab,var(--accent)_60%,var(--card))]' : 'bg-card/60'"
        :data-mode-head="mode"
      >
        <div class="@container px-6 pt-4 xl:px-8">
          <div class="flex min-h-8 flex-wrap items-center gap-x-3 gap-y-1">
            <span
              v-if="isTraining"
              class="grid size-8 shrink-0 place-items-center rounded-lg border border-[color-mix(in_oklab,var(--primary)_55%,var(--border))] bg-card text-primary"
            >
              <GraduationCap class="size-4" />
            </span>
            <span v-else class="grid size-8 shrink-0 place-items-center rounded-lg border bg-card">
              <Box v-if="isModels" class="size-4 text-muted-foreground" />
              <Database v-else class="size-4 text-muted-foreground" />
            </span>
            <template v-if="dataset">
              <h1 class="text-title font-semibold tracking-[-0.01em]">{{ dataset.name }}</h1>
              <span
                v-if="isTraining"
                class="inline-flex h-5 items-center rounded-md bg-primary px-1.5 text-meta font-semibold text-primary-foreground"
              >
                학습
              </span>
              <span
                v-else-if="isModels"
                class="inline-flex h-5 items-center rounded-md px-1.5 text-meta font-semibold text-accent-foreground shadow-[inset_0_0_0_1px_var(--border-strong)]"
              >
                모델
              </span>
              <DatasetJobs :dataset-id="dataset.id" @finished="refreshDataset" />
              <div
                v-if="isTraining"
                class="order-2 flex flex-wrap items-center gap-x-2 text-ui text-muted-foreground @max-[51.25rem]:order-4 @max-[51.25rem]:basis-full @max-[51.25rem]:pl-11 @max-[51.25rem]:[&>span:first-child]:hidden"
                data-training-facts
              >
                <span class="text-border-strong">/</span>
                <span>모델 <b class="font-semibold text-foreground">{{ fmt(doneModels.length) }}</b></span>
                <template v-if="training.usedModel.value">
                  <span class="text-border-strong">/</span>
                  <span>
                    쓰는 모델
                    <b class="font-semibold text-foreground">
                      #{{ training.usedModel.value.number }} · F1 {{ scoreText(training.usedModel.value.score) }}
                    </b>
                  </span>
                </template>
                <template v-if="modeCounts.eval !== null">
                  <span class="text-border-strong">/</span>
                  <span>평가셋 <b class="font-semibold text-foreground">{{ fmt(modeCounts.eval) }}</b></span>
                </template>
              </div>
              <div
                v-else-if="isModels"
                class="order-2 flex flex-wrap items-center gap-x-2 text-ui text-muted-foreground @max-[51.25rem]:order-4 @max-[51.25rem]:basis-full @max-[51.25rem]:pl-11 @max-[51.25rem]:[&>span:first-child]:hidden"
                data-models-facts
              >
                <span class="text-border-strong">/</span>
                <span>판 <b class="font-semibold text-foreground">{{ fmt(modeCounts.versions ?? 0) }}</b></span>
                <template v-if="training.usedModel.value">
                  <span class="text-border-strong">/</span>
                  <span>
                    쓰는 모델
                    <b class="font-semibold text-foreground">
                      #{{ training.usedModel.value.number }} · F1 {{ scoreText(training.usedModel.value.score) }}
                    </b>
                  </span>
                </template>
                <template v-if="loadedHere.length">
                  <span class="text-border-strong">/</span>
                  <RouterLink
                    :to="{ name: 'classification-models-try', params: { datasetId }, query: { model: loadedHere[0].number } }"
                    class="inline-flex h-[18px] items-center gap-1 rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground hover:text-foreground"
                    data-head-loaded
                  >
                    <span class="size-1.5 rounded-full" :class="loadedHere[0].phase === 'ok' ? 'bg-success' : 'bg-primary'" />
                    {{ loadedHere[0].phase_text }} #{{ loadedHere[0].number }} · {{ loadedHere[0].device }}
                  </RouterLink>
                </template>
              </div>
              <div
                v-else
                class="order-2 flex flex-wrap items-center gap-x-2 text-ui text-muted-foreground @max-[51.25rem]:order-4 @max-[51.25rem]:basis-full @max-[51.25rem]:pl-11 @max-[51.25rem]:[&>span:first-child]:hidden"
              >
                <span class="text-border-strong">/</span>
                <span>문장 <b class="font-semibold text-foreground">{{ fmt(dataset.record_count) }}</b></span>
                <span class="text-border-strong">/</span>
                <span>라벨 <b class="font-semibold text-foreground">{{ fmt(dataset.label_count) }}</b></span>
                <span class="text-border-strong">/</span>
                <span>수정 <b class="font-semibold text-foreground">{{ dateTimeText(dataset.updated_at) }}</b></span>
                <template v-if="training.usedModel.value">
                  <span class="text-border-strong">/</span>
                  <span>
                    모델
                    <b class="font-semibold text-foreground">
                      #{{ training.usedModel.value.number }} · F1 {{ scoreText(training.usedModel.value.score) }}
                    </b>
                  </span>
                </template>
              </div>
              <DropdownMenu>
                <DropdownMenuTrigger as-child>
                  <Button variant="quiet" size="icon-sm" class="order-3 ml-auto" aria-label="데이터셋 메뉴" data-action="dataset-menu">
                    <Ellipsis />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end" class="min-w-44">
                  <DropdownMenuItem data-action="open-split" @select="splitOpen = true">
                    <Split />분할
                  </DropdownMenuItem>
                  <DropdownMenuItem class="text-danger-ink" data-action="open-dataset-delete" @select="deleteOpen = true">
                    <Trash2 />데이터셋 지우기
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
              <DatasetDeleteDialog v-model:open="deleteOpen" :dataset="dataset" @deleted="onDeleted" />
              <SplitDialog v-model:open="splitOpen" :dataset="dataset" @changed="onSplitChanged" />
              <ExportDialog v-model:open="exportOpen" :dataset="dataset" />
            </template>
            <template v-else>
              <Skeleton class="h-5 w-48" />
              <Skeleton class="h-4 w-80" />
            </template>
          </div>

          <nav v-if="modeTabs" class="mt-2 -mb-px -ml-2.5 flex gap-0.5 overflow-x-auto" :aria-label="modeTabs.label">
            <RouterLink
              v-for="tab in modeTabs.tabs"
              :key="tab.key"
              :to="{ name: tab.routeName, params: { datasetId: route.params.datasetId } }"
              :class="[TAB_CLASS, tab.routeName === route.name ? ACTIVE_TAB_CLASS : 'text-muted-foreground hover:text-foreground']"
              :aria-current="tab.routeName === route.name ? 'page' : undefined"
              :data-tab="`${mode}-${tab.key}`"
            >
              {{ tab.name }}
              <span v-if="modeCounts[tab.key] !== null" class="count-pill">{{ fmt(modeCounts[tab.key] ?? 0) }}</span>
            </RouterLink>
          </nav>
          <nav v-else class="mt-2 -mb-px -ml-2.5 flex gap-0.5 overflow-x-auto" aria-label="데이터셋 화면">
            <RouterLink
              v-for="tab in TABS"
              :key="tab.key"
              :to="{ name: tab.routeName, params: { datasetId: route.params.datasetId } }"
              :class="[TAB_CLASS, tab.routeName === route.name ? ACTIVE_TAB_CLASS : 'text-muted-foreground hover:text-foreground']"
              :aria-current="tab.routeName === route.name ? 'page' : undefined"
              :data-tab="tab.key"
            >
              {{ tab.name }}
              <span v-if="dataset && tab.count" class="count-pill">{{ fmt(tab.count(dataset)) }}</span>
              <span
                v-if="tab.key === 'suggestions' && openSuggestions"
                class="count-pill bg-accent text-accent-foreground"
                data-open-suggestions
              >
                {{ fmt(openSuggestions) }}
              </span>
            </RouterLink>
          </nav>
        </div>
      </div>

      <RouterView v-if="dataset" v-slot="{ Component }">
        <component :is="Component" :dataset="dataset" />
      </RouterView>
    </div>
    <div id="dataset-side" class="sticky top-[52px] z-20 self-start" />
    <!-- 사람이 열고 닫으면 창이 부드럽게 붙고 떨어진다(system/helper/helperMotion.ts) -->
    <Transition :css="false" @enter="helperEnter" @leave="helperLeave">
      <HelperPanel
        v-if="isHelperOpen && dataset && !isModels"
        :key="isTraining ? 'training' : 'data'"
        :dataset-id="datasetId"
        :api="helperApi"
        :plan-steps="helperSteps"
        :title="helperTitle"
        @close="setHelperOpen(false)"
      />
    </Transition>
  </div>
</template>
