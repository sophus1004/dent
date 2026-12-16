<!--
  분할 탭 (#/retrieval/<id>/splits): 시스템의 분할 탭(SplitsTab)에 검색의 API · 항목 이름(질의) · 데이터 탭 주소를 넘긴다.
  질의만 나눈다(문서 풀은 하나). 바꾸면 머리 · 진단이 다시 읽게 데이터셋을 새로 읽는다.
-->
<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

import SplitsTab from '@/system/splits/SplitsTab.vue'

import { splitApi } from '@/modules/retrieval/api'
import { useDatasetRefresh } from '@/modules/retrieval/datasetRefresh'
import { NO_FILTERS, writeDataQuery } from '@/modules/retrieval/data/filters'
import type { DatasetRead } from '@/modules/retrieval/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const refresh = useDatasetRefresh()

function toData(filter: { split?: string; problem?: string }): RouteLocationRaw {
  return {
    name: 'retrieval-data',
    params: { datasetId: props.dataset.id },
    query: writeDataQuery({
      ...NO_FILTERS,
      view: 'queries',
      split: filter.split ?? null,
      problem: filter.problem ?? null,
      page: 1,
      open: null,
    }),
  }
}
</script>

<template>
  <SplitsTab :api="splitApi" :dataset-id="dataset.id" item-word="질의" :data-route="toData" @changed="refresh()" />
</template>
