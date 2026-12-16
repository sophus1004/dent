<!--
  평가 질의 하나의 오른쪽 패널 (검색 버전 페이지의 평가 결과에서 줄을 누름): 그 버전이 찾은 위 10.
    머리    질의 글 · 평가 질의
    위      정답 순위(베이스 대비) · nDCG@10 · 정답 문서마다 순위
    위 10   순위 · 점수 · 판정 칩(정답 · 오답 · 모름) · 근접 중복(정답의 중복 묶음) · 문서 글. 정답 줄은 옅은 보라
    조치    [데이터에서 열기](데이터 탭에서 그 질의)
  GET …/training/models/{n}/results/{query_id}
-->
<script setup lang="ts">
import { ArrowUpRight, LoaderCircle, PanelRightClose, Search } from '@lucide/vue'
import { onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'

import { getModelResult } from '@/modules/retrieval/api'
import GradeChip from '@/modules/retrieval/GradeChip.vue'
import type { ResultDetailRead } from '@/modules/retrieval/types'

const props = defineProps<{
  datasetId: number
  number: number
  queryId: number
}>()

const emit = defineEmits<{
  close: []
}>()

// 10위 밖은 놓침(빨강)
const RANK_AT = 10

const detail = ref<ResultDetailRead | null>(null)
const error = ref<string | null>(null)
let controller: AbortController | null = null

watch(
  () => [props.datasetId, props.number, props.queryId],
  async () => {
    controller?.abort()
    const current = new AbortController()
    controller = current
    detail.value = null
    error.value = null
    try {
      detail.value = await getModelResult(props.datasetId, props.number, props.queryId, current.signal)
    } catch (failure) {
      if (!isAbortError(failure)) error.value = errorMessage(failure)
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[380px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    aria-label="평가 질의"
    data-panel="result"
  >
    <div class="flex shrink-0 items-start gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"
        ><Search class="size-4"
      /></span>
      <span class="grid min-w-0 flex-1">
        <b class="text-body font-semibold">{{ detail?.text ?? '…' }}</b>
        <span class="text-meta text-muted-foreground">평가 질의 · #{{ number }}의 위 10</span>
      </span>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><PanelRightClose /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <div v-if="error" class="px-4 py-3 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!detail" class="flex items-center gap-2 px-4 py-3 text-ui text-muted-foreground">
        <LoaderCircle class="size-4 animate-spin" />읽는 중
      </div>
      <template v-else>
        <dl class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-result-facts>
          <dt class="text-muted-foreground">정답 순위</dt>
          <dd class="m-0 tabular-nums">
            <b class="font-semibold" :class="detail.rank > RANK_AT ? 'text-danger-ink' : ''">{{ fmt(detail.rank) }}</b>
            <span v-if="detail.base_rank !== null" class="text-muted-foreground">
              · 베이스 {{ fmt(detail.base_rank) }}</span
            >
          </dd>
          <dt class="text-muted-foreground">nDCG@10</dt>
          <dd class="m-0 font-semibold tabular-nums">{{ detail.ndcg.toFixed(3) }}</dd>
          <template v-if="detail.positives.length > 1">
            <dt class="text-muted-foreground">정답</dt>
            <dd class="m-0 tabular-nums">{{ detail.positives.map((item) => `${fmt(item.rank)}위`).join(' · ') }}</dd>
          </template>
        </dl>
        <div
          class="flex h-8 items-center border-t border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-4 text-meta font-semibold text-muted-foreground"
        >
          위 10
        </div>
        <ol class="m-0 list-none p-0" data-result-top>
          <li
            v-for="item in detail.top"
            :key="item.document_id"
            class="grid gap-1 border-b px-4 py-2.5"
            :class="item.grade !== null && item.grade >= 1 ? 'bg-accent/60' : ''"
          >
            <span class="flex flex-wrap items-center gap-2 text-meta">
              <b class="font-semibold tabular-nums">{{ item.rank }}</b>
              <span class="tabular-nums text-muted-foreground">{{ item.score.toFixed(3) }}</span>
              <GradeChip :grade="item.grade" />
              <span
                v-if="item.near_duplicate"
                class="inline-flex h-[22px] items-center rounded-[5px] px-1.5 text-meta font-semibold text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_50%,transparent)]"
                >근접 중복</span
              >
            </span>
            <span class="line-clamp-3 text-ui">{{ item.text }}</span>
          </li>
        </ol>
        <template v-if="detail.positives.some((item) => item.rank > RANK_AT)">
          <div
            class="flex h-8 items-center border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-4 text-meta font-semibold text-muted-foreground"
          >
            위 10 밖 정답
          </div>
          <div
            v-for="item in detail.positives.filter((positive) => positive.rank > RANK_AT)"
            :key="item.document_id"
            class="grid gap-1 border-b px-4 py-2.5"
          >
            <span class="flex items-center gap-2 text-meta">
              <b class="font-semibold tabular-nums text-danger-ink">{{ fmt(item.rank) }}</b
              ><GradeChip :grade="item.grade" />
            </span>
            <span class="line-clamp-3 text-ui">{{ item.text }}</span>
          </div>
        </template>
        <div class="grid gap-2 p-4">
          <Button variant="outline" size="sm" as-child>
            <RouterLink :to="`/retrieval/${datasetId}/data?open=${queryId}`" data-action="result-open"
              ><ArrowUpRight />데이터에서 열기</RouterLink
            >
          </Button>
        </div>
      </template>
    </div>
  </aside>
</template>
