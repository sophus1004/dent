// 뜻 분석(의미 지도 · 근접 중복 · 오라벨 의심 · 의미 쏠림) 상태를 읽고, 만들기 · 멈추기를 보내고,
// 만드는 동안 작업 진행률을 1초마다 본다. 진단 탭과 데이터 탭의 지도 보기가 같이 쓴다. 화면을 떠나면 묻기를 멈춘다(useJob).
//   단계     작업 result의 phase: embedding(임베딩 n / m) → projecting(좌표 계산) → analyzing(분석)
//            → judging(판정 모델 판정 n / m) → saving(저장)
//   남은 시간 임베딩 · 판정 모델 판정 단계에서만, 그 단계가 시작한 뒤 처리한 속도로 어림한다.
import { computed, onBeforeUnmount, ref, toValue, watch, type MaybeRefOrGetter } from 'vue'

import { errorMessage, isAbortError } from '@/system/http'
import { isJobFinished, jobRemainingSeconds, useJob } from '@/system/jobs'

import { cancelMap, getMap, startMap } from '@/modules/classification/api'
import type { MapRead, MapStateRead } from '@/modules/classification/types'

// 작업 단계. queued는 작업 실행기가 아직 꺼내지 않은 것
export type MapPhase = 'queued' | 'embedding' | 'projecting' | 'analyzing' | 'judging' | 'saving'

// 단계 이름
export const PHASE_NAMES: Record<MapPhase, string> = {
  queued: '대기',
  embedding: '임베딩',
  projecting: '좌표 계산',
  analyzing: '분석',
  judging: '판정 모델',
  saving: '저장',
}

// 남은 시간을 어림하는 단계 (한 건씩 고르게 처리하는 단계)
const TIMED_PHASES: MapPhase[] = ['embedding', 'judging']

// 만드는 중인 지도의 진행
export interface MapProgress {
  phase: MapPhase
  done: number
  // 전체 양. 모르면(좌표 계산 · 분석) null
  total: number | null
  // 0~1. 모르면 null
  ratio: number | null
  // 남은 시간(초). 어림할 수 없으면 null
  remainingSeconds: number | null
}

/** 뜻 분석 상태 · 진행과 만들기 · 멈추기. datasetId가 바뀌면 새로 읽는다. */
export function useSemanticMap(datasetId: MaybeRefOrGetter<number>) {
  const state = ref<MapStateRead | null>(null)
  const loadError = ref<string | null>(null)
  // 만들기 · 멈추기가 실패한 까닭
  const actionError = ref<string | null>(null)
  // 만들기 · 멈추기를 보내는 중
  const sending = ref(false)
  let controller: AbortController | null = null

  // 만드는 중(대기 · 실행)인 시도. 없으면 null
  const building = computed<MapRead | null>(() => {
    const run = state.value?.run
    const isBuilding = run?.status === 'queued' || run?.status === 'running'
    return isBuilding ? run : null
  })
  const { job } = useJob(() => building.value?.job_id ?? null)

  // 다 만든 뜻 분석의 요약. 지도가 없거나 뜻 분석 전에 만든 지도면 null
  const checks = computed(() => state.value?.checks ?? null)

  const progress = computed<MapProgress | null>(() => {
    if (!building.value) return null
    const current = job.value
    const result = current?.result ?? null
    const phase = (result?.phase as MapPhase | undefined) ?? 'queued'
    const done = current?.progress_done ?? 0
    const total = current?.progress_total ?? null
    const ratio = total ? Math.min(1, done / total) : null
    return { phase, done, total, ratio, remainingSeconds: TIMED_PHASES.includes(phase) && current ? jobRemainingSeconds(current) : null }
  })

  // 작업이 끝나면(다 만듦 · 실패 · 취소) 상태를 다시 읽는다.
  watch(
    () => job.value?.status,
    (status) => {
      if (status && isJobFinished(status)) void reload()
    },
  )
  watch(() => toValue(datasetId), reload, { immediate: true })
  onBeforeUnmount(() => controller?.abort())

  async function reload(): Promise<void> {
    controller?.abort()
    const current = new AbortController()
    controller = current
    try {
      state.value = await getMap(toValue(datasetId), current.signal)
      loadError.value = null
    } catch (error) {
      if (!isAbortError(error)) loadError.value = errorMessage(error)
    }
  }

  async function send(action: (id: number) => Promise<MapStateRead>): Promise<void> {
    sending.value = true
    actionError.value = null
    try {
      state.value = await action(toValue(datasetId))
    } catch (error) {
      actionError.value = errorMessage(error)
      // 다른 창에서 먼저 눌렀을 수 있으므로 지금 상태를 다시 읽는다.
      void reload()
    } finally {
      sending.value = false
    }
  }

  /** 뜻 분석 만들기(다시 만들기)를 누른다. */
  function start(): Promise<void> {
    return send(startMap)
  }

  /** 만드는 중인 뜻 분석을 멈춘다. */
  function cancel(): Promise<void> {
    return send(cancelMap)
  }

  return { state, checks, loadError, actionError, sending, building, progress, reload, start, cancel }
}

// useSemanticMap이 돌려주는 것
export type SemanticMap = ReturnType<typeof useSemanticMap>

export { remainingText } from '@/system/jobs'

/** 모델 이름의 마지막 조각. 'BAAI/bge-m3' → 'bge-m3' */
export function shortModelName(name: string | null): string {
  if (!name) return '—'
  return name.split('/').pop() || name
}
