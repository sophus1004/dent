<script setup>
import { ArrowRight } from '@lucide/vue'
import { currentDiagnosis } from './diagnosis'
import { jump, route } from './store'
import { computed } from 'vue'
const next = computed(() => currentDiagnosis.value.next)
</script>
<template>
  <div class="next-review">
    <template v-if="next.n && !route.endsWith('/' + next.path)">
      <p>
        다음 확인 항목 · <b>{{ next.title }} {{ next.value }}</b>
      </p>
      <button class="primary" @click="jump(next.path)">{{ next.action }}<ArrowRight /></button>
    </template>
    <button :class="next.n ? 'text' : 'primary'" @click="jump('overview')">진단 결과 보기<ArrowRight /></button>
  </div>
</template>
<style scoped>
.next-review {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 16px;
}
.next-review p {
  width: 100%;
  margin: 0;
}
.empty .next-review {
  justify-content: center;
}
</style>
