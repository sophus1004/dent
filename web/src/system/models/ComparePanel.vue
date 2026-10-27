<!--
  리더보드의 두 판 견주기(오른쪽 곁 패널): 같은 데이터로 학습한 판 둘.
    위      판정(우연과 가를 수 없음 · 한쪽이 앞섬, 한쪽 부호 검정 p) · 점수 · 비용(시간 · 메모리 배수)
    네 칸   둘 다 맞음 · 앞 판만 맞힘 · 뒤 판만 맞힘 · 둘 다 틀림(같은 다른 답). 칸을 누르면 그 항목들
    다른 칸 베이스 모델 · 설정 · 시간 · 메모리 가운데 다른 것만
  평가셋 항목마다 견주는 일은 모듈이 한다(DentModule.versions.compare). [쓰는 모델로]는 쓰는 판이 아닌 쪽을 쓰는 모델로 둔다.
-->
<script setup lang="ts">
import { BadgeCheck, GitCompareArrows, LoaderCircle, PanelRightClose } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { useVersion } from '@/system/api'
import { fileSize, fmt, pctText } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { settingParts, shortBase, totalSeconds } from '@/system/models/board'
import { scoreText, secondsText } from '@/system/models/words'
import type { ModuleVersionTools } from '@/system/module'
import { pushToast } from '@/system/toasts'
import type { GraphVersionRead, VersionCompareRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Skeleton } from '@/system/ui/skeleton'

const props = defineProps<{
  a: GraphVersionRead
  b: GraphVersionRead
  byId: Map<number, GraphVersionRead>
  tools: ModuleVersionTools
  busy: boolean
}>()

const emit = defineEmits<{
  close: []
  changed: []
}>()

type Kind = 'a_only' | 'b_only' | 'both_wrong'

const data = ref<VersionCompareRead | null>(null)
const error = ref<string | null>(null)
const kind = ref<Kind>('a_only')
const using = ref(false)
let controller: AbortController | null = null

const items = computed(() => data.value?.items[kind.value] ?? [])
const shownCount = computed(() => (data.value ? data.value[kind.value] : 0))
// 쓰는 모델로 둘 판: 쓰는 판이 아닌 쪽(둘 다 아니면 뒤 판)
const usable = computed(() => (props.b.is_used ? props.a : props.b))

const verdict = computed(() => {
  const result = data.value
  if (!result) return ''
  if (result.same) return '비슷함'
  return `#${result.b_only > result.a_only ? props.b.number : props.a.number} 앞섬`
})

const cost = computed(() => {
  const parts: string[] = []
  const first = totalSeconds(props.a, props.byId)
  const second = totalSeconds(props.b, props.byId)
  if (first && second) parts.push(`시간 ${ratioText(second, first, '빠름', '느림')}`)
  if (props.a.peak_bytes && props.b.peak_bytes) parts.push(`메모리 ${ratioText(props.b.peak_bytes, props.a.peak_bytes, '적음', '많음')}`)
  return parts.length ? `#${props.b.number} · ${parts.join(' · ')}` : '—'
})

// 다른 칸만: 이름 · 앞 판 값 · 뒤 판 값
const differences = computed(() => {
  const rows: { name: string; a: string; b: string }[] = [
    { name: '베이스', a: shortBase(props.a.base_model), b: shortBase(props.b.base_model) },
    ...settingParts(props.a, null).map((part, index) => {
      const other = settingParts(props.b, null)[index]
      const [name, ...value] = part.text.split(' ')
      return { name: name ?? '', a: value.join(' '), b: other ? other.text.split(' ').slice(1).join(' ') : '—' }
    }),
    { name: '시간', a: secondsText(totalSeconds(props.a, props.byId)) || '—', b: secondsText(totalSeconds(props.b, props.byId)) || '—' },
    { name: '메모리', a: props.a.peak_bytes ? fileSize(props.a.peak_bytes) : '—', b: props.b.peak_bytes ? fileSize(props.b.peak_bytes) : '—' },
  ]
  return rows.filter((row) => row.a !== row.b)
})

