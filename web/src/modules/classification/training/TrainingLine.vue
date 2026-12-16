<!--
  데이터 모드 진단 탭 맨 위의 '학습' 줄: 가장 좋은 버전 · F1 · 그 뒤 고친 문장 n · 몫 · 도는 되풀이 학습의 시간.
  고친 몫이 5% 이상이면 '다시 학습 권함'. [버전 n · 1위 #k](가장 최근 데이터의 1위)는 모델 모드의 그 버전 페이지를 열고,
  [학습 화면]은 학습 모드의 진행 탭으로 간다. 버전이 없고 도는 학습도 없으면 그리지 않는다.
-->
<script setup lang="ts">
import { ArrowRight, GraduationCap, Trophy } from '@lucide/vue'
import { useIntervalFn } from '@vueuse/core'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt } from '@/system/format'
import { shortBase } from '@/system/models/board'
import { Button } from '@/system/ui/button'

import { useBoard } from '@/modules/classification/training/useBoard'

import { trainingClock, useTraining } from '@/modules/classification/training/useTraining'
import { scoreText } from '@/modules/classification/training/words'

const props = defineProps<{
  datasetId: number
}>()

// 가장 좋은 버전 뒤 고친 몫이 이만큼 넘으면 다시 학습을 권한다
const RETRAIN_SHARE = 0.05
// 걸린 시간을 다시 그리는 간격(밀리초)
const CLOCK_MS = 30_000

const { state, running } = useTraining(() => props.datasetId)
const { versions, latestTop } = useBoard(() => props.datasetId)
// 다 학습한 버전 수(학습 모드 머리의 '모델 n'과 같은 셈)
const doneCount = computed(() => versions.value.filter((version) => version.status === 'done').length)
const now = ref(Date.now())
useIntervalFn(() => (now.value = Date.now()), CLOCK_MS)

const stale = computed(() => state.value?.stale ?? null)
const model = computed(() => state.value?.models.find((item) => item.number === stale.value?.number) ?? null)
const share = computed(() => (stale.value && stale.value.total ? stale.value.changed / stale.value.total : 0))
const isRetrainWise = computed(() => !running.value && share.value >= RETRAIN_SHARE)
const clock = computed(() => trainingClock(state.value, now.value, true))
const shown = computed(() => Boolean(stale.value || running.value))
</script>

<template>
  <section v-if="shown" class="card overflow-hidden" aria-label="학습" data-training-line>
    <div
      class="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1.5 bg-[color-mix(in_oklab,var(--muted)_45%,var(--card))] py-1.5 pr-3.5 pl-6 text-meta text-muted-foreground"
    >
      <span class="inline-flex flex-wrap items-center gap-1.5">
        <GraduationCap class="size-3.5" />
        <b class="text-ui font-semibold text-foreground">학습</b>
        <template v-if="model">
          <span>· 가장 좋은 #{{ model.number }} · F1 {{ scoreText(model.score) }}</span>
          <span v-if="stale">
            · 뒤에 고친 것 <b class="font-semibold text-foreground">{{ fmt(stale.changed) }}</b> · {{ Math.round(share * 100) }}%
          </span>
        </template>
        <span v-if="clock">· 되풀이 학습 <b class="font-semibold text-foreground">{{ clock }}</b></span>
      </span>
      <span class="ml-auto flex flex-wrap items-center gap-2">
        <span
          v-if="isRetrainWise"
          class="inline-flex h-[22px] items-center rounded-md bg-card px-2 text-meta font-semibold text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_45%,transparent)]"
          data-retrain
        >
          다시 학습 권함
        </span>
        <Button v-if="latestTop" variant="outline" size="sm" as-child>
          <RouterLink
            :to="{ name: 'classification-model', params: { datasetId, number: latestTop.number } }"
            data-action="open-board"
          >
            <Trophy />버전 {{ fmt(doneCount) }} · 1위 {{ shortBase(latestTop.base_model) }} #{{ latestTop.number }}
          </RouterLink>
        </Button>
        <Button variant="outline" size="sm" as-child>
          <RouterLink :to="{ name: 'classification-training', params: { datasetId } }" data-action="open-training">
            <GraduationCap />학습 화면<ArrowRight />
          </RouterLink>
        </Button>
      </span>
    </div>
  </section>
</template>
