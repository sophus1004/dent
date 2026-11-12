<!--
  설정 › 화면: 테마(시스템 · 밝게 · 어둡게). 고른 것은 이 브라우저에 기억한다(사이드바 아래의 테마 버튼과 같은 값).
-->
<script setup lang="ts">
import { computed } from 'vue'

import { setTheme, theme, THEME_NAMES, THEMES, type Theme } from '@/system/theme'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

const options: SegmentedOption<Theme>[] = THEMES.map((value) => ({ value, label: THEME_NAMES[value] }))

const picked = computed({
  get: () => theme.value,
  set: (value: Theme) => setTheme(value),
})
</script>

<template>
  <section class="card" aria-label="화면" data-section="display">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3.5 text-ui">
      <span class="w-[76px] shrink-0 font-medium">테마</span>
      <Segmented v-model="picked" :options="options" label="테마" data-field="theme" />
      <span class="text-meta text-muted-foreground">이 브라우저</span>
    </div>
  </section>
</template>
