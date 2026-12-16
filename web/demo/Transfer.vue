<!-- 브라우저 안에서 파일을 읽고, 미리 본 범위와 같은 내용으로 저장한다. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { FileUp, Download, ArrowRight, Check, ChevronRight } from '@lucide/vue'
import { fileGoals, usable, hasDocument, hasQuery, conflictingAnswer, negativesOf, questionPage } from './searchFlow'
import { groupJudgments, searchCorpus, searchEvaluation, searchFields, splitValue } from './searchTransfer'
import { trainingReadiness } from './readiness'
import { worksheet } from './files'
import { kinds, parseData, normalize } from './data'
import {
  state,
  collections,
  active,
  all,
  kind,
  id,
  view,
  route,
  go,
  jump,
  dataset,
  record,
  replace,
  download,
  fmt,
  splitNames,
  report,
  plan,
} from './store'
const source = ref('local'),
  repository = ref(''),
  subset = ref('train')
const examples = computed(() =>
  collections.value.filter((d) => d.kind === moduleKey.value && !d.id.startsWith('local-')),
)
function importSubset() {
  const d = examples.value.find((d) => d.id === repository.value) || examples.value[0]
  const records = d.rows.filter((x) => x.split === subset.value)
  if (!records.length) {
    error.value = '이 분할에는 데이터가 없습니다.'
    return
  }
  const data = records.map((x) => ({
    [spec.value.fields[0]]: x.text,
    [spec.value.fields[1]]: x.label && d.kind === 'classify' ? x.label : d.kind === 'search' ? x.title : x.answer,
    분할: x.split,
    ...(d.kind === 'search'
      ? {
          질의: x.query,
          답: x.answer || x.raw?.답,
          ...Object.fromEntries(negativesOf(x).map((answer, i) => ['오답' + (i + 1), answer])),
          synthetic: x.synthetic,
        }
      : {}),
  }))
  file.value = 'example/' + d.id + '-' + subset.value + '.json'
  format.value = 'json'
  text.value = JSON.stringify(data)
  name.value = d.name + ' · ' + subset.value
  parse()
}
const adding = computed(() => view.value === 'imports')
const moduleKey = computed(() => kind.value || view.value)
const spec = computed(() => kinds[moduleKey.value])
const step = ref(0),
  rows = ref([]),
  name = ref(''),
  error = ref(''),
  file = ref(''),
  mapping = ref([]),
  format = ref('csv')
