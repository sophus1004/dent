<!-- 데이터셋 제목과 목록에서 같은 즐겨찾기를 관리한다. -->
<script setup lang="ts">
import { Star } from '@lucide/vue'
import { computed } from 'vue'
import { pinned, togglePin } from '@/system/workspace'
const props = defineProps<{ path: string; name: string }>()
const saved = computed(() => pinned.value.includes(props.path))
</script>
<template>
  <button
    type="button"
    :aria-label="name + ' 즐겨찾기'"
    :aria-pressed="saved"
    :title="saved ? '즐겨찾기 해제' : '즐겨찾기 추가'"
    class="grid size-8 shrink-0 place-items-center rounded-lg text-subtle-foreground hover:bg-muted hover:text-foreground"
    @click="togglePin(path)"
  >
    <Star class="size-[17px]" :class="{ 'fill-amber-400 text-amber-500': saved }" />
  </button>
</template>
