// 학습 모드의 낱말 · 작은 계산 (모델 목록 · 머리 · 세 칸이 같이 쓴다).
import { rateText } from '@/system/format'
import type { ModelBucket, TrainedModelRead, TrainingSettingKey, TrainingSettings } from '@/modules/classification/types'

// 틀린 것의 칸: 이름 · 뜻 · 누가 고치나
export const BUCKETS: { key: ModelBucket; name: string; meaning: string; who: '데이터' | '학습' | '사람' }[] = [
  { key: 'data', name: '데이터 탓', meaning: '라벨이 틀린 듯 · 모델 ≥ 0.9 · 판정 모델 같음', who: '데이터' },
  { key: 'model', name: '모델 탓', meaning: '라벨은 맞음 · 모델이 틀림', who: '학습' },
  { key: 'unsure', name: '애매', meaning: '모델 · 판정 모델 엇갈림', who: '사람' },
]

// 장치 맞음의 이름 · 등급 색
export const FIT_WORDS: Record<string, { name: string; tone: string }> = {
  fits: { name: '들어감', tone: 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_38%,transparent)]' },
  tight: { name: '빠듯', tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]' },
  no: { name: '안 들어감', tone: 'text-danger-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--danger)_38%,transparent)]' },
  slow: { name: '느림', tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]' },
}

// 설정 칸마다 이름 · 값 글 (학습 준비 카드 · 모델 탭의 설정 카드). 학습하는 층은 늘 전체라 칸이 아니다.
export const SETTING_FIELDS: { key: TrainingSettingKey; name: string }[] = [
  { key: 'lr', name: '학습률' },
  { key: 'epochs', name: '최대 에폭' },
  { key: 'batch', name: '배치' },
  { key: 'folds', name: 'K-Fold 교차 검증' },
]

// 학습률 칸의 '찾기'(설정 찾기로 고름)를 나타내는 값
export const SEARCH_LR = 0

/** 설정 값 하나의 글: '2e-5' · '2.5e-5' · '찾기' · '6' · '5폴드' */
export function settingText(key: TrainingSettingKey, value: number): string {
  if (key === 'lr') return value === SEARCH_LR ? '찾기' : rateText(value)
  if (key === 'folds') return `${value}폴드`
  return String(value)
}

/** 설정 한 줄: '전체 층 · 학습률 찾기 · 최대 10에폭 · 배치 32 · 65토큰 · 5폴드' */
export function settingsLine(settings: TrainingSettings): string {
  return [
    '전체 층',
    `학습률 ${settingText('lr', settings.lr)}`,
    `최대 ${settings.epochs}에폭`,
    `배치 ${settings.batch}`,
    `${settings.max_len}토큰`,
    settingText('folds', settings.folds),
  ].join(' · ')
}

/** 시간 상한 글: '45분' · '2시간' · '1시간 30분'. 0은 '나아지지 않을 때까지' */
export function minutesText(minutes: number): string {
  if (minutes <= 0) return '나아지지 않을 때까지'
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (!hours) return `${rest}분`
  return rest ? `${hours}시간 ${rest}분` : `${hours}시간`
}

/** 점수 글 (소수 셋째 자리). 없으면 '—' */
export function scoreText(score: number | null | undefined): string {
  return score === null || score === undefined ? '—' : score.toFixed(3)
}

/** 초를 '4:12'로 */
export function clock(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.round(seconds)
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, '0')}`
}

/** 바이트를 'GB'로 (소수 하나) */
export function gigabytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return '—'
  return `${(bytes / 1024 ** 3).toFixed(1)}GB`
}

/** 판의 앞 판(번호가 하나 작은 끝난 판)과의 점수 차. 없으면 null */
export function deltaOf(model: TrainedModelRead, models: TrainedModelRead[]): number | null {
  if (model.score === null) return null
  const earlier = models
    .filter((other) => other.number < model.number && other.score !== null && other.kept !== false)
    .sort((a, b) => b.number - a.number)[0]
  return earlier?.score != null ? model.score - earlier.score : null
}

/** 학습 전 기준 F1 (가장 최근 판이 잰 값). 없으면 null */
export function baselineOf(models: TrainedModelRead[]): number | null {
  for (const model of models) {
    if (model.metrics.baseline != null) return model.metrics.baseline
  }
  return null
}
