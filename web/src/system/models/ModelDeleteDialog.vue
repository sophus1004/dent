<!--
  모델 지우기 확인 창: 체크포인트 · 버전 기록 · 시스템 모델 파일 · 베이스 모델 · 토크나이저를 지우기 전에 한 번 묻는다.
    머리   제목 · '되돌릴 수 없음'
    몸     이름: 값 줄(지움 · 함께 지움 · 그대로 …) / 한 번 더 묻기(가장 좋은 버전: 고르면 [지우기]가 켜짐) / 실패하면 까닭 한 줄
    바닥   [취소] · [지우기]
  지우기는 부모가 넘긴 remove가 한다(API · 알림 · 다시 읽기). 실패하면 창을 닫지 않고 까닭을 보인다(예: 409 학습 중).
-->
<script setup lang="ts">
import { LoaderCircle, Trash2, TriangleAlert } from '@lucide/vue'
import { ref, watch } from 'vue'

import { errorMessage } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'

const props = defineProps<{
  title: string
  rows: { name: string; value: string }[]
  // 한 번 더 묻기: 이 글을 골라야 [지우기]가 켜진다. 없으면 바로 지울 수 있다.
  ack?: string | null
  remove: () => Promise<void>
}>()

const open = defineModel<boolean>('open', { required: true })

// 되돌릴 수 없음 태그 (빨강 글자, 테두리)
const WARNING_TAG_CLASS =
  'inline-flex h-5 shrink-0 items-center rounded-md px-[7px] text-meta font-semibold text-danger-ink shadow-[inset_0_0_0_1px_var(--danger)]'

const acked = ref(false)
const deleting = ref(false)
const error = ref<string | null>(null)

// 열 때마다 고른 것과 까닭을 비운다.
watch(open, (isOpen) => {
  if (!isOpen) return
  acked.value = false
  error.value = null
})

async function confirm(): Promise<void> {
  const needsAck = Boolean(props.ack) && !acked.value
  if (needsAck || deleting.value) return
  deleting.value = true
  error.value = null
  try {
    await props.remove()
    open.value = false
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent
      class="w-[min(420px,calc(100vw-32px))] max-w-none gap-0 overflow-hidden bg-card p-0 shadow-(--shadow-pop) sm:max-w-none"
      data-dialog="model-delete"
    >
      <DialogHeader class="flex-row items-center gap-2 border-b px-5 py-3.5 pr-12 text-left">
        <Trash2 class="size-4 text-danger" />
        <DialogTitle class="text-title font-semibold">{{ title }}</DialogTitle>
        <span :class="WARNING_TAG_CLASS">되돌릴 수 없음</span>
        <DialogDescription class="sr-only">모델 파일이나 기록을 영구히 지운다</DialogDescription>
      </DialogHeader>
      <form class="space-y-4 px-5 py-4" @submit.prevent="confirm">
        <dl class="m-0 grid grid-cols-[84px_minmax(0,1fr)] gap-x-2.5 gap-y-1.5 text-ui">
          <template v-for="row in rows" :key="row.name">
            <dt class="text-muted-foreground">{{ row.name }}</dt>
            <dd class="m-0 break-all">{{ row.value }}</dd>
          </template>
        </dl>
        <label
          v-if="ack"
          class="flex cursor-pointer items-center gap-2 rounded-[10px] border border-warning/50 bg-warning/10 px-3 py-2 text-ui"
          data-delete-ack
        >
          <input v-model="acked" type="checkbox" class="size-[15px] accent-danger" />
          <TriangleAlert class="size-4 shrink-0 text-warning" />
          <b class="font-semibold">{{ ack }}</b>
        </label>
        <div v-if="error" class="flex items-start gap-2 text-ui" role="alert">
          <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
          <span class="font-semibold text-danger-ink">실패</span>
          <span class="text-muted-foreground">{{ error }}</span>
        </div>
        <div class="flex justify-end gap-2 pt-1">
          <Button type="button" variant="outline" @click="open = false">취소</Button>
          <Button
            type="submit"
            class="bg-danger text-white hover:bg-danger/90"
            :disabled="deleting || (Boolean(ack) && !acked)"
            data-action="model-delete-confirm"
          >
            <LoaderCircle v-if="deleting" class="animate-spin" /><Trash2 v-else />지우기
          </Button>
        </div>
      </form>
    </DialogContent>
  </Dialog>
</template>
