<!--
  분류 모델 모드 · 평가 탭(#/classification/<id>/models/eval): 버전(+ 베이스) × 대상 표에서 칸을 골라 로드할 곳을 정하고 잰다.
  열은 이 데이터셋의 분할뿐이다(분류 머리가 이 데이터셋 라벨에 고정되어 다른 데이터셋으로는 재지 않는다).
  표 · 고르기 · 진행 · 곁 패널은 시스템 부품(EvalBoard)이 그리고, 모듈은 API 앞머리와 낱말만 준다.
-->
<script setup lang="ts">
import EvalBoard from '@/system/model-evals/EvalBoard.vue'
import type { ModelEvalWords } from '@/system/types'

import { modelEvalApi } from '@/modules/classification/api'
import type { DatasetRead } from '@/modules/classification/types'

defineProps<{
  dataset: DatasetRead
}>()

const WORDS: ModelEvalWords = {
  item: '문장',
  buckets: '라벨마다 틀림 / 문장',
  itemHead: '예측 · 정답',
  outLocked: '밖 · 라벨 고정',
}
</script>

<template>
  <EvalBoard :api="modelEvalApi" :dataset-id="dataset.id" :words="WORDS" />
</template>
