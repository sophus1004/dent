// node --test web/tests/retrieval-guidance.test.mjs
import assert from 'node:assert/strict'
import test from 'node:test'

import { nextStep, miningCounts } from '../src/modules/retrieval/diagnosis/guidance.ts'

const ready = {
  goal: 'training',
  documents: 60,
  queries: 30,
  leaks: 0,
  checks: [],
  training: {
    plan: { train_queries: 27, eval_queries: 3, dev_queries: 0 },
    models: [],
  },
  llm: false,
  embedding: false,
}
const guide = (changes = {}) => nextStep({ ...ready, ...changes })
const issue = (key, stage = 2, grade = 'warn', view_count = 1) => ({ key, stage, grade, view_count })

test('문서가 없으면 어떤 목적에서도 문서를 먼저 안내한다', () => {
  for (const goal of ['training', 'index', 'evaluation']) assert.equal(guide({ goal, documents: 0 }).action, 'add')
})

test('문서만 색인할 때 질문이나 모델 연결을 요구하지 않는다', () => {
  const index = { goal: 'index', queries: 0, training: null }
  assert.equal(guide(index).action, 'corpus')
  assert.equal(guide({ ...index, checks: [issue('no_positive'), issue('no_negative', 3)] }).action, 'corpus')
  assert.equal(guide({ ...index, checks: [issue('repeat', 1, 'warn', 0)] }).issue.key, 'repeat')
})

test('질문이 없으면 연결 상태와 평가 목적에 맞춰 실제 질문 또는 AI 도우미로 보낸다', () => {
  assert.equal(guide({ queries: 0 }).action, 'add')
  assert.equal(guide({ queries: 0, llm: true }).action, 'helper')
  assert.equal(guide({ queries: 0, llm: true, goal: 'evaluation' }).action, 'add')
})

test('충돌, 정답 누락, 분할 중복 순서로 확인한다', () => {
  const missing = issue('no_positive', 2, 'bad')
  assert.equal(guide({ checks: [missing, issue('conflict')], leaks: 1 }).issue.key, 'conflict')
  assert.equal(guide({ checks: [missing], leaks: 1 }).issue.key, 'no_positive')
  assert.equal(guide({ leaks: 1 }).action, 'split')
})

test('학습 중에는 진행 상황으로 가고 분할이 모자라면 무엇을 바꿀지 안내한다', () => {
  assert.equal(guide({ training: { run: { status: 'running' } }, leaks: 1 }).action, 'train')
  assert.equal(guide({ queries: 20 }).action, 'add')
  assert.equal(guide({ training: { plan: { train_queries: 30, eval_queries: 0 } } }).action, 'split')
  assert.equal(guide({ training: { plan: { train_queries: 19, eval_queries: 11 } } }).action, 'split')
  assert.equal(guide().action, 'train')
})

test('학습된 모델이 없으면 외부 평가용 파일을 제안한다', () => {
  assert.equal(guide({ goal: 'evaluation' }).action, 'beir')
  assert.equal(
    guide({ goal: 'evaluation', training: { ...ready.training, models: [{ status: 'done' }] } }).action,
    'evaluate',
  )
})

test('오답 자동 찾기는 선택 사항이며 후보 범위와 학습 수를 구분한다', () => {
  const checks = [issue('no_negative', 3)]
  assert.equal(guide({ checks }).action, 'train')
  assert.equal(guide({ checks, embedding: true }).action, 'mine')
  assert.deepEqual(miningCounts(20, 7, 4), { pool: 20, target: 7, used: 4 })
  assert.deepEqual(miningCounts(3, 7), { pool: 7, target: 7, used: undefined })
})
