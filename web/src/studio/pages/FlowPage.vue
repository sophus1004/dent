<!--
  스튜디오 · 워크플로우 하나(/studio/#/flows/<번호>?v=<버전>): LLM이 짜는 과정 · 물음 · 보고를 보고, 말로 답하고 고친다(손으로 고치는 곳은 없다).
    머리   ← 워크플로우 · 이름 · 버전 상태 태그 · [고치기 요청] · [배포](아직 없음)
    왼쪽   짜는 중 · 답 기다림 · 실패: 만들기 카드(단계 줄, 물어볼 것 줄 아래 물음 칸) / 다 짬: 보고 카드 → 고치기 요청 카드
    오른쪽 그림(읽기 전용, 바뀐 단계는 보라 · 길 예시에 올리면 그 길만) · 길 예시(로드한 버전으로 한 시험) · 요청 기록(버전마다 한 줄, 누르면 그 버전)
  짜는 중이면 1초마다 다시 읽는다. 짜는 중에 그림은 앞 버전의 것을 보인다(새 버전은 다 짠 뒤에 그림이 생긴다).
-->
<script setup lang="ts">
import { ArrowLeft, LoaderCircle, Rocket, Send, Sparkles, Workflow } from '@lucide/vue'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { clip, durationText, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

import { answerFlow, getFlow, requestChange } from '@/studio/api'
import AskCard from '@/studio/flow/AskCard.vue'
import BuildSteps from '@/studio/flow/BuildSteps.vue'
import FlowDiagram from '@/studio/flow/FlowDiagram.vue'
import ReportCard from '@/studio/flow/ReportCard.vue'
import type { FlowDetailRead, FlowTestRow, FlowVersionRead } from '@/studio/types'
import { KIND_WORDS, STATUS_WORDS, TONE_CLASS } from '@/studio/words'

// 짜는 중에 다시 읽는 간격
const POLL_MS = 1000
// 요청 기록 · 길 예시의 글 길이
const REQUEST_CLIP = 60
const TEST_CLIP = 48
// 고치기 요청 칸의 예시
const CHANGE_PLACEHOLDER = '예: AS 문의는 확률이 높아도 사람이 한 번 보게 해 줘.'

const route = useRoute()
const router = useRouter()
const flowId = computed(() => Number(route.params.id))

const flow = ref<FlowDetailRead | null>(null)
const loadError = ref<string | null>(null)
const now = ref(Date.now())
const hoverPath = ref<string[] | null>(null)
const changeText = ref('')
const changeBox = ref<HTMLTextAreaElement | null>(null)
const sending = ref(false)
const sendError = ref<string | null>(null)

const latest = computed(() => flow.value?.versions[0] ?? null)
// 보이는 버전: 주소의 v, 없으면 가장 새 버전
const shown = computed<FlowVersionRead | null>(() => {
  const wanted = Number(route.query.v)
  return flow.value?.versions.find((version) => version.number === wanted) ?? latest.value
})
const isLatest = computed(() => shown.value != null && shown.value.number === latest.value?.number)
const isBuilding = computed(() => latest.value?.status === 'building')
// 그림을 그릴 버전: 보이는 버전에 그림이 없으면(짜는 중 · 실패) 그보다 앞의 그림이 있는 버전
const drawn = computed(() => {
  const versions = flow.value?.versions ?? []
  const start = versions.findIndex((version) => version.number === shown.value?.number)
  return versions.slice(Math.max(start, 0)).find((version) => version.spec.steps?.length) ?? null
})
const isDrawnOlder = computed(() => drawn.value != null && drawn.value.number !== shown.value?.number)
const testRows = computed<FlowTestRow[]>(() => drawn.value?.report.tests?.rows ?? [])
const gateThreshold = computed(() => drawn.value?.spec.steps?.find((step) => step.key === 'gate')?.threshold ?? null)
// 고치기를 받을 수 있는지: 짜는 중이 아니고 다 짠(묻는 중 포함) 버전이 있다
const canChange = computed(
  () => !isBuilding.value && (flow.value?.versions ?? []).some((version) => ['ready', 'asking'].includes(version.status)),
)
const elapsed = computed(() => {
  const version = shown.value
  if (!version) return ''
  return durationText(version.created_at, version.finished_at ?? new Date(now.value).toISOString())
})
const mapping = computed(() => shown.value?.spec.steps?.find((step) => step.key === 'map') ?? null)

let controller: AbortController | null = null
let timer: number | null = null

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    flow.value = await getFlow(flowId.value, controller.signal)
    loadError.value = null
  } catch (failure) {
    if (!isAbortError(failure)) loadError.value = errorMessage(failure)
  }
  schedule()
}

