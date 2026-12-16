<!--
  모델 모드 · 써 보기 탭(#/classification/<id>/models/try?model=<버전>): 버전을 메모리에 로드해 문장 하나를 넣고 어떻게 추론하는지 본다.
    왼쪽  버전(파일 있는 다 학습한 버전, 처음엔 주소의 버전 → 로드된 버전 → 가장 좋은 버전) · 버전 로드 한 줄(LoadBar) ·
          문장(말로 적거나 [평가셋에서] 하나 꺼냄 → 정답을 안다) · [추론] · 최근(이 창에서 넣은 문장, 저장 안 함)
    오른쪽 결과: 예측 · 확률 · 정답(평가셋에서 꺼냈을 때 맞음 · 틀림) · 2위 · 시간
          → 1 토큰으로 나눔(학습과 같은 토크나이저 · n / 최대 · 잘림) → 2 모델 → 3 확률(라벨마다 logit · 확률, 막대 없이 숫자)
  예측은 system의 로드한 버전 API(POST /api/v1/models/trained/{데이터셋}/{버전}/predict). 평가 데이터로 평가하기는 아직 없다.
-->
<script setup lang="ts">
import { FlaskConical, LoaderCircle, Play, Shuffle, Table } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { predictVersion } from '@/system/api'
import { errorMessage } from '@/system/http'
import { shortBase } from '@/system/models/board'
import LoadBar from '@/system/models/LoadBar.vue'
import { loadedItems } from '@/system/models/loaded'
import type { PredictRowRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { NativeSelect } from '@/system/ui/native-select'

import { listRecords } from '@/modules/classification/api'
import { useTraining } from '@/modules/classification/training/useTraining'
import { scoreText } from '@/modules/classification/training/words'

// 최근에 넣은 문장을 이만큼 둔다(새것부터)
const RECENT_LIMIT = 8
// 특수 토큰(시작 · 끝 · 채움): 보라로 보인다
const SPECIAL_TOKENS = new Set(['[CLS]', '[SEP]', '[PAD]', '<s>', '</s>', '<pad>'])

interface TryRun {
  // 넣은 문장 · 버전 번호 · 정답(평가셋에서 꺼냈을 때) · 결과 · 계산 시간(밀리초) · 최대 토큰 길이
  text: string
  number: number
  truth: string | null
  row: PredictRowRead
  ms: number
  maxLen: number
}

const route = useRoute()
const router = useRouter()
const datasetId = computed(() => Number(route.params.datasetId))
const { state } = useTraining(() => datasetId.value)

// 고를 수 있는 버전: 다 학습했고 파일이 있는 버전(새것부터)
const usable = computed(() =>
  (state.value?.models ?? []).filter((model) => model.status === 'done' && model.has_files),
)
const loadedHere = computed(() => loadedItems.value.filter((item) => item.dataset_id === datasetId.value))
const picked = computed<number | null>(() => {
  const asked = Number(route.query.model)
  if (usable.value.some((model) => model.number === asked)) return asked
  const loaded = loadedHere.value.find((item) => usable.value.some((model) => model.number === item.number))
  if (loaded) return loaded.number
  return (usable.value.find((model) => model.number === state.value?.best) ?? usable.value[0])?.number ?? null
})
const pickedModel = computed(() => usable.value.find((model) => model.number === picked.value) ?? null)
const pickedLoaded = computed(() => loadedHere.value.find((item) => item.number === picked.value) ?? null)
const isReady = computed(() => pickedLoaded.value?.phase === 'ok')

function pick(value: string): void {
  void router.replace({ query: { ...route.query, model: value } })
}

const text = ref('')
const truth = ref<string | null>(null)
const busy = ref(false)
const drawing = ref(false)
const error = ref<string | null>(null)
const runs = ref<TryRun[]>([])
const shown = ref<TryRun | null>(null)

// 손으로 고치면 평가셋에서 꺼낸 정답은 더 맞지 않는다.
watch(text, (value, before) => {
  if (value !== before && !drawing.value) truth.value = null
})

async function draw(): Promise<void> {
  drawing.value = true
  error.value = null
  try {
    const first = await listRecords(datasetId.value, { split: 'eval', limit: 1 })
    if (!first.total) return
    const offset = Math.floor(Math.random() * first.total)
    const page = await listRecords(datasetId.value, { split: 'eval', limit: 1, offset })
    const record = page.items[0]
    if (!record) return
    text.value = record.text
    truth.value = record.label_name
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    // 문장을 바꾼 뒤에 풀어야 watch가 정답을 지우지 않는다.
    queueMicrotask(() => (drawing.value = false))
  }
}

async function infer(): Promise<void> {
  if (picked.value === null || !text.value.trim() || !isReady.value) return
  busy.value = true
  error.value = null
  try {
    const result = await predictVersion(datasetId.value, picked.value, [text.value])
    const run: TryRun = {
      text: text.value,
      number: picked.value,
      truth: truth.value,
      row: result.rows[0],
      ms: result.ms,
      maxLen: result.max_len,
    }
    runs.value = [run, ...runs.value].slice(0, RECENT_LIMIT)
    shown.value = run
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

const top = computed(() => shown.value?.row.labels[0] ?? null)
const second = computed(() => shown.value?.row.labels[1] ?? null)
const isRight = computed(() => (shown.value?.truth ? shown.value.truth === top.value?.name : null))
</script>

<template>
  <div class="@container max-w-[1320px] space-y-3 px-6 py-6 xl:px-8" data-models-try>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <b class="text-body font-semibold">문장 하나</b>
      <span class="text-ui text-muted-foreground">토큰 → 모델 → 확률</span>
      <!-- 기능 미구현: 사용자와 함께 구현 -->
      <Button variant="quiet" size="sm" class="ml-auto" data-todo="try-eval-data"><Table />평가 데이터</Button>
    </div>

    <div v-if="state && usable.length === 0" class="card p-6 text-center text-ui text-muted-foreground">
      사용 가능한 모델 파일이 없습니다.
      <RouterLink class="ml-2 font-semibold text-primary hover:underline" :to="{ name: 'classification-training', params: { datasetId } }">학습 계획 열기</RouterLink>
    </div>

    <div v-else class="grid items-start gap-3 @min-[62rem]:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <div class="grid content-start gap-3">
        <section class="card overflow-hidden" aria-label="버전">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">버전</h2>
            <span class="text-meta text-muted-foreground">파일 있음 {{ usable.length }}</span>
          </div>
          <div class="grid gap-2.5 px-[18px] py-3">
            <NativeSelect
              :model-value="picked === null ? '' : String(picked)"
              class="w-full"
              aria-label="버전"
              data-try-version
              @update:model-value="pick(String($event))"
            >
              <option v-for="model in usable" :key="model.number" :value="String(model.number)">
                {{ shortBase(model.base_model) }} #{{ model.number }} · F1 {{ scoreText(model.score) }}
              </option>
            </NativeSelect>
            <LoadBar
              v-if="pickedModel"
              :dataset-id="datasetId"
              :number="pickedModel.number"
              module="classification"
              :has-files="pickedModel.has_files"
              done
              hide-try
            />
          </div>
        </section>

        <section class="card overflow-hidden" aria-label="문장">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">문장</h2>
            <span v-if="shown" class="text-meta text-muted-foreground">최대 {{ shown.maxLen }}토큰</span>
          </div>
          <div class="grid gap-2 px-[18px] py-3">
            <textarea
              v-model="text"
              rows="3"
              placeholder="문장"
              class="w-full rounded-lg border border-input bg-card px-3 py-2 text-ui leading-[1.7] outline-none placeholder:text-subtle-foreground focus:border-ring focus:ring-3 focus:ring-ring/22"
              aria-label="문장"
              data-field="try-text"
              @keydown.meta.enter.prevent="infer"
              @keydown.ctrl.enter.prevent="infer"
            />
            <div class="flex flex-wrap items-center gap-2">
              <Button size="sm" :disabled="busy || !isReady || !text.trim()" data-action="try-infer" @click="infer">
                <LoaderCircle v-if="busy" class="animate-spin" /><Play v-else />추론
              </Button>
              <Button variant="quiet" size="sm" :disabled="drawing" data-action="try-draw" @click="draw"><Shuffle />평가셋에서</Button>
              <span v-if="truth" class="ml-auto inline-flex h-5 items-center rounded-md bg-muted px-[7px] text-meta font-semibold text-muted-foreground">
                평가셋 · 정답 {{ truth }}
              </span>
              <span v-else-if="!isReady" class="ml-auto text-meta text-muted-foreground">로드한 뒤</span>
            </div>
            <span v-if="error" class="text-meta text-danger-ink" data-try-error>{{ error }}</span>
          </div>
        </section>

        <section v-if="runs.length" class="card overflow-hidden" aria-label="최근">
          <div class="flex min-h-11 items-center gap-2.5 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">최근</h2>
            <span class="text-meta text-muted-foreground">이 창에서 넣은 문장 · 저장 안 함</span>
          </div>
          <button
            v-for="(run, index) in runs"
            :key="index"
            type="button"
            class="grid w-full grid-cols-[minmax(0,1fr)_auto_48px_40px] items-center gap-x-2.5 border-b px-[18px] py-2 text-left text-ui last:border-b-0 hover:bg-muted/60"
            :class="run === shown ? 'bg-accent/60 shadow-[inset_3px_0_0_var(--primary)]' : ''"
            data-try-run
            @click="shown = run"
          >
            <span class="min-w-0 truncate">{{ run.text }}</span>
            <span class="inline-flex items-center gap-1.5">
              <b class="font-semibold">{{ run.row.labels[0]?.name }}</b>
              <span
                v-if="run.truth"
                class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold"
                :class="run.truth === run.row.labels[0]?.name ? 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_40%,transparent)]' : 'text-danger-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--danger)_40%,transparent)]'"
              >{{ run.truth === run.row.labels[0]?.name ? '맞음' : '틀림' }}</span>
              <span
                v-if="run.row.cut"
                class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_50%,transparent)]"
              >잘림</span>
            </span>
            <span class="text-right tabular-nums">{{ (run.row.labels[0]?.prob ?? 0).toFixed(3) }}</span>
            <span class="text-right tabular-nums text-muted-foreground">{{ run.row.tokens.length }}</span>
          </button>
        </section>
      </div>

      <section class="card overflow-hidden" aria-label="결과" data-try-result>
        <div class="flex min-h-11 items-center gap-2.5 border-b py-2 pr-3.5 pl-[18px]">
          <h2 class="inline-flex items-center gap-2 text-body font-semibold"><FlaskConical class="size-4 text-muted-foreground" />결과</h2>
          <span class="text-meta text-muted-foreground">추론 과정</span>
        </div>
        <div v-if="!shown || !top" class="px-[18px] py-10 text-center text-ui text-muted-foreground">
          {{ isReady ? '문장 → 추론' : '버전을 로드한 뒤 문장 → 추론' }}
        </div>
        <template v-else>
          <div class="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b px-[18px] py-3">
            <span class="text-ui text-muted-foreground">예측</span>
            <b class="text-kpi font-semibold" data-try-label>{{ top.name }}</b>
            <b class="text-title font-semibold tabular-nums">{{ top.prob.toFixed(3) }}</b>
            <span
              v-if="isRight !== null"
              class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold"
              :class="isRight ? 'text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_40%,transparent)]' : 'text-danger-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--danger)_40%,transparent)]'"
            >정답 {{ shown.truth }} · {{ isRight ? '맞음' : '틀림' }}</span>
            <span
              v-if="shown.row.cut"
              class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_50%,transparent)]"
            >잘림 {{ shown.row.cut }}토큰</span>
            <span class="ml-auto text-ui tabular-nums text-muted-foreground">
              <template v-if="second">2위 {{ second.name }} {{ second.prob.toFixed(3) }} · </template>{{ shown.ms.toFixed(1) }}ms
            </span>
          </div>
          <ol class="m-0 grid list-none gap-3.5 px-[18px] py-3.5">
            <li class="grid grid-cols-[22px_minmax(0,1fr)] gap-2.5 text-ui">
              <span class="grid size-5 place-items-center rounded-full bg-muted text-[11.5px] font-semibold text-muted-foreground">1</span>
              <div class="grid min-w-0 gap-1.5">
                <div class="flex flex-wrap items-center gap-x-2">
                  <b class="font-semibold">토큰으로 나눔</b>
                  <span class="text-meta text-muted-foreground">
                    학습과 같은 토크나이저 · {{ shown.row.tokens.length }} / 최대 {{ shown.maxLen }}<template v-if="shown.row.cut">
                      · 전체 {{ shown.row.tokens.length + shown.row.cut }} · 뒤 {{ shown.row.cut }}토큰 안 봄</template><template v-else> · 잘림 없음</template>
                  </span>
                </div>
                <div class="flex flex-wrap gap-1" data-try-tokens>
                  <span
                    v-for="(token, index) in shown.row.tokens"
                    :key="index"
                    class="inline-flex h-[22px] items-center rounded-[5px] px-1.5 font-mono text-[12px]"
                    :class="SPECIAL_TOKENS.has(token) ? 'bg-accent text-accent-foreground' : 'bg-muted'"
                  >{{ token }}</span>
                </div>
              </div>
            </li>
            <li class="grid grid-cols-[22px_minmax(0,1fr)] gap-2.5 text-ui">
              <span class="grid size-5 place-items-center rounded-full bg-muted text-[11.5px] font-semibold text-muted-foreground">2</span>
              <div class="grid min-w-0 gap-1">
                <div class="flex flex-wrap items-center gap-x-2">
                  <b class="font-semibold">모델</b>
                  <span class="text-meta text-muted-foreground">
                    {{ pickedModel ? `${shortBase(pickedModel.base_model)} #${shown.number}` : `#${shown.number}` }}
                    · {{ pickedLoaded?.device ?? '' }} · {{ shown.ms.toFixed(1) }}ms
                  </span>
                </div>
                <span class="text-meta text-muted-foreground">첫 토큰 자리의 벡터 → 분류 머리 → 라벨마다 logit {{ shown.row.labels.length }}개</span>
              </div>
            </li>
            <li class="grid grid-cols-[22px_minmax(0,1fr)] gap-2.5 text-ui">
              <span class="grid size-5 place-items-center rounded-full bg-muted text-[11.5px] font-semibold text-muted-foreground">3</span>
              <div class="grid min-w-0 gap-1.5">
                <div class="flex flex-wrap items-center gap-x-2">
                  <b class="font-semibold">확률</b>
                  <span class="text-meta text-muted-foreground">softmax · 합 1 · 가장 큰 것이 예측</span>
                </div>
                <div class="grid" data-try-probs>
                  <div class="grid grid-cols-[minmax(0,1fr)_64px_64px] items-center gap-2 border-b text-meta font-semibold text-muted-foreground min-h-6">
                    <span>라벨</span><span class="text-right">logit</span><span class="text-right">확률</span>
                  </div>
                  <div
                    v-for="(label, index) in shown.row.labels"
                    :key="label.name"
                    class="grid min-h-[26px] grid-cols-[minmax(0,1fr)_64px_64px] items-center gap-2 border-b last:border-b-0"
                  >
                    <span class="flex min-w-0 items-center gap-1.5">
                      <b v-if="index === 0" class="font-semibold">{{ label.name }}</b><span v-else>{{ label.name }}</span>
                      <span v-if="index === 0" class="inline-flex h-[18px] items-center rounded-[5px] bg-primary px-1.5 text-[11px] font-semibold text-primary-foreground">예측</span>
                      <span
                        v-if="shown.truth === label.name"
                        class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold text-success-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--success)_40%,transparent)]"
                      >정답</span>
                    </span>
                    <span class="text-right tabular-nums text-muted-foreground">{{ label.logit >= 0 ? '+' : '' }}{{ label.logit.toFixed(2) }}</span>
                    <span class="text-right tabular-nums" :class="index === 0 ? 'font-semibold' : 'text-muted-foreground'">{{ label.prob.toFixed(3) }}</span>
                  </div>
                </div>
              </div>
            </li>
          </ol>
        </template>
      </section>
    </div>
  </div>
</template>
