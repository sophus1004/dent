<!--
  곁 패널의 '계보' 칸: 넓은 계보 화면으로 들어가는 곳.
    학습한 모델  고른 판의 길(출발 모델 → … → 이 판, 판마다 처음부터 · 이어 학습 · 점수) · 자식 n · 같은 나무 판 n · [계보 보기 →]
    내장 모델    이 모델에서 학습한 판 n · 이어 학습 n · 데이터셋 n · [계보 보기 →]
  [계보 보기]는 #/models/lineage?tree=<출발 모델>&pick=(v:<판 번호> · r:<출발 모델>)로 간다. 계보는 부모(ModelPanel)가 읽어 넘긴다.
-->
<script setup lang="ts">
import { ArrowRight, GitFork } from '@lucide/vue'
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt } from '@/system/format'
import { ancestorsOf, buildRows, type LineageRow, rootKey, rowMap, rowName, versionKey } from '@/system/models/lineage'
import { scoreText } from '@/system/models/words'
import type { LineageRead } from '@/system/types'
import { Button } from '@/system/ui/button'

const props = defineProps<{
  lineage: LineageRead
  // 학습한 모델이면 데이터셋과 고른 판, 내장 모델이면 저장소
  datasetId?: number | null
  number?: number | null
  repo?: string | null
}>()

const version = computed(
  () => props.lineage.versions.find((item) => item.dataset_id === props.datasetId && item.number === props.number) ?? null,
)
const pickKey = computed(() => (version.value ? versionKey(version.value.id) : props.repo ? rootKey(props.repo) : null))
// 접지 않은 줄로 길을 찾는다(고른 판이 접힌 줄에 들지 않게)
const rows = computed(() => buildRows(props.lineage, pickKey.value, new Set(), false))
const byKey = computed(() => rowMap(rows.value))
const chain = computed<LineageRow[]>(() =>
  version.value ? ancestorsOf(versionKey(version.value.id), byKey.value).map((key) => byKey.value.get(key) as LineageRow) : [],
)
const childCount = computed(() => (pickKey.value ? rows.value.filter((row) => row.parent === pickKey.value).length : 0))
const tree = computed(() => {
  const name = version.value?.base_model ?? props.repo
  const versions = props.lineage.versions.filter((item) => item.base_model === name)
  return {
    versions: versions.length,
    continued: versions.filter((item) => item.parent_id !== null).length,
    datasets: new Set(versions.map((item) => item.dataset_id)).size,
  }
})
// [계보 보기]: 이 판이 든 나무(길의 맨 위 출발 모델)를 열고 이 판을 고른다
const link = computed(() => ({
  path: '/models/lineage',
  query: { tree: chain.value[0]?.root ?? props.repo ?? undefined, pick: pickKey.value ?? undefined },
}))

// 판이 어떻게 생겼는지 한 낱말: 출발 모델 · 처음부터(부모가 출발 모델) · 이어 학습
function wayOf(row: LineageRow): string {
  if (row.kind === 'root') return '출발 모델'
  return row.parent !== null && byKey.value.get(row.parent)?.kind === 'root' ? '처음부터' : '이어 학습'
}
</script>

<template>
  <section class="mx-4 rounded-[10px] border" data-lineage-box>
    <div class="flex min-h-9 items-center gap-1.5 border-b px-3 text-meta font-semibold text-muted-foreground">
      <GitFork class="size-3.5" />계보
      <Button v-if="tree.versions > 0" variant="outline" size="xs" class="ml-auto" as-child>
        <RouterLink :to="link" data-action="lineage-open">계보 보기<ArrowRight /></RouterLink>
      </Button>
    </div>

    <!-- 학습한 모델: 고른 판의 길 -->
    <template v-if="version">
      <div class="px-3 py-2">
        <div v-for="(row, index) in chain" :key="row.key" class="relative flex min-h-7 items-center gap-2">
          <span v-if="index < chain.length - 1" class="absolute top-[18px] -bottom-[6px] left-[6px] w-0.5 bg-primary/50" />
          <svg width="14" height="14" class="shrink-0" aria-hidden="true">
            <rect v-if="row.kind === 'root'" x="2" y="2" width="10" height="10" rx="2.5" class="fill-card stroke-primary" stroke-width="2" />
            <template v-else>
              <circle v-if="index === chain.length - 1" cx="7" cy="7" r="6.25" fill="none" class="stroke-primary" stroke-width="1.5" opacity="0.4" />
              <circle cx="7" cy="7" r="4" class="fill-primary" />
            </template>
          </svg>
          <span class="flex min-w-0 flex-1 items-center gap-1.5 text-ui" :class="index === chain.length - 1 ? 'font-semibold' : 'font-[550]'">
            <span class="truncate" :class="{ 'font-mono text-[12px]': row.kind === 'root' }">{{ rowName(row) }}</span>
            <span
              v-if="index === chain.length - 1"
              class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground"
            >이 판</span>
          </span>
          <span class="shrink-0 text-meta text-muted-foreground">{{ wayOf(row) }}</span>
          <b class="w-11 shrink-0 text-right text-ui font-semibold tabular-nums">{{ row.version ? scoreText(row.version.score) : '' }}</b>
        </div>
      </div>
      <div class="border-t px-3 py-1.5 text-meta text-muted-foreground">
        자식 {{ fmt(childCount) }} · 같은 나무 판 {{ fmt(tree.versions) }} · 이어 학습 {{ fmt(tree.continued) }}
      </div>
    </template>

    <!-- 내장 모델: 이 모델에서 학습한 판 -->
    <div v-else class="px-3 py-2 text-ui">
      <template v-if="tree.versions > 0">
        <b class="font-semibold">판 {{ fmt(tree.versions) }}</b>
        <span class="text-muted-foreground"> · 처음부터 {{ fmt(childCount) }} · 이어 학습 {{ fmt(tree.continued) }} · 데이터셋 {{ fmt(tree.datasets) }}</span>
      </template>
      <span v-else class="text-muted-foreground">학습한 판 없음</span>
    </div>
  </section>
</template>
