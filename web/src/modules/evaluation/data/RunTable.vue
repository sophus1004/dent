<!--
  실행 표: 과제(글) · 단계 · 사람 정답 · 채점기 · 문제 · 번호. 머리줄은 상단 바 밑에 붙어 따라온다(생성 대화 표와 같은 틀).
  과제 글은 두 줄까지 보이고, 줄을 누르면 오른쪽 패널에 연다(open). 연 줄은 보라 바탕. 휴지통 · 만든 실패는 태그.
  사람 정답은 성공(초록) · 실패 · 단계 n(빨강) · 없으면 흐린 '판정 전'. 채점기는 성공 · 실패와 확률.
  처음 불러오는 동안은 회색 막대 줄, 결과가 없으면 '결과 없음', 실패하면 오류 칸. 다시 불러오는 동안은 줄을 흐리게 둔다.
  narrow(패널을 열었거나 칸이 좁을 때)면 단계 · 채점기 · 번호 칸을 뺀다(패널에 있다).
-->
<script setup lang="ts">
import { SearchX, TriangleAlert } from '@lucide/vue'
import { computed } from 'vue'

import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

import { CHOICE_WORDS, stepLabel } from '@/modules/evaluation/checks'
import ProblemMarks from '@/modules/evaluation/data/ProblemMarks.vue'
import type { CheckKey, Grade, RunListItemRead } from '@/modules/evaluation/types'

const props = defineProps<{
  // 이 쪽의 실행. 아직 못 읽었으면 null
  rows: RunListItemRead[] | null
  loading: boolean
  error: string | null
  openId: number | null
  narrow: boolean
  canClear: boolean
  grades: Partial<Record<CheckKey, Grade>>
}>()

const emit = defineEmits<{
  open: [run: RunListItemRead]
  clear: []
  retry: []
}>()

// 불러오는 동안 보일 회색 줄 수와, 글 막대의 폭(줄마다 조금씩 다르게)
const SKELETON_ROWS = 12
const SKELETON_WIDTHS = ['92%', '78%', '85%', '64%', '88%', '72%']

const TH_CLASS =
  'sticky top-[52px] z-[5] h-9 border-b bg-[color-mix(in_oklab,var(--muted)_72%,var(--card))] px-2.5 text-left text-meta font-semibold whitespace-nowrap text-muted-foreground'
const TD_CLASS = 'h-[54px] px-2.5 py-1.5 align-middle'
const TAG_CLASS = 'ml-1.5 inline-flex h-[18px] items-center rounded-[5px] bg-muted px-1.5 align-middle text-[11px] font-semibold text-muted-foreground'

const isWide = computed(() => !props.narrow)
const columnCount = computed(() => (isWide.value ? 6 : 3))

function goldText(run: RunListItemRead): string {
  if (run.gold === null) return '판정 전'
  if (run.gold === 'success') return '성공'
  return run.gold_step === null ? '실패' : `실패 · ${stepLabel(run.gold_step)}`
}

function rowClass(run: RunListItemRead): string {
  return run.id === props.openId
    ? '[&>td]:bg-accent [&>td:first-child]:shadow-[inset_2px_0_0_var(--primary)]'
    : 'hover:[&>td]:bg-muted/65'
}
</script>

