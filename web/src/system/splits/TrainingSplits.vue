<!--
  학습 준비 카드의 '분할' 줄 (분류 · 검색이 같이 쓴다): 분할마다 이번 학습의 자리를 고른다.
    한 줄   분할 이름 · 학습에 쓸 수 있는 수 · [학습 | 평가 | 안 씀](검색은 검증도)
    처음 값은 서버 계획의 자리(분할 이름으로 짐작: train → 학습 · validation → 검증(분류는 학습) · test → 평가, 그 밖은 안 씀).
    한 분할은 한 자리라 겹칠 일이 없다.
  고른 자리는 v-model(분할 번호 → 자리, 분할 없는 항목은 0)로 주고받고, 모듈 카드가 '분할 번호:자리'로 계획 · 시작에 보낸다.
-->
<script setup lang="ts">
import { fmt } from '@/system/format'
import type { TrainingRole, TrainingSplitRead } from '@/system/types'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

defineProps<{
  splits: TrainingSplitRead[]
  // 고를 수 있는 자리 (분류: 학습 · 평가 · 안 씀, 검색: 학습 · 검증 · 평가 · 안 씀)
  options: SegmentedOption<TrainingRole>[]
  // 항목 이름 (분류 문장 · 검색 질의)
  itemName: string
  disabled?: boolean
}>()

const roles = defineModel<Record<string, TrainingRole>>({ required: true })

/** 분할 줄의 열쇠: 분할 번호, 분할 없는 항목은 0 (서버의 '분할 번호:자리'와 같다). */
function keyOf(split: TrainingSplitRead): string {
  return String(split.id ?? 0)
}

function setRole(split: TrainingSplitRead, role: TrainingRole): void {
  roles.value = { ...roles.value, [keyOf(split)]: role }
}
</script>

<template>
  <div class="grid gap-1.5" data-training-splits>
    <div
      v-for="split in splits"
      :key="keyOf(split)"
      class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 @max-[30rem]:grid-cols-1"
      :data-split-row="keyOf(split)"
    >
      <span class="flex min-w-0 items-center gap-2">
        <b
          class="truncate font-mono text-ui font-semibold"
          :class="split.id === null && 'font-sans text-muted-foreground'"
          >{{ split.name }}</b
        >
        <span class="shrink-0 text-meta text-muted-foreground tabular-nums">{{ itemName }} {{ fmt(split.count) }}</span>
      </span>
      <Segmented
        :model-value="roles[keyOf(split)] ?? split.role"
        :options="options"
        :label="`${split.name} 자리`"
        :disabled="disabled"
        @update:model-value="setRole(split, $event)"
      />
    </div>
  </div>
</template>
