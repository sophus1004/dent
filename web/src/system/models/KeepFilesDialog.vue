<!--
  남길 체크포인트 수 바꾸기 창: 학습한 뒤에도 데이터셋의 남길 수를 고친다(학습 준비 카드의 '체크포인트'와 같은 값).
    머리   체크포인트 남기기 · 데이터셋 이름
    몸     남길 수 [n]개(지금 k) / 남음 #a · #b(가장 좋음) · 사용 중 보호 · 지움 #c · 크기(되돌릴 수 없음) · 그대로
           학습 중이면 '학습 중 · 끝날 때 지움'
    바닥   [취소] · [저장] 또는 지울 것이 있으면 [저장 · n개 지움](빨강)
  수를 바꿀 때마다 서버에 미리 물어(GET …/keep?count=) 남는 것 · 지우는 것을 보인다(학습이 끝날 때 · 정리 화면과 같은 규칙).
  저장은 PUT …/keep, 끝나면 알리고 saved로 결과를 넘긴 뒤 닫는다(다시 읽기는 부모가). 실패하면 닫지 않고 까닭을 보인다.
-->
<script setup lang="ts">
import { Archive, LoaderCircle, Save, Trash2, TriangleAlert } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { getKeepPlan, updateKeepFiles } from '@/system/api'
import { fileSize, fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { pushToast } from '@/system/toasts'
import type { KeepPlanRead, KeepResultRead, KeepVersionRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'
import { Input } from '@/system/ui/input'

const props = defineProps<{
  datasetId: number
  datasetName: string
}>()

const emit = defineEmits<{
  saved: [result: KeepResultRead]
}>()

const open = defineModel<boolean>('open', { required: true })

// 수를 적는 동안 미리 묻기를 미루는 시간(밀리초): 두 자리 수를 적는 중에 한 자리 수로 묻지 않게
const PREVIEW_DELAY_MS = 200

// 되돌릴 수 없음 태그 (빨강 글자, 테두리)
const WARNING_TAG_CLASS =
  'inline-flex h-5 shrink-0 items-center rounded-md px-[7px] text-meta font-semibold text-danger-ink shadow-[inset_0_0_0_1px_var(--danger)]'

const draft = ref('')
const plan = ref<KeepPlanRead | null>(null)
const loading = ref(false)
const saving = ref(false)
const error = ref<string | null>(null)
let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | null = null

const range = computed<[number, number]>(() => plan.value?.keep_files_range ?? [1, 20])
// 적은 글이 범위 안의 자연수면 그 수, 아니면 null
const count = computed(() => {
  const text = draft.value.trim()
  if (!/^\d+$/.test(text)) return null
  const value = Number(text)
  return value >= range.value[0] && value <= range.value[1] ? value : null
})
const invalid = computed(() => count.value === null)
// 미리 보기가 지금 적은 수의 것인지(묻는 중이면 앞 수의 것)
const fresh = computed(() => plan.value !== null && plan.value.count === count.value && !loading.value)
const removing = computed(() => (fresh.value && !plan.value?.deferred ? (plan.value?.remove.length ?? 0) : 0))
const unchanged = computed(() => plan.value !== null && count.value === plan.value.saved)

// 열 때마다 지금 정한 수로 채우고 미리 본다.
watch(open, (isOpen) => {
  if (!isOpen) {
    controller?.abort()
    return
  }
  plan.value = null
  draft.value = ''
  error.value = null
  void preview(undefined)
})

watch(draft, () => {
  if (timer) clearTimeout(timer)
  if (!open.value || count.value === null || plan.value === null || count.value === plan.value.count) return
  const asked = count.value
  timer = setTimeout(() => void preview(asked), PREVIEW_DELAY_MS)
})

async function preview(asked: number | undefined): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  try {
    const read = await getKeepPlan(props.datasetId, asked, controller.signal)
    plan.value = read
    if (asked === undefined) draft.value = String(read.saved)
    error.value = null
  } catch (failure) {
    if (isAbortError(failure)) return
    error.value = errorMessage(failure)
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  if (count.value === null || saving.value || !fresh.value) return
  saving.value = true
  error.value = null
  try {
    const result = await updateKeepFiles(props.datasetId, count.value)
    announce(result)
    emit('saved', result)
    open.value = false
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    saving.value = false
  }
}

function announce(result: KeepResultRead): void {
  const removed = result.removed.map((number) => `#${number}`).join(' · ')
  let title = `남길 수 ${fmt(result.count)}`
  let detail = props.datasetName
  if (result.deferred) detail = `${props.datasetName} · 학습이 끝날 때 지움`
  else if (result.removed.length) {
    title = `${title} · 비움 ${fileSize(result.freed_bytes)}`
    detail = `${props.datasetName} · ${removed} 체크포인트`
  }
  pushToast({ tone: 'done', title, detail, actions: [] })
}

function versionText(item: KeepVersionRead): string {
  return item.is_best ? `#${item.number} 가장 좋음` : `#${item.number}`
}

function listText(items: KeepVersionRead[]): string {
  return items.length ? items.map(versionText).join(' · ') : '없음'
}
</script>

<template>
  <Dialog v-model:open="open">
    <DialogContent
      class="w-[min(440px,calc(100vw-32px))] max-w-none gap-0 overflow-hidden bg-card p-0 shadow-(--shadow-pop) sm:max-w-none"
      data-dialog="keep-files"
    >
      <DialogHeader class="flex-row items-center gap-2 border-b px-5 py-3.5 pr-12 text-left">
        <Archive class="size-4 text-muted-foreground" />
        <DialogTitle class="text-title font-semibold">체크포인트 남기기</DialogTitle>
        <span class="min-w-0 truncate text-meta text-muted-foreground">{{ datasetName }}</span>
        <DialogDescription class="sr-only">이 데이터셋에서 체크포인트를 남길 버전 수를 바꾼다</DialogDescription>
      </DialogHeader>
      <form class="space-y-4 px-5 py-4" @submit.prevent="save">
        <div class="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-ui">
          <span class="w-[84px] text-muted-foreground">남길 수</span>
          <span class="inline-flex items-center gap-1.5">
            <Input
              :model-value="draft"
              type="number"
              inputmode="numeric"
              :min="range[0]"
              :max="range[1]"
              step="1"
              class="h-7 w-20 tabular-nums"
              aria-label="남길 체크포인트 수"
              :aria-invalid="(plan !== null && invalid) || undefined"
              data-field="keep-files-count"
              @update:model-value="draft = String($event)"
            />
            <span class="text-muted-foreground">개</span>
          </span>
          <span v-if="plan !== null && invalid" class="text-meta font-semibold text-danger-ink"
            >자연수 {{ range[0] }}~{{ range[1] }}</span
          >
          <span v-else-if="plan" class="text-meta text-muted-foreground"
            >지금 {{ fmt(plan.saved) }} · 점수 높은 순</span
          >
        </div>

        <dl
          v-if="plan"
          class="m-0 grid grid-cols-[84px_minmax(0,1fr)] gap-x-2.5 gap-y-1.5 text-ui"
          :class="{ 'opacity-60': !fresh }"
          data-keep-plan
        >
          <dt class="text-muted-foreground">남음</dt>
          <dd class="m-0" data-keep-list>{{ listText(plan.keep) }}</dd>
          <template v-if="plan.held.length">
            <dt class="text-muted-foreground">사용 중 보호</dt>
            <dd class="m-0" data-keep-held>{{ listText(plan.held) }}</dd>
          </template>
          <dt class="text-muted-foreground">지움</dt>
          <dd class="m-0 flex flex-wrap items-center gap-x-2 gap-y-1" data-keep-remove>
            <span :class="plan.remove.length ? 'font-semibold text-danger-ink' : 'text-muted-foreground'">
              {{ listText(plan.remove)
              }}<template v-if="plan.remove.length"> · {{ fileSize(plan.freed_bytes) }}</template>
            </span>
            <span v-if="plan.remove.length && !plan.deferred" :class="WARNING_TAG_CLASS">되돌릴 수 없음</span>
          </dd>
          <dt class="text-muted-foreground">그대로</dt>
          <dd class="m-0">기록 · 점수 · 평가 데이터 · 그래프</dd>
        </dl>
        <div v-else-if="!error" class="flex items-center gap-2 text-ui text-muted-foreground">
          <LoaderCircle class="size-4 animate-spin" />읽는 중
        </div>

        <div
          v-if="plan?.deferred"
          class="flex items-center gap-2 rounded-[10px] border border-warning/50 bg-warning/10 px-3 py-2 text-ui"
          data-keep-deferred
        >
          <TriangleAlert class="size-4 shrink-0 text-warning" />
          <b class="font-semibold">학습 중</b>
          <span class="text-muted-foreground">끝날 때 지움</span>
        </div>
        <div v-if="error" class="flex items-start gap-2 text-ui" role="alert">
          <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
          <span class="font-semibold text-danger-ink">실패</span>
          <span class="text-muted-foreground">{{ error }}</span>
        </div>
        <div class="flex justify-end gap-2 pt-1">
          <Button type="button" variant="outline" @click="open = false">취소</Button>
          <Button
            type="submit"
            :class="removing ? 'bg-danger text-white hover:bg-danger/90' : ''"
            :disabled="saving || invalid || !fresh || unchanged"
            data-action="keep-files-save"
          >
            <LoaderCircle v-if="saving" class="animate-spin" />
            <Trash2 v-else-if="removing" />
            <Save v-else />
            {{ removing ? `저장 · ${fmt(removing)}개 지움` : '저장' }}
          </Button>
        </div>
      </form>
    </DialogContent>
  </Dialog>
</template>
