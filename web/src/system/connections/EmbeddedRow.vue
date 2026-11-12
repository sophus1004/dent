<!--
  설정 › 시스템 모델의 내장 모델 한 줄(bge-m3 · d1-2B).
    받지 않음  [받기]
    받는 중    진행 막대 · [멈추기]
    받음       로드할 곳 고르기 · [로드] · 지우기(확인 창 → 받아 둔 파일만 지움)
    로드됨     장치 · [언로드]      띄우는 중 · 불러오는 중 · 실패 · 멈춤도 [언로드]
  받기는 모델 패키지와 파일을 받는다(작업). 로드하면 다음 실행에도 같은 장치에 다시 로드한다.
  지우기는 storage에 받아 둔 파일만 지운다(패키지는 그대로). 로드되어 있으면 지우지 않는다(언로드한 뒤).
  학습 베이스 모델과 파일을 같이 쓰지 않아 학습과 상관없다.
  역할마다 하나만 로드한다: 같은 역할의 다른 모델을 로드하면 앞 모델이 언로드된다.
-->
<script setup lang="ts">
import { ArrowDownToLine, CircleStop, Download, Trash2, Upload } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { deleteBuiltin, downloadEmbeddedModel, loadEmbeddedModel, stopEmbeddedDownload, unloadEmbeddedModel } from '@/system/api'
import { ROW_GRID } from '@/system/connections/connections'
import StarButton from '@/system/connections/StarButton.vue'
import StatusWord from '@/system/connections/StatusWord.vue'
import { fileSize } from '@/system/format'
import { errorMessage } from '@/system/http'
import { defaultDevice, deviceList } from '@/system/models/loaded'
import ModelDeleteDialog from '@/system/models/ModelDeleteDialog.vue'
import { pushToast } from '@/system/toasts'
import type { EmbeddedRowRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { NativeSelect } from '@/system/ui/native-select'

const props = defineProps<{
  row: EmbeddedRowRead
  // 그 역할의 기본인지
  isDefault: boolean
}>()

const emit = defineEmits<{
  // 받기 · 멈추기 · 로드 · 언로드를 했다. 목록을 다시 읽게 한다.
  changed: []
  // ☆를 눌렀다
  star: []
}>()

const device = ref(defaultDevice())
const isBusy = ref(false)
const failure = ref<string | null>(null)
const deleteOpen = ref(false)

// 장치 목록이 늦게 오면 처음 고를 장치를 다시 정한다
watch(deviceList, () => (device.value = defaultDevice()))

const isLoaded = computed(() => props.row.device !== null)
// 받아 둔 파일이 있고 로드하지 않았는지(받음 · 패키지 없음): 지울 수 있다
const hasFiles = computed(() => props.row.state === 'ready' || (props.row.state === 'none' && props.row.needs_packages))

// 확인 창의 줄
const deleteRows = computed(() => [
  { name: '지움', value: `${props.row.name} · 받아 둔 파일 ${fileSize(props.row.total_bytes)}` },
  { name: '다시 받기', value: '[받기]' },
  { name: '그대로', value: '패키지 · 학습 베이스 모델 · 등록한 모델' },
])
const deviceLabel = computed(
  () => deviceList.value.find((item) => item.key === props.row.device)?.label ?? props.row.device ?? '',
)

// 상태: 색 · 낱말 · 진행(받는 중만)
const status = computed(() => {
  const { row } = props
  if (row.state === 'downloading') {
    if (row.phase === 'packages') return { tone: 'run', word: '패키지 설치 중', progress: null } as const
    const fraction = Math.min(row.done_bytes / row.total_bytes, 1)
    return { tone: 'run', word: `받는 중 ${Math.floor(fraction * 100)}%`, progress: fraction } as const
  }
  if (row.state === 'ready') return { tone: 'off', word: '받음', progress: null } as const
  if (row.state === 'starting') return { tone: 'run', word: '띄우는 중', progress: null } as const
  if (row.state === 'loading') return { tone: 'run', word: '불러오는 중', progress: null } as const
  if (row.state === 'ok') return { tone: 'good', word: '로드됨', progress: null } as const
  if (row.state === 'failed') return { tone: 'bad', word: '실패', progress: null } as const
  if (row.state === 'stopped') return { tone: 'bad', word: '멈춤', progress: null } as const
  if (row.state === 'no_supervisor') return { tone: 'bad', word: '관리 프로세스 없음', progress: null } as const
  return { tone: 'off', word: row.needs_packages ? '패키지 없음' : '받지 않음', progress: null } as const
})

// 확인 창의 [지우기]: 지우고 알린 뒤 목록을 다시 읽는다. 실패하면 창이 까닭을 보인다(예: 409 로드됨).
async function remove(): Promise<void> {
  const freed = (await deleteBuiltin(props.row.key)).freed_bytes
  pushToast({ tone: 'done', title: `비움 ${fileSize(freed)}`, detail: props.row.name, actions: [] })
  emit('changed')
}

async function run(action: () => Promise<unknown>): Promise<void> {
  if (isBusy.value) return
  isBusy.value = true
  failure.value = null
  try {
    await action()
    emit('changed')
  } catch (error) {
    failure.value = errorMessage(error)
  } finally {
    isBusy.value = false
  }
}
</script>

<template>
  <li :data-embedded="row.key" :data-state="row.state">
    <div :class="ROW_GRID">
      <StarButton :on="isDefault" :disabled="!isLoaded || isDefault" @pick="emit('star')" />
      <span class="flex min-w-0 items-center gap-2">
        <b class="truncate font-semibold">{{ row.name }}</b>
        <span
          v-if="row.license_tag"
          class="inline-flex h-5 shrink-0 items-center rounded-md px-1.5 text-meta font-semibold whitespace-nowrap text-muted-foreground shadow-[inset_0_0_0_1px_var(--border-strong)]"
          :title="row.license_note"
        >
          {{ row.license_tag }}
        </span>
      </span>
      <span class="text-muted-foreground tabular-nums @max-[46rem]:hidden">{{ fileSize(row.total_bytes) }}</span>
      <StatusWord :tone="status.tone" :word="status.word" :progress="status.progress" />
      <span class="min-w-0">
        <span v-if="failure" class="block truncate text-meta text-danger-ink" :title="failure">{{ failure }}</span>
        <NativeSelect v-else-if="row.state === 'ready'" v-model="device" aria-label="로드할 곳" data-field="device">
          <option v-for="item in deviceList" :key="item.key" :value="item.key">{{ item.label }}</option>
        </NativeSelect>
        <span v-else-if="row.detail" class="block truncate text-meta text-muted-foreground" :title="row.detail">
          {{ row.detail }}
        </span>
        <span v-else-if="isLoaded" class="block truncate text-muted-foreground">{{ deviceLabel }}</span>
      </span>
      <span class="flex items-center justify-end gap-1">
        <Button
          v-if="hasFiles"
          type="button"
          variant="quiet"
          size="icon-sm"
          class="size-6 text-muted-foreground hover:text-danger-ink"
          :disabled="isBusy"
          aria-label="지우기"
          title="지우기"
          data-action="delete"
          @click="deleteOpen = true"
        >
          <Trash2 />
        </Button>
        <Button
          v-if="row.state === 'none'"
          type="button"
          variant="outline"
          size="xs"
          :disabled="isBusy"
          data-action="download"
          @click="run(() => downloadEmbeddedModel(row.key))"
        >
          <ArrowDownToLine />받기
        </Button>
        <Button
          v-else-if="row.state === 'downloading'"
          type="button"
          variant="quiet"
          size="xs"
          :disabled="isBusy"
          data-action="stop"
          @click="run(() => stopEmbeddedDownload(row.key))"
        >
          <CircleStop />멈추기
        </Button>
        <Button
          v-else-if="row.state === 'ready'"
          type="button"
          size="xs"
          :disabled="isBusy"
          data-action="load"
          @click="run(() => loadEmbeddedModel(row.key, device))"
        >
          <Upload />로드
        </Button>
        <Button
          v-else
          type="button"
          variant="quiet"
          size="xs"
          :disabled="isBusy"
          data-action="unload"
          @click="run(() => unloadEmbeddedModel(row.key))"
        >
          <Download />언로드
        </Button>
      </span>
    </div>
    <ModelDeleteDialog v-model:open="deleteOpen" title="시스템 모델 파일 지우기" :rows="deleteRows" :remove="remove" />
  </li>
</template>
