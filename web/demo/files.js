// 로컬 XLSX에서 표시값만 읽고 검색 평가 파일을 BEIR 폴더 구조로 묶는다.
import { strFromU8, strToU8, unzipSync, zipSync } from 'fflate'

export function worksheet(bytes) {
  let size = 0
  const files = unzipSync(bytes, {
    filter: (entry) => {
      if (!['xl/sharedStrings.xml', 'xl/worksheets/sheet1.xml'].includes(entry.name)) return false
      size += entry.originalSize
      if (size > 20 * 1024 * 1024) throw Error('압축 해제 후 20MB 이하의 예시 시트를 선택하세요.')
      return true
    },
  })
  function xml(path) {
    if (!files[path]) throw Error('첫 워크시트를 찾을 수 없습니다.')
    const doc = new DOMParser().parseFromString(strFromU8(files[path]), 'application/xml')
    if (doc.querySelector('parsererror')) throw Error('엑셀 시트를 읽을 수 없습니다.')
    return doc
  }
  const shared = 'xl/sharedStrings.xml'
  const strings = files[shared] ? Array.from(xml(shared).querySelectorAll('si'), (s) => s.textContent) : []
  const rows = Array.from(xml('xl/worksheets/sheet1.xml').querySelectorAll('sheetData row'), (row) => {
    const values = []
    for (const cell of row.querySelectorAll('c')) {
      const label = cell.getAttribute('r')?.match(/^[A-Z]+/)?.[0]
      const n = label ? [...label].reduce((num, c) => num * 26 + c.charCodeAt(0) - 64, 0) - 1 : values.length
      if (n < 0 || n >= 16384) throw Error('올바른 열 범위를 확인하세요.')
      const value = cell.querySelector('v')?.textContent || ''
      const t = cell.getAttribute('t')
      values[n] =
        t === 'inlineStr'
          ? cell.querySelector('is')?.textContent || ''
          : t === 's'
            ? strings[Number(value)] || ''
            : value
    }
    return values
  }).filter((r) => r.some(Boolean))
  const names = Array.from(rows.shift() || [], (s) => s?.trim())
  if (names.some((n) => !n) || new Set(names).size !== names.length) throw Error('빈 열 이름과 중복 필드를 확인하세요.')
  return rows.map((row) => Object.fromEntries(names.map((name, i) => [name, row[i] || ''])))
}
export function beirZip(snapshot) {
  // 기존 작업 기록은 배열로, 새 기록은 생성 시점의 전체 문서를 함께 저장한다.
  const { rows, corpus = [] } = Array.isArray(snapshot) ? { rows: snapshot } : snapshot
  const documents = new Map(corpus.map((r) => [r.text, { ...r, _id: 'd' + r._id }]))
  const queries = new Map()
  const judgments = new Map()
  for (const r of rows) {
    if (!documents.has(r.document))
      documents.set(r.document, { _id: 'd' + r.id, title: r.title || '', text: r.document })
    const doc = documents.get(r.document)
    const split = r.split || 'test'
    if (!['train', 'validation', 'test'].includes(split)) throw Error('평가 분할 이름을 확인하세요.')
    // 여러 정답과 원본 오답은 한 질문 ID로 평가한다.
    const question = JSON.stringify([split, r.query.trim()])
    if (!queries.has(question))
      queries.set(question, { _id: 'q' + r.id, text: r.query, metadata: { source: r.source, split } })
    if (!judgments.has(split)) judgments.set(split, new Map())
    const links = judgments.get(split)
    const key = queries.get(question)._id + '\t' + doc._id
    const grade = r.relevance ?? 1
    if (links.has(key) && grade !== links.get(key)) throw Error('같은 질문과 문서에 서로 다른 관련도가 있습니다.')
    links.set(key, grade)
  }
  const lines = (arr) => strToU8(arr.map((x) => JSON.stringify(x)).join('\n') + '\n')
  const files = {
    'corpus.jsonl': lines([...documents.values()]),
    'queries.jsonl': lines([...queries.values()]),
  }
  for (const [split, links] of judgments) {
    const rows = [...links].map(([pair, score]) => pair + '\t' + score)
    files['qrels/' + split + '.tsv'] = strToU8('query-id\tcorpus-id\tscore\n' + rows.join('\n') + '\n')
  }
  return zipSync(files)
}