const fields = computed(() => [...new Set(rows.value.flatMap(Object.keys))])
const isSearch = computed(() => moduleKey.value === 'search')
const suggested = computed(() => searchFields(fields.value))
const labels = computed(() => (isSearch.value ? Object.keys(suggested.value) : [...spec.value.fields, '분할']))
const links = computed(() => Object.fromEntries(labels.value.map((key, i) => [key, mapping.value[i]])))
const showAllFields = ref(false)
const hasExtraFields = computed(() => isSearch.value && mapping.value.slice(2).some((field) => !field))
const fieldName = (label) => ({ 질의: '질문 (질의)', 답: '짧은 답', 관련도: '관련도 점수' })[label] || label
const ignored = computed(() =>
  isSearch.value
    ? labels.value.filter((role) => role !== '제목' && role !== '본문' && suggested.value[role] && !links.value[role])
    : [],
)
const unknownSplitCount = computed(() =>
  !isSearch.value || !links.value.분할 ? 0 : rows.value.filter((row) => !splitValue(row[links.value.분할])).length,
)
const needsConfirmation = computed(() => ignored.value.length || unknownSplitCount.value)
const confirmed = ref(false)
watch(mapping, () => (confirmed.value = false), { deep: true })
const text = ref('')
const mapped = computed(() =>
  rows.value.map((r, i) => {
    const value = (key) => (key ? String(r[key] ?? '') : '')
    const [input, second, split] = mapping.value.slice(0, 3).map(value)
    const query = value(links.value.질의)
    const answer = value(links.value.답)
    const negatives = labels.value
      .filter((key) => key.startsWith('오답'))
      .map((key) => value(links.value[key]))
      .filter((text) => text.trim())
    const rich = Array.isArray(r.messages) || Array.isArray(r.conversations) || Array.isArray(r.chosen)
    const normalized = rich ? normalize(r, i) : {}
    return {
      ...normalized,
      id: all.value.length + i + 1,
      text: input,
      label: moduleKey.value === 'classify' ? second : '',
      answer: ['chat', 'judge'].includes(moduleKey.value) ? second : answer || '',
      title: moduleKey.value === 'search' ? second : '',
      split: isSearch.value ? (splitValue(split) ?? 'train') : Object.hasOwn(splitNames, split) ? split : 'train',
      query: query || '',
      negative: negatives[0] || '',
      ...(moduleKey.value === 'search' && {
        moreNegatives: negatives.slice(1),
        synthetic:
          r.source === 'synthetic' || r.source === 'AI 제안 · 예시' || r.synthetic === true || r.synthetic === 'true',
      }),
      raw: r,
      origin: '가져오기',
    }
  }),
)
const judgments = computed(() => {
  if (
    isSearch.value &&
    suggested.value.관련도 &&
    !links.value.관련도 &&
    links.value.질의 &&
    rows.value.some((row) => Number(row[suggested.value.관련도]) < 0.5)
  )
    return { rows: [], error: '점수 열을 관련도에 연결하세요. 연결하지 않으면 오답도 정답으로 처리됩니다.' }
  return groupJudgments(mapped.value, links.value.관련도)
})
const parsed = computed(() => judgments.value.rows.map((row, i) => ({ ...row, id: all.value.length + i + 1 })))
const valid = computed(
  () =>
    mapping.value[0] &&
    parsed.value.length > 0 &&
    (!needsConfirmation.value || confirmed.value) &&
    new Set(mapping.value.filter(Boolean)).size === mapping.value.filter(Boolean).length &&
    (moduleKey.value !== 'classify' || mapping.value[1]) &&
    parsed.value.every(
      (x) =>
        (hasDocument(x) || (moduleKey.value === 'search' && hasQuery(x))) &&
        (moduleKey.value !== 'classify' || x.label.trim()),
    ),
)
function parse() {
  try {
    error.value = ''
    const data = format.value === 'xlsx' ? worksheet(text.value) : parseData(text.value, format.value)
    if (!Array.isArray(data) || !data.length || data.some((r) => !r || typeof r !== 'object' || Array.isArray(r)))
      throw Error('열 이름과 한 행 이상의 데이터가 필요합니다.')
    rows.value = data.map((r, i) => {
      if (!['chat', 'judge'].includes(moduleKey.value) || ![r.messages, r.conversations, r.chosen].some(Array.isArray))
        return r
      const item = normalize(r, i)
      return { ...r, [spec.value.fields[0]]: item.text, [spec.value.fields[1]]: item.answer }
    })
    mapping.value =
      moduleKey.value === 'search'
        ? Object.values(suggested.value)
        : labels.value.map((k, i) =>
            fields.value.includes(k)
              ? k
              : fields.value.find((x) =>
                  [
                    k,
                    ...[
                      ['text', '문의', 'query', 'input', 'instruction', 'prompt'],
                      ['label', '의도', '주제', 'answer', 'response', 'title'],
                      ['split'],
                    ][i],
                  ].includes(x),
                ) ||
                (fields.value[i] && i < 2 && fields.value[i]) ||
                '',
          )
    showAllFields.value = false
    step.value = 1
  } catch (e) {
    error.value = e.message
  }
}
async function read(event) {
  const f = event.target.files[0]
  if (!f) return
  file.value = f.name
  name.value = f.name.replace(/\.[^.]+$/, '')
  format.value = f.name.split('.').pop().toLowerCase()
  try {
    if (!['csv', 'tsv', 'xlsx', 'json', 'jsonl'].includes(format.value)) throw Error('지원 형식을 확인하세요.')
    text.value = format.value === 'xlsx' ? new Uint8Array(await f.arrayBuffer()) : await f.text()
    parse()
  } catch (e) {
    error.value = e.message
  }
  event.target.value = ''
}
function sample() {
  const samples = {
    classify: '문장,라벨\n제주도는 섬이다.,지리\n제주도는 섬이다.,문화\n한글은 문자다.,문화\n한글은 문자다.,문화',
    chat: '지시,응답\n계절을 나열해 줘.,봄 여름 가을 겨울\n한글로 인사해 줘.,안녕',
    search: '본문,제목\n한강은 서해로 흐른다.,한강\n낙동강은 남해로 흐른다.,낙동강',
    judge: '과제,실행 결과\n인사하기,안녕하세요\n끝인사,또 만나요',
  }
  name.value = spec.value.name + ' 연습'
  file.value = 'sample.csv'
  format.value = 'csv'
  text.value = samples[moduleKey.value]
  parse()
}
function commit() {
  if (!valid.value) return
  const key = adding.value ? id.value : 'local-' + Date.now()
  const info = { id: key, name: name.value.trim(), kind: moduleKey.value, rows: parsed.value }
  const details = { imported: true, key, set: adding.value ? dataset.value.name : info.name }
  const desc = file.value + ' · ' + parsed.value.length + '건 가져오기'
  if (adding.value)
    replace('appended', { ...state.appended, [key]: [...(state.appended[key] || []), ...parsed.value] }, desc, details)
  else replace('added', [info, ...state.added], desc, details)
  go(key)
}
const opts = route.value.split('/')
const ids = opts[2] === 'selection' ? new Set(opts[3]?.split(',').map(Number)) : null
const width = Number(opts[2]),
  overlap = Number(opts[3])
