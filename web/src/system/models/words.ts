// 모델 화면의 낱말: 줄의 기본 한 줄 · 크기 · 학습 설정 한 줄. 화면은 문장 없이 낱말 · 숫자만 쓴다.
import { fileSize, rateText } from '@/system/format'
import type { ModelEntryRead, TrainedVersionRead } from '@/system/types'

// 1분(초)
const SECONDS_PER_MINUTE = 60

/** 점수 셋째 자리까지. 없으면 '—'. */
export function scoreText(score: number | null): string {
  return score === null ? '—' : score.toFixed(3)
}

/** 줄 이름 아래 '기본 하나': 가장 좋은 버전 · 점수 · 버전 수(학습한 모델) / 커밋(베이스 모델) / 토크나이저만. */
export function entryLine(entry: ModelEntryRead): string {
  if (entry.source === 'trained') {
    const best = entry.best_number !== null ? `가장 좋은 #${entry.best_number} · ${scoreText(entry.best_score)}` : '다 학습한 버전 없음'
    return `${best} · 버전 ${entry.versions}`
  }
  if (entry.source === 'base') return `학습 베이스 · 커밋 ${entry.revision?.slice(0, 7) ?? '—'}`
  return '토크나이저만'
}

/** 크기 칸: 차지하는 크기. 파일이 없으면 '—'. */
export function sizeText(entry: ModelEntryRead): string {
  return entry.size_bytes > 0 ? fileSize(entry.size_bytes) : '—'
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
  const negatives = number('negatives')
  if (negatives !== null) parts.push(`오답 ${negatives}`)
  const maxLen = number('max_len')
  const docLen = number('doc_max_len')
  // 검색 임베딩은 질의(max_len) · 문서 길이가 따로다
  if (docLen !== null) parts.push(`질의 ${maxLen ?? '—'} · 문서 ${docLen}토큰`)
  else if (maxLen !== null) parts.push(`${maxLen}토큰`)
  const folds = number('folds')
  if (folds !== null) parts.push(`${folds}폴드`)
  return parts.join(' · ') || '—'
}

/** 버전의 결정 낱말: 유지 · 되돌림 · (아직이면 빈 글). */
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
