<!--
  학습 준비 카드 (학습 모드 · 진행 탭의 처음 · [새 학습]): 사람은 방식 · 장치 · 시간을 고르고, 설정은 학습 도우미에 맡기거나 직접 정한다.
    방식  한 번 학습 · 자동 개선(학습 → 틀린 것 나누기 → 데이터 탓 고치기를 시간 안에서 되풀이)
    베이스 모델  내장 bge-m3 · 받은 모델 가운데 고름(층 · 최대 길이 · 크기) · [다른 모델 받기](허깅페이스 인코더 모델, BaseDownloadDialog) ·
                 이어 학습은 아직 · [모델 화면]. 바꾸면 GET …/training/plan?base=로 다시 재 층 · 최대 길이 · 메모리 · 시간을 바꾼다.
    장치  이 PC의 장치마다 맞음(들어감 · 빠듯 · 안 들어감 · 느림) · 필요 / 여유 메모리 · 모델마다 어림. 학습 도우미가 권한 장치를 먼저 고른다.
          장치 표가 34rem보다 좁으면(도우미 창을 옆에 둘 때) 필요 / 여유 칸을 뺀다.
    시간  상한(10 · 30 · 60분 · 나아지지 않을 때까지). 나아지지 않으면 일찍 끝난다.
    설정  [자동 | 직접]. 자동은 학습 도우미가 정한 값 한 줄(층은 늘 전체 · 최대 길이는 가장 긴 문장의 토큰으로 정해 칸이 없음, 학습률은 '찾기'),
          직접은 칸마다 정하고 옆에 자동 값:
          학습률(찾기 · 후보 넷) · K-Fold 교차 검증의 폴드는 몇 가지 가운데
          고르고, 에폭 · 배치는 범위 안의 자연수를 적는다(범위 밖이면 그 칸이 빨갛고 시작을 막는다).
          직접 정한 값이 바뀌면 GET …/training/plan으로 다시 재 장치마다 메모리 · 시간 어림을 바꾼다. 자동 값과 다른 칸만 보낸다.
          자동 개선은 모든 판이 같은 설정이다(바뀌는 것은 데이터뿐이라 고친 효과를 잴 수 있다).
    계획  바탕 모델(전체 층) · 학습률(찾기: 후보를 교차 검증으로 견줌 · 약 n분, 직접이면 그 값) · 평가셋(데이터 쪽 분할, 누수가 있으면
          호박 경고와 [분할 보기]) · 폴드 · 최대 길이 ·
          고치는 몫 · 되돌림 (읽기만)
  [자동 개선 시작] → POST /classification/datasets/{id}/training. 시작할 수 없으면 까닭(blocked)을 보이고 버튼을 막는다.
