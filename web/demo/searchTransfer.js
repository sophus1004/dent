// 검색 파일과 데모 행의 변환. 0점은 오답으로 보관하고 질문과 분할이 같은 정답에만 연결한다.
import { negativesOf } from './searchFlow'

const aliases = {
  본문: [
    'positive',
    'pos',
    'context',
    'passage',
    '지문',
    '정답',
    'positive_passage',
    'sentence2',
    'document',
    'doc',
    '문서',
    'text',
    'content',
    'body',
    '본문',
    '내용',
  ],
  제목: ['title', 'doc_title', '제목'],
  분할: ['split', '분할', 'subset'],
  질의: ['query', 'question', 'anchor', '질의', '질문', '검색어', 'sentence1', 'q'],
  답: ['answer', 'answer_text', '답'],
  관련도: ['score', 'relevance', 'grade', '점수', '판정', '관련도', '등급', 'label'],
}
const negativeColumn = /^(오답|negative|neg|hard_negative|hard_neg)_?\d*$/i

export function searchFields(columns) {
  const names = new Map(columns.map((name) => [name.trim().toLowerCase(), name]))
  const byRole = Object.fromEntries(
    Object.entries(aliases).map(([key, list]) => [key, list.map((name) => names.get(name)).find(Boolean) || '']),
  )
  // 문서만 있는 자료의 label은 분류용 메타데이터일 수 있다.
  if (!byRole.질의 && byRole.관련도.trim().toLowerCase() === 'label') byRole.관련도 = ''
  const negatives = columns.filter((name) => negativeColumn.test(name.trim()))
  for (let i = 0; i < Math.max(3, negatives.length); i++) byRole['오답' + (i + 1)] = negatives[i] || ''
  return byRole
}

function gradeOf(value) {
  const raw = String(value ?? '').trim()
  if (!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(raw)) return null
  const grade = Number(raw)
  if (Number.isInteger(grade) && grade >= 0 && grade <= 3) return grade
  if (grade >= 0 && grade <= 1) return grade >= 0.5 ? 1 : 0
  return null
}

export function splitValue(value) {
  const raw = String(value || '')
    .trim()
    .toLowerCase()
  if (!raw || ['학습', 'train', 'training'].includes(raw)) return 'train'
  if (['검증', 'validation', 'dev', 'valid', 'val'].includes(raw)) return 'validation'
  if (['테스트', '평가', 'test', 'eval', 'evaluation'].includes(raw)) return 'test'
  return null
}

// 질문 하나에 정답 여러 개를 허용한다. 정답이 없는 경우 본문을 비워 학습 후보에서 제외한다.
export function groupJudgments(rows, scoreColumn) {
  if (!scoreColumn) return { rows }
  const groups = new Map()
  let negativeCount = 0
  const fail = (i, reason) => ({ rows: [], error: '데이터 ' + (i + 1) + '행의 ' + reason })
  for (const [i, row] of rows.entries()) {
    const grade = gradeOf(row.raw[scoreColumn])
    if (grade === null) return fail(i, '관련도를 확인하세요. 0~3 정수 또는 0~1 실수를 입력하세요.')
    if (!row.query.trim() || !row.text.trim()) return fail(i, '질문과 문서가 모두 필요합니다.')
    const key = JSON.stringify([row.split, row.query.trim()])
    if (!groups.has(key)) groups.set(key, new Map())
    const judgments = groups.get(key)
    const document = row.text.trim()
    if (grade === 0) negativeCount++
    const previous = judgments.get(document)
    if (previous && previous.relevance !== grade)
      return fail(i, '관련도가 같은 질문·문서의 이전 판정과 다릅니다. 두 점수를 확인하세요.')
    if (!previous) judgments.set(document, { ...row, relevance: grade })
    else {
      const extra = [...new Set([...negativesOf(previous), ...negativesOf(row)])]
      previous.negative = extra[0] || ''
      previous.moreNegatives = extra.slice(1)
    }
  }
  const result = []
  for (const judgments of groups.values()) {
    const items = [...judgments.values()]
    const correct = items.filter((row) => row.relevance > 0)
    const wrong = items.filter((row) => row.relevance === 0)
    const scoredNegatives = wrong.map(({ text, title, synthetic }) => ({ text, title, synthetic }))
    if (!correct.length) correct.push({ ...wrong[0], text: '', title: '', answer: '', relevance: undefined })
    for (const positive of correct) {
      const negatives = [...new Set([...wrong.map((row) => row.text), ...negativesOf(positive)])]
      result.push({ ...positive, scoredNegatives, negative: negatives[0] || '', moreNegatives: negatives.slice(1) })
    }
  }
  return { rows: result, negativeCount }
}

// 코퍼스는 질문의 분할과 독립적이다. 제목이 있는 정답 문서를 먼저 사용한다.
export function searchCorpus(rows) {
  const documents = new Map()
  function add(id, text, title) {
    if (!text?.trim() || documents.has(text)) return
    documents.set(text, { _id: String(id), title: title || '', text })
  }
  for (const row of rows) add(row.id, row.text, row.title)
  for (const row of rows) {
    const titles = new Map(row.scoredNegatives?.map((doc) => [doc.text, doc.title]))
    negativesOf(row).forEach((text, i) => add(row.id + '-n' + (i + 1), text, titles.get(text)))
  }
  return [...documents.values()]
}

export function searchEvaluation(rows) {
  const pairs = new Map()
  let conflict
  function add(item) {
    const key = JSON.stringify([item.split, item.query.trim(), item.document.trim()])
    const previous = pairs.get(key)
    if (!previous) pairs.set(key, item)
    else if (previous.relevance !== item.relevance) conflict ??= item
  }
  for (const row of rows) {
    const source = (row.synthetic ?? row.origin === 'AI 제안 · 예시') ? 'synthetic' : row.origin || '원본'
    const shared = { split: row.split, query: row.query, source }
    if (row.text.trim())
      add({
        ...shared,
        id: row.id,
        title: row.title || '',
        document: row.text,
        ...(row.answer ? { answer: row.answer } : {}),
        relevance: row.relevance ?? 1,
      })
    // 추가·자동 생성된 오답은 원본 0점 판정으로 내보내지 않는다. 사용자가 뗀 오답도 제외한다.
    const current = new Set(negativesOf(row))
    row.scoredNegatives?.forEach(({ text, title, synthetic }, i) => {
      if (!current.has(text)) return
      add({
        ...shared,
        source: synthetic ? 'synthetic' : '가져오기',
        id: row.id + '-n' + (i + 1),
        title,
        document: text,
        relevance: 0,
      })
    })
  }
  return { rows: [...pairs.values()], conflict }
}
