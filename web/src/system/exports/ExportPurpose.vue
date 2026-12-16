<!-- 하나의 목적을 고르면 그 목적의 파일 조합을 적용한다. 직접 고르기는 임의의 조합을 유지한다. -->
<script setup lang="ts" generic="T extends string">
import { computed, ref, watch } from 'vue'
import { ChevronDown } from '@lucide/vue'
const props = defineProps<{ presets: { name: string; formats: T[] }[] }>()
const formats = defineModel<T[]>({ required: true })
const matching = computed(() =>
  props.presets.find(
    (p) => p.formats.length === formats.value.length && p.formats.every((f) => formats.value.includes(f)),
  ),
)
const custom = ref(!matching.value)
watch(matching, (value) => {
  if (!value) custom.value = true
})
function choose(keys: T[]) {
  formats.value = [...keys]
  custom.value = false
}
</script>
<template>
  <section class="space-y-3 border-b bg-linear-to-r from-accent/65 to-card p-5">
    <h3 class="text-[17px] font-bold">어디에 사용할까요?</h3>
    <div class="flex flex-wrap gap-2" role="group" aria-label="내보낼 목적">
      <button
        type="button"
        v-for="preset in presets"
        :key="preset.name"
        class="rounded-lg border bg-card px-3.5 py-2 text-body font-semibold hover:border-primary aria-pressed:border-primary aria-pressed:bg-accent aria-pressed:text-accent-foreground"
        :aria-pressed="!custom && matching === preset"
        @click="choose(preset.formats)"
      >
        {{ preset.name }}
      </button>
      <button
        type="button"
        class="inline-flex items-center gap-1 rounded-lg border bg-card px-3.5 py-2 text-body font-semibold hover:border-primary aria-pressed:border-primary aria-pressed:bg-accent aria-pressed:text-accent-foreground"
        :aria-pressed="custom"
        :aria-expanded="custom"
        @click="custom = true"
      >
        파일 형식 직접 선택<ChevronDown class="size-4" />
      </button>
    </div>
    <p class="text-ui text-muted-foreground">
      {{
        custom
          ? '필요한 형식을 여러 개 선택할 수 있습니다.'
          : '목적에 맞는 파일을 선택했습니다. 여러 형식이 필요하면 직접 선택하세요.'
      }}
    </p>
  </section>
  <div v-show="custom"><slot /></div>
</template>
