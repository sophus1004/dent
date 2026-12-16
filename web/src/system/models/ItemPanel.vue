<!--
  문장(항목)으로 보기의 오른쪽 패널: 항목 하나를 버전마다 어떻게 골랐는지.
    위      항목 글 · 정답(학습 때 · 지금) · 버전 N이 고른 답 · 칸
    조치    [<버전들이 모두 고른 다른 답>으로 바꾸기](라벨 의심일 때만: 갈림 · 애매는 버전끼리 의견이 달라 권할 답이 없다) · [데이터에서 열기]
    아래    버전마다(리더보드 차례): #버전 · 베이스 모델 · 고른 답 · 확률
  정답을 바꾸면 데이터가 바뀌므로 다음에 학습한 버전부터 새 데이터 묶음이 된다(지금 버전들의 예측은 그대로).
-->
<script setup lang="ts">
import { ArrowUpRight, FileText, LoaderCircle, PanelRightClose, Tag } from '@lucide/vue'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import { fmt, jo } from '@/system/format'
import { errorMessage } from '@/system/http'
import { shortBase } from '@/system/models/board'
import type { ModuleVersionTools } from '@/system/module'
import { pushToast } from '@/system/toasts'
import type { GraphVersionRead, VersionItemRead, VersionItemsRead } from '@/system/types'
import { Button } from '@/system/ui/button'

const props = defineProps<{
  item: VersionItemRead
  labels: VersionItemsRead['labels']
  // 칸이 된 버전들(리더보드 차례, item.picks와 같은 차례)
  versions: GraphVersionRead[]
  tools: ModuleVersionTools
  datasetId: number
  isEval: boolean
}>()

const emit = defineEmits<{
  close: []
  changed: [label: string]
}>()

const saving = ref(false)

const KIND_NAMES = computed<Record<string, string>>(() => ({
  suspect: props.tools.suspectName ?? '라벨 의심',
  mixed: '애매',
  split: '갈림',
  all_right: '모두 맞음',
}))
// 고치는 단추 글: 모듈이 정함(검색: 정답으로 붙이기), 기본 '<답>으로 바꾸기'
const relabelText = computed(() =>
  suggestion.value === null ? '' : (props.tools.relabelText?.(suggestion.value) ?? `${jo(suggestion.value, '으로', '로')} 바꾸기`),
)

const kindName = computed(() => (props.item.kind === 'split' && props.item.shaky ? '흔들림' : KIND_NAMES.value[props.item.kind] ?? props.item.kind))
const current = computed(() => props.item.current_label)
// 버전들이 고른 답: 많은 것부터
const tally = computed(() => {
  const counts = new Map<string, number>()
  for (const pick of props.item.picks) if (pick) counts.set(pick, (counts.get(pick) ?? 0) + 1)
  return [...counts].sort((a, b) => b[1] - a[1])
})
// 바꿀 답: 라벨 의심(모든 버전이 같은 다른 답)일 때 그 답. 갈림 · 애매는 버전끼리 달라 권하지 않는다
// (점수가 높은 버전이 맞혔는데 낮은 버전들의 답을 권하게 된다).
const suggestion = computed(() => (props.item.kind === 'suspect' ? (tally.value.find(([name]) => name !== current.value)?.[0] ?? null) : null))
const suggestionId = computed(() => props.labels.find((label) => label.name === suggestion.value)?.id ?? null)
const tallyText = computed(() => {
  const [first] = tally.value
  if (tally.value.length === 1 && first) {
    const probs = props.item.probs
    return { strong: `모두 ${first[0]}`, rest: ` · 확률 ${Math.min(...probs).toFixed(2)} ~ ${Math.max(...probs).toFixed(2)}` }
  }
  return { strong: tally.value.map(([name, count]) => `${name} ${count}`).join(' · '), rest: '' }
})

