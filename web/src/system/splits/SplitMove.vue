<!--
  패널의 분할 줄: 지금 분할 이름 · [옮기기 ▾](다른 분할 목록, 고르면 묶음째 옮긴다).
  문장 패널(분류) · 질의 패널(검색)이 같이 쓴다. 옮기는 일은 부른 쪽이 한다(move).
-->
<script setup lang="ts">
import { ChevronDown, LoaderCircle } from '@lucide/vue'
import { computed } from 'vue'

import type { SplitRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from '@/system/ui/dropdown-menu'

const props = defineProps<{
  splits: SplitRead[]
  splitId: number | null
  splitName: string | null
  disabled?: boolean
  busy?: boolean
}>()

const emit = defineEmits<{
  move: [splitId: number]
}>()

const others = computed(() => props.splits.filter((split) => split.id !== props.splitId))
</script>

<template>
  <span class="flex flex-wrap items-center gap-2">
    <span class="font-mono font-[550]">{{ splitName ?? '분할 없음' }}</span>
    <DropdownMenu>
      <DropdownMenuTrigger as-child>
        <Button variant="outline" size="xs" :disabled="disabled || busy || !others.length" data-action="move-split">
          <LoaderCircle v-if="busy" class="animate-spin" />옮기기<ChevronDown />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" class="min-w-44">
        <DropdownMenuLabel>묶음째 옮기기</DropdownMenuLabel>
        <DropdownMenuItem v-for="split in others" :key="split.id" @select="emit('move', split.id)">
          <span class="font-mono">{{ split.name }}</span>
          <span class="ml-auto text-meta text-muted-foreground tabular-nums">{{ split.count }}</span>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  </span>
</template>