-->
<script setup lang="ts">
import { Box, Download, GitBranchPlus, GraduationCap, LoaderCircle, OctagonAlert, Play } from '@lucide/vue'
import { useDebounceFn } from '@vueuse/core'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { fileSize, fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import BaseDownloadDialog from '@/system/models/BaseDownloadDialog.vue'
import { NativeSelect } from '@/system/ui/native-select'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

import { getTrainingPlan } from '@/modules/classification/api'
import { dataRoute } from '@/modules/classification/diagnosis/checks'
import {
  FIT_WORDS,
  gigabytes,
  SEARCH_LR,
  SETTING_FIELDS,
  settingsLine,
  settingText,
} from '@/modules/classification/training/words'
import type {
  TrainingCreate,
  TrainingMinutes,
  TrainingMode,
  TrainingPlanRead,
  TrainingSettingKey,
  TrainingSettings,
} from '@/modules/classification/types'

const props = defineProps<{
  datasetId: number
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

// 설정: 학습 도우미에 맡김 · 직접 정함
type SettingsWay = 'auto' | 'manual'
const WAYS: SegmentedOption<SettingsWay>[] = [
  { value: 'auto', label: '자동' },
  { value: 'manual', label: '직접' },
]
// 직접 정한 값이 바뀐 뒤 계획을 다시 재기까지 기다리는 시간(밀리초)
const REPLAN_WAIT_MS = 300
// 자연수를 적는 칸 (나머지는 몇 가지 가운데 고른다)
const NUMBER_KEYS: TrainingSettingKey[] = ['epochs', 'batch']

// 고른 베이스 모델(처음엔 받은 계획의 것, 보통 내장 bge-m3) · 받기 창
const base = ref<string>(props.plan.base_model)
const downloadOpen = ref(false)

const mode = ref<TrainingMode>('auto')
const minutes = ref<TrainingMinutes>(30)
const device = ref<string>('')
const way = ref<SettingsWay>('auto')
// 직접 정하는 값. 처음엔 학습 도우미의 값으로 채운다(학습률은 '찾기').
const manual = ref<TrainingSettings>({ ...props.plan.auto, lr: SEARCH_LR })
// 고른 장치에서 학습 도우미의 값 (배치는 GPU · CPU가 다르고, 학습률은 설정 찾기로 고른다)
const autoValues = computed<TrainingSettings>(() => ({
  ...(shownPlan.value.device_auto[device.value] ?? shownPlan.value.auto),
  lr: SEARCH_LR,
}))
// 직접 정한 값으로 다시 잰 계획. 자동이거나 아직 못 쟀으면 null(받은 계획을 쓴다)
const replanned = ref<TrainingPlanRead | null>(null)
const replanError = ref<string | null>(null)
let controller: AbortController | null = null

// 자연수 칸에 적힌 글. 범위 안의 자연수일 때만 manual에 들어간다.
const drafts = ref<Partial<Record<TrainingSettingKey, string>>>(
  Object.fromEntries(NUMBER_KEYS.map((key) => [key, String(props.plan.auto[key])])),
)

// 다시 재야 하는지: 받은 계획과 다른 베이스 모델이거나 직접 정한 칸이 있을 때
const needsReplan = computed(() => base.value !== props.plan.base_model || (way.value === 'manual' && changedCount.value > 0))
const shownPlan = computed(() => (needsReplan.value && replanned.value) || props.plan)
const chosenBase = computed(() => shownPlan.value.bases.find((item) => item.name === base.value) ?? null)
// 범위 밖이거나 자연수가 아닌 칸
const invalidKeys = computed(() =>
  way.value === 'manual' ? NUMBER_KEYS.filter((key) => parseNatural(key, drafts.value[key] ?? '') === null) : [],
)

/** 칸의 글이 범위 안의 자연수면 그 수, 아니면 null. */
function parseNatural(key: TrainingSettingKey, text: string): number | null {
  if (!/^\d+$/.test(text.trim())) return null
  const value = Number(text.trim())
  const [low, high] = props.plan.ranges[key]
  return value >= low && value <= high ? value : null
}

function onDraft(key: TrainingSettingKey, text: string | number): void {
  drafts.value[key] = String(text)
  const value = parseNatural(key, String(text))
  if (value !== null) manual.value[key] = value
}
// 직접 정한 값 가운데 학습 도우미의 값과 다른 칸
const changed = computed<Partial<TrainingSettings>>(() => {
  if (way.value !== 'manual') return {}
  const picked: Partial<TrainingSettings> = {}
  for (const { key } of SETTING_FIELDS) {
    if (manual.value[key] !== autoValues.value[key]) picked[key] = manual.value[key]
  }
  return picked
})
const changedCount = computed(() => Object.keys(changed.value).length)
// 이번 학습의 설정 (계획 줄): 학습 도우미의 값 위에 직접 정한 칸
const effective = computed<TrainingSettings>(() => ({ ...autoValues.value, ...changed.value }))

/** 칸 하나의 고를 값: 화면이 보이는 값 + 학습 도우미의 값(없으면 더함), 작은 것부터. */
function optionsOf(key: TrainingSettingKey): SegmentedOption<number>[] {
  const values = [...new Set([...(props.plan.choices[key] ?? []), autoValues.value[key]])].sort((a, b) => a - b)
  return values.map((value) => ({ value, label: settingText(key, value) }))
}

const replan = useDebounceFn(async (): Promise<void> => {
  controller?.abort()
  if (!needsReplan.value) {
    replanned.value = null
    return
  }
  const current = new AbortController()
  controller = current
  const isOtherBase = base.value !== props.plan.base_model
  try {
    replanned.value = await getTrainingPlan(props.datasetId, changed.value, current.signal, isOtherBase ? base.value : null)
    replanError.value = null
  } catch (failure) {
    if (!isAbortError(failure)) replanError.value = errorMessage(failure)
  }
}, REPLAN_WAIT_MS)

watch([way, manual, base], () => void replan(), { deep: true })

// 받은 모델을 바로 고른다(다시 잰 계획에 새 모델이 들어 있다)
function onDownloaded(name: string): void {
  base.value = name
  void replan()
}
// 학습 도우미의 값이 바뀌면(장치를 바꿈 · 데이터가 바뀌어 다시 읽음) 아직 직접 바꾸지 않은 칸은 따라간다.
watch(autoValues, (auto, before) => {
  for (const { key } of SETTING_FIELDS) {
    if (manual.value[key] === before[key]) manual.value[key] = auto[key]
  }
})
// 칸 밖에서 값이 바뀌면(자동 값을 따라감) 적힌 글도 맞춘다. 고치는 중인 잘못된 글은 그대로 둔다.
watch(
  () => NUMBER_KEYS.map((key) => manual.value[key]),
  () => {
    for (const key of NUMBER_KEYS) {
      const typed = parseNatural(key, drafts.value[key] ?? '')
      if (typed !== null && typed !== manual.value[key]) drafts.value[key] = String(manual.value[key])
    }
  },
)
onBeforeUnmount(() => controller?.abort())

watch(
  () => shownPlan.value.devices,
  (devices) => {
    if (devices.some((row) => row.key === device.value)) return
    device.value = (devices.find((row) => row.recommended) ?? devices[0])?.key ?? ''
  },
  { immediate: true },
)

const chosen = computed(() => shownPlan.value.devices.find((row) => row.key === device.value) ?? null)
const canStart = computed(
  () =>
    !props.busy &&
    !shownPlan.value.blocked &&
    !replanError.value &&
    invalidKeys.value.length === 0 &&
    chosen.value !== null &&
    chosen.value.fit !== 'no',
)
const perModel = computed(() => Math.max(1, Math.ceil((chosen.value?.seconds ?? 0) / 60)))
// 학습률을 설정 찾기로 고르는지 (직접 정하지 않았으면) · 찾는 데 드는 시간(분)
const wantsSearch = computed(() => effective.value.lr === SEARCH_LR && shownPlan.value.search_share !== null)
const searchMinutes = computed(() =>
  Math.max(1, Math.ceil(((chosen.value?.seconds ?? 0) * (shownPlan.value.search_share ?? 0)) / 60)),
)
// 시간 상한 안에 찾기와 판 하나가 다 들어가는지 (안 들어가면 서버도 찾지 않고 기본 학습률을 쓴다)
const searchFits = computed(
  () => mode.value === 'once' || !minutes.value || minutes.value >= searchMinutes.value + perModel.value,
)
const isSearching = computed(() => wantsSearch.value && searchFits.value)
const plannedModels = computed(() => {
  if (mode.value === 'once') return 1
  const limit = (minutes.value || 60) - (isSearching.value ? searchMinutes.value : 0)
  return Math.max(1, Math.min(8, Math.floor(limit / perModel.value)))
})

function start(): void {
  if (!canStart.value) return
  emit('start', {
    device: device.value,
    mode: mode.value,
    minutes: mode.value === 'once' ? 0 : minutes.value,
    settings: changedCount.value ? changed.value : null,
    base: base.value,
  })
}
</script>

<template>
  <section class="card overflow-hidden" aria-label="학습 준비" data-training-start>
    <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
      <h2 class="inline-flex items-center gap-2 text-body font-semibold"><GraduationCap class="size-4 text-muted-foreground" />학습 준비</h2>
      <span class="text-meta text-muted-foreground">장치 · 시간 고름 · 설정은 자동 또는 직접</span>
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

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3" data-training-base>
      <span class="pt-1 text-ui font-semibold text-muted-foreground">베이스 모델</span>
      <span class="grid gap-1.5">
        <span class="flex flex-wrap items-center gap-2">
          <NativeSelect v-model="base" class="w-64 font-mono text-[12.5px]" aria-label="베이스 모델" data-training-base-select>
            <option v-for="item in shownPlan.bases" :key="item.name" :value="item.name" :disabled="!item.ready">
              {{ item.name }}{{ item.source === 'builtin' ? ' · 내장' : '' }}{{ item.ready ? '' : ' · 파일 없음' }}
            </option>
          </NativeSelect>
          <Button variant="outline" size="sm" data-action="training-base-download" @click="downloadOpen = true"><Download />다른 모델 받기</Button>
          <!-- 기능 미구현: 사용자와 함께 구현 -->
          <Button variant="quiet" size="sm" data-todo="training-continue"><GitBranchPlus />이어 학습</Button>
          <RouterLink to="/models" class="inline-flex items-center gap-1 text-meta font-semibold text-accent-foreground hover:underline"><Box class="size-3" />모델 화면</RouterLink>
        </span>
        <span v-if="chosenBase" class="text-meta tabular-nums text-muted-foreground">
          처음부터 · {{ chosenBase.model_type }} · {{ fmt(chosenBase.layers) }}층 · 최대 {{ fmt(chosenBase.max_tokens) }}토큰 · {{ fileSize(chosenBase.weight_bytes) }}
        </span>
      </span>
      <BaseDownloadDialog v-model:open="downloadOpen" @done="onDownloaded" />
    </div>

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">장치</span>
      <div class="@container overflow-hidden rounded-[10px] border" role="radiogroup" aria-label="장치">
        <div class="grid grid-cols-[36px_minmax(0,1fr)_76px_150px_84px_52px] @max-[34rem]:grid-cols-[28px_minmax(0,1fr)_76px_56px_40px] items-center gap-x-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 py-1.5 text-meta font-semibold text-muted-foreground">
          <span></span><span>장치</span><span>맞음</span><span class="@max-[34rem]:hidden">필요 / 여유</span><span class="text-right">모델마다</span><span></span>
        </div>
        <button
          v-for="row in shownPlan.devices"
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

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3" data-training-settings>
      <span class="pt-1 text-ui font-semibold text-muted-foreground">설정</span>
      <span class="grid gap-1.5">
        <span class="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <Segmented v-model="way" :options="WAYS" label="설정" />
          <span class="text-meta text-muted-foreground">
            {{ way === 'auto' ? '학습 도우미가 정함 · 데이터 크기 · 길이 · 장치로' : `직접 ${changedCount}칸 · 나머지 자동` }}<template
              v-if="mode === 'auto'"
            > · 모든 판 같은 설정</template>
          </span>
        </span>
        <span v-if="way === 'auto'" class="text-ui font-[550]" data-settings-line>{{ settingsLine(autoValues) }}</span>
        <span v-else class="grid gap-1.5 rounded-[10px] border px-3 py-2.5" data-settings-fields>
          <span
            v-for="field in SETTING_FIELDS"
            :key="field.key"
            class="flex flex-wrap items-center gap-x-2.5 gap-y-1"
            :data-setting="field.key"
          >
            <span class="w-[112px] shrink-0 text-ui whitespace-nowrap text-muted-foreground">{{ field.name }}</span>
            <span v-if="NUMBER_KEYS.includes(field.key)" class="inline-flex items-center gap-1.5">
              <Input
                :model-value="drafts[field.key]"
                type="number"
                inputmode="numeric"
                :min="plan.ranges[field.key][0]"
                :max="plan.ranges[field.key][1]"
                step="1"
                class="h-7 w-20 tabular-nums"
                :aria-label="field.name"
                :aria-invalid="invalidKeys.includes(field.key) || undefined"
                @update:model-value="onDraft(field.key, $event)"
              />
            </span>
            <Segmented v-else v-model="manual[field.key]" :options="optionsOf(field.key)" :label="field.name" />
            <span v-if="invalidKeys.includes(field.key)" class="text-meta font-semibold text-danger-ink" data-setting-invalid>
              자연수 {{ plan.ranges[field.key][0] }}~{{ plan.ranges[field.key][1] }}
            </span>
            <span
              v-else
              class="text-meta text-muted-foreground"
              :class="manual[field.key] === autoValues[field.key] ? '' : 'font-semibold text-accent-foreground'"
            >
              {{ manual[field.key] === autoValues[field.key] ? '자동' : `직접 · 자동 ${settingText(field.key, autoValues[field.key])}` }}
            </span>
          </span>
          <span v-if="replanError" class="text-ui text-danger-ink" data-settings-error>{{ replanError }}</span>
        </span>
      </span>
    </div>

    <div class="grid grid-cols-[104px_minmax(0,1fr)] items-start gap-x-4 border-b px-[18px] py-3">
      <span class="pt-1 text-ui font-semibold text-muted-foreground">계획</span>
      <ol class="m-0 grid list-none gap-1 rounded-[10px] border bg-[color-mix(in_oklab,var(--muted)_45%,var(--card))] px-3 py-2.5 text-ui" data-training-plan>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">1</span><span><b class="font-semibold">{{ shownPlan.base_model }}</b> 전체 층 + 분류 머리 · 문장 {{ fmt(plan.rows) }} · 라벨 {{ plan.labels }}</span></li>
        <li class="flex gap-2" data-plan-lr>
          <span class="text-meta font-semibold text-muted-foreground">·</span>
          <span v-if="isSearching">
            학습률 <b class="font-semibold">찾기</b> · {{ (plan.choices.lr ?? []).map((rate) => settingText('lr', rate)).join(' · ') }}를 교차 검증으로 견줌
            · 걸러 가며 잼 · 약 {{ searchMinutes }}분
          </span>
          <span v-else-if="wantsSearch">
            학습률 <b class="font-semibold">{{ settingText('lr', plan.auto.lr) }}</b> ·
            <span class="text-warning-ink">시간 모자람 · 찾지 않음</span> (찾기 약 {{ searchMinutes }}분 + 모델 약 {{ perModel }}분)
          </span>
          <span v-else>학습률 <b class="font-semibold">{{ settingText('lr', effective.lr) }}</b> · 직접 정함 · 찾지 않음</span>
        </li>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">2</span><span>
          평가셋 <b class="font-semibold">{{ fmt(plan.eval_rows) }}</b> · 데이터의 분할 · 학습 도우미는 고치지 않음
          <template v-if="plan.split_leaks">
            · <b class="font-semibold text-warning-ink">누수 {{ fmt(plan.split_leaks) }}묶음</b> ·
            <RouterLink class="text-primary hover:underline" :to="dataRoute(datasetId, { problem: 'split_leak' })">보기</RouterLink>
          </template>
        </span></li>
        <li class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">3</span><span>{{ effective.folds }}폴드 교차 검증 · 배치 {{ effective.batch }} · 에폭은 검증 손실로 멈춤(최대 {{ effective.epochs }})</span></li>
        <li class="flex gap-2" data-plan-length>
          <span class="text-meta font-semibold text-muted-foreground">·</span>
          <span>
            최대 <b class="font-semibold">{{ effective.max_len }}토큰</b> · 가장 긴 문장 {{ fmt(plan.longest_tokens) }}토큰보다 조금 크게
            <template v-if="plan.tokens_by === 'chars'"> · 글자 수 어림</template>
          </span>
        </li>
        <li class="flex gap-2" data-plan-probe>
          <span class="text-meta font-semibold text-muted-foreground">·</span>
          <span>메모리 확인 · 가장 긴 {{ effective.batch }}문장으로 두 걸음 먼저 · 모자라면 배치 반으로</span>
        </li>
        <li v-if="mode === 'auto'" class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">4</span><span>틀린 것을 데이터 탓 · 모델 탓 · 애매로 · 데이터 탓 절반까지 고치고 다시 학습</span></li>
        <li v-if="mode === 'auto'" class="flex gap-2"><span class="text-meta font-semibold text-muted-foreground">5</span><span>나빠지면 그 고치기를 되돌림 · 애매는 사람 확인 · 영구 삭제 없음</span></li>
      </ol>
    </div>

    <div v-if="shownPlan.blocked" class="flex items-center gap-2 border-b px-[18px] py-2.5 text-ui" data-training-blocked>
      <OctagonAlert class="size-4 text-danger" /><span class="text-danger-ink">{{ shownPlan.blocked }}</span>
    </div>

    <div class="flex flex-wrap items-center gap-2 px-[18px] py-3">
      <span class="text-meta text-muted-foreground">
        <template v-if="isSearching">설정 찾기 약 {{ searchMinutes }}분 · </template>모델마다 약 {{ perModel }}분<template
          v-if="mode === 'auto'"
        > · 최대 {{ minutes ? `${minutes}분` : '모델 8개' }}</template> · 작업으로 돎
      </span>
      <span v-if="error" class="text-ui text-danger-ink" data-training-error>{{ error }}</span>
      <Button v-if="cancellable" variant="outline" class="ml-auto" @click="emit('cancel')">취소</Button>
      <Button size="lg" :class="cancellable ? '' : 'ml-auto'" :disabled="!canStart" data-action="training-start" @click="start">
        <LoaderCircle v-if="busy" class="animate-spin" /><Play v-else />{{ mode === 'auto' ? '자동 개선 시작' : '학습 시작' }}
      </Button>
    </div>
  </section>
</template>
