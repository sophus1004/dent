<!--
  검사 묶음 카드(모든 모듈): 검사 카드들이 같은 모양으로 위아래에 선다(분류: 글자 · 뜻, 검색: 단계).
    머리   아이콘 이름 · 사실(facts slot, 예: 5종 · 규칙 계산 · 진단 19:25) · 오른쪽 끝 등급별 수(심각 2 · 주의 1 · 통과 2)
           · 버튼(actions slot, 예: 최신 · [의미 지도] · [다시 만들기])
    몸     CheckTable. checks가 비면 pending의 흐린 줄
  등급별 수는 수가 있는 등급만 보인다.
-->
<script setup lang="ts">
import type { LucideIcon } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import CheckTable from '@/system/diagnosis/CheckTable.vue'
import { GRADE_ORDER, GRADES, gradeCounts, type Check, type CheckWords } from '@/system/diagnosis/grades'

const props = defineProps<{
  icon: LucideIcon
  name: string
  checks: Check[]
  // 검사 이름 → 고정 낱말 (모듈이 준다)
  words: Record<string, CheckWords>
  pending?: string[]
}>()

defineSlots<{
  facts?(): unknown
  actions?(): unknown
}>()

const counts = computed(() => gradeCounts(props.checks))
const shownGrades = computed(() => GRADE_ORDER.filter((grade) => counts.value[grade] > 0))
// 통과한 항목은 필요할 때 펼친다. 진행 중인 검사와 통과 항목만 있는 경우에는 전부 표시한다.
const expanded = ref(false)
watch(
  () => props.name,
  () => {
    expanded.value = false
  },
)
const canFold = computed(
  () => !props.pending?.length && counts.value.good > 0 && counts.value.good < props.checks.length,
)
const visible = computed(() =>
  canFold.value && !expanded.value ? props.checks.filter((c) => c.grade !== 'good') : props.checks,
)
</script>

<template>
  <section class="card overflow-hidden" :aria-label="name">
    <div class="flex min-h-14 flex-wrap items-center gap-x-2.5 gap-y-1.5 border-b py-1.5 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold whitespace-nowrap">
        <component :is="icon" class="size-4 text-muted-foreground" />{{ name }}
      </h2>
      <span class="flex min-w-0 flex-wrap items-center gap-x-1.5 text-meta text-muted-foreground">
        <slot name="facts" />
      </span>
      <span class="ml-auto flex flex-wrap items-center justify-end gap-x-3 gap-y-1.5">
        <span
          v-if="shownGrades.length"
          class="inline-flex items-center gap-2.5 text-meta font-semibold"
          aria-label="등급별 수"
        >
          <span
            v-for="grade in shownGrades"
            :key="grade"
            class="inline-flex items-center gap-1 whitespace-nowrap"
            :class="GRADES[grade].textClass"
          >
            <component :is="GRADES[grade].icon" class="size-3.5" :class="GRADES[grade].iconClass" :stroke-width="2.2" />
            {{ GRADES[grade].name }} {{ counts[grade] }}
          </span>
        </span>
        <slot name="actions" />
      </span>
    </div>
    <CheckTable :checks="visible" :words="words" :pending="pending" />
    <button
      v-if="canFold"
      type="button"
      class="w-full border-t py-3 text-ui font-semibold text-muted-foreground hover:bg-accent/40 hover:text-primary"
      :aria-expanded="expanded"
      @click="expanded = !expanded"
    >
      통과한 검사 {{ counts.good }}개 {{ expanded ? '접기' : '보기' }}
    </button>
  </section>
</template>
