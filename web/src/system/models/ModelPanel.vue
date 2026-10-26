<!--
  모델 화면의 곁 패널: 고른 줄 하나의 자세한 것.
    학습한 모델   머리(이름 · 계보 한 줄 '베이스 → 이 모델') · 판 버튼(#1 · #2 … 쓰는 판에 표, 넘치면 옆으로) ·
                  고른 판의 이름: 값(점수 · 학습 · 데이터 · 설정 · 베이스 · 결정) · 파일(체크포인트 · 크기 · 지움) ·
                  [이 판에서 이어 학습] [내려받기] [데이터셋]
    내장 모델     저장소 · 커밋 · 파일 · 폴더 · 상태 · 쓰는 곳 · 이번 실행
    토크나이저    이름 · 폴더 · 크기 · 받은 때
  판 줄은 GET /api/v1/models/trained/{데이터셋}에서 읽는다. 처음 고른 판은 쓰는 판, 없으면 가장 새 판.
-->
<script setup lang="ts">
import { BadgeCheck, Download, FileBox, FileX, GitBranchPlus, GitFork, GraduationCap, Package, SquareArrowOutUpRight, X } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { getTrainedLine } from '@/system/api'
import { dateTimeText, fileSize, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { useModules } from '@/system/module'
import { builtinState, keptText, scoreText, secondsText, settingsText } from '@/system/models/words'
import type { ModelEntryRead, TrainedLineRead, TrainedVersionRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  entry: ModelEntryRead
}>()

const emit = defineEmits<{
  close: []
}>()

const modules = useModules()

const line = ref<TrainedLineRead | null>(null)
const error = ref<string | null>(null)
const picked = ref<number | null>(null)
let controller: AbortController | null = null

// 판 버튼은 오래된 판부터 왼쪽으로(#1 · #2 …)
const versions = computed(() => [...(line.value?.versions ?? [])].reverse())
const version = computed<TrainedVersionRead | null>(
  () => line.value?.versions.find((item) => item.number === picked.value) ?? null,
)
const moduleName = computed(() => modules.find((module) => module.id === props.entry.module)?.name ?? props.entry.module ?? '')
const datasetLink = computed(() => {
  if (props.entry.dataset_id === null || props.entry.module === null) return null
  const module = modules.find((item) => item.id === props.entry.module)
  return module?.modelsPath?.(props.entry.dataset_id) ?? `/${props.entry.module}/${props.entry.dataset_id}`
})

watch(
  () => props.entry.key,
  () => void load(),
  { immediate: true },
)

async function load(): Promise<void> {
  controller?.abort()
  line.value = null
  error.value = null
  picked.value = null
  if (props.entry.source !== 'trained' || props.entry.dataset_id === null) return
  controller = new AbortController()
  try {
    const read = await getTrainedLine(props.entry.dataset_id, controller.signal)
    line.value = read
    picked.value = read.versions.find((item) => item.is_used)?.number ?? read.versions[0]?.number ?? null
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[400px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel) max-lg:w-[340px]"
    :aria-label="entry.name"
    data-panel="model"
  >
    <div class="flex shrink-0 items-start gap-2.5 border-b py-3 pr-2 pl-4">
      <span class="grid size-9 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground">
        <GraduationCap v-if="entry.source === 'trained'" class="size-[18px]" />
        <Package v-else-if="entry.source === 'builtin'" class="size-[18px]" />
        <Download v-else class="size-[18px]" />
      </span>
      <div class="grid min-w-0 flex-1 gap-0.5">
        <b class="truncate text-body font-semibold" :class="{ 'font-mono text-ui': entry.source !== 'trained' }">{{ entry.name }}</b>
        <span v-if="entry.source === 'trained'" class="flex flex-wrap items-center gap-x-1.5 text-meta text-muted-foreground" data-lineage>
          <GitFork class="size-3" />{{ version?.base_model ?? '—' }} → <b class="text-foreground">이 모델</b> · {{ moduleName }}
        </span>
        <span v-else class="text-meta text-muted-foreground">{{ entry.source === 'builtin' ? '내장 모델' : '토크나이저' }}</span>
      </div>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><X /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <!-- 학습한 모델 -->
      <template v-if="entry.source === 'trained'">
        <div v-if="error" class="p-4 text-ui text-danger-ink">{{ error }}</div>
        <div v-else-if="!line" class="space-y-2 p-4"><Skeleton class="h-8 w-48" /><Skeleton class="h-24 w-full" /></div>
        <template v-else>
          <div class="flex gap-1.5 overflow-x-auto px-4 pt-3 pb-1" role="tablist" aria-label="판" data-versions>
            <button
              v-for="item in versions"
              :key="item.number"
              type="button"
              role="tab"
              class="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg border px-2.5 text-ui transition-colors"
              :class="item.number === picked ? 'border-primary bg-accent font-semibold text-accent-foreground' : 'bg-card text-muted-foreground hover:bg-muted'"
              :aria-selected="item.number === picked"
              :data-version="item.number"
              @click="picked = item.number"
            >
              #{{ item.number }}<BadgeCheck v-if="item.is_used" class="size-3.5" />
            </button>
          </div>

          <dl v-if="version" class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-version-facts>
            <dt class="text-muted-foreground">점수</dt>
            <dd class="m-0">
              <b class="font-semibold tabular-nums">{{ scoreText(version.score) }}</b>
              <span class="text-muted-foreground"> · 평가셋 {{ fmt(version.eval_count) }}</span>
              <span v-if="version.is_used" class="ml-1.5 inline-flex h-[18px] items-center rounded-[5px] bg-accent px-1.5 align-middle text-[11px] font-semibold text-accent-foreground">쓰는 중</span>
              <span v-else-if="version.is_best" class="ml-1.5 inline-flex h-[18px] items-center rounded-[5px] bg-muted px-1.5 align-middle text-[11px] font-semibold text-muted-foreground">가장 좋은</span>
            </dd>
            <dt class="text-muted-foreground">학습</dt>
            <dd class="m-0">
              <b class="font-semibold">{{ dateTimeText(version.finished_at ?? version.created_at) }}</b>
              <span class="text-muted-foreground"> · {{ [secondsText(version.seconds), version.device].filter(Boolean).join(' · ') }}</span>
            </dd>
            <dt class="text-muted-foreground">데이터</dt>
            <dd class="m-0"><b class="font-semibold">문장 {{ fmt(version.train_count) }}</b></dd>
            <dt class="text-muted-foreground">설정</dt>
            <dd class="m-0 font-semibold">{{ settingsText(version.settings) }}</dd>
            <dt class="text-muted-foreground">베이스</dt>
            <dd class="m-0"><b class="font-semibold">{{ version.base_model }}</b><span class="text-muted-foreground"> · 처음부터</span></dd>
            <template v-if="keptText(version)">
              <dt class="text-muted-foreground">결정</dt>
              <dd class="m-0 font-semibold" :class="version.kept === false ? 'text-warning-ink' : ''">{{ keptText(version) }}</dd>
            </template>
          </dl>

          <div v-if="version" class="mx-4 flex items-center gap-2.5 rounded-[10px] border px-3 py-2 text-ui" data-version-files>
            <FileBox v-if="version.has_files" class="size-4 shrink-0 text-muted-foreground" />
            <FileX v-else class="size-4 shrink-0 text-subtle-foreground" />
            <span class="grid min-w-0 flex-1">
              <b class="font-semibold">{{ version.has_files ? '체크포인트 1' : '파일 지움' }}</b>
              <span class="text-meta text-muted-foreground">{{ version.has_files ? '대표 · 마지막 학습' : '기록 · 점수만 남음' }}</span>
            </span>
            <span class="text-meta tabular-nums text-muted-foreground">{{ version.has_files ? fileSize(version.size_bytes) : '—' }}</span>
          </div>

          <div class="grid gap-1.5 px-4 py-3">
            <!-- 기능 미구현: 사용자와 함께 구현 -->
            <Button size="sm" data-todo="model-continue" :disabled="!version?.has_files"><GitBranchPlus />#{{ picked }}에서 이어 학습</Button>
            <div class="grid grid-cols-2 gap-1.5">
              <!-- 기능 미구현: 사용자와 함께 구현 -->
              <Button variant="outline" size="sm" data-todo="model-download" :disabled="!version?.has_files"><Download />내려받기</Button>
              <Button v-if="datasetLink" variant="outline" size="sm" as-child>
                <RouterLink :to="datasetLink"><SquareArrowOutUpRight />데이터셋</RouterLink>
              </Button>
            </div>
          </div>
        </template>
      </template>

      <!-- 내장 모델 -->
      <dl v-else-if="entry.source === 'builtin'" class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 p-4 text-ui" data-builtin-facts>
        <dt class="text-muted-foreground">상태</dt>
        <dd class="m-0 flex items-center gap-1.5">
          <b class="font-semibold" :class="entry.state === 'missing' ? 'text-muted-foreground' : 'text-success-ink'">{{ builtinState(entry) }}</b>
          <span v-if="entry.running" class="text-meta text-muted-foreground">· 이번 실행에 올림</span>
        </dd>
        <dt class="text-muted-foreground">쓰는 곳</dt>
        <dd class="m-0 font-semibold">{{ entry.uses.map((use) => use.role).join(' · ') }}</dd>
        <dt class="text-muted-foreground">저장소</dt>
        <dd class="m-0 truncate font-mono text-[12px]">{{ entry.repo }}</dd>
        <dt class="text-muted-foreground">커밋</dt>
        <dd class="m-0 font-mono text-[12px]">{{ entry.revision?.slice(0, 7) }}</dd>
        <dt class="text-muted-foreground">파일</dt>
        <dd class="m-0 font-semibold">{{ entry.file_count }} · {{ fileSize(entry.total_bytes) }}</dd>
        <dt class="text-muted-foreground">폴더</dt>
        <dd class="m-0 font-mono text-[12px] break-all">{{ entry.folder }}</dd>
        <template v-if="entry.state === 'missing'">
          <dt class="text-muted-foreground">받기</dt>
          <dd class="m-0 text-muted-foreground">uv run dent · 실행할 때 고름</dd>
        </template>
      </dl>

      <!-- 토크나이저 -->
      <dl v-else class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 p-4 text-ui" data-tokenizer-facts>
        <dt class="text-muted-foreground">쓰는 곳</dt>
        <dd class="m-0 font-semibold">길이 세기 · 학습할 모델</dd>
        <dt class="text-muted-foreground">파일</dt>
        <dd class="m-0 font-semibold">{{ entry.file_count }} · {{ fileSize(entry.size_bytes) }}</dd>
        <dt class="text-muted-foreground">받은 때</dt>
        <dd class="m-0 font-semibold">{{ relativeTime(entry.last_at) }}</dd>
        <dt class="text-muted-foreground">폴더</dt>
        <dd class="m-0 font-mono text-[12px] break-all">{{ entry.folder }}</dd>
      </dl>
    </div>
  </aside>
</template>
