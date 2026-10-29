<!--
  모델 화면의 곁 패널: 고른 줄 하나의 자세한 것.
    학습한 모델   머리(이름 · 모듈 · 판 n) · 판 버튼(#1 · #2 … 쓰는 판에 표, 넘치면 옆으로) ·
                  고른 판의 이름: 값(점수 · 학습 · 데이터 · 설정 · 결정) · 판 올리기 한 줄(LoadBar) ·
                  '그래프' 칸(GraphBox: 고른 판의 길 · [그래프 보기]) ·
                  파일(체크포인트 · 크기 · 지움) ·
                  [이 판에서 이어 학습] [쓰는 모델로] [내려받기] [데이터셋] · 지우기 [파일]
    내장 모델     저장소 · 커밋 · 파일 · 폴더 · 상태 · 쓰는 곳 · 이번 실행 · '그래프' 칸(학습한 판 수) · 지우기 [파일](storage에 받아 둔 것만)
    토크나이저    이름 · 폴더 · 크기 · 받은 때 · 지우기
  판 줄은 GET /api/v1/models/trained/{데이터셋}에서 읽는다. 처음 고른 판은 쓰는 판, 없으면 가장 새 판.
  지우기는 확인 창(ModelDeleteDialog)을 거친다. 가장 좋은 판은 한 번 더 묻는다. 판은 파일만 지우고 기록 · 점수 · 그래프는 남긴다
  (판 기록은 여기서 지우지 않는다). 잠김: 쓰는 판(다른 판을 쓰는 모델로 두면 풀림) ·
  학습 중 · 이번 실행에 올린 내장 모델 · 이 PC 폴더의 내장 모델(DENT가 지우지 않음). 바꾸면 changed를 알린다(목록을 다시 읽음).
-->
<script setup lang="ts">
import {
  BadgeCheck,
  Download,
  FileBox,
  FileX,
  GitBranchPlus,
  GraduationCap,
  LoaderCircle,
  Lock,
  Package,
  SquareArrowOutUpRight,
  Trash2,
  X,
} from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { deleteBuiltin, deleteTokenizer, deleteVersionFiles, getGraph, getTrainedLine, useVersion } from '@/system/api'
import { dateTimeText, fileSize, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { useModules } from '@/system/module'
import GraphBox from '@/system/models/GraphBox.vue'
import LoadBar from '@/system/models/LoadBar.vue'
import ModelDeleteDialog from '@/system/models/ModelDeleteDialog.vue'
import { builtinState, keptText, scoreText, secondsText, settingsText } from '@/system/models/words'
import { pushToast } from '@/system/toasts'
import type { GraphRead, ModelEntryRead, TrainedLineRead, TrainedVersionRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  entry: ModelEntryRead
}>()

const emit = defineEmits<{
  close: []
  changed: []
}>()

// 지우기 단추: 빨강 글자의 테두리 단추
const DELETE_BUTTON_CLASS = 'text-danger-ink hover:text-danger-ink'

type DeleteKind = 'files' | 'builtin' | 'tokenizer'

const modules = useModules()

const line = ref<TrainedLineRead | null>(null)
const graph = ref<GraphRead | null>(null)
const error = ref<string | null>(null)
const picked = ref<number | null>(null)
const using = ref(false)
const deleting = ref<DeleteKind | null>(null)
const deleteOpen = ref(false)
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

// 판 지우기를 막는 까닭(잠김). 없으면 null
const versionLock = computed(() => {
  if (props.entry.running) return '학습 중 · 잠김'
  if (version.value?.is_used) return '쓰는 판 · 잠김 · 다른 판을 쓰는 모델로 두면 풀림'
  return null
})

// 내장 모델 지우기를 막는 까닭. storage에 받아 둔 것만 지운다.
const builtinLock = computed(() => {
  if (props.entry.state === 'folder') return '이 PC 폴더 · DENT가 지우지 않음'
  if (props.entry.running) return '이번 실행에 올림 · 잠김'
  return null
})

const canUse = computed(() => version.value !== null && version.value.status === 'done' && !version.value.is_used && !props.entry.running)

// 확인 창의 제목 · 줄 · 한 번 더 묻기
const deleteDialog = computed(() => {
  const item = version.value
  const kind = deleting.value
  if (kind === 'files' && item) {
    return {
      title: `#${item.number} 파일 지우기`,
      rows: [
        { name: '지움', value: `모델 파일 · ${fileSize(item.size_bytes)}` },
        { name: '그대로', value: `#${item.number} 기록 · 점수 · 예측 · 그래프` },
      ],
      ack: item.is_best ? `가장 좋은 판 · ${scoreText(item.score)}` : null,
    }
  }
  if (kind === 'builtin') {
    return {
      title: '내장 모델 파일 지우기',
      rows: [
        { name: '지움', value: `${props.entry.name} · 받아 둔 파일 ${fileSize(props.entry.size_bytes)}` },
        { name: '다음 실행', value: '올리지 않음 · 받으려면 실행할 때 고름' },
        { name: '그대로', value: '이 PC의 다른 폴더' },
      ],
      ack: null,
    }
  }
  return {
    title: '토크나이저 지우기',
    rows: [
      { name: '지움', value: `${props.entry.name} · ${fileSize(props.entry.size_bytes)}` },
      { name: '그대로', value: '잰 토큰 수' },
      { name: '새로 세는 글', value: '글자 수 어림' },
    ],
    ack: null,
  }
})

watch(
  () => props.entry.key,
  () => void load(),
  { immediate: true },
)

async function load(keep: number | null = null): Promise<void> {
  controller?.abort()
  if (keep === null) {
    line.value = null
    picked.value = null
  }
  error.value = null
  if (props.entry.source === 'tokenizer') return
  controller = new AbortController()
  try {
    // 그래프 칸은 판 그래프로 고른 판의 길을 찾는다(판 줄과 함께 읽는다)
    graph.value = await getGraph(controller.signal)
    if (props.entry.source !== 'trained' || props.entry.dataset_id === null) return
    show(await getTrainedLine(props.entry.dataset_id, controller.signal), keep)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

// 판 줄을 보이고 판을 고른다: 남아 있으면 그 판, 아니면 쓰는 판, 없으면 가장 새 판
function show(read: TrainedLineRead, keep: number | null): void {
  line.value = read
  const kept = read.versions.find((item) => item.number === keep)
  picked.value = kept?.number ?? read.versions.find((item) => item.is_used)?.number ?? read.versions[0]?.number ?? null
}

async function use(): Promise<void> {
  const item = version.value
  if (!item || props.entry.dataset_id === null || using.value) return
  using.value = true
  try {
    show(await useVersion(props.entry.dataset_id, item.number), item.number)
    pushToast({ tone: 'done', title: `쓰는 모델 #${item.number}`, detail: props.entry.name, actions: [] })
    emit('changed')
  } catch (failure) {
    pushToast({ tone: 'fail', title: '쓰는 모델로 두지 못함', detail: errorMessage(failure), actions: [] })
  } finally {
    using.value = false
  }
}

function ask(kind: DeleteKind): void {
  deleting.value = kind
  deleteOpen.value = true
}

// 확인 창의 [지우기]: 지우고 알린 뒤 다시 읽는다. 실패하면 창이 까닭을 보인다.
async function remove(): Promise<void> {
  const kind = deleting.value
  const item = version.value
  const datasetId = props.entry.dataset_id
  let freed = 0
  let detail = props.entry.name
  if (kind === 'files' && item && datasetId !== null) {
    freed = (await deleteVersionFiles(datasetId, item.number)).freed_bytes
    detail = `${props.entry.name} #${item.number} · 파일`
    await load(item.number)
  } else if (kind === 'builtin') {
    freed = (await deleteBuiltin(props.entry.key.slice('builtin:'.length))).freed_bytes
  } else if (kind === 'tokenizer') {
    freed = (await deleteTokenizer(props.entry.key.slice('tokenizer:'.length))).freed_bytes
  }
  pushToast({ tone: 'done', title: `비움 ${fileSize(freed)}`, detail, actions: [] })
  emit('changed')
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
        <span v-if="entry.source === 'trained'" class="text-meta text-muted-foreground">{{ moduleName }} · 판 {{ fmt(entry.versions) }}</span>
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
            <template v-if="keptText(version)">
              <dt class="text-muted-foreground">결정</dt>
              <dd class="m-0 font-semibold" :class="version.kept === false ? 'text-warning-ink' : ''">{{ keptText(version) }}</dd>
            </template>
          </dl>

          <LoadBar
            v-if="version && entry.dataset_id !== null && entry.module"
            class="mx-4 mb-3"
            :dataset-id="entry.dataset_id"
            :number="version.number"
            :module="entry.module"
            :has-files="version.has_files"
            :done="version.status === 'done'"
          />

          <GraphBox v-if="version && graph" :graph="graph" :dataset-id="entry.dataset_id" :number="version.number" />

          <div v-if="version" class="mx-4 mt-3 flex items-center gap-2.5 rounded-[10px] border px-3 py-2 text-ui" data-version-files>
            <FileBox v-if="version.has_files" class="size-4 shrink-0 text-muted-foreground" />
            <FileX v-else class="size-4 shrink-0 text-subtle-foreground" />
            <span class="grid min-w-0 flex-1">
              <b class="font-semibold">{{ version.has_files ? '체크포인트 1' : '파일 지움' }}</b>
              <span class="text-meta text-muted-foreground">{{ version.has_files ? '대표 · 마지막 학습' : '기록 · 점수 · 그래프는 남음' }}</span>
            </span>
            <span class="text-meta tabular-nums text-muted-foreground">{{ version.has_files ? fileSize(version.size_bytes) : '—' }}</span>
          </div>

          <div class="grid gap-1.5 px-4 py-3">
            <!-- 기능 미구현: 사용자와 함께 구현 -->
            <Button size="sm" data-todo="model-continue" :disabled="!version?.has_files"><GitBranchPlus />#{{ picked }}에서 이어 학습</Button>
            <div class="grid grid-cols-2 gap-1.5">
              <Button variant="outline" size="sm" :disabled="!canUse || using" data-action="model-use" @click="use">
                <LoaderCircle v-if="using" class="animate-spin" /><BadgeCheck v-else />{{ version?.is_used ? '쓰는 중' : '쓰는 모델로' }}
              </Button>
              <!-- 기능 미구현: 사용자와 함께 구현 -->
              <Button variant="outline" size="sm" data-todo="model-download" :disabled="!version?.has_files"><Download />내려받기</Button>
            </div>
            <Button v-if="datasetLink" variant="outline" size="sm" as-child>
              <RouterLink :to="datasetLink"><SquareArrowOutUpRight />데이터셋</RouterLink>
            </Button>
          </div>

          <section v-if="version" class="mx-4 border-t pt-3" data-version-delete>
            <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
            <div v-if="versionLock" class="flex items-center gap-1.5 text-meta text-muted-foreground" data-delete-lock>
              <Lock class="size-3.5 shrink-0" />{{ versionLock }}
            </div>
            <Button
              v-else
              variant="outline"
              size="sm"
              class="w-full"
              :class="DELETE_BUTTON_CLASS"
              :disabled="!version.has_files"
              data-action="model-delete-files"
              @click="ask('files')"
            >
              <Trash2 />{{ version.has_files ? `파일 ${fileSize(version.size_bytes)}` : '파일 지움' }}
            </Button>
            <div class="mt-1.5 text-meta text-muted-foreground">기록 · 점수 · 그래프는 남음</div>
          </section>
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
      <GraphBox v-if="entry.source === 'builtin' && graph" :graph="graph" :repo="entry.repo" />
      <section v-if="entry.source === 'builtin' && entry.state !== 'missing'" class="mx-4 mt-3 border-t pt-3" data-builtin-delete>
        <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
        <div v-if="builtinLock" class="flex items-center gap-1.5 text-meta text-muted-foreground" data-delete-lock>
          <Lock class="size-3.5 shrink-0" />{{ builtinLock }}
        </div>
        <Button v-else variant="outline" size="sm" class="w-full" :class="DELETE_BUTTON_CLASS" data-action="model-delete-builtin" @click="ask('builtin')">
          <Trash2 />파일 {{ fileSize(entry.size_bytes) }}
        </Button>
      </section>

      <!-- 토크나이저 -->
      <dl v-if="entry.source === 'tokenizer'" class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 p-4 text-ui" data-tokenizer-facts>
        <dt class="text-muted-foreground">쓰는 곳</dt>
        <dd class="m-0 font-semibold">길이 세기 · 학습할 모델</dd>
        <dt class="text-muted-foreground">파일</dt>
        <dd class="m-0 font-semibold">{{ entry.file_count }} · {{ fileSize(entry.size_bytes) }}</dd>
        <dt class="text-muted-foreground">받은 때</dt>
        <dd class="m-0 font-semibold">{{ relativeTime(entry.last_at) }}</dd>
        <dt class="text-muted-foreground">폴더</dt>
        <dd class="m-0 font-mono text-[12px] break-all">{{ entry.folder }}</dd>
      </dl>
      <section v-if="entry.source === 'tokenizer'" class="mx-4 border-t pt-3" data-tokenizer-delete>
        <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
        <Button variant="outline" size="sm" class="w-full" :class="DELETE_BUTTON_CLASS" data-action="model-delete-tokenizer" @click="ask('tokenizer')">
          <Trash2 />파일 {{ fileSize(entry.size_bytes) }}
        </Button>
      </section>
    </div>

    <ModelDeleteDialog
      v-model:open="deleteOpen"
      :title="deleteDialog.title"
      :rows="deleteDialog.rows"
      :ack="deleteDialog.ack"
      :remove="remove"
    />
  </aside>
</template>
