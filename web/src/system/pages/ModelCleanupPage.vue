<!--
  모델 정리 (#/models/cleanup): 모델 파일을 비운다. 파일만 지우고 기록 · 점수는 남는다.
    결론    고른 것 n GB [정리 n GB] → 확인 한 줄(되돌릴 수 없음) → 지움 · 알림 '비움 n GB'
    묶음    까닭별(남길 수를 넘은 버전 · 학습이 남긴 폴더 · 받다 멈춘 파일), 묶음 · 줄마다 고르기(처음엔 모두 고름)
    옆      지우지 않음(남길 버전 n/n · 로드됨 · 학습 중) · 앞으로 남기기(학습 준비 카드의 체크포인트 수, 학습이 끝날 때 스스로)
  GET · POST /api/v1/models/cleanup. 그사이 정리할 것이 아니게 된 것은 서버가 건너뛴다.
-->
<script setup lang="ts">
import { Box, Check, CircleCheck, Lock, LoaderCircle, Settings2, Trash2, TriangleAlert } from '@lucide/vue'
import { computed, onMounted, ref } from 'vue'

import { getCleanup, getModelSettings, runCleanup } from '@/system/api'
import { fileSize, fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import TopBar from '@/system/layout/TopBar.vue'
import { pushToast } from '@/system/toasts'
import type { CleanupGroupRead, CleanupPlanRead, ModelSettingsRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

const plan = ref<CleanupPlanRead | null>(null)
// 남길 버전 수(지난번 학습 준비 카드에 적은 값). 못 읽었으면 null
const modelSettings = ref<ModelSettingsRead | null>(null)
const picked = ref<Set<string>>(new Set())
const error = ref<string | null>(null)
const confirming = ref(false)
const busy = ref(false)

const items = computed(() => plan.value?.groups.flatMap((group) => group.items) ?? [])
const pickedBytes = computed(() => items.value.filter((item) => picked.value.has(item.key)).reduce((sum, item) => sum + item.size_bytes, 0))
const pickedCount = computed(() => items.value.filter((item) => picked.value.has(item.key)).length)

function groupBytes(group: CleanupGroupRead): number {
  return group.items.reduce((sum, item) => sum + item.size_bytes, 0)
}

function groupState(group: CleanupGroupRead): 'all' | 'some' | 'none' {
  const count = group.items.filter((item) => picked.value.has(item.key)).length
  if (count === 0) return 'none'
  return count === group.items.length ? 'all' : 'some'
}

function toggleGroup(group: CleanupGroupRead): void {
  const next = new Set(picked.value)
  const on = groupState(group) !== 'all'
  for (const item of group.items) {
    if (on) next.add(item.key)
    else next.delete(item.key)
  }
  picked.value = next
  confirming.value = false
}

function toggleItem(key: string): void {
  const next = new Set(picked.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  picked.value = next
  confirming.value = false
}

async function load(): Promise<void> {
  try {
    ;[plan.value, modelSettings.value] = await Promise.all([getCleanup(), getModelSettings()])
    picked.value = new Set(plan.value.groups.flatMap((group) => group.items.map((item) => item.key)))
    error.value = null
  } catch (failure) {
    error.value = errorMessage(failure)
  }
}

async function clean(): Promise<void> {
  if (busy.value || pickedCount.value === 0) return
  busy.value = true
  try {
    const result = await runCleanup([...picked.value])
    pushToast({ tone: 'done', title: `비움 ${fileSize(result.freed_bytes)}`, detail: `모델 파일 ${fmt(result.removed)}`, actions: [] })
    confirming.value = false
    await load()
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <TopBar :crumbs="[{ label: '모델', icon: Box, to: '/models' }, { label: '정리' }]" />

  <div class="space-y-4 px-6 py-5 xl:px-8">
    <div class="flex flex-wrap items-center gap-3">
      <span class="grid">
        <h1 class="work-title">모델 파일 정리</h1>
        <span class="text-meta text-muted-foreground">파일만 지움 · 기록 · 점수는 남음</span>
      </span>
      <span v-if="plan && items.length" class="ml-auto flex flex-wrap items-center gap-2">
        <span class="text-ui text-muted-foreground">고른 것</span>
        <b class="text-title font-semibold tabular-nums" data-picked-bytes>{{ fileSize(pickedBytes) }}</b>
        <Button v-if="!confirming" :disabled="pickedCount === 0" data-action="cleanup" @click="confirming = true">
          <Trash2 />정리 {{ fileSize(pickedBytes) }}
        </Button>
      </span>
    </div>

    <div v-if="confirming" class="flex flex-wrap items-center gap-2 rounded-[10px] border border-warning/50 bg-warning/10 px-4 py-2.5 text-ui" data-cleanup-confirm>
      <TriangleAlert class="size-4 text-warning" />
      <b class="font-semibold">파일 {{ fmt(pickedCount) }} · {{ fileSize(pickedBytes) }}</b>
      <span class="text-muted-foreground">되돌릴 수 없음 · 기록은 남음</span>
      <span class="ml-auto flex gap-1.5">
        <Button variant="quiet" size="sm" @click="confirming = false">취소</Button>
        <Button size="sm" :disabled="busy" data-action="cleanup-confirm" @click="clean">
          <LoaderCircle v-if="busy" class="animate-spin" />정리
        </Button>
      </span>
    </div>

    <div v-if="error" class="card p-4 text-ui text-danger-ink">{{ error }}</div>
    <div v-else-if="!plan" class="space-y-3"><Skeleton class="h-24 w-full" /><Skeleton class="h-24 w-full" /></div>

    <div v-else class="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div class="grid gap-3">
        <div v-if="plan.groups.length === 0" class="card flex items-center gap-2.5 px-[18px] py-5 text-ui" data-cleanup-empty>
          <CircleCheck class="size-5 text-success" /><b class="font-semibold">정리할 것 없음</b>
          <span class="text-muted-foreground">남길 버전만 남아 있음</span>
        </div>
        <section v-for="group in plan.groups" :key="group.key" class="card overflow-hidden" :data-cleanup-group="group.key">
          <button type="button" class="flex w-full items-center gap-3 border-b px-[18px] py-3 text-left" @click="toggleGroup(group)">
            <span
              class="grid size-[15px] shrink-0 place-items-center rounded-[4px]"
              :class="groupState(group) === 'none' ? 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]' : 'bg-primary text-primary-foreground'"
            >
              <Check v-if="groupState(group) === 'all'" class="size-3" :stroke-width="3" />
              <span v-else-if="groupState(group) === 'some'" class="h-0.5 w-2 rounded bg-primary-foreground" />
            </span>
            <span class="grid flex-1"><b class="text-body font-semibold">{{ group.title }}</b></span>
            <b class="text-title font-semibold tabular-nums">{{ fileSize(groupBytes(group)) }}</b>
          </button>
          <button
            v-for="item in group.items"
            :key="item.key"
            type="button"
            class="flex w-full items-center gap-3 border-b py-2 pr-[18px] pl-[46px] text-left text-ui last:border-b-0 hover:bg-muted/50"
            :data-cleanup-item="item.key"
            @click="toggleItem(item.key)"
          >
            <span
              class="grid size-[15px] shrink-0 place-items-center rounded-[4px]"
              :class="picked.has(item.key) ? 'bg-primary text-primary-foreground' : 'shadow-[inset_0_0_0_1.5px_var(--border-strong)]'"
            >
              <Check v-if="picked.has(item.key)" class="size-3" :stroke-width="3" />
            </span>
            <span class="min-w-0 flex-1 truncate">{{ item.name }}</span>
            <span class="text-meta text-muted-foreground">{{ item.why }}</span>
            <span class="w-16 text-right tabular-nums text-muted-foreground">{{ fileSize(item.size_bytes) }}</span>
          </button>
        </section>
      </div>

      <div class="grid content-start gap-3">
        <section class="card overflow-hidden" data-cleanup-protected>
          <div class="flex min-h-11 items-center gap-2 border-b px-[18px] text-body font-semibold"><Lock class="size-4 text-muted-foreground" />지우지 않음</div>
          <div class="px-[18px] py-2">
            <div v-if="plan.protected.length === 0" class="py-1 text-ui text-muted-foreground">없음</div>
            <div v-for="item in plan.protected" :key="`${item.name}-${item.why}`" class="flex items-center gap-2 py-1 text-ui">
              <Lock class="size-3.5 shrink-0 text-muted-foreground" />
              <span class="min-w-0 flex-1 truncate">{{ item.name }}</span>
              <span class="text-meta text-muted-foreground">{{ item.why }}</span>
            </div>
          </div>
        </section>
        <section class="card overflow-hidden">
          <div class="flex min-h-11 items-center gap-2 border-b px-[18px] text-body font-semibold">
            <Settings2 class="size-4 text-muted-foreground" />앞으로 남기기<span class="text-meta font-normal text-muted-foreground">학습이 끝날 때</span>
          </div>
          <dl class="m-0 grid grid-cols-[76px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-[18px] py-3 text-ui">
            <dt class="text-muted-foreground">버전</dt>
            <dd class="m-0 font-semibold">데이터셋마다 정한 수(정하지 않으면 {{ modelSettings ? fmt(modelSettings.keep_files) : '—' }}) · 점수 높은 순 · 학습 준비 · 모델 화면에서 바꿈</dd>
            <dt class="text-muted-foreground">체크포인트</dt>
            <dd class="m-0 font-semibold">버전마다 마지막 모델 하나</dd>
          </dl>
        </section>
      </div>
    </div>
  </div>
</template>