async function relabel(): Promise<void> {
  const target = suggestion.value
  if (saving.value || suggestionId.value === null || target === null) return
  saving.value = true
  try {
    await props.tools.relabel(props.item.record_id, suggestionId.value)
    pushToast({ tone: 'done', title: `${relabelText.value} · ${current.value ?? '—'} → ${target}`, detail: props.item.text, actions: [] })
    emit('changed', target)
  } catch (failure) {
    pushToast({ tone: 'fail', title: '정답을 바꾸지 못함', detail: errorMessage(failure), actions: [] })
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[380px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    :aria-label="`${tools.itemName} · ${kindName}`"
    data-panel="item"
  >
    <div class="flex shrink-0 items-center gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"><FileText class="size-4" /></span>
      <span class="grid min-w-0 flex-1">
        <b class="truncate text-body font-semibold">{{ tools.itemName }} · {{ kindName }}</b>
        <span class="truncate text-meta text-muted-foreground">{{ isEval ? '평가셋' : '학습 쪽' }} · 버전 {{ fmt(versions.length) }}</span>
      </span>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><PanelRightClose /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <div class="px-4 pt-3 text-body" data-item-text>{{ item.text }}</div>
      <dl class="m-0 grid grid-cols-[64px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-item-facts>
        <dt class="text-muted-foreground">정답</dt>
        <dd class="m-0">
          <b class="font-semibold">{{ current ?? '—' }}</b>
          <span v-if="current !== item.label" class="text-muted-foreground"> · 학습 때 {{ item.label ?? '—' }}</span>
        </dd>
        <dt class="text-muted-foreground">버전 {{ fmt(versions.length) }}</dt>
        <dd class="m-0"><b class="font-semibold">{{ tallyText.strong }}</b><span class="text-muted-foreground tabular-nums">{{ tallyText.rest }}</span></dd>
        <dt class="text-muted-foreground">칸</dt>
        <dd class="m-0">
          <span
            class="inline-flex h-[18px] items-center rounded-[5px] px-1.5 text-[11px] font-semibold"
            :class="item.kind === 'suspect' ? 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_55%,transparent)]' : 'bg-muted text-muted-foreground'"
          >{{ kindName }}</span>
        </dd>
        <template v-if="isEval && suggestion">
          <dt class="text-muted-foreground">바꾸면</dt>
          <dd class="m-0 text-muted-foreground">평가셋 바뀜 · 다음 버전부터 새 데이터 묶음</dd>
        </template>
      </dl>

      <div class="grid gap-1.5 px-4 pb-3">
        <Button
          v-if="suggestion"
          variant="default"
          size="sm"
          :disabled="saving || suggestionId === null"
          data-action="item-relabel"
          @click="relabel"
        >
          <LoaderCircle v-if="saving" class="animate-spin" /><Tag v-else />{{ relabelText }}
        </Button>
        <Button variant="outline" size="sm" as-child>
          <RouterLink :to="tools.itemPath(datasetId, item.record_id)" data-action="item-open"><ArrowUpRight />데이터에서 열기</RouterLink>
        </Button>
      </div>

      <section class="mx-4 mb-3 overflow-hidden rounded-[10px] border" data-item-versions>
        <div class="flex min-h-9 items-center border-b px-3 text-meta font-semibold text-muted-foreground">버전마다 · 리더보드 차례</div>
        <div v-for="(version, index) in versions" :key="version.id" class="flex items-center gap-2 border-b px-3 py-1.5 text-ui last:border-b-0">
          <span class="w-5 shrink-0 text-right text-meta tabular-nums text-muted-foreground">{{ index + 1 }}</span>
          <b class="w-9 shrink-0 font-semibold tabular-nums">#{{ version.number }}</b>
          <span class="truncate text-meta text-muted-foreground">{{ shortBase(version.base_model) }}</span>
          <span
            class="ml-auto inline-flex h-[18px] shrink-0 items-center rounded-[5px] px-1.5 text-[11px] font-semibold"
            :class="item.picks[index] === item.label ? 'bg-muted text-muted-foreground' : 'text-warning-ink shadow-[inset_0_0_0_1px_color-mix(in_oklab,var(--warning)_55%,transparent)]'"
          >{{ item.picks[index] ?? '—' }}</span>
          <span class="w-9 text-right text-meta tabular-nums text-muted-foreground">{{ item.probs[index]?.toFixed(2) ?? '—' }}</span>
        </div>
      </section>
    </div>
  </aside>
</template>
