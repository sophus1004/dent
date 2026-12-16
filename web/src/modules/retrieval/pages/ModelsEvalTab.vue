<!--
  검색 모델 모드 · 평가 탭(#/retrieval/<id>/models/eval): 버전(+ 베이스) × 대상 표에서 칸을 골라 로드할 곳을 정하고 잰다.
  열은 이 데이터셋의 분할 + [+ 다른 데이터셋]으로 더한 다른 검색 데이터셋의 분할(그 데이터셋 코퍼스로 잼).
  표 · 고르기 · 진행 · 곁 패널은 시스템 부품(EvalBoard)이 그리고, 모듈은 API 앞머리와 낱말만 준다.
-->
<script setup lang="ts">
import EvalBoard from '@/system/model-evals/EvalBoard.vue'
import type { ModelEvalWords } from '@/system/types'

import { modelEvalApi } from '@/modules/retrieval/api'
import type { DatasetRead } from '@/modules/retrieval/types'

defineProps<{
  dataset: DatasetRead
}>()

const WORDS: ModelEvalWords = { item: '질의', buckets: '정답 순위', itemHead: '첫 정답 순위 · 베이스', outLocked: null }
</script>

<template>
  <EvalBoard :api="modelEvalApi" :dataset-id="dataset.id" :words="WORDS" />
</template>
