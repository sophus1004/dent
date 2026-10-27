<!--
  그래프 화면의 오른쪽 자세히: 고른 줄 하나.
    판         머리(이름 · 쓰는 중 · 가장 좋은) · 길(베이스 모델 → … → 이 판) ·
               이름: 값(점수 · 지표 · 부모 대비 · 학습 · 메모리 · 한 일 · 데이터(지문) · 설정 · 자식 · 파일) ·
               [이 판에서 이어 학습] [쓰는 모델로] [모델 정보] · 지우기 [파일] [기록 지우기]
    베이스 모델  이름 · 출처 · 이 나무의 판 · 이어 학습 · 데이터셋
  리더보드에서 열면 [#n와 견주기](같은 데이터의 쓰는 판과, compareWith가 있을 때)가 붙는다.
  판 기록 지우기는 이 화면에만 있다(목록 · 곁 패널은 파일만). 잠김: 학습 중 · 쓰는 판 · 이어 학습한 자식 판이 있는 판.
  지우기는 확인 창(ModelDeleteDialog)을 거치고 가장 좋은 판은 한 번 더 묻는다. 바꾸면 changed를 알린다(그래프를 다시 읽음).
-->
<script setup lang="ts">
import { BadgeCheck, ChevronRight, Eraser, FileBox, FileX, GitBranchPlus, GitCompareArrows, GitFork, LoaderCircle, Lock, PanelRightClose, SquareArrowOutUpRight, Trash2 } from '@lucide/vue'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { deleteVersion, deleteVersionFiles, useVersion } from '@/system/api'
import { dateTimeText, fileSize, fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import {
  ancestorsOf,
  deltaOf,
  deltaText,
  descendantsOf,
  howText,
  type GraphRow,
  rowName,
} from '@/system/models/graph'
import ModelDeleteDialog from '@/system/models/ModelDeleteDialog.vue'
import { scoreText, secondsText, settingsText } from '@/system/models/words'
import { pushToast } from '@/system/toasts'
import type { GraphRootRead, GraphVersionRead } from '@/system/types'
import { Button } from '@/system/ui/button'

const props = defineProps<{
  row: GraphRow
  rows: GraphRow[]
  byKey: Map<string, GraphRow>
  roots: GraphRootRead[]
  busy: boolean
  // 견줄 판(리더보드에서 연 때: 같은 데이터의 쓰는 판). 없으면 견주기 버튼이 없다
  compareWith?: GraphVersionRead | null
}>()

const emit = defineEmits<{
  close: []
  changed: []
  pick: [key: string]
  compare: []
}>()

// 지문은 앞 몇 자만 보인다(깃 커밋처럼)
const DATA_KEY_SHOWN = 7

// 지우기 단추: 빨강 글자의 테두리 단추
const DELETE_BUTTON_CLASS = 'text-danger-ink hover:text-danger-ink'

const using = ref(false)
const deleting = ref<'files' | 'record' | null>(null)
const deleteOpen = ref(false)

const version = computed(() => props.row.version)
const chain = computed(() => ancestorsOf(props.row.key, props.byKey).map((key) => props.byKey.get(key) as GraphRow))
const children = computed(() => props.rows.filter((row) => row.parent === props.row.key))
const descendantCount = computed(() => descendantsOf(props.row.key, props.rows).size)
const delta = computed(() => deltaOf(props.row, props.byKey))
const parentVersion = computed(() => (props.row.parent !== null ? props.byKey.get(props.row.parent)?.version ?? null : null))

const tree = computed(() => {
  const versions = props.rows.flatMap((row) => (row.root === props.row.root ? (row.version ? [row.version] : row.members) : []))
  return {
    versions: versions.length,
    continued: versions.filter((item) => item.parent_id !== null).length,
    datasets: new Set(versions.map((item) => item.dataset_id)).size,
  }
})
const rootSource = computed(() => props.roots.find((root) => root.name === props.row.root)?.source)

// 지우기를 막는 까닭. 없으면 null
const lock = computed(() => {
  if (!version.value) return null
  if (props.busy) return '학습 중 · 잠김'
  if (version.value.is_used) return '쓰는 판 · 잠김 · 다른 판을 쓰는 모델로 두면 풀림'
  return null
})
const canUse = computed(() => version.value !== null && version.value.status === 'done' && !version.value.is_used && !props.busy)

const deleteDialog = computed(() => {
  const item = version.value
  if (!item) return { title: '', rows: [], ack: null }
  const ack = item.is_best ? `가장 좋은 판 · ${scoreText(item.score)}` : null
  if (deleting.value === 'record') {
    return {
      title: `${rowName(props.row)} 기록 지우기`,
      rows: [
        { name: '지움', value: ['기록 · 점수 · 예측', item.has_files ? `파일 ${fileSize(item.size_bytes)}` : null].filter(Boolean).join(' · ') },
        { name: '그래프', value: '끝 판 · 나무에서 빠짐' },
        { name: '번호', value: `#${item.number} 다시 쓰지 않음` },
      ],
      ack,
    }
  }
  return {
    title: `${rowName(props.row)} 파일 지우기`,
    rows: [
      { name: '지움', value: `모델 파일 · ${fileSize(item.size_bytes)}` },
      { name: '그대로', value: '기록 · 점수 · 예측 · 그래프' },
    ],
    ack,
  }
})

async function use(): Promise<void> {
  const item = version.value
  if (!item || using.value) return
  using.value = true
  try {
    await useVersion(item.dataset_id, item.number)
    pushToast({ tone: 'done', title: `쓰는 모델 #${item.number}`, detail: item.dataset_name, actions: [] })
    emit('changed')
  } catch (failure) {
    pushToast({ tone: 'fail', title: '쓰는 모델로 두지 못함', detail: errorMessage(failure), actions: [] })
  } finally {
    using.value = false
  }
}

function ask(kind: 'files' | 'record'): void {
  deleting.value = kind
  deleteOpen.value = true
}

async function remove(): Promise<void> {
  const item = version.value
  if (!item) return
  const isRecord = deleting.value === 'record'
  const removed = isRecord ? await deleteVersion(item.dataset_id, item.number) : await deleteVersionFiles(item.dataset_id, item.number)
  pushToast({
    tone: 'done',
    title: `비움 ${fileSize(removed.freed_bytes)}`,
    detail: `${rowName(props.row)} · ${isRecord ? '기록' : '파일'}`,
    actions: [],
  })
  emit('changed')
}
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[360px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    :aria-label="rowName(row)"
    data-panel="graph"
  >
    <div class="flex shrink-0 items-center gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"><GitFork class="size-4" /></span>
      <b class="min-w-0 truncate text-body font-semibold" :class="{ 'font-mono text-ui': row.kind === 'root' }">{{ rowName(row) }}</b>
      <span v-if="version?.is_used" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-accent px-1.5 text-[11px] font-semibold text-accent-foreground">쓰는 중</span>
      <span v-else-if="version?.is_best" class="inline-flex h-[18px] shrink-0 items-center rounded-[5px] bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground">가장 좋은</span>
      <Button variant="quiet" size="icon-sm" class="ml-auto" aria-label="닫기" @click="emit('close')"><PanelRightClose /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <!-- 길: 베이스 모델 → … → 이 판 -->
      <div class="flex flex-wrap items-center gap-x-1 gap-y-0.5 px-4 pt-3 text-meta" data-graph-path>
        <template v-for="(item, index) in chain" :key="item.key">
          <ChevronRight v-if="index > 0" class="size-3 text-subtle-foreground" />
          <button
            type="button"
            class="hover:underline"
            :class="[item.key === row.key ? 'font-semibold text-accent-foreground' : 'text-muted-foreground', { 'font-mono': item.kind === 'root' }]"
            @click="emit('pick', item.key)"
          >{{ rowName(item) }}</button>
        </template>
      </div>

      <!-- 판 -->
      <template v-if="version">
        <dl class="m-0 grid grid-cols-[64px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-graph-facts>
          <dt class="text-muted-foreground">점수</dt>
          <dd class="m-0"><b class="font-semibold tabular-nums">{{ scoreText(version.score) }}</b><span class="text-muted-foreground"> · 평가셋 {{ fmt(version.eval_count) }}</span></dd>
          <template v-if="version.board.length > 1">
            <dt class="text-muted-foreground">지표</dt>
            <dd class="m-0 tabular-nums" data-graph-board>{{ version.board.map((item) => `${item.name} ${scoreText(item.value)}`).join(' · ') }}</dd>
          </template>
          <dt class="text-muted-foreground">부모 대비</dt>
          <dd class="m-0">
            <b v-if="delta !== null" class="font-semibold tabular-nums" :class="delta >= 0 ? 'text-success-ink' : 'text-warning-ink'">{{ deltaText(delta) }}</b>
            <span v-else class="text-muted-foreground">{{ parentVersion ? '데이터셋이 달라 견주지 않음' : '처음부터' }}</span>
          </dd>
          <dt class="text-muted-foreground">학습</dt>
          <dd class="m-0">
            <b class="font-semibold">{{ dateTimeText(version.finished_at ?? version.created_at) }}</b>
            <span class="text-muted-foreground"> · {{ [secondsText(version.seconds), version.device].filter(Boolean).join(' · ') }}</span>
          </dd>
          <template v-if="version.peak_bytes">
            <dt class="text-muted-foreground">메모리</dt>
            <dd class="m-0"><b class="font-semibold tabular-nums">{{ fileSize(version.peak_bytes) }}</b><span class="text-muted-foreground"> · 장치 최대</span></dd>
          </template>
          <dt class="text-muted-foreground">한 일</dt>
          <dd class="m-0">{{ howText(row, byKey) }}</dd>
          <dt class="text-muted-foreground">데이터</dt>
          <dd class="m-0">
            <b class="font-semibold">{{ version.dataset_name }}</b>
            <span class="text-muted-foreground"> · 문장 {{ fmt(version.train_count) }}{{ version.data_key ? ` · 지문 ${version.data_key.slice(0, DATA_KEY_SHOWN)}` : '' }}</span>
          </dd>
          <dt class="text-muted-foreground">설정</dt>
          <dd class="m-0 font-semibold">{{ settingsText(version.settings) }}</dd>
          <dt class="text-muted-foreground">자식</dt>
          <dd class="m-0">
            <template v-if="children.length">
              <template v-for="(child, index) in children" :key="child.key">
                <span v-if="index > 0" class="text-muted-foreground"> · </span>
                <button type="button" class="font-semibold hover:underline" @click="emit('pick', child.key)">{{ rowName(child) }}</button>
              </template>
              <span class="text-muted-foreground"> · 자손 {{ fmt(descendantCount) }}</span>
            </template>
            <span v-else class="text-muted-foreground">없음</span>
          </dd>
        </dl>

        <div class="mx-4 flex items-center gap-2.5 rounded-[10px] border px-3 py-2 text-ui">
          <FileBox v-if="version.has_files" class="size-4 shrink-0 text-muted-foreground" />
          <FileX v-else class="size-4 shrink-0 text-subtle-foreground" />
          <span class="grid min-w-0 flex-1">
            <b class="font-semibold">{{ version.has_files ? '체크포인트 1' : '파일 지움' }}</b>
            <span class="text-meta text-muted-foreground">{{ version.has_files ? '대표 · 마지막 학습' : '기록 · 점수 · 그래프는 남음' }}</span>
          </span>
          <span class="text-meta tabular-nums text-muted-foreground">{{ version.has_files ? fileSize(version.size_bytes) : '—' }}</span>
        </div>

        <div class="grid gap-1.5 px-4 py-3">
          <Button v-if="compareWith" variant="outline" size="sm" data-action="graph-compare" @click="emit('compare')">
            <GitCompareArrows />#{{ compareWith.number }}와 견주기
          </Button>
          <!-- 기능 미구현: 사용자와 함께 구현 -->
          <Button size="sm" data-todo="model-continue" :disabled="!version.has_files"><GitBranchPlus />이 판에서 이어 학습</Button>
          <div class="grid grid-cols-2 gap-1.5">
            <Button variant="outline" size="sm" :disabled="!canUse || using" data-action="graph-use" @click="use">
              <LoaderCircle v-if="using" class="animate-spin" /><BadgeCheck v-else />{{ version.is_used ? '쓰는 중' : '쓰는 모델로' }}
            </Button>
            <Button variant="outline" size="sm" as-child>
              <RouterLink :to="{ path: '/models', query: { model: `trained:${version.dataset_id}` } }"><SquareArrowOutUpRight />모델 정보</RouterLink>
            </Button>
          </div>
        </div>

        <section class="mx-4 border-t pt-3" data-graph-delete>
          <div class="mb-1.5 text-meta font-semibold text-muted-foreground">지우기</div>
          <div v-if="lock" class="flex items-center gap-1.5 text-meta text-muted-foreground"><Lock class="size-3.5 shrink-0" />{{ lock }}</div>
          <template v-else>
            <div class="grid grid-cols-2 gap-1.5">
              <Button variant="outline" size="sm" :class="DELETE_BUTTON_CLASS" :disabled="!version.has_files" data-action="graph-delete-files" @click="ask('files')">
                <Trash2 />{{ version.has_files ? `파일 ${fileSize(version.size_bytes)}` : '파일 지움' }}
              </Button>
              <Button variant="outline" size="sm" :class="DELETE_BUTTON_CLASS" :disabled="children.length > 0" data-action="graph-delete-record" @click="ask('record')">
                <Eraser />기록 지우기
              </Button>
            </div>
            <div class="mt-1.5 text-meta text-muted-foreground">
              {{ children.length > 0 ? `자식 판 ${children.length} · 자식을 먼저 지우면 기록을 지울 수 있음` : '끝 판 · 기록을 지우면 나무에서 빠짐' }}
            </div>
          </template>
        </section>
      </template>

      <!-- 베이스 모델 -->
      <dl v-else class="m-0 grid grid-cols-[64px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-graph-root>
        <dt class="text-muted-foreground">출처</dt>
        <dd class="m-0 font-semibold">{{ rootSource === 'builtin' ? '내장 모델' : '바탕 모델' }}</dd>
        <dt class="text-muted-foreground">판</dt>
        <dd class="m-0"><b class="font-semibold">{{ fmt(tree.versions) }}</b><span class="text-muted-foreground"> · 이어 학습 {{ fmt(tree.continued) }} · 데이터셋 {{ fmt(tree.datasets) }}</span></dd>
        <dt class="text-muted-foreground">처음부터</dt>
        <dd class="m-0">
          <template v-for="(child, index) in children" :key="child.key">
            <span v-if="index > 0" class="text-muted-foreground"> · </span>
            <button type="button" class="font-semibold hover:underline" @click="emit('pick', child.key)">{{ rowName(child) }}</button>
          </template>
        </dd>
      </dl>
    </div>

    <ModelDeleteDialog v-model:open="deleteOpen" :title="deleteDialog.title" :rows="deleteDialog.rows" :ack="deleteDialog.ack" :remove="remove" />
  </aside>
</template>
