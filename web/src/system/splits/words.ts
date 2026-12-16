// 분할의 신호와 낱말: 데이터셋마다 바뀐 분할 알림 · 데이터 탭 분할 거르기 · 버전이 쓴 분할 한 줄.
// 분할은 이름 있는 나눔일 뿐이고 어느 분할로 학습 · 평가할지는 학습 준비 카드에서 고른다(학습의 자리).
import { ref } from 'vue'

// 데이터셋마다 분할이 바뀐 횟수: 분할 탭 · 패널 · 거르기 줄이 보고 다시 읽는다.
const changes = ref<Record<number, number>>({})

/** 분할이 바뀌었다고 알린다. */
export function splitsChanged(datasetId: number): void {
  changes.value = { ...changes.value, [datasetId]: (changes.value[datasetId] ?? 0) + 1 }
}

/** 데이터셋의 분할이 바뀐 횟수 (watch로 본다). */
export function splitChanges(datasetId: number): number {
  return changes.value[datasetId] ?? 0
}

// 데이터 탭 분할 거르기 값: 분할 번호(글) · 'none'(분할 없음)
const SPLIT_NONE = 'none'
const SPLIT_NONE_NAME = '분할 없음'

/** 주소의 분할 거르기 값이 맞는지 (모르는 값은 거르지 않는다). */
export function isSplitFilter(value: string): boolean {
  return /^\d+$/.test(value) || value === SPLIT_NONE
}

/** 분할 거르기 값의 이름 (분할 번호면 그 분할 이름). */
export function splitFilterName(value: string, byId: Map<number, { name: string }>): string {
  if (value === SPLIT_NONE) return SPLIT_NONE_NAME
  return byId.get(Number(value))?.name ?? `분할 #${value}`
}

// 학습 자리의 낱말 (학습 준비 카드 · 버전 기록 settings.splits의 열쇠: train · dev · eval)
export const ROLE_NAMES: Record<string, string> = { train: '학습', dev: '검증', eval: '평가', none: '안 씀' }

/** 버전이 어느 분할로 학습 · 검증 · 평가했는지 한 줄('학습 train · 평가 test'). 기록이 없으면(분할을 고르기 전 버전) null. */
export function splitRolesText(value: unknown): string | null {
  if (!value || typeof value !== 'object') return null
  const parts = ['train', 'dev', 'eval']
    .map((role) => {
      const names = (value as Record<string, unknown>)[role]
      return Array.isArray(names) && names.length ? `${ROLE_NAMES[role]} ${names.join(', ')}` : null
    })
    .filter((part): part is string => part !== null)
  return parts.length ? parts.join(' · ') : null
}
