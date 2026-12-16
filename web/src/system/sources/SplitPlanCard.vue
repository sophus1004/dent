<!--
  가져오기 · 데이터 추가의 '분할' 카드: 넣는 줄을 어느 분할에 둘지 고른다(가져오기 입력의 split_plan).
    원본 분할 그대로   원본 값(분할 칸 값 · 허깅페이스 분할)마다 넣을 분할(있는 분할 · 새 분할 = 값 이름)
    기존 분할 하나로   데이터 추가일 때 · 고른 분할에 모두
    새 분할           이름
    지금 규칙으로 나눔  묶음 열쇠의 해시 비율로 train · test(test 15%) · 같은 글은 한 분할
    같은 묶음 따름     데이터 추가일 때 · 이미 있는 항목과 같은 묶음이면 그 분할로(누수 막음)
  원본 값이 없으면(분할 칸 없음 · 파일) 원본 분할 줄을 숨기고 규칙이 기본이다.
  분할은 나눔일 뿐이다: 어느 분할로 학습 · 평가할지는 학습 준비 카드에서 고른다.
-->
<script setup lang="ts">
import { computed, watch } from 'vue'

import { fmt } from '@/system/format'
import type { SplitPlanCreate, SplitRead } from '@/system/types'
import { Input } from '@/system/ui/input'
import { NativeSelect } from '@/system/ui/native-select'

const props = defineProps<{
  // 원본 분할 값과 줄 수(모르면 null)
  values: { value: string; count: number | null }[]
  // 데이터 추가면 데이터셋의 분할들, 새 데이터셋이면 빈 목록
  existing: SplitRead[]
  // 원본 줄 수의 뜻 (예: '앞 50줄에서')
  countHint?: string
  disabled?: boolean
}>()

const plan = defineModel<SplitPlanCreate>('plan', { required: true })

const isAdding = computed(() => props.existing.length > 0)
const byName = computed(() => new Map(props.existing.map((split) => [split.name, split])))

// 원본 값이 바뀌면 값마다 넣을 분할을 값 이름으로 채운다(있는 분할과 이름이 같으면 그 분할).
// 값이 새로 생기면 '원본 분할 그대로'가 기본이고, 값이 없어지면 규칙으로 돌아간다. 값이 같으면(3단계에 갔다 옴) 고른 것을 그대로 둔다.
watch(
  () => props.values.map((item) => item.value).join('\u0000'),
  (key) => {
    const isSame = plan.value.values.map((item) => item.value).join('\u0000') === key
    if (isSame && plan.value.values.length === props.values.length && key) return
    const mode = props.values.length ? 'source' : plan.value.mode === 'source' ? 'rule' : plan.value.mode
    plan.value = {
      ...plan.value,
      mode,
      values: props.values.map((item) => ({ value: item.value, name: item.value })),
    }
  },
  { immediate: true },
)

function setMode(mode: SplitPlanCreate['mode']): void {
  const next: SplitPlanCreate = { ...plan.value, mode }
  if (mode === 'existing' && !next.split_id) next.split_id = props.existing[0]?.id ?? null
  if (mode === 'new') next.name = next.name || '새 분할'
  plan.value = next
}

function setValue(index: number, name: string): void {
  const values = plan.value.values.map((item, at) => (at === index ? { ...item, name } : item))
  plan.value = { ...plan.value, values }
}

const radio = 'flex items-start gap-3 border-t px-4 py-3 first:border-t-0'
const dot = 'mt-0.5 size-3.5 shrink-0 rounded-full shadow-[inset_0_0_0_1.5px_var(--border-strong)]'
const dotOn = 'shadow-[inset_0_0_0_4px_var(--primary)]'
</script>

