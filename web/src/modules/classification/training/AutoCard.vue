<!--
  학습 상태 카드 (학습 모드 · 진행 탭 맨 위, 진단의 종합 상태와 같은 틀):
    왼쪽      학습: 도는 중이면 걸린 분 / 상한 · 끝났으면 끝남 · 멈춤 · 실패
    수        쓰는 모델 F1(학습 전 기준) · 모델 수(나아짐 · 되돌림) · 고친 데이터(라벨 바꾸기 · 사람 확인)
    오른쪽    장치 · 평가셋 · 시작 시각, [지금 끝내기](가장 좋은 판으로 끝냄) · [멈추기] 또는 [새 학습]
    아래 줄   지금 회차의 고리: (메모리 확인 · 설정 찾기 →) 학습 #n → 평가셋 → 틀린 것 나누기 → 데이터 탓 고치기 → 다음 모델 (지금 칸 강조)
-->
<script setup lang="ts">
import {
  ArrowRight,
  CircleCheck,
  CircleDashed,
  Flag,
  LoaderCircle,
  OctagonAlert,
  Pause,
  Pencil,
  Plus,
  RotateCw,
  Target,
  TriangleAlert,
  Boxes,
} from '@lucide/vue'
import { computed } from 'vue'

import { dateTimeText, fmt } from '@/system/format'
import { Button } from '@/system/ui/button'

import { trainingClock } from '@/modules/classification/training/useTraining'
import { baselineOf, scoreText } from '@/modules/classification/training/words'
import type { TrainingStateRead } from '@/modules/classification/types'

const props = defineProps<{
  state: TrainingStateRead
  // 지금 시각(밀리초). 부모가 1초마다 바꿔 걸린 분을 다시 그린다.
  now: number
  busy: boolean
}>()

const emit = defineEmits<{
  finish: []
  stop: []
  restart: []
}>()

const run = computed(() => props.state.run)
const running = computed(() => run.value?.status === 'running')
const used = computed(() => props.state.models.find((model) => model.number === props.state.used) ?? null)
const baseline = computed(() => baselineOf(props.state.models))
const doneModels = computed(() => props.state.models.filter((model) => model.status === 'done'))
const reverted = computed(() => doneModels.value.filter((model) => model.kept === false).length)
const improved = computed(() => doneModels.value.length - reverted.value)
const clock = computed(() => trainingClock(props.state, props.now, true))

const status = computed(() => {
  if (running.value) return { word: clock.value ?? '도는 중', icon: LoaderCircle, tone: 'text-primary', spin: true }
  const value = run.value?.status
  if (value === 'failed') return { word: '실패', icon: OctagonAlert, tone: 'text-danger-ink', spin: false }
  if (value === 'stopped') return { word: '멈춤', icon: TriangleAlert, tone: 'text-warning-ink', spin: false }
  if (used.value) return { word: `#${used.value.number} 쓰는 중`, icon: CircleCheck, tone: 'text-success-ink', spin: false }
  return { word: '아직 없음', icon: CircleDashed, tone: 'text-muted-foreground', spin: false }
})

// 지금 회차의 고리에서 지금 칸: 도는 단계의 열쇠(train-n · fix-n)로 정한다.
const loopNow = computed(() => {
  const steps = run.value?.steps ?? []
  const current = steps.find((step) => step.status === 'running')
  if (!running.value || !current) return null
  if (current.key === 'search' || current.key === 'probe') return 'search'
  if (String(current.key).startsWith('fix-')) return 'fix'
  if (current.plan === '판정 모델') return 'blame'
  return 'train'
})
// 첫 판 전 단계(메모리 확인 · 설정 찾기): 있으면 고리 앞에 한 칸. 도는 동안은 그 단계의 이름과 지금 후보 · 배치
const searchStep = computed(() => {
  const steps = (run.value?.steps ?? []).filter((step) => step.key === 'probe' || step.key === 'search')
  return steps.find((step) => step.status === 'running') ?? steps[steps.length - 1] ?? null
})
const trainingNumber = computed(() => {
  const phase = props.state.progress?.phase ?? ''
  return phase.startsWith('학습 #') ? phase.slice(3) : null
})
const percent = computed(() => {
  const progress = props.state.progress
  if (!progress?.total) return null
  return Math.min(99, Math.round(((progress.done ?? 0) * 100) / progress.total))
})

const STAGES = [
  { key: 'train', name: '학습', no: '1' },
  { key: 'blame', name: '틀린 것 나누기', no: '2' },
  { key: 'fix', name: '데이터 탓 고치기', no: '3' },
]
</script>

