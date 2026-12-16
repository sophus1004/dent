// 모델 화면의 한꺼번에 지우기: 선택 모드에서 고른 줄들을 차례로 지운다.
//   학습한 모델  체크포인트만(모든 버전의 체크포인트, 기록 · 점수는 남음) · 기록까지(버전 기록 · 예측 · 체크포인트)
//   베이스 모델 · 토크나이저  기록이 없으므로 어느 쪽이든 파일을 지운다
// 줄마다 따로 부르므로 하나가 막혀도(409 학습 중 · 로드됨) 나머지는 지운다. 못 지운 줄은 까닭과 함께 돌려준다.
import { deleteBaseModel, deleteModel, deleteModelFiles, deleteTokenizer } from '@/system/api'
import { fileSize, fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import type { ModelEntryRead } from '@/system/types'

// 학습한 모델을 어디까지 지우나
export type BulkMode = 'files' | 'records'

export interface BulkResult {
  // 지운 줄 수 · 비운 바이트
  done: number
  freed: number
  // 못 지운 줄: 열쇠 · 이름 · 까닭(첫 실패는 그대로 다시 던질 수 있게 원래 오류도)
  failures: { key: string; name: string; reason: string; error: unknown }[]
}

/** 고른 줄 가운데 한 출처의 수 · 크기. */
function part(entries: ModelEntryRead[], source: ModelEntryRead['source']): { count: number; bytes: number } {
  const rows = entries.filter((entry) => entry.source === source)
  return { count: rows.length, bytes: rows.reduce((sum, entry) => sum + entry.size_bytes, 0) }
}

/** 확인 창의 제목 · 줄 · 한 번 더 묻기. */
export function bulkDialog(entries: ModelEntryRead[], mode: BulkMode): { title: string; rows: { name: string; value: string }[]; ack: string | null } {
  const trained = entries.filter((entry) => entry.source === 'trained')
  const versions = trained.reduce((sum, entry) => sum + entry.versions, 0)
  const trainedBytes = trained.reduce((sum, entry) => sum + entry.size_bytes, 0)
  const base = part(entries, 'base')
  const tokenizer = part(entries, 'tokenizer')
  const isRecords = mode === 'records' && trained.length > 0
  const rows: { name: string; value: string }[] = []
  if (trained.length > 0) {
    const what = isRecords ? '기록 · 점수 · 예측 · 체크포인트' : '체크포인트'
    rows.push({ name: '학습한 모델', value: `${fmt(trained.length)} · 버전 ${fmt(versions)} · ${what} ${fileSize(trainedBytes)}` })
  }
  if (base.count > 0) rows.push({ name: '베이스 모델', value: `${fmt(base.count)} · 파일 ${fileSize(base.bytes)}` })
  if (tokenizer.count > 0) rows.push({ name: '토크나이저', value: `${fmt(tokenizer.count)} · 파일 ${fileSize(tokenizer.bytes)}` })
  if (trained.length > 0) rows.push({ name: '그대로', value: isRecords ? '데이터셋 · 데이터' : '학습한 모델의 기록 · 점수 · 그래프' })

  const bestCount = trained.filter((entry) => entry.best_number !== null).length
  let ack: string | null = null
  if (isRecords) ack = `학습한 모델 ${fmt(trained.length)} · 버전 ${fmt(versions)} 기록 모두`
  else if (bestCount > 0) ack = `가장 좋은 버전 ${fmt(bestCount)}개 체크포인트도`
  const title = trained.length === 0 ? `고른 ${fmt(entries.length)}개 지우기` : isRecords ? `고른 ${fmt(entries.length)}개 기록까지 지우기` : `고른 ${fmt(entries.length)}개 체크포인트 지우기`
  return { title, rows, ack }
}

/** 고른 줄들을 차례로 지운다. 하나가 막혀도 나머지는 지운다. */
export async function removeEntries(entries: ModelEntryRead[], mode: BulkMode): Promise<BulkResult> {
  const result: BulkResult = { done: 0, freed: 0, failures: [] }
  for (const entry of entries) {
    try {
      result.freed += (await removeOne(entry, mode)).freed_bytes
      result.done += 1
    } catch (error) {
      result.failures.push({ key: entry.key, name: entry.name, reason: errorMessage(error), error })
    }
  }
  return result
}

function removeOne(entry: ModelEntryRead, mode: BulkMode): Promise<{ freed_bytes: number }> {
  if (entry.source === 'base') return deleteBaseModel(entry.name)
  if (entry.source === 'tokenizer') return deleteTokenizer(entry.key.slice('tokenizer:'.length))
  // 학습한 모델 줄은 늘 데이터셋 번호가 있다(trained:<데이터셋>)
  const datasetId = entry.dataset_id as number
  return mode === 'records' ? deleteModel(datasetId) : deleteModelFiles(datasetId)
}
