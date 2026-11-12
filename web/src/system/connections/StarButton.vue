<!--
  설정 › 시스템 모델 줄의 ★: 그 역할의 기본. ☆를 누르면 기본이 된다.
  로드하지 않은 내장 모델 · 연결하지 않은 추천 모델은 기본으로 고를 수 없어 막는다(아직 기본이 없으면 첫 줄에 ★만 보인다).
-->
<script setup lang="ts">
import { Star } from '@lucide/vue'

defineProps<{
  // 기본인지
  on: boolean
  // 고를 수 없는지
  disabled?: boolean
}>()

const emit = defineEmits<{ pick: [] }>()
</script>

<template>
  <button
    type="button"
    class="grid size-7 place-items-center rounded-md transition-colors disabled:cursor-default"
    :class="on ? 'text-primary' : 'text-subtle-foreground enabled:hover:bg-muted enabled:hover:text-foreground'"
    :aria-label="on ? '기본' : '기본으로'"
    :aria-pressed="on"
    :title="on ? '기본' : '기본으로'"
    :disabled="disabled"
    data-action="star"
    @click.stop="emit('pick')"
  >
    <Star class="size-4" :class="{ 'fill-primary': on }" />
  </button>
</template>
