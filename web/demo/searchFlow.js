// 원문, 질문, 오답을 구분한다. 파일의 형식 조건과 실제 모델 학습 조건은 서로 다르다.
import { computed } from 'vue'
import { clean, report, state } from './store'

export const fileGoals = ['index', 'triples', 'evaluate']
export const hasDocument = (row) => !!row.text?.trim()
export const hasQuery = (row) => !!row.query?.trim()
export const hasNegative = (row) => hasQuery(row) && !!row.negative?.trim()
export function negativesOf(row) {
  if (!hasNegative(row)) return []
  const more = row.moreNegatives ?? [row.raw?.오답2, row.raw?.오답3]
  return [row.negative, ...more].filter((t) => typeof t === 'string' && t.trim())
}
export const conflictingAnswer = (row) => negativesOf(row).some((text) => clean(row.text) === clean(text))
export function usable(row, key) {
  if (!hasDocument(row)) return false
  if (key === 'index') return true
  if (key === 'rank' || key === 'triples') return hasNegative(row) && !conflictingAnswer(row)
  return hasQuery(row)
}
export const trainSplit = (row, validation) => row.split === 'train' || (validation && row.split === 'validation')
export const searchBases = ['BGE-M3', 'multilingual-e5-small', 'bge-reranker-v2-m3']
export const questionPage = computed(() => (report.value.ai.length && state.settings.llm ? 'queries' : 'data/no-query'))