// 뒤 판이 앞 판의 몇 배인지: '1.5배 빠름' · '2.0배 느림'(낱말은 작을 때 · 클 때)
function ratioText(value: number, base: number, smaller: string, larger: string): string {
  const ratio = value / base
  return ratio < 1 ? `${(1 / ratio).toFixed(1)}배 ${smaller}` : `${ratio.toFixed(1)}배 ${larger}`
}

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  data.value = null
  error.value = null
  try {
    const result = await props.tools.compare(props.a.dataset_id, props.a.number, props.b.number, controller.signal)
    data.value = result
    // 처음엔 엇갈린 칸 가운데 항목이 있는 칸을 연다
    kind.value = result.a_only > 0 ? 'a_only' : result.b_only > 0 ? 'b_only' : 'both_wrong'
  } catch (failure) {
    if (!isAbortError(failure)) error.value = errorMessage(failure)
  }
}

async function use(): Promise<void> {
  if (using.value) return
  using.value = true
  try {
    await useVersion(usable.value.dataset_id, usable.value.number)
    pushToast({ tone: 'done', title: `쓰는 모델 #${usable.value.number}`, detail: usable.value.dataset_name, actions: [] })
    emit('changed')
  } catch (failure) {
    pushToast({ tone: 'fail', title: '쓰는 모델로 두지 못함', detail: errorMessage(failure), actions: [] })
  } finally {
    using.value = false
  }
}

