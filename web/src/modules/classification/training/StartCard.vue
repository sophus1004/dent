<!--
  학습 준비 카드 (학습 모드 · 진행 탭의 처음 · [새 학습]): 사람은 방식 · 장치 · 시간만 고르고, 나머지는 학습 도우미의 계획이다.
    방식  한 번 학습 · 자동 개선(학습 → 틀린 것 나누기 → 데이터 탓 고치기를 시간 안에서 되풀이)
    장치  이 PC의 장치마다 맞음(들어감 · 빠듯 · 안 들어감 · 느림) · 필요 / 여유 메모리 · 모델마다 어림. 학습 도우미가 권한 장치를 먼저 고른다.
          장치 표가 34rem보다 좁으면(도우미 창을 옆에 둘 때) 필요 / 여유 칸을 뺀다.
    시간  상한(10 · 30 · 60분 · 나아지지 않을 때까지). 나아지지 않으면 일찍 끝난다.
    계획  바탕 모델 · 문장 · 평가셋 잠금 · 겹 · 최대 길이 · 고치는 몫 · 되돌림 (읽기만)
  [자동 개선 시작] → POST /classification/datasets/{id}/training. 시작할 수 없으면 까닭(blocked)을 보이고 버튼을 막는다.
-->
<script setup lang="ts">
import { GraduationCap, LoaderCircle, OctagonAlert, Play } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { Button } from '@/system/ui/button'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

import { FIT_WORDS, gigabytes } from '@/modules/classification/training/words'
import type { TrainingCreate, TrainingMinutes, TrainingMode, TrainingPlanRead } from '@/modules/classification/types'

const props = defineProps<{
  plan: TrainingPlanRead
  // 보내는 중인지 · 실패 까닭
  busy: boolean
  error: string | null
  // [취소]를 보일지 (모델이 이미 있어 새 학습을 열었을 때)
  cancellable?: boolean
}>()

const emit = defineEmits<{
  start: [data: TrainingCreate]
  cancel: []
}>()

const MODES: SegmentedOption<TrainingMode>[] = [
  { value: 'once', label: '한 번 학습' },
  { value: 'auto', label: '자동 개선' },
]
const MINUTES: SegmentedOption<TrainingMinutes>[] = [
  { value: 10, label: '10분' },
  { value: 30, label: '30분' },
  { value: 60, label: '1시간' },
  { value: 0, label: '나아지지 않을 때까지' },
]

const mode = ref<TrainingMode>('auto')
const minutes = ref<TrainingMinutes>(30)
const device = ref<string>('')

watch(
  () => props.plan.devices,
  (devices) => {
    if (devices.some((row) => row.key === device.value)) return
    device.value = (devices.find((row) => row.recommended) ?? devices[0])?.key ?? ''
  },
  { immediate: true },
)

const chosen = computed(() => props.plan.devices.find((row) => row.key === device.value) ?? null)
const canStart = computed(() => !props.busy && !props.plan.blocked && chosen.value !== null && chosen.value.fit !== 'no')
const perModel = computed(() => Math.max(1, Math.ceil((chosen.value?.seconds ?? 0) / 60)))
const plannedModels = computed(() => {
  if (mode.value === 'once') return 1
  const limit = minutes.value || 60
  return Math.max(1, Math.min(8, Math.floor(limit / perModel.value)))
})

function start(): void {
  if (!canStart.value) return
  emit('start', { device: device.value, mode: mode.value, minutes: mode.value === 'once' ? 0 : minutes.value })
}
</script>

