<!-- 전체 데이터 탐색 · 편집 · 분할과 복구 -->
<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { Search, ChevronLeft, ChevronRight, Trash2, RotateCcw } from '@lucide/vue'
import { alignSplits } from './helper'
import SearchSplits from './SearchSplits.vue'
import NextReview from './NextReview.vue'
import { conflictingAnswer, hasDocument, hasQuery, negativesOf } from './searchFlow'
import {
  state,
  active,
  all,
  trash,
  report,
  kind,
  id,
  view,
  route,
  update,
  patch,
  splitNames,
  totals,
  go,
  jump,
  fmt,
  clean,
} from './store'
const bin = view.value === 'trash'
const search = kind.value === 'search'
const segment = route.value.split('/')[2]
const reviewFilter =
  search && view.value === 'data' && ['wrong', 'no-query', 'no-answer'].includes(segment) ? segment : ''
const source = computed(() => (bin ? trash.value : active.value))
const checked = ref([]),
  term = ref(''),
  filter = ref(reviewFilter),
  label = ref(''),
  page = ref(0),
  split = ref(''),
  newLabel = ref('')
const edit = ref(null),
  drawer = ref(),
  width = ref(500),
  overlap = ref(50)
const field = id.value + (bin ? '-trash' : '-list')
// 진단에서 들어온 목록은 이전 검색 조건에 가리지 않고, 원래의 목록 상태도 바꾸지 않는다.
const saved = !reviewFilter && state.filters[field]
if (saved) {
  term.value = saved.term
  filter.value = saved.filter
  label.value = saved.label
  page.value = saved.page
}
watch([term, filter, label, page], () => {
  if (reviewFilter) return
  state.filters[field] = { term: term.value, filter: filter.value, label: label.value, page: page.value }
})
const group = computed(() => report.value.leaks)
const conflict = computed(() => new Set(report.value.conflicts.flat().map((r) => r.id)))
function matchesFilter(row) {
  if (filter.value === 'wrong') return conflictingAnswer(row)
  if (filter.value === 'no-answer') return !hasDocument(row)
  if (filter.value === 'no-query') return hasDocument(row) && !hasQuery(row)
  if (filter.value === 'conflict') return conflict.value.has(row.id)
  return !filter.value || row.split === filter.value
}
const filtered = computed(() =>
  source.value.filter(
    (r) =>
      (!term.value ||
        (r.text + ' ' + r.title + ' ' + r.answer + ' ' + r.query + ' #' + r.id)
          .toLowerCase()
          .includes(term.value.toLowerCase())) &&
      matchesFilter(r) &&
      (!label.value || r.label === label.value),
  ),
)
const visible = computed(() => filtered.value.slice(page.value * 12, page.value * 12 + 12))
const selected = computed(() => filtered.value.filter((r) => checked.value.includes(r.id)))
watch([term, filter, label], () => {
  checked.value = []
  page.value = 0
})
watch(
  filtered,
  (v) => {
    page.value = Math.min(page.value, Math.max(0, Math.ceil(v.length / 12) - 1))
    const visibleIds = new Set(v.map((r) => r.id))
    checked.value = checked.value.filter((id) => visibleIds.has(id))
  },
  { immediate: true },
)
function show(r) {
  edit.value = { ...r }
  if (search) edit.value.moreNegatives = [...(r.moreNegatives ?? negativesOf(r).slice(1))]
  drawer.value.showModal()
}
const draftAnswers = computed(() => [edit.value.negative, ...edit.value.moreNegatives].filter((t) => t?.trim()))
const sameAsDocument = (text) => !!text?.trim() && clean(text) === clean(edit.value.text)
const matchingCount = computed(() => draftAnswers.value.filter(sameAsDocument).length)
function setAnswers(answers) {
  edit.value.negative = answers[0] || ''
  edit.value.moreNegatives = answers.slice(1)
}
function removeMatching() {
  setAnswers(draftAnswers.value.filter((text) => !sameAsDocument(text)))
}
onMounted(() => {
  const row = all.value.find((r) => r.id === Number(segment))
  if (row) show(row)
})
function save() {
  const row = edit.value
  const orig = all.value.find((r) => r.id === row.id)
  if (search) {
    setAnswers(draftAnswers.value)
    const changedQuestion = row.query !== orig.query
    if (changedQuestion) delete row.skipAI
    row.synthetic = changedQuestion ? false : (orig.synthetic ?? orig.origin === 'AI 제안 · 예시')
    if (changedQuestion || JSON.stringify(negativesOf(row)) !== JSON.stringify(negativesOf(orig))) delete row.decision
  }
  if (row.text !== orig.text || row.answer !== orig.answer) {
    delete row.decision
    if (kind.value === 'judge') {
      row.verdict = ''
      row.source = ''
      row.score = undefined
      row.disputed = false
      delete row.second
    }
  }
  patch(row, { origin: '사람 수정' }, '#' + row.id + ' 편집')
  drawer.value.close()
}
function bulk(values, text) {
  update(
    selected.value.length + '건 ' + text,
    selected.value.map((r) => ({ ...r, ...values })),
  )
  checked.value = []
  newLabel.value = ''
}
const chunks = computed(() => {
  if (
    !Number.isInteger(width.value) ||
    !Number.isInteger(overlap.value) ||
    width.value <= overlap.value ||
    width.value < 1 ||
    overlap.value < 0
  )
    return []
  const t = source.value[0]?.text || '',
    result = []
  for (let i = 0; i < t.length; i += width.value - overlap.value) {
    result.push(t.slice(i, i + width.value))
    if (i + width.value >= t.length) break
  }
  return result
})
function mergeSplits() {
  update('겹치는 묶음의 분할 통일', alignSplits(group.value))
}
</script>
<template>
  <SearchSplits v-if="view === 'splits' && search" @show="show" />
  <template v-else-if="view === 'splits'">
    <div class="three">
      <div class="panel stat" v-for="(n, k) in splitNames" :key="k">
        <b>{{ n }}</b
        ><strong>{{ fmt(active.filter((x) => x.split === k).length) }}<em>건</em></strong>
      </div>
    </div>
    <section class="panel box">
      <h2>서로 다른 분할에 같은 문장 {{ group.length }}묶음</h2>
      <p>
        테스트가 포함된 묶음은 테스트로, 나머지는 검증으로 모읍니다. 원본 분할을 직접 바꾸려면 데이터 목록에서 여러 행을
        선택하세요.
      </p>
      <div class="cluster">
        <button class="primary" :disabled="!group.length" @click="mergeSplits">분할 {{ group.length }}묶음 통일</button
        ><button class="btn" @click="jump('training')">학습 계획 확인</button>
      </div>
      <button v-for="g in group" :key="g[0].id" class="option" @click="show(g[0])">
        <div>
          {{ g[0].text.slice(0, 90)
          }}<small>{{ g.map((x) => '#' + x.id + ' ' + splitNames[x.split]).join(' · ') }}</small>
        </div>
        <ChevronRight />
      </button>
    </section>
  </template>
  <div v-else-if="view === 'corpus'" class="layout">
    <section class="panel box">
      <h2>코퍼스 · 문서 {{ active.length }}개</h2>
      <p>첫 문서 청크 미리보기 · 글자 수 기준</p>
      <div class="sample" v-for="(c, i) in chunks" :key="i">
        <small>청크 {{ i + 1 }} · {{ c.length }}자</small>{{ c }}
      </div>
    </section>
    <section class="panel box form">
      <h2>문서 나누기</h2>
      <label>청크 길이<input type="number" min="1" v-model.number="width" /></label>
      <label>겹치는 길이<input type="number" min="0" v-model.number="overlap" /></label>
      <p v-if="!chunks.length">겹치는 길이를 청크보다 작게 입력하세요.</p>
      <button class="primary" :disabled="!chunks.length" @click="go(id + '/export/' + width + '/' + overlap)">
        청크 내보내기
      </button>
      <button class="btn" @click="jump('queries')">질문 만들기</button>
    </section>
  </div>
  <template v-else>
    <div class="panel">
      <div class="inset cluster filters">
        <label class="input grow"
          ><Search /><input
            :placeholder="search ? '질문, 본문, 제목, 번호 검색' : '본문, 제목, 번호 검색'"
            v-model="term"
        /></label>
        <select v-model="filter" aria-label="분할 및 문제 필터">
          <option value="">전체 분할</option>
          <option v-for="(v, k) in splitNames" :value="k" :key="k">{{ v }}</option>
          <option v-if="kind === 'classify' && !bin" value="conflict">라벨 충돌</option>
          <option v-if="search && !bin" value="no-answer">정답 문서 없음</option>
          <option v-if="search && !bin" value="wrong">정답과 같은 오답</option>
          <option v-if="search && !bin" value="no-query">질문 없는 문서</option>
        </select>
        <select v-if="source.some((r) => r.label)" v-model="label" aria-label="라벨 필터">
          <option value="">전체 라벨</option>
          <option v-for="[k] in totals(source, 'label').filter(([l]) => l !== '미지정')" :key="k">{{ k }}</option>
        </select>
      </div>
      <div v-if="search && ['wrong', 'no-query', 'no-answer'].includes(filter)" class="cluster strip">
        {{
          filter === 'wrong'
            ? '문서를 열고 정답과 일치하는 오답만 빼거나 수정하세요.'
            : filter === 'no-answer'
              ? '질문을 열고 정답이 되는 문서의 본문을 입력하세요.'
              : '문서를 열고 이 글이 정답이 되는 질문을 입력하세요.'
        }}
        <button class="text" @click="jump('overview')">진단으로 돌아가기</button>
      </div>
      <div class="cluster strip">
        <label
          ><input
            type="checkbox"
            :checked="!!visible.length && visible.every((r) => checked.includes(r.id))"
            @change="checked = $event.target.checked ? visible.map((r) => r.id) : []"
          />
          현재 페이지</label
        >
        <button @click="checked = filtered.map((r) => r.id)">검색 결과 {{ fmt(filtered.length) }}건 선택</button>
        <button v-if="checked.length" @click="checked = []">선택 해제</button>
        <button
          v-if="!bin && filtered.length !== active.length && filtered.length"
          class="text"
          @click="go(id + '/export/selection/' + filtered.map((r) => r.id).join(','))"
        >
          검색 결과만 내보내기
        </button>
      </div>
      <div class="cluster inset bulk" v-if="selected.length">
        <b>{{ selected.length }}건</b>
        <template v-if="!bin">
          <template v-if="kind === 'classify'"
            ><input v-model="newLabel" placeholder="새 라벨" size="8" /><button
              class="btn"
              :disabled="!newLabel.trim()"
              @click="bulk({ label: newLabel.trim() }, '라벨 변경')"
            >
              라벨 적용
            </button></template
          >
          <select v-model="split" aria-label="새 분할">
            <option value="">분할 선택</option>
            <option v-for="(v, k) in splitNames" :key="k" :value="k">{{ v }}</option>
          </select>
          <button class="btn" :disabled="!split" @click="bulk({ split }, '분할 이동')">이동</button>
          <button class="btn" @click="bulk({ trash: true }, '휴지통으로 이동')"><Trash2 />제외</button>
          <button class="btn" @click="go(id + '/export/selection/' + checked.join(','))">
            선택 내보내기
          </button></template
        >
        <button v-else class="btn" @click="bulk({ trash: false }, '복원')"><RotateCcw />복원</button>
      </div>
      <div class="entry" v-for="r in visible" :key="r.id">
        <input type="checkbox" :value="r.id" v-model="checked" :aria-label="'행 ' + r.id" />
        <button class="record" @click="show(r)">
          <span>#{{ r.id }}</span>
          <div class="grow">
            <div v-if="search" class="query-line">
              <b>{{ hasQuery(r) ? r.query : '질문 없음' }}</b>
              <span v-if="conflictingAnswer(r)" class="badge amber">정답과 같은 오답</span>
            </div>
            {{ r.text.slice(0, 120) || (search ? '정답 문서 없음' : '빈 문장')
            }}<small>{{ [r.title, splitNames[r.split], r.origin].filter(Boolean).join(' · ') }}</small>
          </div>
          <span v-if="r.label || r.verdict" class="badge">{{ r.label || r.verdict }}</span
          ><ChevronRight />
        </button>
      </div>
      <div class="empty" v-if="reviewFilter && !visible.length && filter === reviewFilter && !label && !term">
        이 목록에서 확인할 항목이 없습니다.<NextReview />
      </div>
      <div class="empty" v-else-if="!visible.length">
        {{ bin ? '휴지통에 표시할 항목이 없습니다.' : '일치하는 데이터가 없습니다.' }}
      </div>
      <div class="line inset">
        <button class="btn" :disabled="!page" @click="page--"><ChevronLeft />이전</button>{{ page + 1 }} /
        {{ Math.max(1, Math.ceil(filtered.length / 12))
        }}<button class="btn" :disabled="(page + 1) * 12 >= filtered.length" @click="page++">
          다음<ChevronRight />
        </button>
      </div>
    </div>
  </template>
  <dialog ref="drawer" class="drawer" @click.self="drawer.close()">
    <div class="box form" v-if="edit">
      <div class="line">
        <h2>#{{ edit.id }} 상세</h2>
        <button class="btn" @click="drawer.close()">닫기</button>
      </div>
      <label>{{ search && hasQuery(edit) ? '정답 문서 본문' : '본문' }}<textarea rows="6" v-model="edit.text" /></label>
      <label v-if="kind === 'classify'">라벨<input v-model="edit.label" /></label>
      <template v-if="search">
        <label>제목<input v-model="edit.title" /></label>
        <label>질문 (질의)<input v-model="edit.query" /></label>
        <label v-if="edit.answer || edit.raw?.답">짧은 답<input v-model="edit.answer" /></label>
        <div v-if="matchingCount" class="matching">
          <b>정답 본문과 같은 오답이 {{ matchingCount }}개 있어요.</b>
          <p>오답 목록에서만 뺍니다. 아래 저장 버튼을 누르면 반영됩니다.</p>
          <button class="btn" @click="removeMatching">같은 오답만 빼기</button>
        </div>
        <label
          >오답 1 (하드 네거티브) {{ sameAsDocument(edit.negative) ? '· 정답과 같음' : '' }}
          <textarea v-model="edit.negative" rows="3" />
        </label>
        <label v-for="(value, i) in edit.moreNegatives" :key="i"
          >오답 {{ i + 2 }} {{ sameAsDocument(value) ? '· 정답과 같음' : '' }}
          <textarea v-model="edit.moreNegatives[i]" rows="3" />
        </label>
        <div class="cluster">
          <button class="btn" @click="edit.moreNegatives.push('')">오답 추가</button>
          <small>빈 오답은 저장할 때 빠집니다.</small>
        </div>
        <small v-if="!hasQuery(edit) && draftAnswers.length">질문이 없으면 오답을 학습에 쓰지 않습니다.</small>
      </template>
      <label v-if="['chat', 'judge'].includes(kind)">응답<textarea v-model="edit.answer" rows="5" /></label>
      <p v-if="kind === 'judge'">본문이나 응답을 수정하면 기존 판정과 점수가 초기화됩니다.</p>
      <label
        >분할<select v-model="edit.split">
          <option v-for="(v, k) in splitNames" :key="k" :value="k">{{ v }}</option>
        </select></label
      >
      <button class="primary" :disabled="!edit.text.trim()" @click="save">이 항목만 저장</button>
      <details v-if="kind !== 'judge' || edit.verdict">
        <summary>가져온 원본 확인</summary>
        <pre>{{ JSON.stringify(edit.raw, null, 2) }}</pre>
      </details>
    </div>
  </dialog>
</template>
<style scoped>
.query-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
  margin-bottom: 6px;
}
.entry .record .query-line .badge {
  max-width: 100%;
}
.matching {
  padding: 14px;
  border-radius: 10px;
  background: #fff6df;
}
.matching p {
  margin: 5px 0 10px;
}
</style>