<template>
  <section class="@container card overflow-hidden" aria-label="학습 상태" data-training-status>
    <div class="flex flex-wrap items-center gap-x-8 gap-y-4 px-6 py-5">
      <div class="min-w-0">
        <div class="caps">{{ running && state.progress?.params.mode === 'auto' ? '자동 개선' : '학습' }}</div>
        <div class="mt-1 flex items-center gap-2.5" :class="status.tone">
          <component :is="status.icon" class="size-7" :class="status.spin ? 'animate-spin' : ''" :stroke-width="2" />
          <span class="text-kpi font-bold tracking-[-0.03em] whitespace-nowrap" data-training-word>{{ status.word }}</span>
        </div>
        <div v-if="running" class="mt-0.5 text-meta text-muted-foreground">나아지지 않으면 일찍 끝남</div>
        <div v-else-if="run?.error" class="mt-0.5 max-w-[22rem] text-meta text-muted-foreground">{{ run.error }}</div>
      </div>
      <div class="hidden w-px self-stretch bg-border @min-[56rem]:block" />
      <div class="flex flex-wrap gap-x-6 gap-y-3" data-kpi>
        <div>
          <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><Target class="size-3.5" />쓰는 모델 F1</div>
          <div class="text-kpi font-semibold tracking-[-0.02em]">{{ scoreText(used?.score) }}</div>
          <div class="text-meta text-muted-foreground">학습 전 <s class="text-subtle-foreground">{{ scoreText(baseline) }}</s></div>
        </div>
        <div>
          <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><Boxes class="size-3.5" />모델</div>
          <div class="text-kpi font-semibold tracking-[-0.02em]">{{ fmt(doneModels.length) }}</div>
          <div class="text-meta text-muted-foreground">유지 {{ improved }} · 되돌림 {{ reverted }}</div>
        </div>
        <div>
          <div class="flex items-center gap-1.5 text-ui text-muted-foreground"><Pencil class="size-3.5" />고친 데이터</div>
          <div class="text-kpi font-semibold tracking-[-0.02em]">{{ fmt(run?.changed ?? 0) }}</div>
          <div class="text-meta text-muted-foreground">사람 확인 {{ fmt(run?.held ?? 0) }}</div>
        </div>
      </div>
      <div class="hidden w-px self-stretch bg-border @min-[56rem]:block" />
      <dl class="grid grid-cols-[auto_auto] gap-x-3 gap-y-0.5 text-ui">
        <dt class="text-muted-foreground">장치</dt>
        <dd class="font-semibold">{{ state.progress?.params.device ?? used?.device ?? '—' }}</dd>
        <dt class="text-muted-foreground">평가셋</dt>
        <dd class="font-semibold">{{ fmt(state.plan.eval_rows) }} · 데이터의 분할</dd>
        <dt class="text-muted-foreground">시작</dt>
        <dd class="font-semibold">{{ dateTimeText(run?.created_at) || '—' }}</dd>
      </dl>
      <div class="ml-auto flex flex-wrap gap-2 @max-[51.25rem]:ml-0 @max-[51.25rem]:w-full">
        <template v-if="running">
          <Button variant="outline" size="lg" :disabled="busy || run?.stop_requested" data-action="training-finish" @click="emit('finish')">
            <Flag />{{ run?.stop_requested ? '끝내는 중' : '지금 끝내기' }}
          </Button>
          <Button variant="ghost" size="lg" :disabled="busy || run?.stop_requested" data-action="training-stop" @click="emit('stop')">
            <Pause />멈추기
          </Button>
        </template>
        <Button v-else size="lg" data-action="training-new" @click="emit('restart')"><Plus />새 학습</Button>
      </div>
    </div>

    <div v-if="running" class="border-t" data-flow-line>
      <div class="flex flex-wrap items-center gap-y-2 px-[18px] py-3">
        <template v-if="searchStep">
          <span
            class="inline-flex h-[34px] items-center gap-[7px] rounded-full border pr-[13px] pl-1.5 text-ui whitespace-nowrap"
            :class="
              loopNow === 'search'
                ? 'border-[color-mix(in_oklab,var(--primary)_55%,var(--border))] bg-accent text-foreground shadow-[0_0_0_2px_color-mix(in_oklab,var(--primary)_30%,transparent)]'
                : 'border-border bg-card text-muted-foreground'
            "
            data-loop-stage="search"
          >
            <span
              class="inline-grid size-[22px] place-items-center rounded-full text-[11.5px] font-bold"
              :class="loopNow === 'search' ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground'"
            >0</span>
            <b class="font-[650]">{{ searchStep.title }}</b>
            <span v-if="loopNow === 'search' && searchStep.plan" class="text-meta font-semibold text-accent-foreground">
              {{ searchStep.key === 'search' ? `학습률 ${searchStep.plan}` : searchStep.plan }}
            </span>
          </span>
          <span class="flex min-w-8 flex-1 items-center gap-2 px-2 text-meta text-muted-foreground">
            <span class="h-px min-w-3 flex-1 bg-border-strong" /><ArrowRight class="size-3.5" /><span class="h-px min-w-3 flex-1 bg-border-strong" />
          </span>
        </template>
        <template v-for="(stage, index) in STAGES" :key="stage.key">
          <span
            class="inline-flex h-[34px] items-center gap-[7px] rounded-full border pr-[13px] pl-1.5 text-ui whitespace-nowrap"
            :class="
              loopNow === stage.key
                ? 'border-[color-mix(in_oklab,var(--primary)_55%,var(--border))] bg-accent text-foreground shadow-[0_0_0_2px_color-mix(in_oklab,var(--primary)_30%,transparent)]'
                : 'border-border bg-card text-muted-foreground'
            "
            :data-loop-stage="stage.key"
          >
            <span
              class="inline-grid size-[22px] place-items-center rounded-full text-[11.5px] font-bold"
              :class="loopNow === stage.key ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground'"
            >{{ stage.no }}</span>
            <b class="font-[650]">{{ stage.key === 'train' && trainingNumber ? `학습 ${trainingNumber}` : stage.name }}</b>
            <span v-if="stage.key === 'train' && loopNow === 'train' && percent !== null" class="text-meta font-semibold text-accent-foreground">{{ percent }}%</span>
          </span>
          <span
            class="flex flex-1 items-center gap-2 px-2 text-meta text-muted-foreground"
            :class="index < STAGES.length - 1 ? 'min-w-8' : 'min-w-max'"
          >
            <span class="h-px min-w-3 flex-1 bg-border-strong" />
            <ArrowRight v-if="index < STAGES.length - 1" class="size-3.5" />
            <span v-else class="inline-flex items-center gap-1 font-[550] whitespace-nowrap"><RotateCw class="size-3.5" />다음 모델</span>
            <span class="h-px min-w-3 flex-1 bg-border-strong" />
          </span>
        </template>
      </div>
    </div>
  </section>
</template>
