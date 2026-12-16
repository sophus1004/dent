// 모델 평가 탭의 낱말 · 작은 계산 (표 · 아래 줄 · 곁 패널이 같이 쓴다).
import { shortBase } from '@/system/models/board'
import type { ModelEvalBoardRead, ModelEvalCellRead, ModelEvalRowRead } from '@/system/types'

// 로드할 곳 맞음의 이름 · 등급 색 (학습 준비 카드와 같은 낱말)
export const FIT_WORDS: Record<string, { name: string; tone: string }> = {
  fits: {
    name: '들어감',
    tone: 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_38%,transparent)]',
  },
  tight: {
    name: '빠듯',
    tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]',
  },
  no: {
    name: '안 들어감',
    tone: 'text-danger-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--danger)_38%,transparent)]',
  },
  slow: {
    name: '느림',
    tone: 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]',
  },
}

// 칸 상태의 짧은 이름 (점수가 있는 칸은 값을 보인다)
export const CELL_WORDS: Record<ModelEvalCellRead['status'], string> = {
  done: '',
  skipped: '못 잼',
  queued: '대기',
  running: '도는 중',
  failed: '실패',
  stopped: '멈춤',
}

/** 칸 열쇠 '줄|열' (고른 칸 모음의 열쇠). */
export function cellKey(row: string, column: string): string {
  return `${row}|${column}`
}

/** 줄 이름: 'bge-m3 #3' · 베이스 줄은 'bge-m3 · 베이스'. */
export function rowName(row: ModelEvalRowRead): string {
  return row.number === null ? `${shortBase(row.base_model)} · 베이스` : `${shortBase(row.base_model)} #${row.number}`
}

/** 점수 글: 소수 셋째 자리, 1위는 몫이라 같은 모양. */
export function valueText(value: number | undefined): string {
  return value === undefined || Number.isNaN(value) ? '—' : value.toFixed(3)
}

/** 도는 칸의 진행 글: '찾기 41%' · '로드' (단계 이름의 뒤쪽 낱말 + 몫). */
export function progressText(cell: Pick<ModelEvalCellRead, 'phase' | 'done' | 'total'>): string {
  const phase = (cell.phase ?? '').split(' · ').pop() || '도는 중'
  if (cell.total && cell.done !== null && cell.done !== undefined) {
    return `${phase} ${Math.min(100, Math.round((cell.done / cell.total) * 100))}%`
  }
  return phase
}

/** 줄마다 잰 칸의 평균(고른 지표) · 잰 칸 수. 잰 칸이 없으면 null. */
export function rowAverage(
  board: ModelEvalBoardRead,
  cells: Map<string, ModelEvalCellRead>,
  row: string,
  metric: string,
): { value: number; count: number } | null {
  const values = board.columns
    .map((column) => cells.get(cellKey(row, column.key)))
    .filter((cell): cell is ModelEvalCellRead => cell?.status === 'done' && typeof cell.metrics[metric] === 'number')
    .map((cell) => cell.metrics[metric] as number)
  if (!values.length) return null
  return { value: values.reduce((sum, value) => sum + value, 0) / values.length, count: values.length }
}

/** 두 점수 글의 차이 '+0.012' · '−0.012' (둘 다 수가 아니면 빈 글). */
export function deltaText(value: string, base: string | null | undefined): string {
  const a = Number(value)
  const b = Number(base)
  if (!base || Number.isNaN(a) || Number.isNaN(b)) return ''
  const delta = a - b
  if (Math.abs(delta) < 0.0005) return '±0'
  return `${delta > 0 ? '+' : '−'}${Math.abs(delta).toFixed(3)}`
}
