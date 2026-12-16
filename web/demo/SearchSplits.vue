<script setup>
import { computed, reactive, watch } from 'vue'
import { ArrowRight, Undo2 } from '@lucide/vue'
import { active, fmt, jump, lastChange, plan, splitNames, undo, update } from './store'
import { keys, defaultSplit, splitPlan } from './searchSplits'
import { trainingReadiness } from './readiness'

defineEmits(['show'])
const settings = reactive({ ...defaultSplit })
const preview = computed(() => splitPlan(active.value, settings))
const usable = computed(() => trainingReadiness(preview.value.next || active.value, plan.value))
const current = computed(() => new Map(active.value.map((r) => [r.id, r.split])))
const removesTest = computed(() => preview.value.changes.filter((r) => current.value.get(r.id) === 'test').length)
const total = computed(() => (settings.unit === 'percent' ? 100 : usable.value.questions))
watch(
  () => settings.unit,
  (unit) => {
    const n = usable.value.questions
    if (!n) return
    for (const key of ['train', 'validation']) {
      if (!Number.isFinite(settings[key])) continue
      settings[key] = Math.round(unit === 'count' ? (settings[key] * n) / 100 : (settings[key] * 100) / n)
    }
  },
)
const modes = [
  ['preserve', '평가 질문 보호 · 추천'],
  ['minimum', '이동 최소화'],
  ['new', '직접 나누기'],
]
function apply(changes = preview.value.changes) {
  update('데이터 분할 · ' + fmt(changes.length) + '행 이동', changes, { splitChange: true })
}
function move(group, split) {
  apply(group.filter((r) => r.split !== split).map((r) => ({ ...r, split })))
}
</script>
<template>
  <section class="panel box distribution">
    <div class="line">
      <h2>학습과 평가에 쓸 질문 나누기</h2>
      <span class="badge">미리보기</span>
    </div>
    <p>
      학습으로 모델을 가르치고, 검증으로 학습 도중 성능을 확인합니다. 테스트는 마지막 평가까지 따로 둡니다. 같은
      질문이나 같은 정답 문서는 함께 이동합니다.
    </p>
    <div class="cluster" role="group" aria-label="분할 방법">
      <button
        v-for="[key, label] in modes"
        :key="key"
        :aria-pressed="settings.mode === key"
        class="btn"
        @click="settings.mode = key"
      >
        {{ label }}
      </button>
    </div>
    <p v-if="settings.mode === 'preserve'">
      기존 평가 질문을 유지합니다. 평가용이 없으면 질문·정답이 있는 행 중 학습에 최소 20개를 남기고, 테스트와 검증에
      각각 약 10%를 배정합니다.
    </p>
    <p v-else-if="settings.mode === 'minimum'">
      겹치는 묶음만 가장 많은 행이 속한 쪽으로 합칩니다. 새로운 평가 질문은 만들지 않습니다.
    </p>
    <template v-else>
      <p>
        질문·정답이 있는 {{ fmt(usable.questions) }}행을 기준으로 다시 나눕니다. 묶음 크기에 따라 실제 배정량은
        달라집니다. 같은 시드와 데이터는 같은 결과를 만듭니다.
      </p>
      <div class="custom">
        <label
          >기준<select v-model="settings.unit">
            <option value="percent">비율 (%)</option>
            <option value="count">행 수</option>
          </select></label
        >
        <label>학습<input type="number" min="1" :max="total - 1" v-model.number="settings.train" /></label>
        <label>검증<input type="number" min="0" :max="total - 1" v-model.number="settings.validation" /></label>
        <label
          >테스트<input disabled :value="preview.error ? '—' : total - settings.train - settings.validation"
        /></label>
        <label>시드<input type="number" min="0" v-model.number="settings.seed" /></label>
      </div>
    </template>
    <div class="rows" aria-live="polite">
      <div v-for="(key, i) in keys" :key="key">
        {{ splitNames[key] }} 행<strong>{{ fmt(preview.before[i]) }} <ArrowRight /> {{ fmt(preview.after[i]) }}</strong>
      </div>
      <div>
        겹치는 묶음<strong>{{ fmt(preview.leaks.length) }} <ArrowRight /> {{ fmt(preview.remaining) }}</strong>
      </div>
    </div>
    <p v-if="preview.error" role="alert" class="alert">{{ preview.error }}</p>
    <template v-else>
      <p v-if="removesTest" class="alert">
        기존 테스트 {{ fmt(removesTest) }}행이 다른 분할로 이동합니다. 이전 평가 점수와 직접 비교하기 어려울 수
        있습니다.
      </p>
      <p>
        <b>적용 후 학습 계획</b> · 학습 {{ fmt(usable.training.length) }} · 검증 {{ fmt(usable.validation.length) }} ·
        평가 {{ fmt(usable.test.length) }}건
      </p>
      <small v-if="usable.dropped || usable.autoValidation || plan.roles"
        >학습 화면에서 지정한 용도와 자동 검증, 합성 질문 제외 규칙을 반영한 수입니다.</small
      >
      <small v-if="usable.syntheticEval"
        >평가 {{ usable.syntheticEval }}건은 모두 AI 예시입니다. 실제 질문을 추가해 성능을 확인하세요.</small
      >
      <p v-if="usable.blockers.length" class="alert">{{ usable.blockers.join(' ') }}</p>
      <details v-if="preview.changes.length">
        <summary>이동할 {{ fmt(preview.changes.length) }}행 확인하기</summary>
        <div class="changed">
          <button
            v-for="r in preview.changes"
            :key="r.id"
            class="option"
            @click="
              $emit(
                'show',
                active.find((x) => x.id === r.id),
              )
            "
          >
            <span>#{{ r.id }} · {{ r.query || r.title || r.text.slice(0, 80) }}</span
            ><small>{{ splitNames[current.get(r.id)] }} → {{ splitNames[r.split] }}</small>
          </button>
        </div>
      </details>
      <p v-else>
        {{ preview.remaining ? '겹치는 묶음을 아래에서 직접 확인하세요.' : '이 설정에서 이동할 행이 없습니다.' }}
      </p>
    </template>
    <div class="cluster">
      <button v-if="preview.changes.length" class="primary" @click="apply()">
        분할 적용 · {{ fmt(preview.changes.length) }}행 이동
      </button>
      <button :class="preview.changes.length ? 'btn' : 'primary'" @click="jump('training')">
        학습 계획 확인<ArrowRight />
      </button>
      <button v-if="lastChange?.splitChange" class="btn" @click="undo(lastChange)"><Undo2 />분할 되돌리기</button>
      <button class="text" @click="jump('imports')">평가 질문 가져오기</button>
    </div>
  </section>
  <section v-if="preview.leaks.length" class="panel box">
    <h2>현재 겹치는 질문과 정답 문서 · {{ fmt(preview.leaks.length) }}묶음</h2>
    <details v-for="g in preview.leaks" :key="g[0].id">
      <summary>{{ g[0].query || g[0].title || g[0].text.slice(0, 60) }} · {{ g.length }}행</summary>
      <button v-for="r in g" :key="r.id" class="option" @click="$emit('show', r)">
        <span
          >#{{ r.id }} · {{ r.query || '질문 없음' }}<small>{{ r.title }} {{ r.text.slice(0, 80) }}</small></span
        >
        <b>{{ splitNames[r.split] }}</b>
      </button>
      <div class="cluster">
        <button class="btn" v-for="key in keys" :key="key" @click="move(g, key)">
          {{ splitNames[key] }}에 모두 배정
        </button>
      </div>
    </details>
  </section>
</template>
<style scoped>
.distribution {
  display: grid;
  gap: 16px;
  margin-bottom: 18px;
}
.distribution p {
  margin: 0;
}
[aria-pressed='true'] {
  background: #f4f2ff;
  border-color: var(--purple);
  color: var(--purple);
}
.custom,
.rows {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(130px, 100%), 1fr));
  gap: 12px;
}
.custom label {
  min-width: 0;
  display: grid;
  gap: 7px;
  font-size: 14px;
  color: var(--mid);
}
.custom input,
.custom select {
  min-width: 0;
  width: 100%;
  height: 42px;
}
.custom input {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 0 12px;
  color: #242639;
  background: #fff;
}
.custom input:disabled {
  background: var(--bg);
  color: var(--mid);
}
.rows div {
  background: #f7f8fc;
  padding: 14px;
  border-radius: 10px;
  color: var(--mid);
}
strong {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 19px;
  color: #26213e;
}
strong svg {
  width: 16px;
  color: var(--mid);
}
.distribution .alert {
  color: #935009;
}
.changed {
  max-height: 38vh;
  overflow: auto;
}
.option {
  overflow-wrap: anywhere;
  text-align: left;
}
.option b,
.option > small {
  flex-shrink: 0;
}
</style>