<template>
  <section class="card overflow-clip" aria-label="분할" data-split-plan>
    <div class="flex min-h-11 items-center gap-3 border-b px-4">
      <b class="text-body font-semibold">분할</b>
      <span class="text-meta text-muted-foreground">넣는 줄을 둘 분할</span>
    </div>

    <div v-if="values.length" :class="radio">
      <button
        type="button"
        :class="[dot, plan.mode === 'source' && dotOn]"
        :disabled="disabled"
        aria-label="원본 분할 그대로"
        @click="setMode('source')"
      />
      <div class="grid min-w-0 flex-1 gap-2">
        <button type="button" class="grid text-left" :disabled="disabled" @click="setMode('source')">
          <b class="text-ui font-semibold">원본 분할 그대로</b>
          <span class="text-meta text-muted-foreground"
            >값마다 분할<template v-if="countHint"> · {{ countHint }}</template></span
          >
        </button>
        <table
          v-if="plan.mode === 'source'"
          class="w-full border-separate border-spacing-0 overflow-hidden rounded-[10px] border text-ui"
          data-split-plan-values
        >
          <thead>
            <tr class="text-meta text-muted-foreground">
              <th class="h-8 border-b px-3 text-left font-semibold">원본 값</th>
              <th class="h-8 border-b px-3 text-right font-semibold">줄</th>
              <th class="h-8 border-b px-3 text-left font-semibold">넣을 분할</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in plan.values" :key="item.value" class="group">
              <td class="h-10 border-b px-3 font-mono group-last:border-b-0">{{ item.value }}</td>
              <td class="h-10 border-b px-3 text-right tabular-nums group-last:border-b-0">
                {{
                  values[index]?.count === null || values[index]?.count === undefined
                    ? '—'
                    : fmt(values[index].count ?? 0)
                }}
              </td>
              <td class="h-10 border-b px-3 group-last:border-b-0">
                <NativeSelect
                  :model-value="item.name"
                  class="w-44"
                  :disabled="disabled"
                  :aria-label="`${item.value} 넣을 분할`"
                  @update:model-value="setValue(index, $event ?? item.value)"
                >
                  <option :value="item.value">{{ byName.has(item.value) ? item.value : `새: ${item.value}` }}</option>
                  <option
                    v-for="split in existing.filter((other) => other.name !== item.value)"
                    :key="split.id"
                    :value="split.name"
                  >
                    {{ split.name }}
                  </option>
                </NativeSelect>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="isAdding" :class="radio">
      <button
        type="button"
        :class="[dot, plan.mode === 'existing' && dotOn]"
        :disabled="disabled"
        aria-label="기존 분할 하나로"
        @click="setMode('existing')"
      />
      <button type="button" class="grid flex-1 text-left" :disabled="disabled" @click="setMode('existing')">
        <b class="text-ui font-semibold">기존 분할 하나로</b>
        <span class="text-meta text-muted-foreground">모두 한 곳</span>
      </button>
      <NativeSelect
        v-if="plan.mode === 'existing'"
        :model-value="plan.split_id ? String(plan.split_id) : null"
        class="w-44"
        :disabled="disabled"
        aria-label="넣을 분할"
        @update:model-value="plan = { ...plan, split_id: $event ? Number($event) : null }"
      >
        <option v-for="split in existing" :key="split.id" :value="String(split.id)">
          {{ split.name }} · {{ fmt(split.count) }}
        </option>
      </NativeSelect>
    </div>

    <div :class="radio">
      <button
        type="button"
        :class="[dot, plan.mode === 'new' && dotOn]"
        :disabled="disabled"
        aria-label="새 분할"
        @click="setMode('new')"
      />
      <button type="button" class="grid flex-1 text-left" :disabled="disabled" @click="setMode('new')">
        <b class="text-ui font-semibold">새 분할</b>
        <span class="text-meta text-muted-foreground">이름</span>
      </button>
      <span v-if="plan.mode === 'new'" class="flex flex-wrap items-center justify-end gap-1">
        <Input
          :model-value="plan.name ?? ''"
          class="h-8 w-36"
          placeholder="이름"
          :disabled="disabled"
          aria-label="새 분할 이름"
          @update:model-value="plan = { ...plan, name: String($event) }"
        />
      </span>
    </div>

    <div :class="radio">
      <button
        type="button"
        :class="[dot, plan.mode === 'rule' && dotOn]"
        :disabled="disabled"
        aria-label="지금 규칙으로 나눔"
        @click="setMode('rule')"
      />
      <button type="button" class="grid flex-1 text-left" :disabled="disabled" @click="setMode('rule')">
        <b class="text-ui font-semibold">지금 규칙으로 나눔</b>
        <span class="text-meta text-muted-foreground">train · test 15% · 같은 글 · 근접 중복은 한 분할</span>
      </button>
    </div>

    <label
      v-if="isAdding"
      class="flex items-center gap-2 border-t px-4 py-2.5 text-meta text-muted-foreground"
      data-split-plan-follow
    >
      <input
        type="checkbox"
        class="size-3.5 accent-(--primary)"
        :checked="plan.follow_groups"
        :disabled="disabled"
        @change="plan = { ...plan, follow_groups: ($event.target as HTMLInputElement).checked }"
      />
      이미 있는 항목과 같은 묶음 → 그 분할로
      <span class="font-semibold text-success-ink">누수 막음</span>
    </label>
  </section>
</template>
