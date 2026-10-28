// 모델 화면의 낱말: 줄의 기본 한 줄 · 쓸 곳 · 상태 · 학습 설정 한 줄. 화면은 문장 없이 낱말 · 숫자만 쓴다.
import { fileSize, rateText } from '@/system/format'
import type { ModelEntryRead, TrainedVersionRead } from '@/system/types'

// 1분(초)
const SECONDS_PER_MINUTE = 60

// 내장 모델 상태 낱말
const BUILTIN_STATES: Record<string, string> = { ready: '받음', folder: '이 PC 폴더', missing: '받지 않음' }

/** 점수 셋째 자리까지. 없으면 '—'. */
export function scoreText(score: number | null): string {
  return score === null ? '—' : score.toFixed(3)
}

/** 줄 이름 아래 '기본 하나': 쓰는 판 · 점수 · 판 수(학습한 모델) / 쓰는 곳(내장) / 토크나이저만. */
export function entryLine(entry: ModelEntryRead): string {
  if (entry.source === 'trained') {
    const used = entry.used_number !== null ? `쓰는 #${entry.used_number} · ${scoreText(entry.used_score)}` : '쓰는 판 없음'
    return `${used} · 판 ${entry.versions}`
  }
  if (entry.source === 'builtin') return entry.uses.map((use) => use.role).join(' · ')
  return '토크나이저만'
}

/** 내장 모델 상태 낱말. */
export function builtinState(entry: ModelEntryRead): string {
  return BUILTIN_STATES[entry.state] ?? entry.state
}

/** 크기 칸: 차지하는 크기, 내장 모델을 받지 않았으면 받을 크기. */
export function sizeText(entry: ModelEntryRead): string {
  if (entry.size_bytes > 0) return fileSize(entry.size_bytes)
  if (entry.source === 'builtin' && entry.total_bytes > 0) return entry.state === 'folder' ? '—' : `받을 ${fileSize(entry.total_bytes)}`
  return '—'
}

/** 학습 설정 한 줄: '2e-5 · 최대 10에폭 · 배치 32 · 24토큰 · 5폴드' (있는 칸만). */
export function settingsText(settings: Record<string, unknown>): string {
  const number = (key: string): number | null => (typeof settings[key] === 'number' ? (settings[key] as number) : null)
  const parts: string[] = []
  const lr = number('lr')
  // 2e-5처럼 지수로 (학습 준비 화면과 같은 모양)
  if (lr !== null) parts.push(rateText(lr))
  const epochs = number('epochs')
  if (epochs !== null) parts.push(`최대 ${epochs}에폭`)
  const batch = number('batch')
  if (batch !== null) parts.push(`배치 ${batch}`)
  const maxLen = number('max_len')
  if (maxLen !== null) parts.push(`${maxLen}토큰`)
  const folds = number('folds')
  if (folds !== null) parts.push(`${folds}폴드`)
  return parts.join(' · ') || '—'
}

/** 판의 결정 낱말: 유지 · 되돌림 · (아직이면 빈 글). */
export function keptText(version: TrainedVersionRead): string {
  if (version.kept === true) return '유지'
  if (version.kept === false) return '되돌림'
  return ''
}

/** 걸린 시간: 195 → '3분 15초'. */
export function secondsText(seconds: number | null): string {
  if (seconds === null) return ''
  const total = Math.round(seconds)
  const minutes = Math.floor(total / SECONDS_PER_MINUTE)
  return minutes > 0 ? `${minutes}분 ${total % SECONDS_PER_MINUTE}초` : `${total}초`
}