const chunk = Number.isInteger(width) && Number.isInteger(overlap) && width > overlap && overlap >= 0
function initialGoal() {
  if (view.value !== 'export' || chunk) return 0
  if (kind.value === 'chat') return opts[2] === 'prompts' ? 2 : 0
  if (kind.value !== 'search') return 0
  const purpose = { train: 'triples', evaluate: 'evaluate', index: 'index' }[plan.value?.purpose]
  const key = fileGoals.includes(opts[2]) ? opts[2] : purpose || state.exportChoices[id.value] || 'triples'
  return Math.max(0, fileGoals.indexOf(key))
}
const range = ref(''),
  type = ref('jsonl'),
  goal = ref(initialGoal()),
  made = ref(null)
const goals = computed(
  () =>
    ({
      classify: ['분류 학습 데이터', '원본과 변경 사항 보관'],
      search: ['검색 색인용 문서', '학습용 파일', '평가용 파일'],
      chat: ['SFT 대화', '선호 쌍', '지시 모음'],
      judge: ['판정 결과', '독립 검증용 정답', '미판정 과제'],
    })[kind.value] || [],
)
const readiness = computed(() => (isSearch.value ? trainingReadiness(active.value, plan.value) : null))
const leaks = computed(() => (range.value === 'plan' ? readiness.value?.leaks : readiness.value?.allLeaks))
const defaultRange = (g) => (isSearch.value && g ? 'plan' : '')
function scope(g) {
  const choice = g === goal.value ? range.value : defaultRange(g)
  const source = choice === 'plan' ? (g === 2 ? readiness.value.test : readiness.value.training) : active.value
  return source.filter((x) => (!ids || ids.has(x.id)) && (!choice || choice === 'plan' || choice === x.split))
}
const scoped = computed(() => scope(goal.value))
const corpus = computed(() => (isSearch.value ? searchCorpus(active.value) : []))
const queryCount = computed(() => new Set(output.value.map((r) => JSON.stringify([r.split, r.query.trim()]))).size)
const qrels = computed(() => [...new Set(output.value.map((r) => 'qrels/' + r.split + '.tsv'))])
const outsidePlan = computed(() => {
  if (!isSearch.value || !goal.value || range.value === 'plan') return 0
  const included = new Set((goal.value === 1 ? readiness.value.training : readiness.value.test).map((x) => x.id))
  return records.value.filter((r) => !included.has(r.id)).length
})
const hasPairs = computed(() => active.value.some((x) => hasQuery(x) && hasDocument(x)))
const needsSplit = computed(
  () => isSearch.value && range.value === 'plan' && !ids && hasPairs.value && !scoped.value.length,
)
const missingDocuments = computed(() =>
  kind.value === 'search' ? scoped.value.filter((x) => !hasDocument(x) && !eligible(x, goal.value)).length : 0,
)
const onlyZero = computed(() =>
  isSearch.value && goal.value === 2 ? records.value.filter((r) => !hasDocument(r)).length : 0,
)
const conflicts = computed(() =>
  kind.value === 'search' && goal.value === 1 ? scoped.value.filter(conflictingAnswer).length : 0,
)
const preparation = computed(() => {
  if (kind.value === 'judge' && goal.value === 1)
    return report.value.review.length
      ? ['manual/pending', '점수를 보기 전 직접 판정']
      : ['validation', '비교 표본 확인']
  if (kind.value === 'chat' && goal.value === 0 && report.value.ai.length) return ['suggestions', '응답 제안 보기']
  if (kind.value !== 'search') return ['review', '필요한 데이터 준비']
  if (!active.value.length) return ['imports', '문서 가져오기']
  if (needsSplit.value) return ['splits', '분할 준비하기']
  if (!active.value.some(hasQuery))
    return [questionPage.value, questionPage.value === 'queries' ? '질문 만들기' : '문서에서 직접 입력']
  if (!hasPairs.value) return ['data/no-answer', '정답 입력']
  if (!scoped.value.length) return ['data', '문서 다시 선택']
  if (goal.value === 1 && scoped.value.some(hasQuery)) return ['negative', '오답 연결하기']
  return [questionPage.value, questionPage.value === 'queries' ? '질문 만들기' : '문서에서 직접 입력']
})
function eligible(x, g) {
  if (kind.value === 'search' && g === 0) return hasDocument(x) || negativesOf(x).length > 0
  // 원본 분할을 직접 내보낼 때만 정답이 없는 질문의 0점 판정도 보존한다.
  if (kind.value === 'search' && g === 2 && !hasDocument(x)) {
    const current = new Set(negativesOf(x))
    return x.scoredNegatives?.some(({ text }) => current.has(text))
  }
  if (kind.value === 'search') return usable(x, fileGoals[g])
  if (kind.value === 'chat') return !!x.text.trim() && (g === 2 || (!!x.answer?.trim() && (!g || !!x.rejected?.trim())))
  if (kind.value === 'judge') return g === 2 ? !x.verdict : !!x.verdict && (g === 0 || x.source === '독립 판정')
  return g === 1 || !!x.label
}
const records = computed(() => scoped.value.filter((x) => eligible(x, goal.value)))
const evaluation = computed(() => (isSearch.value && goal.value === 2 ? searchEvaluation(records.value) : null))
const output = computed(() => {
  if (isSearch.value && !goal.value) {
    const documents = searchCorpus(records.value)
    if (!chunk) return documents
    return documents.flatMap((x) => {
      const parts = []
      for (let i = 0; i < x.text.length; i += width - overlap) {
        parts.push({ _id: x._id + '-' + parts.length, title: x.title, text: x.text.slice(i, i + width) })
        if (i + width >= x.text.length) break
      }
      return parts
    })
  }
  if (evaluation.value) return evaluation.value.rows
  const graded = isSearch.value && records.value.some((x) => x.relevance != null)
  return records.value.flatMap((x) => {
    const basic = {
      id: x.id,
      split: x.split,
      source: x.synthetic ? 'synthetic' : x.origin?.startsWith('AI ') ? 'helper' : x.origin || '원본',
    }
    const g = goal.value
    if (kind.value === 'search') {
      if (x.synthetic ?? x.origin === 'AI 제안 · 예시') basic.source = 'synthetic'
      const answers = Object.fromEntries(
        negativesOf(x).map((answer, i) => [i ? 'negative_' + (i + 1) : 'negative', answer]),
      )
      return [
        { ...basic, query: x.query, positive: x.text, ...answers, ...(graded && { relevance: x.relevance ?? 1 }) },
      ]
    }
    if (kind.value === 'chat') {
      if (g === 2 && x.synthetic) basic.source = '원본'
      const messages = x.messages?.length
        ? x.messages.map((m) =>
            m.from ? { role: { human: 'user', gpt: 'assistant' }[m.from] || m.from, content: m.value } : { ...m },
          )
        : []
      const user = messages.find((m) => m.role === 'user')
      if (user) user.content = x.text
      else messages.push({ role: 'user', content: x.text })
      if (messages.at(-1).role === 'assistant') messages.at(-1).content = x.answer
      else messages.push({ role: 'assistant', content: x.answer })
      return [
        {
          ...basic,
          ...(g === 1
            ? { prompt: x.text, chosen: x.answer, rejected: x.rejected }
            : g === 2
              ? { instruction: x.text }
              : { messages }),
        },
      ]
    }
    if (kind.value === 'judge')
      return [{ ...basic, task: x.text, response: x.answer, verdict: x.verdict || '', source: x.source || '' }]
    return [{ ...basic, text: x.text, label: x.label, ...(g ? { original: x.raw } : {}) }]
  })
})
function count(g) {
  if (g === goal.value && !chunk) return output.value.length
  const items = scope(g).filter((x) => eligible(x, g))
  if (isSearch.value && g === 0) return searchCorpus(items).length
  if (isSearch.value && g === 2) return searchEvaluation(items).rows.length
  return items.length
}
const counts = computed(() => goals.value.map((_, i) => count(i)))
const beir = computed(() => kind.value === 'search' && goal.value === 2 && type.value === 'zip')
watch(
  goal,
  (value, previous) => {
    if (kind.value === 'search') range.value = defaultRange(value)
    if (kind.value === 'search' && view.value === 'export' && (!chunk || previous !== undefined))
      state.exportChoices[id.value] = fileGoals[value]
    type.value = kind.value === 'search' && value === 2 ? 'zip' : 'jsonl'
  },
  { immediate: true },
)
watch([range, type, goal, records], () => (made.value = null))
function make() {
  const arr = output.value
  if (!arr.length || evaluation.value?.conflict) return
  if (beir.value) {
    made.value = record(
      'BEIR 평가 세트 · 질문 ' + fmt(queryCount.value) + '개 · 검색 문서 ' + fmt(corpus.value.length) + '개',
      {
        file: dataset.value.name + '-beir.zip',
        beir: true,
        searchGoal: 'evaluate',
        body: JSON.stringify({ rows: arr, corpus: corpus.value }),
      },
    )
    return
  }
  const keys = [...new Set(arr.flatMap(Object.keys))]
  const esc = (v) => {
    const str = typeof v === 'string' ? v : JSON.stringify(v ?? '')
    return '"' + (/^[=+@\-\t\r]/.test(str) ? "'" : '') + str.replaceAll('"', '""') + '"'
  }
  const body =
    type.value === 'jsonl'
      ? arr.map((x) => JSON.stringify(x)).join('\n') + '\n'
      : '\uFEFF' + keys.join(',') + '\r\n' + arr.map((x) => keys.map((k) => esc(x[k])).join(',')).join('\r\n')
  made.value = record(goals.value[goal.value] + ' · ' + fmt(arr.length) + '건 생성', {
    searchGoal: kind.value === 'search' ? fileGoals[goal.value] : undefined,
    file: dataset.value.name + '-' + goal.value + '.' + type.value,
    body,
  })
}
</script>
<template>
  <section v-if="id === 'new' || adding" class="panel box">
    <h2>{{ spec.name }} 데이터 {{ adding ? '추가' : '가져오기' }}</h2>
    <div class="steps">
      <span
        v-for="(label, i) in ['파일 선택', '형식 확인', '열 연결', '가져오기']"
        :key="i"
        :aria-current="i === step ? 'step' : undefined"
        :class="{ purple: step === i }"
        ><Check v-if="step > i" /><template v-else>{{ i + 1 }}.</template> {{ label }}</span
      >
    </div>
    <template v-if="!step">
      <div class="seg">
        <button
          :aria-pressed="source === 'local'"
          @click="
            () => {
              source = 'local'
              error = ''
            }
          "
        >
          로컬 파일</button
        ><button
          :aria-pressed="source === 'hub'"
          @click="
            () => {
              source = 'hub'
              error = ''
            }
          "
        >
          Hugging Face · 예시
        </button>
      </div>
      <div class="form" v-if="source === 'hub'">
        <p>외부 요청 없이 내장 예시로 저장소의 분할을 가져오는 과정입니다.</p>
        <label
          >예시 저장소<select v-model="repository" @change="subset = 'train'">
            <option value="">기본 예시</option>
            <option v-for="d in examples" :key="d.id" :value="d.id">example/{{ d.id }} · {{ d.name }}</option>
          </select></label
        >
        <label
          >가져올 분할<select v-model="subset">
            <option v-for="(n, k) in splitNames" :key="k" :value="k">
              {{ n }} ·
              {{
                (examples.find((d) => d.id === repository) || examples[0]).rows.filter((r) => r.split === k).length
              }}건
            </option>
          </select></label
        >
        <button class="primary" @click="importSubset">분할 미리보기</button>
      </div>
      <template v-else>
        <label class="upload"
          ><FileUp /><b>이 기기에서 파일 선택</b><small>CSV · TSV · XLSX 첫 시트 · JSONL · JSON 배열</small
          ><input type="file" accept=".csv,.tsv,.xlsx,.jsonl,.json" @change="read"
        /></label>
        <p>이 브라우저에만 저장합니다. 민감한 정보가 없는 작은 연습용 파일을 사용하세요.</p>
        <button class="btn" @click="sample">예시 파일로 연습</button></template
      >
    </template>
    <template v-else-if="step === 1">
      <p>{{ file }} · {{ fmt(rows.length) }}행 · {{ fields.length }}열</p>
      <p v-if="format === 'xlsx'">XLSX · 첫 번째 시트의 값만 읽습니다.</p>
      <select v-else v-model="format" @change="parse" aria-label="파일 형식">
        <option v-for="f in ['csv', 'tsv', 'jsonl', 'json']" :key="f">{{ f }}</option>
      </select>
      <pre>{{ JSON.stringify(rows.slice(0, 2), null, 2) }}</pre>
    </template>
    <div v-else-if="step === 2" class="form">
      <small v-if="isSearch">본문과 질문이 맞게 연결됐는지 확인하세요. 문서만 있는 파일도 가져올 수 있습니다.</small>
      <label
        v-for="(label, i) in labels"
        :key="label"
        v-show="!isSearch || i < 2 || mapping[i] || suggested[label] || showAllFields"
        >{{ fieldName(label) }} {{ !i || (i === 1 && moduleKey === 'classify') ? '(필수)' : '' }}
        <select v-model="mapping[i]">
          <option value="">사용 안 함</option>
          <option v-for="f in fields" :key="f">{{ f }}</option>
        </select>
      </label>
      <button
        v-if="hasExtraFields"
        class="text purple"
        :aria-expanded="showAllFields"
        @click="showAllFields = !showAllFields"
      >
        {{ showAllFields ? '연결하지 않은 열 접기' : '분할·질문·점수·오답 등 추가 열 연결' }}<ChevronRight />
      </button>
      <small v-if="moduleKey === 'classify'"
        >분할이 없거나 train, test, validation 외의 값이면 학습으로 지정합니다.</small
      >
      <template v-if="isSearch">
        <small v-if="links.관련도"
          >0점은 오답, 1~3점은 정답입니다. 0과 1 사이 소수는 0.5부터 정답으로 처리합니다.</small
        >
        <small>분할이 비어 있으면 학습으로 가져옵니다. dev와 val은 검증, eval은 테스트로 가져옵니다.</small>
        <div class="sample" v-if="needsConfirmation || judgments.error" role="alert">
          <p v-if="judgments.error">{{ judgments.error }}</p>
          <p v-if="ignored.length">연결하지 않은 항목 · {{ ignored.map(fieldName).join(', ') }}</p>
          <button v-if="ignored.length" class="text" @click="mapping = Object.values(suggested)">추천 연결 복원</button>
          <p v-if="unknownSplitCount">분할을 알 수 없는 {{ fmt(unknownSplitCount) }}행은 학습으로 가져옵니다.</p>
          <label v-if="needsConfirmation && !judgments.error" class="option">
            <input type="checkbox" v-model="confirmed" />이 설정으로 계속하기
          </label>
        </div>
      </template>
      <p v-if="moduleKey === 'search' && valid && parsed.some((x) => !hasDocument(x))">
        정답 문서가 없는 질문 {{ parsed.filter((x) => !hasDocument(x)).length }}건은 가져온 뒤 진단에서 보완할 수
        있습니다.
      </p>
      <p v-if="!valid && !judgments.error && (!needsConfirmation || confirmed)">
        필수 값의 빈칸과 중복으로 연결한 필드를 확인하세요.
      </p>
    </div>
    <template v-else
      ><label v-if="!adding" class="input">이름<input v-model="name" /></label>
      <p>
        {{ adding ? dataset.name : name }}에 {{ fmt(parsed.length) }}건을 추가하고 바로 진단합니다. 수정은 별도 승인을
        거칩니다.
      </p>
      <p v-if="isSearch" class="sample">
        원본 {{ fmt(rows.length) }}행 · 질문
        {{ fmt(new Set(parsed.filter(hasQuery).map((x) => x.query.trim())).size) }}개 · 정답
        {{ fmt(parsed.filter((x) => hasQuery(x) && hasDocument(x)).length) }}건
        <template v-if="links.관련도"> · 원본 0점 {{ fmt(judgments.negativeCount) }}건</template>
        <small v-if="links.관련도"
          >같은 분할의 같은 질문에 오답을 연결했습니다. 정답이 없는 질문은 보완 전까지 학습에서 제외합니다.</small
        >
      </p>
      <div v-for="x in parsed.slice(0, 3)" class="entry" :key="x.id">
        {{ x.text.slice(0, 100) || '정답 문서 없음' }}
        <template v-if="moduleKey === 'search'">
          <small v-if="x.query"
            >{{ splitNames[x.split] }} · 질문 {{ x.query }} <template v-if="x.answer"> · 답 {{ x.answer }}</template
            ><template v-if="x.relevance"> · {{ x.relevance }}점</template> · 오답 {{ negativesOf(x).length }}개</small
          >
          <small v-else-if="x.title">{{ x.title }}</small> </template
        ><template v-else> · {{ x.label || x.answer }}</template>
        <small v-if="isSearch && x.scoredNegatives?.length">0점 · {{ x.scoredNegatives[0].text.slice(0, 100) }}</small>
      </div>
    </template>
    <p role="alert" v-if="error">{{ error }}</p>
    <div class="actions">
      <button class="btn" @click="step ? (step--, (error = '')) : go(adding ? id : 'home')">이전</button
      ><button v-if="step && step < 3" class="primary" :disabled="!!error || (step === 2 && !valid)" @click="step++">
        다음<ArrowRight /></button
      ><button v-if="step === 3" class="primary" :disabled="!name.trim() && !adding" @click="commit">
        가져오고 진단하기
      </button>
    </div>
  </section>
  <div class="layout" v-else>
    <section class="panel box">
      <h2>{{ kind === 'search' ? '내보낼 목적 선택' : '어디에 사용할까요?' }}</h2>
      <p>{{ ids ? '선택한 ' + ids.size + '건' : '휴지통을 제외한 데이터' }}에서 가져옵니다.</p>
      <label v-for="(name, i) in goals" :key="i" class="option" :class="{ picked: goal === i }">
        <input type="radio" v-model="goal" :value="i" name="format" />
        <div>
          <b>{{ name }}</b
          ><small v-if="kind === 'search'">{{
            ['같은 문서를 하나로 합침', '학습 질문 · 정답 · 오답', '평가 질문 · 문서 · 관련도'][i]
          }}</small>
        </div>
        <span class="badge" :class="counts[i] ? 'green' : 'amber'"
          >{{ isSearch ? ['문서 ', '학습 쌍 ', '판정 '][i] : '' }}{{ fmt(counts[i]) }}건</span
        >
      </label>
      <small v-if="kind === 'judge' && goal === 1"
        >점수를 보기 전 직접 판정한 실행만 포함합니다. 가져온 판정과 점수 참고·채택 건은 제외합니다.</small
      >
      <div v-if="conflicts" class="sample">
        정답과 같은 오답이 있는 {{ fmt(conflicts) }}건은 제외했습니다.
        <button class="text wide" @click="jump('data/wrong')">정답과 오답 확인<ChevronRight /></button>
      </div>
      <div v-if="missingDocuments" class="sample">
        정답 문서가 없는 {{ fmt(missingDocuments) }}건은 제외했습니다.<button
          class="text wide"
          @click="jump('data/no-answer')"
        >
          정답 입력<ChevronRight />
        </button>
      </div>
      <div v-if="onlyZero" class="sample">
        질문 {{ fmt(onlyZero) }}개는 정답 없이 0점 판정만 포함됩니다. 이번 계획의 학습과 평가에서는 제외됩니다.
        <button class="text wide" @click="jump('data/no-answer')">정답 입력<ChevronRight /></button>
      </div>
      <div v-if="evaluation?.conflict" class="sample" role="alert">
        ‘{{ evaluation.conflict.query.slice(0, 70) }}’의 같은 문서에 서로 다른 관련도가 있습니다. 점수를 확인한 뒤 다시
        내보내세요.
        <button class="text wide" @click="jump('data')">데이터 확인<ChevronRight /></button>
      </div>
      <div v-if="!records.length && !conflicts && !missingDocuments" class="sample">
        <template v-if="needsSplit">
          {{ goal === 2 ? '평가' : '학습' }}에 사용할 질문이 없습니다. 질문과 정답을 확인하고 분할을 준비하세요.
        </template>
        <template v-else-if="isSearch && range === 'plan' && !hasPairs">
          질문과 정답 문서가 모두 있어야 이번 계획에 포함됩니다.
        </template>
        <template v-else>{{
          scoped.length
            ? '조건에 맞는 데이터가 없습니다.'
            : '선택한 범위에 데이터가 없습니다. 분할이나 선택 범위를 확인하세요.'
        }}</template
        ><button class="text wide" @click="jump(preparation[0])">{{ preparation[1] }}<ChevronRight /></button>
      </div>
      <template v-if="records.length"
        ><h3>첫 행 미리보기</h3>
        <pre>{{ JSON.stringify(output[0], null, 2).slice(0, 750) }}</pre>
      </template>
    </section>
    <section class="panel box form">
      <h2>내보내기 범위</h2>
      <label v-if="['classify', 'search'].includes(kind)"
        >{{ isSearch && goal ? '질문 범위' : '분할'
        }}<select v-model="range">
          <option v-if="isSearch && goal" value="plan">이번 계획의 {{ goal === 2 ? '평가' : '학습' }} 질문만</option>
          <option value="">전체 분할</option>
          <option v-for="(n, k) in splitNames" :key="k" :value="k">
            {{ isSearch && goal ? '원본 분할 · ' : '' }}{{ n }}
          </option>
        </select></label
      >
      <small v-if="isSearch && range === 'plan'"
        >학습 화면에서 지정한 용도와 자동 검증 분리를 반영합니다. 파일의 분할 이름은 원본을 유지합니다.</small
      >
      <div v-if="isSearch && goal && leaks.length" role="alert" class="sample">
        {{ range === 'plan' ? '서로 다른 용도' : '여러 분할' }}에 같은 질문이나 정답이 {{ fmt(leaks.length) }}묶음
        있습니다. 평가 결과가 실제보다 높아질 수 있습니다.
        <button class="text wide" @click="jump('splits')">분할 확인<ChevronRight /></button>
      </div>
      <small v-if="outsidePlan" role="alert"
        >이번 {{ goal === 2 ? '평가' : '학습' }} 계획에 없는 질문 {{ fmt(outsidePlan) }}행도 포함됩니다.</small
      >
      <label
        >파일 형식<select v-model="type">
          <option v-if="kind === 'search' && goal === 2" value="zip">BEIR · ZIP</option>
          <option value="jsonl">JSONL</option>
          <option value="csv">CSV</option>
        </select></label
      >
      <template v-if="beir">
        <b>평가 질문 {{ fmt(queryCount) }}개 · 검색 문서 {{ fmt(corpus.length) }}개</b>
        <small>질문 범위와 관계없이 검색 대상은 전체 문서입니다. 정답표는 분할별로 나눕니다.</small>
        <small
          >corpus.jsonl · queries.jsonl<template v-if="qrels.length"> · {{ qrels.join(' · ') }}</template></small
        >
      </template>
      <b v-else>대상 {{ fmt(scoped.length) }}건 · 제외 {{ fmt(scoped.length - records.length) }}건</b>
      <small v-if="chunk && !goal">청크 {{ width }}자 · 겹침 {{ overlap }}자</small>
      <small v-if="(kind !== 'search' || goal === 1) && (report.manual || report.held)"
        >데이터셋에 검토 항목이 남아 있습니다. 조건을 만족하는 항목은 현재 값으로 포함합니다.</small
      >
      <button class="primary" :disabled="!output.length || !!evaluation?.conflict" @click="make">
        {{ fmt(output.length) }}{{ beir ? '개 판정 ZIP 만들기' : '행 파일 만들기' }}
      </button>
      <template v-if="made"
        ><b><Check /> {{ made.file }}</b
        ><button class="btn" @click="download(made)"><Download />파일 받기</button></template
      >
      <button class="text" @click="jump('history')">작업 기록에서 다시 받기<ArrowRight /></button>
    </section>
  </div>
</template>
