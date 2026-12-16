<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowLeft, Check } from '@lucide/vue'
import { active, fmt, jump, route, state, update } from './store'
import NextReview from './NextReview.vue'
import { documentChecks, previewDocument } from './documentChecks'

const key = computed(() => route.value.split('/')[2] || 'repeats')
const check = computed(() => documentChecks(active.value).find((item) => item.key === key.value))
const enabled = ref(new Set())
const selected = ref(new Set())
const page = ref(0)
const perPage = 6
const applied = ref(null)
const changed = computed(() => (applied.value && !applied.value.undone ? Object.keys(applied.value.before).length : 0))
watch(
  check,
  (value) => {
    enabled.value = new Set(value?.patterns.map(([pattern]) => pattern))
    selected.value = new Set()
    page.value = 0
  },
  { immediate: true },
)
const previews = computed(() =>
  (check.value?.items || [])
    .map((item) => previewDocument(item, enabled.value))
    .filter((item) => item.edits.length && item.after.trim()),
)
watch(previews, () => {
  selected.value = new Set()
  page.value = 0
})
const visible = computed(() => previews.value.slice(page.value * perPage, (page.value + 1) * perPage))
const targets = computed(() => previews.value.filter((item) => selected.value.has(item.row.id)))
function apply() {
  if (!targets.value.length) return
  const rows = targets.value.map(({ row, after }) => ({ ...row, text: after }))
  update(check.value.title + ' 정리 · 문서 ' + fmt(rows.length) + '건', rows)
  applied.value = state.events[0]
}
// 가까운 두 변경점을 하나의 문맥으로 보여 준다.
function excerpts(item) {
  const { text } = item.row
  const groups = []
  for (const edit of item.edits) {
    const start = Math.max(0, edit.start - 35)
    const end = Math.min(text.length, edit.end + 35)
    const previous = groups.at(-1)
    if (previous && previous.end >= start) {
      previous.end = end
      previous.edits.push(edit)
    } else groups.push({ start, end, edits: [edit] })
  }
  return groups.map(({ start, end, edits }) => {
    let cursor = start
    const pieces = []
    for (const edit of edits) {
      const before = text.slice(cursor, edit.start)
      pieces.push({ before, original: text.slice(edit.start, edit.end), replacement: edit.replacement })
      cursor = edit.end
    }
    return { prefix: start ? '…' : '', pieces, suffix: text.slice(cursor, end) + (end < text.length ? '…' : '') }
  })
}
</script>
<template>
  <section class="panel box documents" v-if="check">
    <button class="text" @click="jump('overview')"><ArrowLeft />진단으로 돌아가기</button>
    <h2>{{ check.title }} 검토 · 문서 {{ fmt(check.items.length) }}건</h2>
    <p>{{ check.impact }}</p>
    <div v-if="changed" class="done" role="status">
      <Check />{{ fmt(changed) }}건을 변경했습니다.
      <button class="text" @click="jump('history')">변경 이력과 복구</button>
    </div>
    <template v-if="check.items.length">
      <h3>{{ key === 'repeats' ? '본문에서 뺄 문구를 선택하세요' : '적용할 글자 정리 규칙을 선택하세요' }}</h3>
      <p v-if="key === 'repeats'">
        서로 다른 문서 3개 이상에서 첫머리나 끝에 같은 줄이 반복됩니다. 출처와 저작권 표시 등 남길 문구는 선택을
        해제하세요.
      </p>
      <p v-else>
        잘못 읽힌 글자는 되돌립니다. �는 원래 글자를 알 수 없어 기호만 지웁니다. 문장이 어색하면 직접 편집하세요.
      </p>
      <label v-for="[pattern, n] in check.patterns" :key="pattern" class="pattern">
        <input type="checkbox" v-model="enabled" :value="pattern" />
        <span>{{ pattern }}</span
        ><b>{{ fmt(n) }}건</b>
      </label>
      <div class="selection">
        <div>
          <h3>수정할 문서 선택</h3>
          <small>한 문서에 여러 규칙이 겹쳐도 한 번만 셉니다. 규칙을 바꾸면 문서 선택이 풀립니다.</small>
        </div>
        <div class="cluster">
          <button class="btn" :disabled="!previews.length" @click="selected = new Set(previews.map((x) => x.row.id))">
            전체 {{ fmt(previews.length) }}건 선택
          </button>
          <button class="text" :disabled="!selected.size" @click="selected = new Set()">선택 해제</button>
        </div>
      </div>
      <p v-if="!previews.length">위에서 적용할 규칙을 한 가지 이상 선택하세요.</p>
      <article v-for="item in visible" :key="item.row.id">
        <div class="line">
          <label
            ><input type="checkbox" v-model="selected" :value="item.row.id" />
            <b>#{{ item.row.id }} {{ item.row.title || item.row.text.slice(0, 28) }}</b>
          </label>
          <button class="text" @click="jump('data/' + item.row.id)">직접 편집</button>
        </div>
        <div class="compare">
          <div v-for="(title, index) in ['변경 전', '적용 후']" :key="title">
            <b>{{ title }}</b>
            <div class="fragment" v-for="(excerpt, i) in excerpts(item)" :key="i">
              {{ excerpt.prefix
              }}<template v-for="(piece, k) in excerpt.pieces" :key="k"
                >{{ piece.before }}<mark v-if="!index">{{ piece.original }}</mark
                ><ins v-else-if="piece.replacement">{{ piece.replacement }}</ins></template
              >{{ excerpt.suffix }}
            </div>
          </div>
        </div>
        <details>
          <summary>본문 전체 비교</summary>
          <div class="compare">
            <div>{{ item.row.text }}</div>
            <div>{{ item.after }}</div>
          </div>
        </details>
      </article>
      <div class="cluster pages" v-if="previews.length > perPage">
        <button class="btn" :disabled="!page" @click="page--">이전</button>
        {{ page + 1 }} / {{ Math.ceil(previews.length / perPage) }}
        <button class="btn" :disabled="(page + 1) * perPage >= previews.length" @click="page++">다음</button>
      </div>
      <div class="line confirm-bar">
        <span
          >전체 문서 {{ fmt(active.length) }}건 중 <b>{{ fmt(targets.length) }}건</b> 변경
          <small>선택한 문서의 본문만 바뀝니다. 변경 이력에서 되돌릴 수 있습니다.</small>
        </span>
        <button class="primary" :disabled="!targets.length" @click="apply">
          선택 {{ fmt(targets.length) }}건 적용
        </button>
      </div>
    </template>
    <template v-else>
      <p>현재 규칙으로 찾은 항목이 없습니다.</p>
      <NextReview />
    </template>
  </section>
  <button v-else class="btn" @click="jump('overview')">진단으로 돌아가기</button>
