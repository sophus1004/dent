// 학습 모드의 낱말 · 작은 계산 (모델 목록 · 머리 · 세 칸이 같이 쓴다).
import type { ModelBucket, TrainedModelRead, TrainingSettingKey, TrainingSettings } from '@/modules/classification/types'

// 틀린 것의 칸: 이름 · 뜻 · 누가 고치나
export const BUCKETS: { key: ModelBucket; name: string; meaning: string; who: '데이터' | '학습' | '사람' }[] = [
  { key: 'data', name: '데이터 탓', meaning: '라벨이 틀린 듯 · 모델 ≥ 0.9 · Jev 같음', who: '데이터' },
  { key: 'model', name: '모델 탓', meaning: '라벨은 맞음 · 모델이 틀림', who: '학습' },
  { key: 'unsure', name: '애매', meaning: '모델 · Jev 엇갈림', who: '사람' },
]

// 장치 맞음의 이름 · 등급 색
export const FIT_WORDS: Record<string, { name: string; tone: string }> = {
  fits: { name: '들어감', tone: 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_38%,transparent)]' },
  tight: { name: '빠듯', tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]' },
  no: { name: '안 들어감', tone: 'text-danger-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--danger)_38%,transparent)]' },
  slow: { name: '느림', tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]' },
}

// 설정 칸마다 이름 · 값 글 (학습 준비 카드 · 모델 탭의 설정 카드). 전체 층은 가장 큰 층 수(바탕 모델의 층 수)
export const SETTING_FIELDS: { key: TrainingSettingKey; name: string }[] = [
  { key: 'unfreeze', name: '학습하는 층' },
  { key: 'lr', name: '학습률' },
  { key: 'epochs', name: '최대 에폭' },
  { key: 'batch', name: '배치' },
  { key: 'max_len', name: '최대 길이' },
  { key: 'folds', name: '교차 예측' },
]

/** 설정 값 하나의 글: '위 4층' · '전체 24층' · '5e-5' · '6' · '65토큰' · '5겹'. allLayers는 바탕 모델의 층 수 */
export function settingText(key: TrainingSettingKey, value: number, allLayers = 24): string {
  if (key === 'unfreeze') return value >= allLayers ? `전체 ${value}층` : `위 ${value}층`
  if (key === 'lr') return value.toExponential(0)
  if (key === 'max_len') return `${value}토큰`
  if (key === 'folds') return `${value}겹`
  return String(value)
}

/** 설정 한 줄: '위 4층 · 학습률 5e-5 · 최대 6에폭 · 배치 32 · 65토큰 · 5겹' */
export function settingsLine(settings: TrainingSettings, allLayers = 24): string {
  return [
    settingText('unfreeze', settings.unfreeze, allLayers),
    `학습률 ${settingText('lr', settings.lr)}`,
    `최대 ${settings.epochs}에폭`,
    `배치 ${settings.batch}`,
    settingText('max_len', settings.max_len),
    settingText('folds', settings.folds),
  ].join(' · ')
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
