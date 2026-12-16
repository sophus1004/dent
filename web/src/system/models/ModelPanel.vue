<!--
  모델 화면의 곁 패널: 고른 줄 하나의 자세한 것.
    학습한 모델   머리(이름 · 모듈 · 버전 n) · 버전 버튼(#1 · #2 …, 넘치면 옆으로) ·
                  고른 버전의 이름: 값(점수 · 학습 · 데이터 · 설정 · 결정) · 버전 로드 한 줄(LoadBar) ·
                  '그래프' 칸(GraphBox: 고른 버전의 길 · [그래프 보기]) ·
                  파일(체크포인트 · 크기 · 지움) ·
                  [이 버전에서 이어 학습] [내려받기] [데이터셋] ·
                  체크포인트 n · 남길 수 k [바꾸기](KeepFilesDialog: 줄이면 수 밖의 체크포인트를 지움) ·
                  지우기: 버전 #n [체크포인트] · 모든 버전 [체크포인트만] [기록까지](모델째, 확인 창에서 한 번 더 고름)
    베이스 모델   저장소 · 커밋 · 파일 · 폴더 · 받은 때 · '그래프' 칸(이 모델로 학습한 버전) · 지우기 [파일](학습이 도는 동안 409)
                  시스템 모델과 파일을 같이 쓰지 않는다(시스템 모델은 설정 › 시스템 모델에서 받고 지운다)
    토크나이저    이름 · 폴더 · 크기 · 받은 때 · 지우기
  버전 줄은 GET /api/v1/models/trained/{데이터셋}에서 읽는다. 처음 고른 버전은 가장 좋은 버전, 없으면 가장 새 버전.
  지우기는 확인 창(ModelDeleteDialog)을 거친다. 가장 좋은 버전 · 모델째 기록은 한 번 더 묻는다.
  버전 하나는 파일만 지운다(버전 하나의 기록은 그래프 화면에서). 모델째는 모든 버전의 체크포인트만(기록 · 점수 · 그래프는 남음) 또는 기록까지 지운다.
  잠김: 버전은 학습 중, 모델째는 학습 중 · 로드된 버전. 바꾸면 changed를 알린다(목록을 다시 읽음).
-->
<script setup lang="ts">
import {
  Archive,
  Download,
  FileBox,
  FileX,
  GitBranchPlus,
  GraduationCap,
  Lock,
  Layers,
  Settings2,
  SquareArrowOutUpRight,
  Trash2,
  X,
} from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import {
  deleteBaseModel,
  deleteModel,
  deleteModelFiles,
  deleteTokenizer,
  deleteVersionFiles,
  getGraph,
  getTrainedLine,
} from '@/system/api'
import { dateTimeText, fileSize, fmt, relativeTime } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { useModules } from '@/system/module'
import GraphBox from '@/system/models/GraphBox.vue'
import KeepFilesDialog from '@/system/models/KeepFilesDialog.vue'
import LoadBar from '@/system/models/LoadBar.vue'
import { loadedItems } from '@/system/models/loaded'
import ModelDeleteDialog from '@/system/models/ModelDeleteDialog.vue'
import { keptText, scoreText, secondsText, settingsText } from '@/system/models/words'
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

// 머리 아래 출처 낱말 (학습한 모델은 모듈 · 버전 수를 따로 보인다)
const SOURCE_NAMES: Record<ModelEntryRead['source'], string> = {
  trained: '학습한 모델',
  base: '베이스 모델',
  tokenizer: '토크나이저',
}

// 버전 하나의 파일 · 모델째 파일 · 모델째 기록 · 베이스 모델 · 토크나이저
type DeleteKind = 'files' | 'model-files' | 'model' | 'base' | 'tokenizer'

const modules = useModules()

const line = ref<TrainedLineRead | null>(null)
const graph = ref<GraphRead | null>(null)
const error = ref<string | null>(null)
const picked = ref<number | null>(null)
const deleting = ref<DeleteKind | null>(null)
const deleteOpen = ref(false)
const keepOpen = ref(false)
let controller: AbortController | null = null

// 버전 버튼은 오래된 버전부터 왼쪽으로(#1 · #2 …)
const versions = computed(() => [...(line.value?.versions ?? [])].reverse())
// 체크포인트가 남은 버전 수
const withFiles = computed(() => line.value?.versions.filter((item) => item.has_files).length ?? 0)
const version = computed<TrainedVersionRead | null>(
  () => line.value?.versions.find((item) => item.number === picked.value) ?? null,
)
// 학습 항목 이름(문장 · 질의). 모르면 '학습'
const itemWord = computed(() => modules.find((module) => module.id === props.entry.module)?.itemName ?? '학습')
const moduleName = computed(() => modules.find((module) => module.id === props.entry.module)?.name ?? props.entry.module ?? '')
const datasetLink = computed(() => {
  if (props.entry.dataset_id === null || props.entry.module === null) return null
  const module = modules.find((item) => item.id === props.entry.module)
  return module?.modelsPath?.(props.entry.dataset_id) ?? `/${props.entry.module}/${props.entry.dataset_id}`
})

// 버전 지우기를 막는 까닭(잠김). 없으면 null
const versionLock = computed(() => {
  if (props.entry.running) return '학습 중 · 잠김'
  return null
})

// 모델째 지우기를 막는 까닭. 없으면 null
const modelLock = computed(() => {
  if (props.entry.running) return '학습 중 · 잠김'
  if (loadedItems.value.some((item) => item.dataset_id === props.entry.dataset_id)) return '로드됨 · 잠김 · 언로드하면 풀림'
  return null
})

// 확인 창의 제목 · 줄 · 한 번 더 묻기
const deleteDialog = computed(() => {
  const item = version.value
  const kind = deleting.value
  if (kind === 'files' && item) {
    return {
      title: `#${item.number} 체크포인트 지우기`,
      rows: [
        { name: '지움', value: `체크포인트 · ${fileSize(item.size_bytes)}` },
        { name: '그대로', value: `#${item.number} 기록 · 점수 · 예측 · 그래프` },
      ],
      ack: item.is_best ? `가장 좋은 버전 · ${scoreText(item.score)}` : null,
    }
  }
  if (kind === 'model-files') {
    return {
      title: '모든 체크포인트 지우기',
      rows: [
        { name: '지움', value: `${props.entry.name} · 버전 ${props.entry.versions} · ${fileSize(props.entry.size_bytes)}` },
        { name: '그대로', value: '기록 · 점수 · 예측 · 그래프' },
      ],
      ack: props.entry.best_number !== null ? `가장 좋은 버전 #${props.entry.best_number} 체크포인트도` : null,
    }
  }
  if (kind === 'model') {
    return {
      title: '모델 기록까지 지우기',
      rows: [
        { name: '지움', value: `${props.entry.name} · 버전 ${props.entry.versions} · 점수 · 예측 · 그래프` },
        { name: '체크포인트', value: fileSize(props.entry.size_bytes) },
        { name: '그대로', value: '데이터셋 · 데이터' },
      ],
      ack: `버전 ${props.entry.versions} 모두`,
    }
  }
  if (kind === 'base') {
    return {
      title: '베이스 모델 파일 지우기',
      rows: [
        { name: '지움', value: `${props.entry.name} · ${fileSize(props.entry.size_bytes)}` },
        { name: '다시 받기', value: '학습 준비 › 베이스 모델' },
        { name: '그대로', value: '학습한 버전 · 그래프 · 시스템 모델(설정)' },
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
    // 그래프 칸은 버전 그래프로 고른 버전의 길을 찾는다(버전 줄과 함께 읽는다)
    graph.value = await getGraph(controller.signal)
    if (props.entry.source !== 'trained' || props.entry.dataset_id === null) return
    show(await getTrainedLine(props.entry.dataset_id, controller.signal), keep)
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

// 버전 줄을 보이고 버전을 고른다: 남아 있으면 그 버전, 아니면 가장 좋은 버전, 없으면 가장 새 버전
function show(read: TrainedLineRead, keep: number | null): void {
  line.value = read
  const kept = read.versions.find((item) => item.number === keep)
  picked.value = kept?.number ?? read.versions.find((item) => item.is_best)?.number ?? read.versions[0]?.number ?? null
}

// 남길 수를 바꾼 뒤: 고른 버전 그대로 다시 읽고 목록(크기 · 정리할 수 있음)도 다시 읽게 알린다
function onKeepSaved(): void {
  void load(picked.value)
  emit('changed')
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
    detail = `${props.entry.name} #${item.number} · 체크포인트`
    await load(item.number)
  } else if (kind === 'model-files' && datasetId !== null) {
    freed = (await deleteModelFiles(datasetId)).freed_bytes
    detail = `${props.entry.name} · 모든 체크포인트`
    await load(picked.value)
  } else if (kind === 'model' && datasetId !== null) {
    // 줄이 없어지므로 목록이 다시 읽으며 패널을 닫는다
    freed = (await deleteModel(datasetId)).freed_bytes
    detail = `${props.entry.name} · 버전 ${props.entry.versions} 기록`
  } else if (kind === 'base') {
    freed = (await deleteBaseModel(props.entry.name)).freed_bytes
  } else if (kind === 'tokenizer') {
    freed = (await deleteTokenizer(props.entry.key.slice('tokenizer:'.length))).freed_bytes
  }
  const title = kind === 'model' ? `모델 지움 · 비움 ${fileSize(freed)}` : `비움 ${fileSize(freed)}`
  pushToast({ tone: 'done', title, detail, actions: [] })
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
        <Layers v-else-if="entry.source === 'base'" class="size-[18px]" />
        <Download v-else class="size-[18px]" />
      </span>
      <div class="grid min-w-0 flex-1 gap-0.5">
        <b class="truncate text-body font-semibold" :class="{ 'font-mono text-ui': entry.source !== 'trained' }">{{ entry.name }}</b>
        <span v-if="entry.source === 'trained'" class="text-meta text-muted-foreground">{{ moduleName }} · 버전 {{ fmt(entry.versions) }}</span>
        <span v-else class="text-meta text-muted-foreground">{{ SOURCE_NAMES[entry.source] }}</span>
      </div>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><X /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <!-- 학습한 모델 -->
      <template v-if="entry.source === 'trained'">
        <div v-if="error" class="p-4 text-ui text-danger-ink">{{ error }}</div>
        <div v-else-if="!line" class="space-y-2 p-4"><Skeleton class="h-8 w-48" /><Skeleton class="h-24 w-full" /></div>
        <template v-else>
          <div class="flex gap-1.5 overflow-x-auto px-4 pt-3 pb-1" role="tablist" aria-label="버전" data-versions>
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
              #{{ item.number }}
            </button>
          </div>

          <dl v-if="version" class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-version-facts>
            <dt class="text-muted-foreground">점수</dt>
            <dd class="m-0">
              <b class="font-semibold tabular-nums">{{ scoreText(version.score) }}</b>
              <span class="text-muted-foreground"> · 평가셋 {{ fmt(version.eval_count) }}</span>
              <span v-if="version.is_best" class="ml-1.5 inline-flex h-[18px] items-center rounded-[5px] bg-muted px-1.5 align-middle text-[11px] font-semibold text-muted-foreground">가장 좋은</span>
            </dd>
            <dt class="text-muted-foreground">학습</dt>
            <dd class="m-0">
              <b class="font-semibold">{{ dateTimeText(version.finished_at ?? version.created_at) }}</b>
              <span class="text-muted-foreground"> · {{ [secondsText(version.seconds), version.device].filter(Boolean).join(' · ') }}</span>
            </dd>
            <dt class="text-muted-foreground">데이터</dt>
            <dd class="m-0"><b class="font-semibold">{{ itemWord }} {{ fmt(version.train_count) }}</b></dd>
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
              <span class="text-meta text-muted-foreground">{{ version.has_files ? '마지막 학습' : '기록 · 점수 · 그래프는 남음' }}</span>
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

          <div class="mx-4 mb-3 flex items-center gap-2.5 rounded-[10px] border px-3 py-2 text-ui" data-keep-files>
            <Archive class="size-4 shrink-0 text-muted-foreground" />
            <span class="grid min-w-0 flex-1">
              <b class="font-semibold">체크포인트 {{ fmt(withFiles) }} · 남길 수 {{ fmt(line.keep_files) }}</b>
              <span class="text-meta text-muted-foreground">점수 높은 순 · 넘으면 지움</span>
            </span>
            <Button variant="outline" size="sm" data-action="keep-files" @click="keepOpen = true"><Settings2 />바꾸기</Button>
          </div>

          <section v-if="version" class="mx-4 border-t pt-3" data-version-delete>
            <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
            <div class="grid grid-cols-[4.5rem_minmax(0,1fr)] items-center gap-x-2 gap-y-2">
              <!-- 고른 버전 하나: 체크포인트만 -->
              <span class="text-meta text-muted-foreground">버전 #{{ version.number }}</span>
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
                <FileX />{{ version.has_files ? `체크포인트 ${fileSize(version.size_bytes)}` : '체크포인트 지움' }}
              </Button>
              <!-- 모델째(모든 버전): 체크포인트만 · 기록까지 -->
              <span class="text-meta text-muted-foreground">모든 버전 {{ fmt(entry.versions) }}</span>
              <div v-if="modelLock" class="flex items-center gap-1.5 text-meta text-muted-foreground" data-model-delete-lock>
                <Lock class="size-3.5 shrink-0" />{{ modelLock }}
              </div>
              <div v-else class="grid grid-cols-2 gap-1.5" data-model-delete>
                <Button
                  variant="outline"
                  size="sm"
                  :class="DELETE_BUTTON_CLASS"
                  :disabled="entry.size_bytes === 0"
                  data-action="model-delete-all-files"
                  @click="ask('model-files')"
                >
                  <FileX />체크포인트만
                </Button>
                <Button variant="outline" size="sm" :class="DELETE_BUTTON_CLASS" data-action="model-delete-records" @click="ask('model')">
                  <Trash2 />기록까지
                </Button>
              </div>
            </div>
            <div class="mt-1.5 text-meta text-muted-foreground">체크포인트만: 기록 · 점수 · 그래프 남음</div>
          </section>
        </template>
      </template>

      <!-- 학습 베이스 모델 -->
      <dl v-if="entry.source === 'base'" class="m-0 grid grid-cols-[72px_minmax(0,1fr)] gap-x-3 gap-y-1.5 p-4 text-ui" data-base-facts>
        <dt class="text-muted-foreground">쓰는 곳</dt>
        <dd class="m-0 font-semibold">학습 베이스</dd>
        <dt class="text-muted-foreground">저장소</dt>
        <dd class="m-0 truncate font-mono text-[12px]">{{ entry.repo }}</dd>
        <dt class="text-muted-foreground">커밋</dt>
        <dd class="m-0 font-mono text-[12px]">{{ entry.revision?.slice(0, 7) }}</dd>
        <dt class="text-muted-foreground">파일</dt>
        <dd class="m-0 font-semibold">{{ entry.file_count }} · {{ fileSize(entry.size_bytes) }}</dd>
        <dt class="text-muted-foreground">받은 때</dt>
        <dd class="m-0 font-semibold">{{ relativeTime(entry.last_at) }}</dd>
        <dt class="text-muted-foreground">폴더</dt>
        <dd class="m-0 font-mono text-[12px] break-all">{{ entry.folder }}</dd>
      </dl>
      <GraphBox v-if="entry.source === 'base' && graph" :graph="graph" :repo="entry.repo" />
      <section v-if="entry.source === 'base'" class="mx-4 mt-3 border-t pt-3" data-base-delete>
        <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
        <Button variant="outline" size="sm" class="w-full" :class="DELETE_BUTTON_CLASS" data-action="model-delete-base" @click="ask('base')">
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
    <KeepFilesDialog
      v-if="entry.source === 'trained' && entry.dataset_id !== null"
      v-model:open="keepOpen"
      :dataset-id="entry.dataset_id"
      :dataset-name="entry.name"
      @saved="onKeepSaved"
    />
  </aside>
</template>
