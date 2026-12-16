<!-- 진단이 끝난 원본, 자동 정리, 제안, 사람의 판단을 구분한다. -->
<script setup>
import { computed, ref } from 'vue'
import { ArrowRight, ChevronRight, TriangleAlert } from '@lucide/vue'
import {
  active,
  report as r,
  id,
  kind,
  view,
  go,
  jump,
  fmt,
  tabs,
  totals,
  update,
  plan,
  state,
  chatIssue,
  comparable,
} from './store'
const counts = computed(() => totals(active.value, 'label'))
const colors = ['#7455dd', '#14a994', '#f0a442', '#5088ed', '#dd728e', '#9e72cf', '#57b7da']
const focus = ref(''),
  current = ref(0)
const points = computed(() =>
  active.value
    .map((row) => {
      const group = counts.value.findIndex(([k]) => k === (row.label || '미지정'))
      const theta = (group * 6.283) / Math.min(9, counts.value.length)
      const radius = counts.value.length === 1 ? 0 : 1
      return {
        row,
        x: 300 + radius * 174 * Math.cos(theta) + Math.sin(row.id * 197) * Math.cos(row.id * 25) * 95,
        y: 162 + radius * 92 * Math.sin(theta) + Math.cos(row.id * 11) * Math.sin(row.id * 51) * 58,
        color: colors[group % 7],
      }
    })
    .filter((p) => !focus.value || focus.value === (p.row.label || '미지정')),
)
const point = computed(() => points.value[current.value]?.row)
const ratio = computed(() => (counts.value.length ? (counts.value[0][1] / counts.value.at(-1)[1]).toFixed(1) : 0))
const rename = ref(''),
  target = ref('')
