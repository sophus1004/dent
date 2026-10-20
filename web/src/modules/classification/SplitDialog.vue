<!--
  분할 창: 데이터셋 머리의 [⋯] → [분할]로 연다. 학습 · 평가 분할을 데이터 쪽에서 본다 · 맞춘다 · 다시 나눈다.
    몸     학습 n · 평가 n(실제 몫) · 몫 설정 / 누수 n묶음 · n문장 → [누수 보기](데이터 탭) · [누수 맞추기]
           다시 나누기: 몫(10 · 15 · 20%) → [다시 나누기] → 확인 한 줄('옮긴 것 · 원본 분할 덮음') → [다시 나누기]
    바닥   [닫기]
  GET …/split · POST …/split/fix-leaks · POST …/split/resplit. 바꾸면 changed를 알려 부모가 머리 · 진단을 다시 읽는다.
  같은 묶음(같은 글 · 근접 중복)은 한쪽에 두고, 새로 만든 문장은 늘 학습이다(서버 규칙).
-->
<script setup lang="ts">
import { LoaderCircle, Split, TriangleAlert } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

import { fixSplitLeaks, getSplit, resplit } from '@/modules/classification/api'
import { dataRoute } from '@/modules/classification/diagnosis/checks'
import type { DatasetRead, SplitRead } from '@/modules/classification/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const emit = defineEmits<{
  changed: []
}>()

const open = defineModel<boolean>('open', { required: true })

const split = ref<SplitRead | null>(null)
const share = ref<number>(15)
const confirming = ref(false)
const busy = ref<'load' | 'fix' | 'resplit' | null>(null)
const error = ref<string | null>(null)

const total = computed(() => (split.value ? split.value.train + split.value.eval : 0))
const actualShare = computed(() => (total.value ? Math.round(((split.value?.eval ?? 0) * 100) / total.value) : 0))
const shareOptions = computed<SegmentedOption<number>[]>(() =>
  (split.value?.share_choices ?? [10, 15, 20]).map((value) => ({ value, label: `${value}%` })),
)

watch(open, (isOpen) => {
  if (!isOpen) return
  confirming.value = false
  error.value = null
  void load()
})

async function load(): Promise<void> {
  busy.value = 'load'
  try {
    split.value = await getSplit(props.dataset.id)
    share.value = split.value.share
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = null
  }
}

async function act(kind: 'fix' | 'resplit', action: () => Promise<SplitRead>): Promise<void> {
  if (busy.value) return
  busy.value = kind
  error.value = null
  try {
    split.value = await action()
    confirming.value = false
    emit('changed')
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent
      class="w-[min(480px,calc(100vw-32px))] max-w-none gap-0 overflow-hidden bg-card p-0 shadow-(--shadow-pop) sm:max-w-none"
      data-dialog="split"
    >
      <DialogHeader class="flex-row items-center gap-2 border-b px-5 py-3.5 pr-12 text-left">
        <Split class="size-4 text-muted-foreground" />
        <DialogTitle class="text-title font-semibold">분할</DialogTitle>
        <span class="text-meta text-muted-foreground">학습 · 평가 · 같은 묶음은 한쪽</span>
        <DialogDescription class="sr-only">학습 · 평가 분할을 보고, 누수를 맞추고, 몫을 바꿔 다시 나눈다</DialogDescription>
      </DialogHeader>

      <div class="space-y-4 px-5 py-4">
        <div v-if="!split" class="flex h-20 items-center justify-center text-muted-foreground">
          <LoaderCircle class="size-5 animate-spin" />
        </div>
        <template v-else>
          <dl class="grid grid-cols-[84px_minmax(0,1fr)] gap-x-2.5 gap-y-1.5 text-ui" data-split-counts>
            <dt class="text-muted-foreground">학습</dt>
            <dd><b class="font-semibold">{{ fmt(split.train) }}</b></dd>
            <dt class="text-muted-foreground">평가</dt>
            <dd>
              <b class="font-semibold">{{ fmt(split.eval) }}</b>
              <span class="text-muted-foreground"> · {{ actualShare }}% · 몫 설정 {{ split.share }}%</span>
            </dd>
            <dt class="text-muted-foreground">누수</dt>
            <dd class="flex flex-wrap items-center gap-2" data-split-leaks>
              <template v-if="split.leak_groups">
                <span class="font-semibold text-warning-ink">{{ fmt(split.leak_groups) }}묶음 · {{ fmt(split.leak_records) }}문장</span>
                <Button variant="outline" size="xs" as-child>
                  <RouterLink :to="dataRoute(dataset.id, { problem: 'split_leak' })" @click="open = false">누수 보기</RouterLink>
                </Button>
                <Button size="xs" :disabled="busy !== null" data-action="fix-split-leaks" @click="act('fix', () => fixSplitLeaks(dataset.id))">
                  <LoaderCircle v-if="busy === 'fix'" class="animate-spin" />누수 맞추기
                </Button>
              </template>
              <span v-else class="text-success-ink">없음</span>
            </dd>
          </dl>

          <section class="rounded-[10px] border px-3 py-2.5" data-split-resplit>
            <div class="flex flex-wrap items-center gap-2">
              <span class="text-ui font-[550]">다시 나누기</span>
              <Segmented v-model="share" :options="shareOptions" label="평가셋 몫" />
              <Button
                v-if="!confirming"
                variant="outline"
                size="sm"
                class="ml-auto"
                :disabled="busy !== null"
                data-action="resplit"
                @click="confirming = true"
              >
                다시 나누기
              </Button>
            </div>
            <div v-if="confirming" class="mt-2 flex flex-wrap items-center gap-2 text-ui" data-resplit-confirm>
              <TriangleAlert class="size-4 text-warning" />
              <span class="text-muted-foreground">옮긴 것 · 원본 분할 덮음 · 평가셋 {{ share }}%</span>
              <span class="ml-auto flex gap-1.5">
                <Button variant="quiet" size="sm" @click="confirming = false">취소</Button>
                <Button size="sm" :disabled="busy !== null" data-action="resplit-confirm" @click="act('resplit', () => resplit(dataset.id, share))">
                  <LoaderCircle v-if="busy === 'resplit'" class="animate-spin" />다시 나누기
                </Button>
              </span>
            </div>
          </section>
        </template>

        <div v-if="error" class="flex items-start gap-2 text-ui" role="alert">
          <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
          <span class="font-semibold text-danger-ink">실패</span>
          <span class="text-muted-foreground">{{ error }}</span>
        </div>

        <div class="flex justify-end pt-1">
          <Button type="button" variant="outline" @click="open = false">닫기</Button>
        </div>
      </div>
    </DialogContent>
  </Dialog>
</template>
