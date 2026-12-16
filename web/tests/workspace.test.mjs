// 정식 작업 공간의 데이터셋 구분, 정렬과 이어서 열기.
import assert from 'node:assert/strict'
import test from 'node:test'
import { lastDataset, workspaceRows } from '../src/system/workspaceRows.ts'

const row = { id: 1, name: '예시', updated_at: '2026-12-15T08:00:00Z', importing: false, hint: '문서 확인' }
const group = (id, rows) => ({ module: { id }, rows })

test('읽지 않은 목록은 비워 두고 실제 수정 시각 순으로 섞어 보여 준다', () => {
  const rows = workspaceRows([
    group('generation', null),
    group('classification', [row]),
    group('retrieval', [{ ...row, updated_at: '2026-12-15T17:01:00+09:00', dataView: 'documents' }]),
  ])
  assert.deepEqual(
    rows.map((d) => d.path),
    ['/retrieval/1', '/classification/1'],
  )
  assert.equal(rows[0].dataPath, '/retrieval/1/data?view=documents')
  assert.equal(rows[1].to, '/classification/1/diagnosis')
  assert.equal(lastDataset(rows, '/classification/1/training'), rows[1])
  assert.equal(lastDataset(rows, '/retrieval/10/data'), undefined)
  assert.equal(lastDataset(rows, '/evaluation/1/data'), undefined)
})

test('가져오는 중에는 빈 데이터 추가 안내보다 진행 상황을 우선한다', () => {
  const empty = { ...row, tab: 'add', action: '문서 추가' }
  const [adding, pending] = workspaceRows([group('retrieval', [empty, { ...empty, id: 2, importing: true }])])
  assert.equal(adding.to, '/retrieval/1/add')
  assert.equal(pending.to, '/retrieval/2/imports')
  assert.equal(pending.hint, '가져오는 중')
  assert.equal(pending.action, '진행 상황')
})