</template>
<style scoped>
.documents {
  overflow: visible;
}
h2 {
  margin-top: 12px;
  font-size: 22px;
}
h3 {
  font-size: 17px;
}
p,
.fragment {
  font-size: 15px;
  line-height: 1.65;
}
label,
.done,
.selection {
  display: flex;
  align-items: center;
  gap: 10px;
}
label {
  cursor: pointer;
  line-height: 1.55;
}
.pattern {
  background: #f7f8fc;
  padding: 12px;
  border-radius: 9px;
  margin: 6px 0;
}
.pattern b {
  margin-left: auto;
  white-space: nowrap;
}
.done {
  color: #067660;
  background: #ecfaf7;
  padding: 12px;
  margin-bottom: 14px;
  flex-wrap: wrap;
}
.selection {
  margin: 24px 0 14px;
  justify-content: space-between;
  flex-wrap: wrap;
}
article {
  padding: 15px 0;
  border-top: 1px solid var(--line);
}
.compare {
  display: grid;
  gap: 10px;
  grid-template-columns: repeat(auto-fit, minmax(min(270px, 100%), 1fr));
  margin-top: 10px;
}
.compare > div {
  border-radius: 10px;
  background: #f8f8fc;
  padding: 15px;
  white-space: pre-wrap;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.compare > div:last-child {
  background: #f1faf7;
}
.compare > div b {
  font-size: 13px;
  color: var(--mid);
}
.fragment {
  margin-top: 6px;
}
mark {
  background: #ffdfb1;
  color: #67350a;
}
ins {
  color: #006452;
  background: #b8f0d9;
  font-weight: 650;
}
details,
summary {
  margin-bottom: 0;
}
.pages {
  justify-content: center;
  padding-bottom: 15px;
}
.confirm-bar {
  background: white;
  position: sticky;
  bottom: 0;
  padding: 14px 0;
  border-top: 1px solid var(--line);
}
@media (max-width: 600px) {
  .confirm-bar small {
    display: none;
  }
  .confirm-bar {
    font-size: 14px;
  }
}
</style>
