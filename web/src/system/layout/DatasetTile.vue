<!-- 작업 공간과 상세 화면에서 유형별 아이콘을 같은 색으로 표시한다. -->
<script setup lang="ts">
import { computed } from 'vue'
import { useModules } from '@/system/module'
const props = defineProps<{ kind: string }>()
const modules = useModules()
const item = computed(() => modules.find((m) => m.id === props.kind)?.workspace)
</script>
<template>
  <span
    v-if="item"
    class="grid size-9 shrink-0 place-items-center rounded-[10px]"
    :class="item.color"
    aria-hidden="true"
    ><component :is="item.icon" class="size-[19px]"
  /></span>
</template>