function schedule(): void {
  if (timer !== null) window.clearTimeout(timer)
  timer = isBuilding.value ? window.setTimeout(() => void load(), POLL_MS) : null
}

// 짜는 중에는 걸린 시간을 1초마다 늘린다
let clock: number | null = null
watch(
  isBuilding,
  (building) => {
    if (clock !== null) window.clearInterval(clock)
    clock = building ? window.setInterval(() => (now.value = Date.now()), POLL_MS) : null
  },
  { immediate: true },
)

watch(flowId, () => {
  flow.value = null
  void load()
}, { immediate: true })

onBeforeUnmount(() => {
  controller?.abort()
  if (timer !== null) window.clearTimeout(timer)
  if (clock !== null) window.clearInterval(clock)
})

async function sendAnswer(text: string): Promise<void> {
  await send(() => answerFlow(flowId.value, text))
}

async function sendChange(): Promise<void> {
  const text = changeText.value.trim()
  if (!text) return
  const sent = await send(() => requestChange(flowId.value, text))
  if (sent) changeText.value = ''
}

async function send(call: () => Promise<FlowDetailRead>): Promise<boolean> {
  sending.value = true
  sendError.value = null
  try {
    flow.value = await call()
    await router.replace({ query: {} })
    schedule()
    return true
  } catch (failure) {
    sendError.value = errorMessage(failure)
    return false
  } finally {
    sending.value = false
  }
}

function showVersion(version: FlowVersionRead): void {
  void router.replace({ query: version.number === latest.value?.number ? {} : { v: version.number } })
}

async function focusChange(): Promise<void> {
  if (!isLatest.value) await router.replace({ query: {} })
  await nextTick()
  changeBox.value?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  changeBox.value?.focus()
}

function routeText(row: FlowTestRow): string {
  if (row.route === 'review') {
    const isBelow = gateThreshold.value != null && row.prob < gateThreshold.value
    return isBelow ? `${row.prob.toFixed(3)} < ${gateThreshold.value?.toFixed(2)} → 사람 확인` : '늘 확인 라벨 → 사람 확인'
  }
  return `자동${row.cut ? ' · 잘림' : ''} → ${row.value ?? '출구'}`
}
</script>

