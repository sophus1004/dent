<script setup>
import { plan } from './store'
defineProps({ disabled: Boolean })
const goals = [
  ['train', '검색 모델 학습'],
  ['index', '색인용 문서 준비'],
  ['evaluate', '검색 성능 평가'],
]
</script>
<template>
  <div class="cluster purpose" role="group" aria-label="검색 데이터 사용 목적">
    <b>내 목표</b>
    <button
      v-for="[key, label] in goals"
      :key="key"
      class="btn"
      :disabled="disabled"
      :aria-pressed="plan.purpose === key"
      @click="plan.purpose = key"
    >
      {{ label }}
    </button>
  </div>
</template>
<style scoped>
.purpose {
  margin: 0 0 16px;
  gap: 8px;
}
.purpose b {
  margin-right: 5px;
}
.purpose button {
  font-size: 14px;
  min-height: 36px;
}
.purpose button[aria-pressed='true'] {
  color: #5735c3;
  background: #f2eeff;
  border-color: #957ff6;
}
@media (max-width: 540px) {
  .purpose {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 5px;
  }
  .purpose b {
    grid-column: 1/-1;
  }
  .purpose button {
    white-space: normal;
    word-break: keep-all;
    padding: 6px;
    font-size: 13px;
    line-height: 1.4;
  }
}
</style>
