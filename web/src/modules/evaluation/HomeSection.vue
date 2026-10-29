<!--
  홈의 평가 칸: 평가 데이터셋 목록(이름 · 과제 · 실행 · 사람 정답 · 채점기 일치 · 문제). 생성 칸과 같은 표다.
  데이터셋이 없으면 한 줄: '데이터셋 없음 · 받는 모양'과 [가져오기], 그 아래 내장 예시 데이터 목록. 이름을 누르면 그 데이터셋 화면으로 간다.
  채점기 일치는 분석의 판정 모델이 사람 정답과 같은 몫(분석 전이면 —). 문제는 형식이 틀렸거나 사람 정답이 없는 실행 수다.
-->
<script setup lang="ts">
import { ClipboardCheck, Plus } from '@lucide/vue'
import { onMounted } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt } from '@/system/format'
import ExampleList from '@/system/sources/ExampleList.vue'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

import { installExample, listExamples } from '@/modules/evaluation/api'
import { percent } from '@/modules/evaluation/checks'
import { datasets, loadDatasets, loadFailed } from '@/modules/evaluation/datasets'

onMounted(loadDatasets)
</script>

<template>
  <section class="card" aria-label="평가 데이터셋">
    <div class="flex h-11 items-center gap-2.5 border-b px-4">
      <ClipboardCheck class="size-4 text-muted-foreground" />
      <h2 class="text-body font-semibold">평가 데이터셋</h2>
      <span v-if="datasets" class="rounded-full bg-muted px-1.5 text-caps font-semibold text-muted-foreground">
        {{ datasets.length }}
      </span>
      <Button variant="outline" size="sm" class="ml-auto" as-child>
        <RouterLink to="/evaluation/new"><Plus />가져오기</RouterLink>
      </Button>
    </div>
    <div v-if="loadFailed && !datasets" class="flex h-14 items-center justify-center gap-3 text-ui">
      <span class="font-semibold text-danger-ink">오류</span>
      <Button variant="outline" size="sm" @click="loadDatasets">다시 불러오기</Button>
    </div>
    <div v-else-if="!datasets" class="px-4 py-4"><Skeleton class="h-4 w-48" /></div>
    <div v-else-if="datasets.length === 0" class="flex h-14 items-center justify-center text-ui text-subtle-foreground">
      데이터셋 없음 · 에이전트 실행 기록 messages · tools · jsonl
    </div>
    <table v-else class="w-full table-fixed text-ui">
      <colgroup>
        <col />
        <col class="w-[72px]" />
        <col class="w-[72px]" />
        <col class="w-[84px]" />
        <col class="w-[84px]" />
        <col class="w-[72px]" />
      </colgroup>
      <thead>
        <tr class="text-meta text-muted-foreground">
          <th class="h-8 px-4 text-left font-semibold">이름</th>
          <th class="px-2 text-right font-semibold">과제</th>
          <th class="px-2 text-right font-semibold">실행</th>
          <th class="px-2 text-right font-semibold">사람 정답</th>
          <th class="px-2 text-right font-semibold">채점기 일치</th>
          <th class="px-4 text-right font-semibold">문제</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="dataset in datasets" :key="dataset.id" class="border-t hover:bg-muted/40">
          <td class="h-11 px-4">
            <RouterLink :to="`/evaluation/${dataset.id}`" class="block truncate font-medium">{{ dataset.name }}</RouterLink>
          </td>
          <td class="px-2 text-right tabular-nums">{{ fmt(dataset.task_count) }}</td>
          <td class="px-2 text-right tabular-nums">{{ fmt(dataset.run_count) }}</td>
          <td class="px-2 text-right tabular-nums">{{ fmt(dataset.judged_count) }}</td>
          <td class="px-2 text-right tabular-nums" :class="dataset.agreement === null ? 'text-subtle-foreground' : ''">
            {{ dataset.agreement === null ? '—' : percent(dataset.agreement, 0) }}
          </td>
          <td class="px-4 text-right tabular-nums" :class="dataset.problem_count ? 'font-semibold text-warning-ink' : 'text-subtle-foreground'">
            {{ fmt(dataset.problem_count) }}
          </td>
        </tr>
      </tbody>
    </table>
  </section>
  <ExampleList
    v-if="datasets?.length === 0"
    :load="listExamples"
    :install="installExample"
    :dataset-route="(id: number) => `/evaluation/${id}`"
    @installed="loadDatasets"
  />
</template>
