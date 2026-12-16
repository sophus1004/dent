// 검색 데모에는 문서·질문이 한 행에 있다. 같은 질문이나 본문으로 연결된 행은 함께 다룬다.
import { usable } from './searchFlow'
import { normalized as normalize, connected, overlaps, synthetic } from './searchSplits'

export function trainingReadiness(rows, plan = {}) {
  const documents = new Set(rows.map((row) => normalize(row.text)).filter(Boolean)).size
  const questions = rows.filter((row) => normalize(row.text) && normalize(row.query))
  const rerank = plan.mode === '리랭커'
  const ready = rerank ? questions.filter((row) => usable(row, 'rank')) : questions
  const originals = questions.some((row) => !synthetic(row))
  const roles = {
    train: 'train',
    validation: plan.validation === false ? 'none' : rows.some((row) => row.split === 'test') ? 'validation' : 'test',
    test: 'test',
    ...plan.roles,
  }
  const role = (row) => roles[row.split] || 'none'
  const groups = connected(rows)
  const training = [],
    validation = [],
    test = [],
    leaks = [],
    allLeaks = overlaps(groups)
  let dropped = 0
  const selected = new Set(ready)
  for (const group of groups) {
    const members = group.filter((r) => selected.has(r))
    const used = new Set(members.filter((r) => !synthetic(r)).map(role))
    used.delete('none')
    if (originals && !used.size && members.some((r) => role(r) === 'validation')) used.add('validation')
    const assigned = new Set()
    for (const row of members) {
      const target = role(row)
      if (target === 'none') continue
      if (originals && synthetic(row) && (target === 'test' || [...used].some((side) => side !== target))) {
        dropped++
        continue
      }
      assigned.add(target)
      if (target === 'test') test.push(row)
      else if (target === 'validation') validation.push(row)
      else if (target === 'train') training.push(row)
    }
    if (assigned.size > 1) leaks.push(group)
  }
  // 백엔드의 묶음 해시와 달리 데모에서는 매 10번째 묶음으로 검증량을 어림한다.
  const autoValidation = !validation.length && training.length >= 50
  if (autoValidation) {
    const batches = connected(training)
    training.length = 0
    batches.forEach((batch, index) => (index % 10 === 9 ? validation : training).push(...batch))
  }
  const blockers = []
  if (leaks.length) blockers.push('학습·검증·평가에 겹치는 질문이나 정답 문서가 ' + leaks.length + '묶음 있습니다.')
  if (rerank) blockers.push('리랭커는 데모에서만 지원합니다.')
  if (documents < 2) blockers.push('서로 다른 문서가 2개 이상 필요합니다.')
  if (training.length < 20) blockers.push('학습 질문 ' + (20 - training.length) + '건이 더 필요합니다.')
  if (!test.length) blockers.push('평가 질문이 1건 이상 필요합니다.')
  return {
    training,
    validation,
    test,
    ready,
    roles,
    blockers,
    documents,
    questions: questions.length,
    dropped,
    syntheticEval: test.filter(synthetic).length,
    leaks,
    allLeaks,
    autoValidation,
  }
}