watch(() => [props.a.id, props.b.id], load, { immediate: true })
onBeforeUnmount(() => controller?.abort())
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[380px] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    :aria-label="`#${a.number}와 #${b.number} 견주기`"
    data-panel="compare"
  >
    <div class="flex shrink-0 items-center gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"><GitCompareArrows class="size-4" /></span>
      <span class="grid min-w-0 flex-1">
        <b class="truncate text-body font-semibold">판 #{{ a.number }} ↔ 판 #{{ b.number }}</b>
        <span class="truncate text-meta text-muted-foreground">{{ a.dataset_name }} · 같은 데이터</span>
      </span>
      <Button variant="quiet" size="icon-sm" aria-label="닫기" @click="emit('close')"><PanelRightClose /></Button>
    </div>

    <div class="flex-1 overflow-y-auto pb-16">
      <div v-if="error" class="px-4 py-3 text-ui text-danger-ink">{{ error }}</div>
      <div v-else-if="!data" class="space-y-2 px-4 py-3"><Skeleton class="h-16 w-full" /><Skeleton class="h-32 w-full" /></div>
      <template v-else>
        <dl class="m-0 grid grid-cols-[64px_minmax(0,1fr)] gap-x-3 gap-y-1.5 px-4 py-3 text-ui" data-compare-facts>
          <dt class="text-muted-foreground">판정</dt>
          <dd class="m-0">
            <b class="font-semibold">{{ verdict }}</b>
            <span class="text-muted-foreground tabular-nums"> · p {{ data.p < 0.01 ? '< 0.01' : data.p.toFixed(2) }} · 엇갈림 {{ fmt(data.a_only + data.b_only) }}</span>
          </dd>
          <dt class="text-muted-foreground">점수</dt>
          <dd class="m-0 tabular-nums">{{ scoreText(a.score) }} → {{ scoreText(b.score) }}</dd>
          <dt class="text-muted-foreground">비용</dt>
          <dd class="m-0">{{ cost }}</dd>
        </dl>

        <section class="mx-4 mb-3 overflow-hidden rounded-[10px] border" data-compare-cells>
          <div class="flex min-h-9 items-center border-b px-3 text-meta font-semibold text-muted-foreground">평가셋 {{ fmt(data.eval_count) }} · 네 칸</div>
          <div class="grid grid-cols-2 gap-1.5 p-2.5">
            <div class="grid gap-0.5 rounded-lg border px-3 py-2">
              <span class="text-meta text-muted-foreground">둘 다 맞음</span>
              <b class="text-title font-semibold tabular-nums">{{ fmt(data.both_right) }}</b>
              <span class="text-meta text-muted-foreground">{{ pctText(data.both_right, data.eval_count) }}</span>
            </div>
            <button
              v-for="cell in ([
                { key: 'a_only', label: `#${a.number}만 맞힘`, value: data.a_only, sub: `#${b.number}가 틀림` },
                { key: 'b_only', label: `#${b.number}만 맞힘`, value: data.b_only, sub: `#${a.number}가 틀림` },
                { key: 'both_wrong', label: '둘 다 틀림', value: data.both_wrong, sub: `같은 다른 답 ${fmt(data.same_wrong)}` },
              ] as const)"
              :key="cell.key"
              type="button"
              class="grid gap-0.5 rounded-lg border px-3 py-2 text-left hover:bg-muted/50 disabled:hover:bg-transparent"
              :class="{ 'border-primary bg-accent/60 shadow-[inset_0_0_0_1px_var(--primary)]': kind === cell.key }"
              :disabled="cell.value === 0"
              :data-compare-cell="cell.key"
              @click="kind = cell.key"
            >
              <span class="text-meta text-muted-foreground">{{ cell.label }}</span>
              <b class="text-title font-semibold tabular-nums">{{ fmt(cell.value) }}</b>
              <span class="text-meta text-muted-foreground">{{ cell.sub }}</span>
            </button>
          </div>
        </section>

        <section v-if="shownCount > 0" class="mx-4 mb-3 overflow-hidden rounded-[10px] border" data-compare-items>
          <div class="flex min-h-9 items-center border-b px-3 text-meta font-semibold text-muted-foreground">
            {{ kind === 'a_only' ? `#${a.number}만 맞힘` : kind === 'b_only' ? `#${b.number}만 맞힘` : '둘 다 틀림' }} {{ fmt(shownCount) }}
            <span v-if="items.length < shownCount" class="ml-auto font-normal">앞 {{ fmt(items.length) }}</span>
          </div>
          <div v-for="item in items" :key="item.record_id" class="grid gap-0.5 border-b px-3 py-2 text-ui last:border-b-0">
            <span class="line-clamp-2">{{ item.text }}</span>
            <span class="flex flex-wrap items-center gap-x-1.5 text-meta text-muted-foreground">
              <span>정답 <b class="font-semibold text-foreground">{{ item.label ?? '—' }}</b></span>
              <span>· #{{ a.number }} <b class="font-semibold" :class="item.a_label === item.label ? 'text-foreground' : 'text-warning-ink'">{{ item.a_label ?? '—' }}</b></span>
              <span>· #{{ b.number }} <b class="font-semibold" :class="item.b_label === item.label ? 'text-foreground' : 'text-warning-ink'">{{ item.b_label ?? '—' }}</b></span>
            </span>
          </div>
        </section>

        <section class="mx-4 mb-3 overflow-hidden rounded-[10px] border" data-compare-diff>
          <div class="grid grid-cols-[72px_1fr_1fr] items-center gap-2 border-b bg-[color-mix(in_oklab,var(--muted)_60%,var(--card))] px-3 py-1.5 text-meta font-semibold text-muted-foreground">
            <span>다른 칸</span><span>#{{ a.number }}</span><span>#{{ b.number }}</span>
          </div>
          <div v-for="row in differences" :key="row.name" class="grid grid-cols-[72px_1fr_1fr] items-center gap-2 border-b px-3 py-1.5 text-ui last:border-b-0">
            <span class="text-meta text-muted-foreground">{{ row.name }}</span>
            <span class="truncate font-semibold tabular-nums">{{ row.a }}</span>
            <span class="truncate font-semibold tabular-nums">{{ row.b }}</span>
          </div>
          <div v-if="differences.length === 0" class="px-3 py-2 text-meta text-muted-foreground">다른 칸 없음 · 같은 설정</div>
        </section>

        <div class="px-4">
          <Button variant="outline" size="sm" class="w-full" :disabled="busy || using || usable.is_used" data-action="compare-use" @click="use">
            <LoaderCircle v-if="using" class="animate-spin" /><BadgeCheck v-else />#{{ usable.number }} 쓰는 모델로
          </Button>
        </div>
      </template>
    </div>
  </aside>
</template>