<template>
  <table class="w-full table-fixed border-separate border-spacing-0 text-ui">
    <colgroup>
      <col />
      <col v-if="isWide" class="w-[56px]" />
      <col :class="narrow ? 'w-[112px]' : 'w-[124px]'" />
      <col v-if="isWide" class="w-[104px]" />
      <col :class="narrow ? 'w-[100px]' : 'w-[112px]'" />
      <col v-if="isWide" class="w-[72px]" />
    </colgroup>
    <thead>
      <tr>
        <th :class="[TH_CLASS, 'pl-4']">과제</th>
        <th v-if="isWide" :class="[TH_CLASS, 'text-right']">단계</th>
        <th :class="TH_CLASS">사람 정답</th>
        <th v-if="isWide" :class="TH_CLASS">채점기</th>
        <th :class="TH_CLASS">문제</th>
        <th v-if="isWide" :class="[TH_CLASS, 'pr-4 text-right']"><span class="sr-only">번호</span></th>
      </tr>
    </thead>

    <tbody v-if="error">
      <tr>
        <td :colspan="columnCount" class="py-14 text-center">
          <span class="mx-auto grid size-10 place-items-center rounded-lg bg-muted"><TriangleAlert class="size-5 text-danger" /></span>
          <div class="mt-3 text-body font-semibold">불러오기 실패</div>
          <div class="mt-1 text-ui text-muted-foreground">{{ error }}</div>
          <Button variant="outline" size="sm" class="mt-4" @click="emit('retry')">다시 불러오기</Button>
        </td>
      </tr>
    </tbody>

    <tbody v-else-if="!rows" aria-busy="true">
      <tr v-for="index in SKELETON_ROWS" :key="index" class="[&>td]:border-b">
        <td :class="[TD_CLASS, 'pl-4']"><Skeleton class="h-3.5" :style="{ width: SKELETON_WIDTHS[index % SKELETON_WIDTHS.length] }" /></td>
        <td v-if="isWide" :class="TD_CLASS" />
        <td :class="TD_CLASS" />
        <td v-if="isWide" :class="TD_CLASS" />
        <td :class="TD_CLASS" />
        <td v-if="isWide" :class="[TD_CLASS, 'pr-4']"><Skeleton class="ml-auto h-3 w-10" /></td>
      </tr>
    </tbody>

    <tbody v-else-if="rows.length === 0">
      <tr>
        <td :colspan="columnCount" class="py-14 text-center">
          <span class="mx-auto grid size-10 place-items-center rounded-lg bg-muted"><SearchX class="size-5 text-muted-foreground" /></span>
          <div class="mt-3 text-body font-semibold">결과 없음</div>
          <Button v-if="canClear" variant="outline" size="sm" class="mt-4" @click="emit('clear')">조건 지우기</Button>
        </td>
      </tr>
    </tbody>

    <tbody v-else class="transition-opacity" :class="{ 'opacity-60': loading }" :aria-busy="loading">
      <tr
        v-for="run in rows"
        :key="run.id"
        :data-run-id="run.id"
        class="cursor-pointer scroll-mt-[96px] scroll-mb-4 [&>td]:border-b [&>td]:transition-colors"
        :class="rowClass(run)"
        :aria-current="run.id === openId ? 'true' : undefined"
        @click="emit('open', run)"
      >
        <td :class="[TD_CLASS, 'pl-4']">
          <div class="line-clamp-2 break-all" :class="run.trashed ? 'text-muted-foreground' : 'text-foreground'">
            {{ run.task_text || '(빈 과제)' }}
            <span v-if="run.source === 'synthetic'" :class="TAG_CLASS">만든 실패</span>
            <span v-if="run.trashed" :class="TAG_CLASS">휴지통</span>
          </div>
        </td>
        <td v-if="isWide" :class="[TD_CLASS, 'text-right tabular-nums']">{{ run.steps }}</td>
        <td :class="TD_CLASS">
          <span
            class="font-semibold whitespace-nowrap"
            :class="run.gold === null ? 'font-normal text-subtle-foreground' : run.gold === 'fail' ? 'text-danger-ink' : 'text-success-ink'"
            :data-gold="run.gold ?? 'none'"
          >{{ goldText(run) }}</span>
        </td>
        <td v-if="isWide" :class="[TD_CLASS, 'whitespace-nowrap text-muted-foreground']">
          <template v-if="run.judge">
            <b class="font-semibold" :class="run.gold && run.gold !== run.judge ? 'text-warning-ink' : 'text-foreground'">{{ CHOICE_WORDS[run.judge] }}</b>
            <span v-if="run.judge_probability !== null" class="ml-1 tabular-nums">{{ run.judge_probability.toFixed(2) }}</span>
          </template>
          <span v-else class="text-subtle-foreground">—</span>
        </td>
        <td :class="TD_CLASS"><ProblemMarks :problems="run.problems" :grades="grades" /></td>
        <td v-if="isWide" :class="[TD_CLASS, 'pr-4 text-right font-mono text-meta text-subtle-foreground']">#{{ run.id }}</td>
      </tr>
    </tbody>
  </table>
</template>
