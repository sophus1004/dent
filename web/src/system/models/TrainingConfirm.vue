<!-- 학습 제출 전 실제 모델과 데이터 변경 범위를 보여 준다. 재계산이 시작되면 확인을 다시 받는다. -->
<script setup lang="ts">
import { ref, watch } from 'vue'
import { LoaderCircle, Play } from '@lucide/vue'
import { Button } from '@/system/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'
const props = defineProps<{
  ready: boolean
  busy: boolean
  model: string
  device: string
  data: string
  duration: string
  automaticEdits?: boolean
  leaks: number
}>()
const emit = defineEmits<{ start: [] }>()
const open = ref(false)
watch(
  () => [props.ready, props.model, props.device, props.data, props.duration, props.leaks, props.automaticEdits],
  () => {
    open.value = false
  },
)
function confirm() {
  if (!open.value || props.busy || !props.ready) return
  open.value = false
  emit('start')
}
</script>
<template>
  <Button size="lg" class="ml-auto" :disabled="!ready || busy" data-action="training-start" @click="open = true">
    <LoaderCircle v-if="busy" class="animate-spin" /><Play v-else />{{ busy ? '시작하는 중' : '학습 전 확인' }}
  </Button>
  <Dialog v-model:open="open">
    <DialogContent class="max-h-[90dvh] overflow-auto rounded-2xl bg-card">
      <DialogHeader class="text-left">
        <DialogTitle>학습을 시작할까요?</DialogTitle>
        <DialogDescription
          >이 컴퓨터에서 선택한 장치로 학습합니다. 작업 기록에서 진행 상황을 확인할 수 있습니다.</DialogDescription
        >
      </DialogHeader>
      <dl class="grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-3 rounded-xl bg-muted/60 p-4 text-body">
        <dt>기반 모델</dt>
        <dd class="font-semibold wrap-anywhere">{{ model }}</dd>
        <dt>사용 데이터</dt>
        <dd>{{ data }}</dd>
        <dt>장치</dt>
        <dd>{{ device }}</dd>
        <dt>시간</dt>
        <dd>{{ duration }}</dd>
      </dl>
      <p class="text-body" :class="automaticEdits ? 'text-warning-ink' : 'text-muted-foreground'">
        {{
          automaticEdits
            ? '되풀이 학습 중 틀렸다고 판단한 라벨을 자동 수정하고 다시 학습합니다. 원하지 않으면 계획에서 데이터 고치기를 끄세요.'
            : '한 번 학습하며 원본 데이터를 자동으로 수정하지 않습니다.'
        }}
      </p>
      <p v-if="leaks" class="text-ui text-warning-ink">
        분할 사이에 겹치는 데이터가 있어 평가 점수가 실제보다 높게 나올 수 있습니다.
      </p>
      <div class="flex flex-wrap justify-end gap-2">
        <Button variant="outline" @click="open = false">계획 수정</Button>
        <Button :disabled="busy || !ready" data-action="confirm-training" @click="confirm"
          ><Play />{{ automaticEdits ? '되풀이 학습 시작' : '학습 시작' }}</Button
        >
      </div>
    </DialogContent>
  </Dialog>
</template>
