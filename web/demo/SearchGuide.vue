<script setup>
import { computed } from 'vue'
import { ArrowLeft, ArrowRight } from '@lucide/vue'
import { active, fmt, jump, view, plan } from './store'
import { conflictingAnswer, usable, hasNegative, questionPage } from './searchFlow'
import { trainingReadiness } from './readiness'
const scope = computed(() => trainingReadiness(active.value, plan.value))
const trainCount = computed(() => scope.value.training.filter((r) => usable(r, 'triples')).length)
const questions = computed(() => active.value.filter((row) => usable(row, 'evaluate')))
const linked = computed(() => questions.value.filter(hasNegative))
const wrong = computed(() => linked.value.filter(conflictingAnswer))
</script>

<template>
  <div class="line search-links">
    <button class="text" @click="jump('overview')"><ArrowLeft />진단으로 돌아가기</button>
    <div class="cluster">
      <button
        v-if="view === 'negative' && active.length > questions.length && questions.length"
        class="text"
        @click="jump(questionPage)"
      >
        질문 추가<ArrowRight />
      </button>
      <button v-if="wrong.length" class="text purple" @click="jump('data/wrong')">
        정답과 같은 오답 {{ fmt(wrong.length) }}건<ArrowRight />
      </button>
      <button
        v-if="view !== 'negative' && questions.length > linked.length"
        class="text purple"
        @click="jump('negative')"
      >
        오답 연결하기 · {{ fmt(questions.length - linked.length) }}건<ArrowRight />
      </button>
      <button v-if="questions.length" class="text" @click="jump('export/evaluate')">
        계획 평가 {{ fmt(scope.test.length) }}행<ArrowRight />
      </button>
      <button v-if="linked.length > wrong.length" class="text" @click="jump('export/triples')">
        계획 학습 파일 {{ fmt(trainCount) }}행<ArrowRight />
      </button>
    </div>
  </div>
</template>
<style scoped>
.search-links {
  margin: -6px 0 12px;
  gap: 4px;
}
.cluster {
  gap: 4px 16px;
}
</style>
