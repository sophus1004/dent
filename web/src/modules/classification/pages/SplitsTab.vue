<!--
  분할 탭 (#/classification/<id>/splits): 시스템의 분할 탭(SplitsTab)에 분류의 API · 항목 이름 · 데이터 탭 주소를 넘긴다.
  바꾸면 머리 · 진단이 다시 읽게 데이터셋을 새로 읽는다.
-->
<script setup lang="ts">
import SplitsTab from '@/system/splits/SplitsTab.vue'

import { splitApi } from '@/modules/classification/api'
import { useDatasetRefresh } from '@/modules/classification/datasetRefresh'
import { dataRoute } from '@/modules/classification/diagnosis/checks'
import type { DatasetRead } from '@/modules/classification/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const refresh = useDatasetRefresh()

function toData(filter: { split?: string; problem?: string }) {
  return dataRoute(props.dataset.id, {
    split: filter.split ?? null,
    problem: (filter.problem as 'split_leak' | undefined) ?? null,
    status: 'active',
  })
}
</script>

<template>
  <SplitsTab :api="splitApi" :dataset-id="dataset.id" item-word="문장" :data-route="toData" @changed="refresh()" />
</template>
