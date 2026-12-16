<!--
  평가 표에 데이터셋 밖 열 더하기 창(검색만): 같은 모듈의 다른 데이터셋과 그 분할들.
    줄   데이터셋 이름 · 문서 n / 분할마다 [이름 · 질의 n] 버튼(더한 것은 '더함', 누르면 뺌)
  밖 열은 그 데이터셋의 질의 · 판정 × 그 데이터셋의 코퍼스로 잰다(이 데이터셋에 같은 글이 있는 질의는 뺀다).
  더하고 빼는 일은 api.addColumn · removeColumn, 바뀐 표는 changed로 넘긴다.
-->
<script setup lang="ts">
import { Check, Database, LoaderCircle, Plus } from '@lucide/vue'
import { ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import type { ModelEvalApi, ModelEvalBoardRead, ModelEvalDatasetOptionRead } from '@/system/types'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  api: ModelEvalApi
  datasetId: number
  itemName: string
}>()

const emit = defineEmits<{
  changed: [board: ModelEvalBoardRead]
}>()

const open = defineModel<boolean>('open', { required: true })

const options = ref<ModelEvalDatasetOptionRead[] | null>(null)
const error = ref<string | null>(null)
const busy = ref<string | null>(null)

async function load(): Promise<void> {
  options.value = null
  error.value = null
  try {
    options.value = await props.api.options(props.datasetId)
  } catch (failure) {
    error.value = errorMessage(failure)
  }
}

async function toggle(target: string, added: boolean): Promise<void> {
  busy.value = target
  error.value = null
  try {
    const board = added
      ? await props.api.removeColumn(props.datasetId, target)
      : await props.api.addColumn(props.datasetId, target)
    emit('changed', board)
    for (const option of options.value ?? []) {
      for (const split of option.splits) if (split.target === target) split.added = !added
    }
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = null
  }
}

watch(open, (value) => {
  if (value) void load()
})
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent
      class="w-[min(520px,calc(100vw-32px))] max-w-none gap-0 overflow-hidden bg-card p-0 shadow-(--shadow-pop) sm:max-w-none"
      data-dialog="model-eval-columns"
    >
      <DialogHeader class="flex-row items-center gap-2 border-b px-5 py-3.5 pr-12 text-left">
        <Database class="size-4 text-muted-foreground" />
        <DialogTitle class="text-title font-semibold">다른 데이터셋</DialogTitle>
        <span class="min-w-0 truncate text-meta text-muted-foreground"
          >그 데이터셋 {{ itemName }} · 판정 × 그 코퍼스</span
        >
        <DialogDescription class="sr-only">평가 표에 다른 데이터셋의 분할을 열로 더한다</DialogDescription>
      </DialogHeader>
      <div class="max-h-[60vh] overflow-y-auto">
        <div v-if="error" class="px-5 py-3 text-ui text-danger-ink">{{ error }}</div>
        <div v-if="!options" class="space-y-2 px-5 py-4">
          <Skeleton class="h-10 w-full" /><Skeleton class="h-10 w-full" />
        </div>
        <div v-else-if="!options.length" class="px-5 py-6 text-center text-ui text-muted-foreground">
          다른 데이터셋 없음
        </div>
        <div
          v-for="option in options ?? []"
          :key="option.dataset_id"
          class="grid gap-2 border-b px-5 py-3 last:border-b-0"
          :data-option="option.dataset_id"
        >
          <span class="flex items-baseline gap-2 text-ui">
            <b class="min-w-0 truncate font-semibold">{{ option.name }}</b>
            <span class="text-meta text-muted-foreground tabular-nums">문서 {{ fmt(option.documents) }}</span>
          </span>
          <span v-if="!option.splits.length" class="text-meta text-muted-foreground">분할 없음</span>
          <span v-else class="flex flex-wrap gap-1.5">
            <button
              v-for="split in option.splits"
              :key="split.target"
              type="button"
              class="inline-flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-ui transition-colors disabled:opacity-45"
              :class="split.added ? 'border-primary bg-accent text-accent-foreground' : 'hover:bg-muted/60'"
              :disabled="busy !== null || (!split.added && split.items === 0)"
              :aria-pressed="split.added"
              :data-target="split.target"
              @click="toggle(split.target, split.added)"
            >
              <LoaderCircle v-if="busy === split.target" class="size-3.5 animate-spin" />
              <Check v-else-if="split.added" class="size-3.5" />
              <Plus v-else class="size-3.5" />
              <span class="font-[550]">{{ split.name }}</span>
              <span class="text-meta tabular-nums opacity-80">{{ itemName }} {{ fmt(split.items) }}</span>
            </button>
          </span>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