<template>
  <div class="space-y-3" data-studio-flow>
    <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
      <RouterLink :to="{ name: 'studio-flows' }" class="inline-flex items-center gap-1 text-ui text-muted-foreground hover:text-foreground">
        <ArrowLeft class="size-4" />워크플로우
      </RouterLink>
      <template v-if="flow">
        <b class="text-title font-semibold" data-studio-flow-name>{{ flow.name }}</b>
        <span
          v-if="latest"
          class="inline-flex h-5 items-center rounded-md px-[7px] text-meta font-semibold"
          :class="TONE_CLASS[STATUS_WORDS[latest.status].tone]"
          data-studio-status
        >v{{ latest.number }} · {{ STATUS_WORDS[latest.status].label }}</span>
        <span v-if="!isLatest && shown" class="text-meta text-muted-foreground">
          v{{ shown.number }} 보는 중 ·
          <button type="button" class="font-semibold text-accent-foreground hover:underline" @click="showVersion(latest!)">가장 새 버전</button>
        </span>
      </template>
      <span class="ml-auto flex items-center gap-2">
        <Button variant="outline" size="sm" :disabled="!canChange" data-action="studio-change" @click="focusChange">
          <Sparkles />고치기 요청
        </Button>
        <!-- 기능 미구현: 사용자와 함께 구현 -->
        <Button size="sm" :disabled="latest?.status !== 'ready'" data-todo="studio-deploy"><Rocket />배포</Button>
      </span>
    </div>

    <div v-if="loadError" class="card px-[18px] py-4 text-ui text-danger-ink">{{ loadError }}</div>
    <div v-else-if="!flow" class="grid gap-3 @min-[62rem]:grid-cols-2">
      <Skeleton class="h-80 w-full" />
      <Skeleton class="h-80 w-full" />
    </div>

    <div v-else-if="shown" class="grid items-start gap-3 @min-[62rem]:grid-cols-2">
      <div class="grid gap-3">
        <section v-if="shown.status === 'ready'" class="card overflow-hidden" aria-label="보고">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">보고</h2>
            <span class="text-meta text-muted-foreground">v{{ shown.number }} · {{ KIND_WORDS[shown.kind] }} · 만든 것 · 시험 · 남은 것</span>
          </div>
          <ReportCard :version="shown" />
        </section>

        <section v-else class="card overflow-hidden" aria-label="만들기">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">만들기 · LLM</h2>
            <span class="text-meta text-muted-foreground tabular-nums">
              v{{ shown.number }} · {{ elapsed }} · 토큰 {{ fmt(shown.tokens) }}<template v-if="shown.status === 'asking'"> · {{ isLatest ? '답 기다림' : '답함' }}</template>
            </span>
          </div>
          <div class="border-b px-[18px] py-2.5 text-ui" data-studio-request-text>
            <span class="text-meta text-muted-foreground">{{ KIND_WORDS[shown.kind] }}</span>
            <p class="m-0 whitespace-pre-wrap">{{ shown.request }}</p>
          </div>
          <div v-if="shown.status === 'failed'" class="border-b bg-danger/10 px-[18px] py-2.5 text-ui text-danger-ink" data-studio-error>
            {{ shown.error }}
          </div>
          <BuildSteps :steps="shown.steps" :building="shown.status === 'building'">
            <template v-if="isLatest && shown.status === 'asking'" #ask>
              <AskCard
                :questions="shown.report.questions ?? []"
                :mapping="mapping"
                :busy="sending"
                :error="sendError"
                @answer="sendAnswer"
              />
            </template>
          </BuildSteps>
        </section>

        <section v-if="canChange && isLatest && shown.status !== 'asking'" class="card overflow-hidden" aria-label="고치기 요청">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">고치기 요청</h2>
            <span class="text-meta text-muted-foreground">말로 · LLM이 바꿀 단계만</span>
          </div>
          <div class="grid gap-2.5 px-[18px] py-3">
            <textarea
              ref="changeBox"
              v-model="changeText"
              rows="3"
              :placeholder="CHANGE_PLACEHOLDER"
              class="w-full rounded-lg border border-input bg-card px-3 py-2 text-ui leading-[1.7] outline-none placeholder:text-subtle-foreground focus:border-ring focus:ring-3 focus:ring-ring/22"
              aria-label="고치기 요청"
              data-field="studio-change"
            />
            <div class="flex flex-wrap items-center gap-2">
              <Button size="sm" :disabled="sending || !changeText.trim()" data-action="studio-change-send" @click="sendChange">
                <LoaderCircle v-if="sending" class="animate-spin" /><Send v-else />보내기
              </Button>
              <span v-if="sendError" class="text-meta text-danger-ink">{{ sendError }}</span>
            </div>
          </div>
        </section>
      </div>

      <div class="grid gap-3">
        <section class="card overflow-hidden" aria-label="그림">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">그림</h2>
            <span class="text-meta text-muted-foreground">
              <template v-if="drawn">
                v{{ drawn.number }} · 단계 {{ drawn.spec.steps?.length }}<template v-if="drawn.spec.model"> · 버전 고정 #{{ drawn.spec.model.number }}</template><template v-if="gateThreshold != null"> · 문턱 {{ gateThreshold.toFixed(2) }}</template>
                <template v-if="isDrawnOlder"> · 앞 버전</template>
              </template>
              <template v-else>{{ isBuilding ? '짜는 중' : '없음' }}</template>
              · 읽기 전용
            </span>
          </div>
          <div class="bg-[radial-gradient(var(--border)_1px,transparent_1px)] [background-size:14px_14px]">
            <FlowDiagram
              v-if="drawn"
              :steps="drawn.spec.steps ?? []"
              :changed="isDrawnOlder ? [] : (drawn.report.changed ?? [])"
              :path="hoverPath"
            />
            <div v-else class="grid place-items-center gap-2 px-6 py-14 text-center">
              <span class="grid size-10 place-items-center rounded-xl bg-accent text-accent-foreground">
                <LoaderCircle v-if="isBuilding" class="size-5 animate-spin" /><Workflow v-else class="size-5" />
              </span>
              <span class="text-ui text-muted-foreground">{{ isBuilding ? '다 짜면 그림' : '그림 없음' }}</span>
            </div>
          </div>
          <div v-if="testRows.length" class="border-t px-[18px] py-2.5" data-studio-test-rows>
            <span class="text-meta text-muted-foreground">길 예시 {{ testRows.length }}</span>
            <ul class="m-0 list-none p-0">
              <li
                v-for="(row, index) in testRows"
                :key="index"
                class="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-0.5 border-b py-1.5 text-ui last:border-b-0 @min-[36rem]:grid-cols-[minmax(0,1fr)_7rem_minmax(0,12rem)]"
                :data-route="row.route"
                @mouseenter="hoverPath = row.path"
                @mouseleave="hoverPath = null"
              >
                <span class="truncate" :title="row.text">{{ clip(row.text, TEST_CLIP) }}</span>
                <span class="tabular-nums"><b class="font-semibold">{{ row.label }}</b> {{ row.prob.toFixed(3) }}</span>
                <span class="text-muted-foreground" :class="row.route === 'review' ? 'text-warning-ink' : ''">{{ routeText(row) }}</span>
              </li>
            </ul>
          </div>
        </section>

        <section class="card overflow-hidden" aria-label="요청 기록">
          <div class="flex min-h-11 flex-wrap items-center gap-x-2.5 gap-y-1 border-b py-2 pr-3.5 pl-[18px]">
            <h2 class="text-body font-semibold">요청 기록</h2>
            <span class="text-meta text-muted-foreground">버전마다 한 줄</span>
          </div>
          <ul class="m-0 list-none p-0" data-studio-history>
            <li v-for="version in flow.versions" :key="version.number">
              <button
                type="button"
                class="grid w-full grid-cols-[2.5rem_minmax(0,1fr)_auto] items-center gap-3 border-b px-[18px] py-2 text-left text-ui last:border-b-0 hover:bg-muted/60"
                :class="version.number === shown.number ? 'bg-accent/60' : ''"
                :aria-current="version.number === shown.number ? 'true' : undefined"
                :data-version="version.number"
                @click="showVersion(version)"
              >
                <b class="font-semibold tabular-nums">v{{ version.number }}</b>
                <span class="flex min-w-0 items-center gap-2">
                  <span class="shrink-0 text-meta text-muted-foreground">{{ KIND_WORDS[version.kind] }}</span>
                  <span class="truncate" :title="version.request">{{ clip(version.request, REQUEST_CLIP) }}</span>
                </span>
                <span class="flex items-center gap-2 text-meta whitespace-nowrap text-muted-foreground">
                  <span
                    class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold"
                    :class="TONE_CLASS[STATUS_WORDS[version.status].tone]"
                  >{{ STATUS_WORDS[version.status].label }}</span>
                  {{ relativeTime(version.created_at) }}
                </span>
              </button>
            </li>
          </ul>
        </section>
      </div>
    </div>
  </div>
</template>