<template>
  <section class="card overflow-hidden" aria-label="학습 준비" data-training-start>
    <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold"><GraduationCap class="size-4 text-muted-foreground" />학습 준비</h2>
      <span class="text-meta text-muted-foreground">장치 · 시간만 고름 · 나머지는 학습 도우미가 정함</span>
    </div>

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">방식</span>
      <span class="grid gap-1.5">
        <Segmented v-model="mode" :options="MODES" label="방식" />
        <span class="text-meta text-muted-foreground">
          {{ mode === 'auto' ? '학습 → 틀린 것 나누기 → 데이터 탓 고치기를 시간 안에서 되풀이' : '모델 하나 · 데이터는 그대로' }}
        </span>
      </span>
    </div>

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">장치</span>
      <div class="@container overflow-hidden rounded-[10px] border" role="radiogroup" aria-label="장치">
        <div class="grid grid-cols-[36px_minmax(0,1fr)_76px_150px_84px_52px] @max-[34rem]:grid-cols-[28px_minmax(0,1fr)_76px_56px_40px] items-center gap-x-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 py-1.5 text-meta font-semibold text-muted-foreground">
          <span></span><span>장치</span><span>맞음</span><span class="@max-[34rem]:hidden">필요 / 여유</span><span class="text-right">모델마다</span><span></span>
        </div>
        <button
          v-for="row in plan.devices"
          :key="row.key"
          type="button"
          role="radio"
          :aria-checked="device === row.key"
          :disabled="row.fit === 'no'"
          class="grid w-full grid-cols-[36px_minmax(0,1fr)_76px_150px_84px_52px] @max-[34rem]:grid-cols-[28px_minmax(0,1fr)_76px_56px_40px] items-center gap-x-2 border-b px-3 py-2 text-left text-ui last:border-b-0 disabled:opacity-50"
          :class="device === row.key ? 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]' : 'hover:bg-muted/60'"
          :data-device="row.key"
          @click="device = row.key"
        >
          <span
            class="grid size-[15px] place-items-center rounded-full"
            :class="device === row.key ? 'bg-primary' : 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]'"
          >
            <span v-if="device === row.key" class="size-[5px] rounded-full bg-card" />
          </span>
          <span class="min-w-0 truncate"><b class="font-semibold">{{ row.key }}</b> · {{ row.name || row.label }}</span>
          <span>
            <span class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold whitespace-nowrap" :class="FIT_WORDS[row.fit]?.tone">
              {{ FIT_WORDS[row.fit]?.name ?? row.fit }}
            </span>
          </span>
          <span class="tabular-nums text-muted-foreground @max-[34rem]:hidden">~{{ gigabytes(row.need_bytes) }} / {{ gigabytes(row.free_bytes) }}</span>
          <span class="text-right tabular-nums">약 {{ Math.max(1, Math.ceil(row.seconds / 60)) }}분</span>
          <span class="text-right">
            <span v-if="row.recommended" class="inline-flex h-[18px] items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground">권장</span>
          </span>
        </button>
      </div>
    </div>

    <div v-if="mode === 'auto'" class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">시간</span>
      <span class="grid gap-1.5">
        <Segmented v-model="minutes" :options="MINUTES" label="시간" />
        <span class="text-meta text-muted-foreground">상한 · 나아지지 않으면 일찍 끝남 · 모델 최대 {{ plannedModels }}개 어림</span>
      </span>
    </div>

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">계획</span>
      <ol class="m-0 grid list-none gap-1 rounded-[10px] border bg-[color-mix(in_oklab,var(--muted)_45%,var(--card))] px-3 py-2.5 text-ui" data-training-plan>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">1</span><span><b class="font-semibold">{{ plan.base_model }}</b> 위 {{ plan.unfreeze }}층 · 문장 {{ fmt(plan.rows) }} · 라벨 {{ plan.labels }}</span></li>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">2</span><span>평가셋 <b class="font-semibold">{{ fmt(plan.eval_rows) }} 잠금</b> · 묶음째 · 두 도우미 모두 못 봄</span></li>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">3</span><span>{{ plan.folds }}겹 교차 예측 · 최대 {{ plan.max_len }}토큰 · 에폭은 검증 손실로 멈춤(최대 {{ plan.epochs }})</span></li>
        <li v-if="mode === 'auto'" class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">4</span><span>틀린 것을 데이터 탓 · 모델 탓 · 애매로 · 데이터 탓 절반까지 고치고 다시 학습</span></li>
        <li v-if="mode === 'auto'" class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">5</span><span>나빠지면 그 고치기를 되돌림 · 애매는 사람 확인 · 영구 삭제 없음</span></li>
      </ol>
    </div>

    <div v-if="plan.blocked" class="flex items-center gap-2 border-b px-[18px] py-2.5 text-ui" data-training-blocked>
      <OctagonAlert class="size-4 text-danger" /><span class="text-danger-ink">{{ plan.blocked }}</span>
    </div>

    <div class="flex flex-wrap items-center gap-2 px-[18px] py-3">
      <span class="text-meta text-muted-foreground">
        모델마다 약 {{ perModel }}분<template v-if="mode === 'auto'"> · 최대 {{ minutes ? `${minutes}분` : '모델 8개' }}</template> · 작업으로 돎
      </span>
      <span v-if="error" class="text-ui text-danger-ink" data-training-error>{{ error }}</span>
      <Button v-if="cancellable" variant="outline" class="ml-auto" @click="emit('cancel')">취소</Button>
      <Button size="lg" :class="cancellable ? '' : 'ml-auto'" :disabled="!canStart" data-action="training-start" @click="start">
        <LoaderCircle v-if="busy" class="animate-spin" /><Play v-else />{{ mode === 'auto' ? '자동 개선 시작' : '학습 시작' }}
      </Button>
    </div>
  </section>
</template>