function relabel() {
  if (!rename.value.trim() || !target.value) return
  update(
    '라벨 ' + target.value + ' → ' + rename.value.trim(),
    active.value
      .filter((x) => (x.label || '미지정') === target.value)
      .map((x) => ({ ...x, label: rename.value.trim() })),
  )
  target.value = rename.value = ''
}
const includeImported = ref(true)
const reference = computed(() => active.value.filter(comparable))
const independent = computed(() => reference.value.filter((x) => x.source === '독립 판정'))
const judged = computed(() => (includeImported.value ? reference.value : independent.value))
const matrix = computed(() =>
  ['성공', '실패'].flatMap((h) =>
    ['성공', '실패'].map(
      (m) =>
        judged.value.filter((x) => x.verdict === h && (x.score >= plan.value.cutoff ? '성공' : '실패') === m).length,
    ),
  ),
)
const rate = computed(() =>
  judged.value.length
    ? (((matrix.value[0] + matrix.value[3]) / judged.value.length) * 100).toFixed(1) + '%'
    : '검증 전',
)
const inspect = computed(() =>
  active.value.filter((x) => (view.value === 'failures' ? x.verdict === '실패' : chatIssue(x))),
)
const filter = ref('')
const example = computed(() => r.value.similar[0])
</script>
<template>
  <template v-if="view === 'map' || view === 'labels'">
    <div class="layout">
      <section class="panel box">
        <h2>{{ tabs[view] }}</h2>
        <template v-if="view === 'map'">
          <button v-if="!state.settings.embed" class="option warn" @click="go('settings')">
            임베딩 연결이 꺼져 있습니다. 설정 열기
          </button>
          <p>라벨별 배치 시뮬레이션 · 점을 선택하면 원문을 확인할 수 있습니다.</p>
          <svg v-if="state.settings.embed" class="scatter" viewBox="0 0 600 324" aria-label="라벨별 분포 예시">
            <circle
              v-for="(p, i) in points"
              :key="p.row.id"
              :cx="p.x"
              :cy="p.y"
              :r="i === current ? 7 : 3.5"
              :fill="p.color"
              :opacity="i === current ? 1 : 0.72"
              :stroke="i === current ? '#181734' : 'none'"
              @click="current = i"
            />
          </svg>
          <div v-if="point && state.settings.embed" class="sample">
            <small>#{{ point.id }} · {{ point.label }}</small
            >{{ point.text.slice(0, 200)
            }}<button class="text wide" @click="go(id + '/data/' + point.id)">원문 편집<ArrowRight /></button>
          </div>
        </template>
        <template v-else
          ><p>라벨 {{ counts.length }}종 · 최다/최소 {{ ratio }}배</p>
          <button v-for="([label, n], i) in counts" :key="label" class="bar" @click="target = label">
            <span>{{ label }}</span
            ><i><i :style="{ background: colors[i % 7], width: (n / counts[0][1]) * 100 + '%' }" /></i>{{ n }}
          </button></template
        >
      </section>
      <section class="panel box" v-if="view === 'map'">
        <h2>표시할 라벨</h2>
        <button
          class="option"
          @click="
            () => {
              focus = ''
              current = 0
            }
          "
        >
          모두 보기 · {{ active.length }}
        </button>
        <button
          class="line wide"
          v-for="([label, n], i) in counts"
          :key="label"
          @click="
            () => {
              focus = label
              current = 0
            }
          "
        >
          <b :style="{ color: colors[i % 7] }">{{ label }}</b
          >{{ n }}
        </button>
      </section>
      <section v-else class="panel box">
        <h2>라벨 변경 · 병합</h2>
        <p>기존 이름을 입력하면 두 라벨이 합쳐집니다.</p>
        <select v-model="target" aria-label="대상 라벨">
          <option value="">대상 선택</option>
          <option v-for="[k] in counts" :key="k">{{ k }}</option>
        </select>
        <label class="input"><input v-model="rename" placeholder="변경할 이름" /></label
        ><button class="primary" :disabled="!target || !rename.trim() || target === rename.trim()" @click="relabel">
          {{ counts.find((x) => x[0] === target)?.[1] || 0 }}건 변경
        </button>
      </section>
    </div>
  </template>
  <section v-else-if="view === 'similar'" class="panel box">
    <h2>근접 중복 {{ r.similar.length }}쌍</h2>
    <p>예시 데이터에 포함된 유사 문장 후보입니다. 두 문장을 비교한 뒤 선택하세요.</p>
    <template v-if="example"
      ><div v-for="a in example" :key="a.id" class="sample">
        <small>#{{ a.id }} · {{ a.label }}</small
        >{{ a.text }}
      </div>
      <div class="actions">
        <button
          class="btn"
          @click="
            update(
              '근접 중복 유지',
              example.map((a) => ({ ...a, distinct: true })),
            )
          "
        >
          둘 다 유지</button
        ><button class="primary" @click="update('유사 문장 제외', [{ ...example[1], trash: true }])">
          두 번째 문장 제외
        </button>
      </div></template
    >
  </section>
  <div class="layout" v-else-if="view === 'validation'">
    <section class="panel box">
      <h2>채점기와 판정의 일치율</h2>
      <div class="subtabs">
        <button :aria-pressed="includeImported" @click="includeImported = true">
          기존 판정 포함 {{ reference.length }}건
        </button>
        <button :aria-pressed="!includeImported" @click="includeImported = false">
          독립 판정만 {{ independent.length }}건
        </button>
      </div>
      <div class="metric">{{ rate }}</div>
      <p v-if="includeImported">
        기존 판정 {{ reference.length - independent.length }}건의 독립 여부는 확인되지 않았습니다.
      </p>
      <p v-else>채점기 점수를 보기 전에 직접 판정한 실행만 비교합니다.</p>
      <div v-if="judged.length" class="matrix">
        <div v-for="(n, i) in matrix" :key="i" :class="{ good: i === 0 || i === 3 }">
          <small>사람 {{ i < 2 ? '성공' : '실패' }} · 채점기 {{ i % 2 ? '실패' : '성공' }}</small>
          <h2>{{ n }}건</h2>
        </div>
      </div>
      <p>
        점수를 먼저 본 판정 {{ active.filter((x) => x.source === '점수 참고' || x.source === '점수 채택').length }}건은
        분모에서 제외합니다.
      </p>
      <button class="btn" @click="jump('manual')">미판정 {{ r.review.length }}건 검토</button>
    </section>
    <section class="panel box">
      <h2>판정 기준</h2>
      <h3>성공 기준 {{ plan.cutoff }}</h3>
      <input type="range" min="0" max="1" step=".05" v-model.number="plan.cutoff" aria-label="성공 기준" />
      <h3>집중 검토 범위 ±{{ plan.threshold }}</h3>
      <input type="range" min="0" max=".5" step=".05" v-model.number="plan.threshold" aria-label="집중 검토 범위" />
      <p>
        기존 표본 중 {{ judged.filter((x) => Math.abs(x.score - plan.cutoff) <= plan.threshold).length }}건이 범위 안에
        있습니다.
      </p>
      <h3>평가자 간 일치</h3>
      <p>
        복수 평가 {{ active.filter((x) => x.second).length }}건 중 불일치
        {{ active.filter((x) => x.disputed).length }}건
      </p>
    </section>
  </div>
  <section v-else class="panel box">
    <h2>{{ tabs[view] }} · {{ inspect.length }}건</h2>
    <p>유형을 선택하고 해당 원문을 확인하세요.</p>
    <div class="subtabs">
      <button @click="filter = ''">전체</button
      ><button
        v-for="[key, n] in totals(
          inspect.map((x) => ({ reason: kind === 'chat' ? chatIssue(x) : x.raw.failure })),
          'reason',
        )"
        :key="key"
        :aria-pressed="filter === key"
        @click="filter = key"
      >
        {{ key }} {{ n }}
      </button>
    </div>
    <button
      class="entry full"
      v-for="x in inspect.filter(
        (x) => !filter || filter === (kind === 'chat' ? chatIssue(x) : x.raw.failure || '미지정'),
      )"
      :key="x.id"
      @click="go(id + '/data/' + x.id)"
    >
      <TriangleAlert />#{{ x.id }} {{ x.text.slice(0, 60) }}<ChevronRight />
    </button>
  </section>
</template>
