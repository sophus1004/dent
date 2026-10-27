<!--
  리더보드 위 결론: 1위 · 권함.
    1위   주 지표(분류는 F1)가 가장 큰 판(같으면 빠른 판)
    권함  1위와 우연과 가를 수 없는 판(1위 포함) 가운데 다시 만드는 시간이 가장 짧은 판(이어 학습은 부모 판까지 더한 시간).
          가를 수 있는지는 모듈이 평가셋 항목마다 견줘 정한다(DentModule.versions.agreement). 견주기가 없는 모듈은 1위만.
-->
<script setup lang="ts">
import { BadgeCheck, Trophy } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { boardColumns, type DataGroup, defaultSort, recommendOf, shortBase, topOf, totalSeconds, valueOf } from '@/system/models/board'
import { scoreText, secondsText } from '@/system/models/words'
import type { ModuleVersionTools } from '@/system/module'
import type { GraphVersionRead } from '@/system/types'

const props = defineProps<{
  group: DataGroup
  byId: Map<number, GraphVersionRead>
  datasetId: number
  tools: ModuleVersionTools | null
}>()

const emit = defineEmits<{
  pick: [id: number]
}>()

// 1위와 견줘 우연과 가를 수 없는 판 번호. 아직 모르면 null
const sameNumbers = ref<Set<number> | null>(null)
const error = ref<string | null>(null)
let controller: AbortController | null = null

const column = computed(() => defaultSort(boardColumns(props.group.versions)).column)
const top = computed(() => topOf(props.group, props.byId))
const recommended = computed(() => (top.value && sameNumbers.value ? recommendOf(top.value, sameNumbers.value, props.group, props.byId) : null))
const used = computed(() => props.group.versions.find((version) => version.is_used) ?? null)

function nameOf(version: GraphVersionRead): string {
  return `${shortBase(version.base_model)} #${version.number}`
}

function valueText(version: GraphVersionRead): string {
  return `${column.value} ${scoreText(valueOf(version, column.value))}`
}

async function load(): Promise<void> {
  controller?.abort()
  sameNumbers.value = null
  error.value = null
  const base = top.value
  if (!props.tools || !base) return
  controller = new AbortController()
  const others = props.group.versions.filter((version) => version.status === 'done' && version.id !== base.id).map((version) => version.number)
  try {
    const rows = others.length ? await props.tools.agreement(props.datasetId, base.number, others, controller.signal) : []
    sameNumbers.value = new Set(rows.filter((row) => row.same).map((row) => row.number))
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

watch(() => [props.group.key, props.group.versions.length, top.value?.id], load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <section v-if="top" class="card grid overflow-hidden" :class="tools ? 'grid-cols-2' : 'grid-cols-1'" data-board-summary>
    <button type="button" class="grid content-start gap-0.5 px-4 py-3 text-left hover:bg-muted/50" data-summary="top" @click="emit('pick', top.id)">
      <span class="flex items-center gap-1.5 text-meta text-muted-foreground"><Trophy class="size-3.5" />1위</span>
      <b class="text-body font-semibold tabular-nums">{{ nameOf(top) }} · {{ valueText(top) }}</b>
      <span class="text-meta text-muted-foreground">
        {{ [top.is_used ? '쓰는 중' : used ? `쓰는 판 #${used.number}` : '쓰는 판 없음', `평가 ${fmt(top.eval_count)}`].join(' · ') }}
      </span>
    </button>
    <button
      v-if="tools"
      type="button"
      class="grid content-start gap-0.5 border-l px-4 py-3 text-left hover:bg-muted/50 disabled:hover:bg-transparent"
      :disabled="!recommended"
      data-summary="recommended"
      @click="recommended && emit('pick', recommended.id)"
    >
      <span class="flex items-center gap-1.5 text-meta text-muted-foreground"><BadgeCheck class="size-3.5" />권함</span>
      <template v-if="recommended && sameNumbers">
        <b class="text-body font-semibold tabular-nums">{{ nameOf(recommended) }} · {{ valueText(recommended) }}</b>
        <span class="text-meta text-muted-foreground">
          {{ [`1위와 비슷함 ${fmt(sameNumbers.size)}`, `가장 빠름 ${secondsText(totalSeconds(recommended, byId)) || '—'}`].join(' · ') }}
        </span>
      </template>
      <span v-else-if="error" class="text-meta text-danger-ink">{{ error }}</span>
      <span v-else class="text-meta text-muted-foreground">1위와 견주는 중</span>
    </button>
  </section>
</template>
