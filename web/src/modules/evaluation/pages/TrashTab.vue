<!--
  휴지통 탭 (#/evaluation/<id>/trash): 평가에서 뺀 과제(겹친 과제 · 합친 여분 · 사람이 뺀 것)의 실행을 한 쪽에 50건씩 보고,
  과제를 골라 되살리거나 모두 비운다(생성 휴지통과 같은 틀).
    머리   휴지통 과제 n · 실행 n · 보관 · 비울 때까지 · [되살리기 n](고른 과제) · [휴지통 비우기]
    표     고르기 · 과제 · 사람 정답 · 출처 · 번호. 고르기는 과제 단위다(같은 과제의 실행은 함께 골라진다).
    비면   '휴지통 비어 있음'
  GET runs?status=trash로 읽고, 되살리기는 POST tasks/bulk(restore)로 보낸다. 되살린 뒤 이 쪽과 머리 건수를 다시 읽는다.
  비우기는 확인 창을 거쳐 DELETE .../trash로 모두 영구히 지운다(되돌릴 수 없음, 그 과제의 실행 · 판정 · 결정 기록도 함께).
  줄을 누르면 데이터 탭의 휴지통 거르기에서 그 실행을 연다.
-->
<script setup lang="ts">
import { ArchiveRestore, ChevronLeft, ChevronRight, LoaderCircle, Trash2, TriangleAlert } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/system/ui/dialog'
import { Skeleton } from '@/system/ui/skeleton'

import { bulkUpdateTasks, emptyTrash, listRuns } from '@/modules/evaluation/api'
import { CHOICE_WORDS, SOURCE_WORDS } from '@/modules/evaluation/checks'
import { NO_FILTERS, PAGE_SIZE, readDataQuery, writeDataQuery } from '@/modules/evaluation/data/filters'
import { useDatasetRefresh } from '@/modules/evaluation/datasetRefresh'
import type { DatasetRead, RunListItemRead, RunPageRead } from '@/modules/evaluation/types'

const props = defineProps<{
  dataset: DatasetRead
}>()

const TH_CLASS =
  'h-9 border-b bg-[color-mix(in_oklab,var(--muted)_72%,var(--card))] px-2.5 text-left text-meta font-semibold whitespace-nowrap text-muted-foreground'
const TD_CLASS = 'h-[50px] border-b px-2.5 align-middle'
const WARNING_TAG_CLASS =
  'inline-flex h-5 shrink-0 items-center rounded-md px-[7px] text-meta font-semibold text-danger-ink shadow-[inset_0_0_0_1px_var(--danger)]'

const route = useRoute()
const router = useRouter()
const refreshDataset = useDatasetRefresh()

const datasetId = computed(() => Number(route.params.datasetId))
const page = computed(() => readDataQuery(route.query).page)

const result = ref<RunPageRead | null>(null)
const loading = ref(false)
const loadError = ref<string | null>(null)
let controller: AbortController | null = null

const rows = computed(() => result.value?.items ?? null)
const total = computed(() => result.value?.total ?? 0)
const firstNumber = computed(() => (page.value - 1) * PAGE_SIZE + 1)
const lastNumber = computed(() => firstNumber.value + (rows.value?.length ?? 0) - 1)
const hasNextPage = computed(() => page.value * PAGE_SIZE < total.value)
const isEmpty = computed(() => result.value !== null && total.value === 0 && props.dataset.trash_count === 0)

// 고른 과제 번호와, 되살리기를 보내는 중인지 · 실패한 까닭
const selected = ref<number[]>([])
const restoring = ref(false)
const restoreError = ref<string | null>(null)

const pageTasks = computed(() => [...new Set((rows.value ?? []).map((row) => row.task_id))])
const isAllSelected = computed(() => pageTasks.value.length > 0 && pageTasks.value.every((id) => selected.value.includes(id)))

watch([datasetId, page], () => {
  selected.value = []
  restoreError.value = null
  void loadTrash()
}, { immediate: true })
onBeforeUnmount(() => controller?.abort())

const emptyOpen = ref(false)
const emptying = ref(false)
const emptyError = ref<string | null>(null)

function toggle(taskId: number): void {
  selected.value = selected.value.includes(taskId) ? selected.value.filter((id) => id !== taskId) : [...selected.value, taskId]
}

function toggleAll(): void {
  selected.value = isAllSelected.value ? [] : [...pageTasks.value]
}

function openEmptyDialog(): void {
  emptyError.value = null
  emptyOpen.value = true
}

/** 휴지통을 비운다(영구 삭제). 그 뒤 첫 쪽으로 가서 다시 읽고 머리 건수도 맞춘다. */
async function emptyAll(): Promise<void> {
  if (emptying.value) return
  emptying.value = true
  emptyError.value = null
  try {
    await emptyTrash(datasetId.value)
    emptyOpen.value = false
    selected.value = []
    void refreshDataset()
    if (page.value > 1) goToPage(1)
    else await loadTrash()
  } catch (error) {
    emptyError.value = errorMessage(error)
  } finally {
    emptying.value = false
  }
}

/** 고른 과제를 되살린다. 그 뒤 이 쪽과 머리 건수를 다시 읽고, 이 쪽이 비었으면 앞 쪽으로 간다. */
async function restoreSelected(): Promise<void> {
  if (!selected.value.length || restoring.value) return
  restoring.value = true
  restoreError.value = null
  try {
    await bulkUpdateTasks(datasetId.value, { ids: selected.value, action: 'restore' })
    selected.value = []
    void refreshDataset()
    await loadTrash()
    if (rows.value?.length === 0 && page.value > 1) goToPage(page.value - 1)
  } catch (error) {
    restoreError.value = errorMessage(error)
  } finally {
    restoring.value = false
  }
}

async function loadTrash(): Promise<void> {
  controller?.abort()
  const current = new AbortController()
  controller = current
  loading.value = true
  loadError.value = null
  try {
    const query = { status: 'trash' as const, source: 'all' as const, limit: PAGE_SIZE, offset: (page.value - 1) * PAGE_SIZE }
    result.value = await listRuns(datasetId.value, query, current.signal)
  } catch (error) {
    if (isAbortError(error)) return
    result.value = null
    loadError.value = errorMessage(error)
  } finally {
    if (!current.signal.aborted) loading.value = false
  }
}

function goToPage(next: number): void {
  void router.push({ query: next > 1 ? { page: String(next) } : {} })
}

// 실행 상세는 데이터 탭의 오른쪽 패널에서 본다(휴지통 거르기 + 그 실행).
function open(run: RunListItemRead): void {
  void router.push({
    name: 'evaluation-data',
    params: { datasetId: datasetId.value },
    query: writeDataQuery({ ...NO_FILTERS, status: 'trash', source: 'all', page: 1, runId: run.id }),
  })
}
</script>

<template>
  <div class="max-w-[1320px] px-6 py-5 xl:px-8">
    <section class="card overflow-clip" aria-label="휴지통">
      <div class="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 border-b px-4 py-2">
        <Skeleton v-if="!result && !loadError" class="h-5 w-24" />
        <b v-else class="text-title font-semibold">휴지통 과제 {{ fmt(dataset.trash_count) }} · 실행 {{ fmt(total) }}</b>
        <dl class="flex items-center gap-x-2 text-ui text-muted-foreground">
          <dt>보관</dt>
          <dd class="font-semibold text-foreground">비울 때까지</dd>
        </dl>
        <div v-if="rows?.length && total > PAGE_SIZE" class="ml-auto flex items-center gap-0.5 text-ui text-muted-foreground">
          <span class="mr-1.5">{{ fmt(firstNumber) }}–{{ fmt(lastNumber) }}</span>
          <Button variant="quiet" size="icon-sm" :disabled="page <= 1" aria-label="이전 쪽" @click="goToPage(page - 1)"><ChevronLeft /></Button>
          <Button variant="quiet" size="icon-sm" :disabled="!hasNextPage" aria-label="다음 쪽" @click="goToPage(page + 1)"><ChevronRight /></Button>
        </div>
        <Button
          v-if="!isEmpty"
          type="button"
          variant="outline"
          size="sm"
          :class="rows?.length && total > PAGE_SIZE ? '' : 'ml-auto'"
          :disabled="!selected.length || restoring"
          data-action="trash-restore"
          @click="restoreSelected"
        >
          <LoaderCircle v-if="restoring" class="animate-spin" /><ArchiveRestore v-else />되살리기
          <span v-if="selected.length" class="count-pill">{{ fmt(selected.length) }}</span>
        </Button>
        <Button v-if="!isEmpty && result" type="button" variant="outline" size="sm" class="text-danger-ink" data-action="open-trash-empty" @click="openEmptyDialog">
          <Trash2 />휴지통 비우기
        </Button>
      </div>
      <div v-if="restoreError" class="flex items-center gap-2 border-b px-4 py-2 text-ui" role="alert">
        <TriangleAlert class="size-4 shrink-0 text-danger" />
        <span class="font-semibold text-danger-ink">되살리기 실패</span>
        <span class="text-muted-foreground">{{ restoreError }}</span>
      </div>

      <div v-if="isEmpty" class="py-14 text-center" data-empty="trash">
        <span class="mx-auto grid size-10 place-items-center rounded-lg bg-muted"><Trash2 class="size-5 text-muted-foreground" /></span>
        <div class="mt-3 text-body font-semibold">휴지통 비어 있음</div>
        <dl class="mt-2 inline-grid grid-cols-[auto_auto] gap-x-3 gap-y-0.5 text-left text-ui">
          <dt class="text-muted-foreground">보관</dt>
          <dd>비울 때까지</dd>
          <dt class="text-muted-foreground">평가</dt>
          <dd>휴지통 과제 제외 · 내보내기에도 제외</dd>
        </dl>
      </div>

      <div v-else-if="loadError" class="flex h-28 items-center justify-center gap-2 text-ui">
        <TriangleAlert class="size-4 text-danger" />
        <span class="text-muted-foreground">{{ loadError }}</span>
        <Button variant="outline" size="sm" @click="loadTrash">다시 불러오기</Button>
      </div>

      <table v-else class="w-full table-fixed border-separate border-spacing-0 text-ui" :class="{ 'opacity-60': loading }">
        <colgroup>
          <col class="w-10" />
          <col />
          <col class="w-[120px]" />
          <col class="w-[96px]" />
          <col class="w-[88px]" />
        </colgroup>
        <thead>
          <tr>
            <th :class="[TH_CLASS, 'pr-0 pl-4']">
              <input type="checkbox" class="checkbox" aria-label="모두 고르기" :checked="isAllSelected" :disabled="!pageTasks.length" data-select="all" @change="toggleAll" />
            </th>
            <th :class="TH_CLASS">과제</th>
            <th :class="TH_CLASS">사람 정답</th>
            <th :class="TH_CLASS">출처</th>
            <th :class="[TH_CLASS, 'pr-4 text-right']"><span class="sr-only">번호</span></th>
          </tr>
        </thead>
        <tbody v-if="!rows" aria-busy="true">
          <tr v-for="index in 6" :key="index">
            <td :class="TD_CLASS" />
            <td :class="TD_CLASS"><Skeleton class="h-3.5 w-3/4" /></td>
            <td :class="TD_CLASS" />
            <td :class="TD_CLASS" />
            <td :class="TD_CLASS" />
          </tr>
        </tbody>
        <tbody v-else>
          <tr v-for="row in rows" :key="row.id" class="cursor-pointer hover:[&>td]:bg-muted/65" :data-run-id="row.id" @click="open(row)">
            <td :class="[TD_CLASS, 'pr-0 pl-4']" @click.stop>
              <input
                type="checkbox"
                class="checkbox"
                :aria-label="`과제 #${row.task_id} 고르기`"
                :checked="selected.includes(row.task_id)"
                :data-select="row.task_id"
                @change="toggle(row.task_id)"
              />
            </td>
            <td :class="TD_CLASS"><div class="line-clamp-2 break-all text-muted-foreground">{{ row.task_text }}</div></td>
            <td :class="TD_CLASS">{{ row.gold ? CHOICE_WORDS[row.gold] : '판정 전' }}</td>
            <td :class="TD_CLASS">{{ SOURCE_WORDS[row.source] ?? row.source }}</td>
            <td :class="[TD_CLASS, 'pr-4 text-right font-mono text-meta text-subtle-foreground']">#{{ row.id }}</td>
          </tr>
        </tbody>
      </table>
    </section>

    <Dialog v-model:open="emptyOpen">
      <DialogContent class="w-[min(420px,calc(100vw-32px))] max-w-none gap-0 overflow-hidden bg-card p-0 shadow-(--shadow-pop) sm:max-w-none" data-dialog="trash-empty">
        <DialogHeader class="flex-row items-center gap-2 border-b px-5 py-3.5 pr-12 text-left">
          <Trash2 class="size-4 text-danger" />
          <DialogTitle class="text-title font-semibold">휴지통 비우기</DialogTitle>
          <span :class="WARNING_TAG_CLASS">되돌릴 수 없음</span>
          <DialogDescription class="sr-only">평가에서 뺀 과제를 모두 영구히 지운다</DialogDescription>
        </DialogHeader>
        <div class="space-y-4 px-5 py-4">
          <dl class="grid grid-cols-[84px_minmax(0,1fr)] gap-x-2.5 gap-y-1.5 text-ui">
            <dt class="text-muted-foreground">과제</dt>
            <dd><b class="font-semibold">{{ fmt(dataset.trash_count) }}</b> · 휴지통 전부</dd>
            <dt class="text-muted-foreground">함께 지움</dt>
            <dd>그 과제의 실행 · 판정 · 결정 기록</dd>
            <dt class="text-muted-foreground">그대로</dt>
            <dd>평가에 쓰는 과제</dd>
          </dl>
          <div v-if="emptyError" class="flex items-start gap-2 text-ui" role="alert">
            <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
            <span class="font-semibold text-danger-ink">실패</span>
            <span class="text-muted-foreground">{{ emptyError }}</span>
          </div>
          <div class="flex justify-end gap-2 pt-1">
            <Button type="button" variant="outline" @click="emptyOpen = false">취소</Button>
            <Button type="button" class="bg-danger text-white hover:bg-danger/90" :disabled="emptying" data-action="trash-empty" @click="emptyAll">
              <LoaderCircle v-if="emptying" class="animate-spin" /><Trash2 v-else />비우기
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  </div>
</template>
