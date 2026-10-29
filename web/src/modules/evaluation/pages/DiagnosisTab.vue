<!--
  진단 탭 (#/evaluation/<id>/diagnosis): 보고서처럼 낱말 · 숫자로만 보인다(생성 진단과 같은 틀).
    종합 상태   StatusCard. 등급 수 · 과제 · 실행 · 사람 정답 · 흐름 줄 한 줄 · 다음 할 일
    검사 카드   고른 단계(처음엔 지금 단계). 흐름 줄의 단계 칩을 누르면 바뀐다(주소 ?stage=).
                1 시험지: 과제 · 정답 · 실행 기록 검사 한 장
                2 채점: 채점기 지표(사람과 일치 · 순서 뒤집힘 · 긴 답 편향 · 사람끼리 일치) 한 장 + 채점기 학습 데이터 한 장
                검사 줄의 [→]는 그 검사의 검토 큐(#/evaluation/<id>/review?check=)로 간다.
                재지 못한 것은 흐린 줄(—)과 까닭(분석 전 · 판정 모델 미연결 · 학습 데이터 없음 · 사람 판정 없음 …).
                카드 머리에 분석 만들기 칸(AnalysisAction) · [채점기 검증] · 할 수 있는 일이 없으면 [연결 설정].
  숫자는 GET …/overview 한 번. 작업이 데이터를 바꾸거나 분석이 끝나면 조용히 다시 읽는다.
  이 탭은 데이터를 바꾸지 않는다([분석 만들기]만 작업을 넣는다).
-->
<script setup lang="ts">
import { ArrowRight, ClipboardList, Gauge, GraduationCap, LoaderCircle, Plug, TriangleAlert, type LucideIcon } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { openConnectionSettings } from '@/system/connections/connections'
import CheckGroup from '@/system/diagnosis/CheckGroup.vue'
import type { Check } from '@/system/diagnosis/grades'
import { helperChanged } from '@/system/helper/helperSignals'
import { clockText, fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { isConnected } from '@/system/readiness'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

import { useAnalysis } from '@/modules/evaluation/analysis'
import { getOverview } from '@/modules/evaluation/api'
import { CHECK_WORDS, checkWords, toCheck } from '@/modules/evaluation/checks'
import AnalysisAction from '@/modules/evaluation/diagnosis/AnalysisAction.vue'
import StatusCard from '@/modules/evaluation/diagnosis/StatusCard.vue'
import { jobFinished } from '@/modules/evaluation/jobEvents'
import StageNo from '@/modules/evaluation/StageNo.vue'
import type { CheckKey, DatasetRead, OverviewRead } from '@/modules/evaluation/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

// 읽는 동안 보일 회색 줄 수
const SKELETON_ROWS = 5

// 단계 번호
const STAGE_NOS = [1, 2]

// 분석 전이라 기다리는 까닭 (카드 머리에 따로 쓰지 않는다: 분석 만들기 칸이 있다)
const NOT_ANALYZED = '분석 전'

// 검사 카드 한 장: 이름 · 아이콘 · 그 카드에 드는 검사인지
interface CardSpec {
  key: string
  name: string
  icon: LucideIcon
  stage: number
  has: (metric: boolean) => boolean
}

const CARDS: CardSpec[] = [
  { key: 'sheet', name: '시험지', icon: ClipboardList, stage: 1, has: () => true },
  { key: 'metrics', name: '채점기 지표', icon: Gauge, stage: 2, has: (metric) => metric },
  { key: 'training', name: '채점기 학습 데이터', icon: GraduationCap, stage: 2, has: (metric) => !metric },
]

// 서버가 지표로 보는 검사 (재지 못해 checks에 없을 때 기다림 줄을 알맞은 카드에 두려고)
const METRIC_KEYS: CheckKey[] = ['agreement', 'order_flip', 'length_bias', 'rater_agreement']

const route = useRoute()
const router = useRouter()

const datasetId = computed(() => Number(route.params.datasetId))
const analysis = useAnalysis(datasetId)
const overview = ref<OverviewRead | null>(null)
const loadError = ref<string | null>(null)
let controller: AbortController | null = null

// 분석으로 할 수 있는 일이 있는지: 임베딩 · 판정 모델 연결 또는 대조할 학습 데이터
const canAnalyze = computed(() => isConnected('embedding') || isConnected('decision_model') || props.dataset.reference_count > 0)

const checks = computed<Check[]>(() => (overview.value ? overview.value.checks.map((check) => toCheck(check, datasetId.value)) : []))

// 고른 단계: 주소 ?stage= → 없으면 지금 단계(내보내기면 마지막 단계)
const selected = computed(() => {
  const asked = Number(route.query.stage)
  if (STAGE_NOS.includes(asked)) return asked
  const now = overview.value?.now_stage ?? 1
  return STAGE_NOS.includes(now) ? now : STAGE_NOS[STAGE_NOS.length - 1]
})

// 고른 단계의 카드들: 잰 검사 + 재지 못한 것(흐린 줄)
const cards = computed(() =>
  CARDS.filter((card) => card.stage === selected.value).map((card) => {
    const reads = overview.value?.checks ?? []
    const shown = checks.value.filter((_check, index) => reads[index].stage === card.stage && card.has(reads[index].metric))
    const waiting = (overview.value?.waiting ?? []).filter(
      (item) => item.stage === card.stage && card.has(METRIC_KEYS.includes(item.key)),
    )
    return { ...card, checks: shown, waiting, pending: waiting.map((item) => item.key) }
  }),
)

watch(datasetId, loadOverview, { immediate: true })
// 분석이 끝나면 검사가 바뀐다.
watch(
  () => analysis.state.value?.done?.id,
  (next, previous) => {
    if (previous !== undefined && next !== previous) void refreshOverview()
  },
)
// 작업이 데이터를 바꾸면 조용히 다시 읽는다(회색 막대 없이 숫자만 바꿔 끼운다).
watch([() => jobFinished(datasetId.value), helperChanged], () => {
  void refreshOverview()
  void analysis.reload()
})
// 머리가 다시 읽히면(검토 · 휴지통에서 바꿈) 진단도 맞춘다.
watch(
  () => props.dataset.updated_at,
  (next, previous) => {
    if (previous !== undefined && next !== previous) void refreshOverview()
  },
)
onBeforeUnmount(() => controller?.abort())

function selectStage(no: number): void {
  void router.replace({ query: { ...route.query, stage: String(no) } })
}

async function refreshOverview(): Promise<void> {
  try {
    overview.value = await getOverview(datasetId.value)
  } catch {
    // 못 읽으면 앞의 값을 그대로 둔다.
  }
}

async function loadOverview(): Promise<void> {
  controller?.abort()
  const current = new AbortController()
  controller = current
  overview.value = null
  loadError.value = null
  try {
    overview.value = await getOverview(datasetId.value, current.signal)
  } catch (error) {
    if (isAbortError(error)) return
    loadError.value = errorMessage(error)
  }
}
</script>

<template>
  <div class="max-w-[1320px] space-y-3 px-6 py-6 xl:px-8">
    <section v-if="loadError" class="card flex h-28 items-center justify-center gap-3 text-ui" aria-label="진단 오류">
      <TriangleAlert class="size-4 text-danger" />
      <span class="font-medium">진단</span>
      <span class="font-semibold text-danger-ink">오류</span>
      <span class="text-muted-foreground">{{ loadError }}</span>
      <Button variant="outline" size="sm" @click="loadOverview">다시 불러오기</Button>
    </section>

    <template v-else-if="!overview">
      <section class="card overflow-hidden" aria-busy="true" aria-label="진단 계산 중">
        <div class="flex items-center gap-8 border-b px-6 py-5">
          <div>
            <div class="caps">종합 상태</div>
            <div class="mt-1.5 flex items-center gap-2.5 text-muted-foreground">
              <LoaderCircle class="size-7 animate-spin" />
              <span class="text-kpi font-bold tracking-[-0.03em]">진단 중</span>
            </div>
          </div>
        </div>
        <div class="h-14" />
      </section>
      <section class="card overflow-hidden" aria-busy="true">
        <div v-for="index in SKELETON_ROWS" :key="index" class="flex h-[54px] items-center gap-6 border-b px-5 last:border-b-0">
          <Skeleton class="h-5 w-12" />
          <Skeleton class="h-4 w-24" />
          <Skeleton class="ml-auto h-6 w-14" />
          <Skeleton class="h-5 w-28" />
        </div>
      </section>
    </template>

    <template v-else>
      <StatusCard :overview="overview" :checks="checks" :selected="selected" @select="selectStage" />

      <CheckGroup
        v-for="(card, index) in cards"
        :key="card.key"
        :icon="card.icon"
        :name="card.name"
        :checks="card.checks"
        :words="CHECK_WORDS"
        :pending="card.pending"
        :data-stage-card="card.key"
      >
        <template #facts>
          <StageNo :no="card.stage" size="xs" />
          <template v-if="card.key === 'sheet'">
            <span>과제 <b class="font-semibold text-foreground">{{ fmt(overview.tasks) }}</b></span>
            <span class="text-border-strong">·</span>
            <span>실행 <b class="font-semibold text-foreground">{{ fmt(overview.runs) }}</b></span>
          </template>
          <template v-else-if="card.key === 'metrics'">
            <span>채점기 <b class="font-semibold text-foreground">{{ overview.judge_name ?? '없음' }}</b></span>
            <span class="text-border-strong">·</span>
            <span>사람 정답 <b class="font-semibold text-foreground">{{ fmt(overview.judged) }}</b></span>
          </template>
          <template v-else>
            <span>만든 실패 <b class="font-semibold text-foreground">{{ fmt(overview.synthetic) }}</b></span>
          </template>
          <span class="text-border-strong">·</span>
          <span>{{ card.checks.length + card.pending.length }}종</span>
          <span class="text-border-strong">·</span>
          <span class="whitespace-nowrap">진단 <b class="font-semibold text-foreground">{{ clockText(overview.computed_at) }}</b></span>
          <template v-for="item in card.waiting.filter((row) => row.reason !== NOT_ANALYZED)" :key="item.key">
            <span class="text-border-strong">·</span>
            <span class="font-semibold text-warning-ink">{{ checkWords(item.key).name }} {{ item.reason }}</span>
          </template>
        </template>
        <template v-if="index === 0" #actions>
          <AnalysisAction
            :state="analysis.state.value"
            :progress="analysis.progress.value"
            :sending="analysis.sending.value"
            :action-error="analysis.actionError.value"
            :connected="canAnalyze"
            facts
            rebuild
            @start="analysis.start"
            @cancel="analysis.cancel"
          />
          <Button v-if="card.stage === 2 && overview.judge" variant="outline" size="sm" as-child>
            <RouterLink :to="{ name: 'evaluation-validation', params: { datasetId } }" data-action="open-validation">
              채점기 검증<ArrowRight />
            </RouterLink>
          </Button>
          <Button v-if="!canAnalyze" type="button" variant="outline" size="sm" @click="openConnectionSettings">
            <Plug />연결 설정
          </Button>
        </template>
      </CheckGroup>
    </template>
  </div>
</template>
