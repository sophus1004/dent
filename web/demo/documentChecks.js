// 원문 한 줄 전체가 여러 문서의 첫머리나 끝에 반복될 때만 후보로 삼는다.
// 같은 지문이 여러 질문에 붙어 있어도 서로 다른 원문 한 편으로 센다.
function edges(text) {
  const lines = Array.from(text.matchAll(/[^\r\n]+/g)).filter((m) => m[0].trim())
  if (lines.length < 2) return []
  return lines
    .filter((_, i) => i < 2 || i >= lines.length - 2)
    .map((m) => ({ key: m[0].trim(), start: m.index, end: m.index + m[0].length, replacement: '' }))
    .filter((m) => m.key.length >= 12 && m.key.length <= 160)
}

function repeated(rows) {
  const hits = rows.map((row) => ({ row, edits: edges(row.text) }))
  const sources = new Map()
  for (const { row, edits } of hits) {
    for (const edit of edits) {
      if (!sources.has(edit.key)) sources.set(edit.key, new Set())
      sources.get(edit.key).add(row.text.trim())
    }
  }
  const threshold = Math.max(3, Math.ceil(new Set(rows.map((row) => row.text.trim())).size * 0.005))
  return hits.map(({ row, edits }) => ({
    row,
    edits: edits.filter((edit) => sources.get(edit.key).size >= threshold),
  }))
}

const decoder = new TextDecoder('utf-8', { fatal: true })
const damaged = /[ÃÂ][\u0080-\u00bf]|�|[\x00-\x08\x0b\x0c\x0e-\x1f]/g
function encodingEdits(text) {
  const edits = []
  for (const match of text.matchAll(damaged)) {
    const raw = match[0]
    let replacement = ''
    if (raw.length === 2) {
      // Latin-1로 잘못 읽힌 문자열 중 유효한 UTF-8만 되돌린다.
      replacement = decoder.decode(Uint8Array.from(raw, (char) => char.charCodeAt(0)))
    }
    const key =
      raw.length === 2 ? raw + ' → ' + replacement : raw === '�' ? '대체 문자 � 제거' : '보이지 않는 제어 문자 제거'
    edits.push({ key, start: match.index, end: match.index + raw.length, replacement })
  }
  return edits
}

// 미리보기와 적용에 같은 편집 범위를 사용한다. 빈 문서가 되는 제안은 제외한다.
export function previewDocument(item, enabled) {
  const edits = item.edits.filter((edit) => !enabled || enabled.has(edit.key))
  let cursor = 0,
    after = ''
  for (const edit of edits) {
    after += item.row.text.slice(cursor, edit.start) + edit.replacement
    cursor = edit.end
  }
  after += item.row.text.slice(cursor)
  if (item.key === 'repeats' && edits.length) after = after.replace(/^[\r\n]+|[\r\n]+$/g, '')
  return { ...item, edits, after }
}

function check(key, title, impact, action, hits) {
  const items = hits
    .filter((item) => item.edits.length)
    .map((item) => previewDocument({ ...item, key }))
    .filter((item) => item.after.trim() && item.after !== item.row.text)
  const counts = new Map()
  for (const item of items) {
    for (const pattern of new Set(item.edits.map((edit) => edit.key))) {
      counts.set(pattern, (counts.get(pattern) || 0) + 1)
    }
  }
  const patterns = [...counts].sort((a, b) => b[1] - a[1])
  const first = items[0]
  const offset = first?.edits[0].start
  const sample = !first
    ? ''
    : key === 'repeats'
      ? patterns[0][0]
      : first.row.text.slice(Math.max(0, offset - 16), offset + 18)
  return { key, title, impact, action, items, sample, patterns }
}

export function documentChecks(rows) {
  return [
    check(
      'repeats',
      '반복 구간',
      '같은 안내문이 여러 글에 들어가면 서로 다른 문서도 비슷하게 검색될 수 있어요.',
      '반복 문구 검토',
      repeated(rows),
    ),
    check(
      'encoding',
      '깨진 글자',
      '깨진 글자가 섞이면 검색어와 본문의 단어가 일치하지 않을 수 있어요.',
      '글자 복구 검토',
      rows.map((row) => ({ row, edits: encodingEdits(row.text) })),
    ),
  ]
}
