<!--
  가져오기 단계 표시: ① 파일 고르기 — ② 형식 확인 — ③ 필드 맞추기 — ④ 가져오기.
  지난 단계는 체크, 지금 단계는 보라 동그라미, 남은 단계는 회색이다. 단계 이름은 화면(모듈)이 준다.
-->
<script setup lang="ts">
import { Check } from '@lucide/vue'

defineProps<{
  steps: string[]
  // 지금 단계 (1부터)
  current: number
}>()
</script>

<template>
  <section class="card space-y-3 p-5">
    <ol class="grid grid-cols-2 items-center gap-3 sm:grid-cols-4" aria-label="단계">
      <li v-for="(step, index) in steps" :key="step" class="flex items-center gap-2 text-body">
        <span
          class="grid size-7 shrink-0 place-items-center rounded-full text-meta font-semibold"
          :class="
            index + 1 === current
              ? 'bg-primary text-primary-foreground'
              : index + 1 < current
                ? 'bg-accent text-accent-foreground'
                : 'bg-muted text-subtle-foreground ring-1 ring-border ring-inset'
          "
        >
          <Check v-if="index + 1 < current" class="size-3.5" aria-label="끝남" />
          <template v-else>{{ index + 1 }}</template>
        </span>
        <span
          :class="
            index + 1 === current
              ? 'font-semibold text-foreground'
              : index + 1 < current
                ? 'text-foreground'
                : 'text-subtle-foreground'
          "
          :aria-current="index + 1 === current ? 'step' : undefined"
        >
          {{ step }}
        </span>
      </li>
    </ol>
    <div class="h-1 overflow-hidden rounded-full bg-muted" aria-hidden="true">
      <div
        class="h-full rounded-full bg-primary transition-all"
        :style="{ width: (current / steps.length) * 100 + '%' }"
      />
    </div>
    <p class="text-ui text-muted-foreground" role="status">
      {{
        [
          '파일을 선택하거나 예시로 시작하세요.',
          '표의 첫 줄과 구분 방식이 올바른지 확인하세요.',
          '파일의 열을 데이터 항목에 연결하세요.',
          '가져오기 전에 내용과 건수를 확인하고, 실행한 뒤에는 진행 상황을 확인하세요.',
        ][current - 1]
      }}
    </p>
  </section>
</template>
