<!--
  분할 탭(분류 · 검색이 같이 쓴다): 데이터셋의 분할을 보고 고친다.
    머리     분할 n · 항목 n · 분할 없음 n · 누수 칩 · [누수 맞추기] · [나누기]
    카드     분할마다 이름 · 수 · 비율 · 출처 · [⋯](이름 바꾸기 · 데이터 보기 · 합치기 · 분할 없음으로)
             · '새 분할' 카드(이름 · [만들기]) · 분할 없음 카드
    표       나눠 보기(분류 라벨 · 검색 출처) × 분할, 아래 줄에 누수
  분할은 나눔일 뿐이다: 어느 분할로 학습 · 평가할지는 학습 준비 카드에서 고른다.
    기록     가져오기 · 나누기 · 누수 맞추기 · 옮기기 · 합치기 · 지우기 (가장 최근의 옮긴 일만 [되돌리기])
  [나누기]는 곁 패널(SplitPanel)을 열고, 미리 보기가 오면 카드와 표가 '전 → 후'로 바뀐다(적용 전).
  바꾸면 splitsChanged로 알려 패널 · 거르기가 다시 읽고, changed로 머리 · 진단을 다시 읽게 한다.
-->
<script setup lang="ts">
import { ArrowRight, Ellipsis, LoaderCircle, Plus, RotateCcw, Split, TriangleAlert } from '@lucide/vue'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute, type RouteLocationRaw } from 'vue-router'

import { fmt, relativeTime } from '@/system/format'
import { errorMessage } from '@/system/http'
import SplitPanel from '@/system/splits/SplitPanel.vue'
import { splitChanges, splitsChanged } from '@/system/splits/words'
import type { SplitApi, SplitPreviewRead, SplitRead, SplitsRead } from '@/system/types'
import { Button } from '@/system/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/system/ui/dropdown-menu'
import { Input } from '@/system/ui/input'

const route = useRoute()
const datasetBase = computed(() => route.path.slice(0, route.path.lastIndexOf('/')))
const props = defineProps<{
  api: SplitApi
  datasetId: number
  // 항목 이름 (문장 · 질의)
  itemWord: string
  // 데이터 탭으로 가는 주소: 분할 하나(번호 · none) 또는 누수
  dataRoute: (filter: { split?: string; problem?: string }) => RouteLocationRaw
}>()

const emit = defineEmits<{
  changed: []
}>()

const LOG_NAMES: Record<string, string> = {
  import: '가져오기',
  split: '나누기',
  fix: '누수 맞추기',
  move: '옮기기',
  merge: '합치기',
  delete: '지우기',
}

const TH =
  'h-9 border-b bg-[color-mix(in_oklab,var(--muted)_72%,var(--card))] px-3 text-meta font-semibold whitespace-nowrap text-muted-foreground'
const TD = 'h-10 border-b px-3 tabular-nums group-last:border-b-0'

const summary = ref<SplitsRead | null>(null)
const preview = ref<SplitPreviewRead | null>(null)
const panelOpen = ref(false)
const repairing = ref(false)
const protectEval = ref(true)
function cancelRepair(): void {
  repairing.value = false
  preview.value = null
}
async function repair(protect: boolean): Promise<void> {
  if (!props.api.previewFix) return act('fix', () => props.api.fixLeaks(props.datasetId))
  if (busy.value) return
  const id = props.datasetId
  busy.value = 'fix'
  error.value = null
  protectEval.value = protect
  cancelRepair()
  try {
    const plan = await props.api.previewFix(id, protect)
    if (id !== props.datasetId) return
    preview.value = plan
    repairing.value = true
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = null
  }
}
async function confirmRepair(): Promise<void> {
  if (!repairing.value || !preview.value || !props.api.previewFix) return
  const current = preview.value
  const id = props.datasetId
  const check = props.api.previewFix
  await act('apply-fix', async () => {
    const latest = await check(id, protectEval.value)
    if (id !== props.datasetId) return
    if (JSON.stringify(latest) !== JSON.stringify(current)) {
      preview.value = latest
      throw new Error('데이터가 바뀌어 다시 계산했습니다. 이동 수를 확인해 주세요.')
    }
    const result = await props.api.fixLeaks(id, protectEval.value)
    cancelRepair()
    return result
  })
}
watch(() => props.datasetId, cancelRepair)
const busy = ref<string | null>(null)
const error = ref<string | null>(null)
const renaming = ref<number | null>(null)
const renameText = ref('')
const adding = ref(false)
const newName = ref('')
let controller: AbortController | null = null

watch([() => props.datasetId, () => splitChanges(props.datasetId)], () => void load(), { immediate: true })
onBeforeUnmount(() => controller?.abort())

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  try {
    summary.value = await props.api.get(props.datasetId, controller.signal)
    error.value = null
  } catch (failure) {
    if ((failure as Error).name !== 'AbortError') error.value = errorMessage(failure)
  }
}

async function act(key: string, action: () => Promise<SplitsRead | unknown>): Promise<void> {
  if (busy.value) return
  busy.value = key
  error.value = null
  try {
    const result = await action()
    if (result && typeof result === 'object' && 'splits' in result) summary.value = result as SplitsRead
    else await load()
    splitsChanged(props.datasetId)
    emit('changed')
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = null
  }
}

function startRename(split: SplitRead): void {
  renaming.value = split.id
  renameText.value = split.name
}

function saveRename(split: SplitRead): void {
  const name = renameText.value.trim()
  renaming.value = null
  if (!name || name === split.name) return
  void act(`rename-${split.id}`, () => props.api.update(props.datasetId, split.id, { name }))
}

function addSplit(): void {
  const name = newName.value.trim()
  if (!name) return
  void act('add', async () => {
    await props.api.create(props.datasetId, { name })
    adding.value = false
    newName.value = ''
  })
}

function closePanel(): void {
  preview.value = null
  panelOpen.value = false
}

function onApplied(next: SplitsRead): void {
  summary.value = next
  closePanel()
  splitsChanged(props.datasetId)
  emit('changed')
}

// 미리 보기 중이면 열쇠마다 전 · 후, 아니면 지금 수
interface Column {
  key: string
  name: string
  isNew: boolean
  before: number
  after: number
  split: SplitRead | null
}

const columns = computed<Column[]>(() => {
  const current = summary.value
  if (!current) return []
  const byKey = new Map(current.splits.map((split) => [`s${split.id}`, split]))
  if (preview.value) {
    return preview.value.columns
      .filter((column) => column.key !== 'none' || column.before || column.after)
      .map((column) => ({
        key: column.key,
        name: column.name,
        isNew: column.is_new,
        before: column.before,
        after: column.after,
        split: byKey.get(column.key) ?? null,
      }))
  }
  const found: Column[] = current.splits.map((split) => ({
    key: `s${split.id}`,
    name: split.name,
    isNew: false,
    before: split.count,
    after: split.count,
    split,
  }))
  if (current.unassigned) {
    found.push({
      key: 'none',
      name: '분할 없음',
      isNew: false,
      before: current.unassigned,
      after: current.unassigned,
      split: null,
    })
  }
  return found
})

const rows = computed(() => (preview.value ? preview.value.breakdown.rows : (summary.value?.breakdown.rows ?? [])))

function cell(
  row: { counts: Record<string, number>; after?: Record<string, number> | null },
  key: string,
): { before: number; after: number } {
  const before = row.counts[key] ?? 0
  return { before, after: row.after ? (row.after[key] ?? 0) : before }
}

const totals = computed(() => {
  const result: Record<string, { before: number; after: number }> = {}
  for (const column of columns.value) result[column.key] = { before: column.before, after: column.after }
  return result
})
</script>

<template>
  <div class="max-w-[1320px] space-y-3 px-6 py-5 xl:px-8" data-tab-content="splits">
    <div v-if="!summary && !error" class="flex h-40 items-center justify-center text-muted-foreground">
      <LoaderCircle class="size-5 animate-spin" />
    </div>

    <template v-else-if="summary">
      <div class="card flex flex-wrap items-center gap-3 bg-linear-to-r from-accent to-card p-5" role="status">
        <div class="min-w-0 flex-[1_1_20rem] space-y-1">
          <h2 class="text-[17px] font-bold">
            {{
              !summary.total
                ? '분할하려면 먼저 데이터를 준비하세요'
                : preview
                  ? '변경될 건수를 확인하세요'
                  : summary.leak_groups
                    ? '같은 데이터가 여러 분할에 있습니다'
                    : '학습용과 평가용 데이터를 나누세요'
            }}
          </h2>
          <p class="text-ui text-muted-foreground" v-if="!summary.total">
            {{ itemWord }} 항목이 0건입니다. 진단에서 필요한 데이터를 확인하세요.
          </p>
          <p class="text-ui text-muted-foreground" v-else-if="preview">
            아직 저장되지 않았습니다. 적용하기 전에 각 분할의 이동 건수를 확인하세요.
          </p>
          <p class="text-ui text-muted-foreground" v-else-if="summary.leak_groups">
            학습에서 본 데이터로 평가하면 점수가 실제보다 높게 나올 수 있습니다.
          </p>
          <p class="text-ui text-muted-foreground" v-else>
            나누기에서 비율과 건수를 미리 보세요. 각 분할을 학습, 검증, 평가 중 어디에 쓸지는 학습 계획에서 정합니다.
          </p>
        </div>
        <Button v-if="!summary.total" size="lg" as-child
          ><RouterLink :to="datasetBase + '/diagnosis'">데이터 준비로 이동</RouterLink></Button
        >
        <Button v-else-if="!preview && !panelOpen && summary.splits.length" variant="outline" as-child
          ><RouterLink :to="datasetBase + '/training'">학습 계획 열기</RouterLink></Button
        >
      </div>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-2">
        <b class="text-title font-semibold"
          >분할 {{ fmt(summary.splits.length)
          }}<template v-if="preview">
            → {{ fmt(columns.filter((column) => column.key !== 'none').length) }}</template
          ></b
        >
        <span class="text-meta text-muted-foreground">
          {{ itemWord }} {{ fmt(summary.total) }} · 분할 없음
          {{ fmt(preview ? (columns.find((column) => column.key === 'none')?.after ?? 0) : summary.unassigned) }}
          <template v-if="preview"> · 미리 보기</template>
        </span>
        <RouterLink
          v-if="summary.leak_groups && !preview"
          :to="dataRoute({ problem: 'split_leak' })"
          class="inline-flex items-center gap-1.5 text-meta font-semibold text-warning-ink hover:underline"
          data-split-leaks
        >
          <span class="size-1.5 rounded-full bg-warning" />누수 {{ fmt(summary.leak_groups) }}묶음 ·
          {{ fmt(summary.leak_items) }}{{ itemWord }}
        </RouterLink>
        <span class="ml-auto flex gap-2">
          <Button
            v-if="summary.leak_groups && !preview && !panelOpen"
            variant="outline"
            size="sm"
            :disabled="busy !== null"
            data-action="fix-split-leaks"
            @click="repair(true)"
          >
            <LoaderCircle v-if="busy === 'fix'" class="animate-spin" />{{
              api.previewFix ? '누수 해결 미리보기' : '누수 맞추기'
            }}
          </Button>
          <Button
            size="sm"
            :disabled="panelOpen || busy !== null || repairing || !summary.total"
            data-action="open-split-panel"
            @click="panelOpen = true"
          >
            <Split />나누기
          </Button>
        </span>
      </div>

      <section v-if="repairing && preview" class="card space-y-3 p-4 text-ui" aria-live="polite">
        <h3 class="font-semibold">같은 질문과 정답 문서를 한 분할로 모읍니다</h3>
        <div class="flex flex-wrap gap-3">
          <label v-for="option in [true, false]" :key="String(option)" class="flex items-center gap-1.5">
            <input
              type="radio"
              name="repair-mode"
              :checked="protectEval === option"
              :disabled="busy !== null"
              @change="repair(option)"
            />
            {{ option ? '기존 평가 질문 우선' : '질문 이동 최소화' }}
          </label>
        </div>
        <p class="text-muted-foreground">
          {{
            protectEval
              ? '분할 이름으로 찾은 평가 질문과 연결된 묶음은 평가 쪽에 둡니다.'
              : '각 묶음에서 원본 질문이 가장 많은 분할로 모읍니다. 평가 질문 수가 줄어들 수 있습니다.'
          }}
          평가 질문 구성이 바뀌면 이전 점수와 직접 비교하기 어렵습니다.
        </p>
        <p class="font-semibold">
          질문 {{ fmt(preview.moved) }}개 이동 · 누수 {{ preview.leaks_before }} → {{ preview.leaks_after }}묶음
        </p>
        <div class="flex flex-wrap gap-2">
          <Button size="sm" :disabled="busy !== null || !preview.moved" @click="confirmRepair"
            >미리 본 이동 적용</Button
          >
          <Button size="sm" variant="outline" :disabled="busy !== null" @click="cancelRepair">취소</Button>
        </div>
      </section>
      <div v-if="error" class="flex items-start gap-2 text-ui" role="alert">
        <TriangleAlert class="mt-0.5 size-4 shrink-0 text-danger" />
        <span class="font-semibold text-danger-ink">실패</span>
        <span class="text-muted-foreground">{{ error }}</span>
      </div>

      <div class="grid grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] gap-2.5" data-split-cards>
        <div
          v-for="column in columns"
          :key="column.key"
          class="grid min-w-0 gap-1 rounded-[10px] border bg-card px-3.5 py-3"
          :class="
            column.isNew
              ? 'border-dashed border-[color-mix(in_oklab,var(--primary)_50%,transparent)] bg-[color-mix(in_oklab,var(--accent)_40%,var(--card))]'
              : ''
          "
          :data-split-card="column.name"
        >
          <span class="flex min-w-0 items-center gap-2">
            <Input
              v-if="column.split && renaming === column.split.id"
              v-model="renameText"
              class="h-7 font-mono"
              aria-label="분할 이름"
              autofocus
              @keydown.enter="saveRename(column.split)"
              @keydown.esc="renaming = null"
              @blur="saveRename(column.split)"
            />
            <b v-else class="truncate font-mono text-body font-semibold">{{ column.name }}</b>
            <span
              v-if="column.isNew"
              class="inline-flex h-5 items-center rounded-md bg-accent px-1.5 text-meta font-bold text-accent-foreground"
              >새</span
            >
            <DropdownMenu v-if="column.split && !preview">
              <DropdownMenuTrigger as-child>
                <Button variant="quiet" size="icon-sm" class="ml-auto" :aria-label="`${column.name} 고치기`"
                  ><Ellipsis
                /></Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" class="w-48">
                <DropdownMenuItem @select="startRename(column.split)">이름 바꾸기</DropdownMenuItem>
                <DropdownMenuItem as-child>
                  <RouterLink :to="dataRoute({ split: String(column.split.id) })">데이터 보기</RouterLink>
                </DropdownMenuItem>
                <template v-if="summary.splits.length > 1">
                  <DropdownMenuSeparator />
                  <DropdownMenuLabel>합치기</DropdownMenuLabel>
                  <DropdownMenuItem
                    v-for="other in summary.splits.filter((item) => item.id !== column.split!.id)"
                    :key="other.id"
                    @select="act(`merge-${column.split!.id}`, () => api.remove(datasetId, column.split!.id, other.id))"
                  >
                    → {{ other.name }}
                  </DropdownMenuItem>
                </template>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  class="text-danger-ink"
                  @select="act(`delete-${column.split!.id}`, () => api.remove(datasetId, column.split!.id))"
                >
                  분할 없음으로
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </span>
          <span class="text-[20px] leading-[26px] font-bold tabular-nums">
            <template v-if="preview && column.before !== column.after">
              <template v-if="column.isNew"
                ><span class="text-accent-foreground">+{{ fmt(column.after) }}</span></template
              >
              <template v-else
                >{{ fmt(column.before) }}<ArrowRight class="mx-1 inline size-4 text-subtle-foreground" />{{
                  fmt(column.after)
                }}</template
              >
            </template>
            <template v-else>{{ fmt(column.after) }}</template>
          </span>
          <span class="truncate text-meta text-muted-foreground">
            <template v-if="preview && summary.total"
              >적용 후 {{ ((100 * column.after) / summary.total).toFixed(1) }}%<template v-if="column.isNew">
                · 새 분할</template
              ></template
            >
            <template v-else-if="column.split"
              >{{ column.split.share }}%<template v-if="column.split.note">
                · {{ column.split.note }}</template
              ></template
            >
            <template v-else-if="column.isNew">새로 만듦</template>
            <template v-else>분할 없음</template>
          </span>
        </div>

        <div
          v-if="!preview"
          class="grid min-h-[92px] place-content-center rounded-[10px] border border-dashed px-3.5 py-3 text-ui text-muted-foreground"
          data-split-add
        >
          <template v-if="adding">
            <span class="grid gap-1.5">
              <Input
                v-model="newName"
                class="h-8"
                placeholder="이름"
                aria-label="새 분할 이름"
                @keydown.enter="addSplit"
              />
              <span class="flex justify-end gap-1">
                <Button variant="quiet" size="xs" @click="adding = false">취소</Button>
                <Button size="xs" :disabled="!newName.trim() || busy !== null" @click="addSplit">만들기</Button>
              </span>
            </span>
          </template>
          <button
            v-else
            type="button"
            class="inline-flex items-center gap-1.5 hover:text-foreground"
            data-action="add-split"
            @click="adding = true"
          >
            <Plus class="size-4" />새 분할
          </button>
        </div>
      </div>

      <section class="card overflow-clip" aria-label="나눠 보기" data-split-breakdown>
        <div class="flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1 border-b px-4 py-2">
          <b class="text-body font-semibold">{{ summary.breakdown.title }} × 분할</b>
          <span class="text-meta text-muted-foreground">{{ summary.breakdown.title }} {{ fmt(rows.length) }}</span>
          <span
            v-if="preview"
            class="inline-flex h-5 items-center rounded-md bg-accent px-1.5 text-meta font-bold text-accent-foreground"
            >미리 보기</span
          >
        </div>
        <div class="overflow-x-auto">
          <table class="w-full border-separate border-spacing-0 text-ui">
            <thead>
              <tr>
                <th :class="TH" class="text-left">{{ summary.breakdown.title }}</th>
                <th v-for="column in columns" :key="column.key" :class="TH" class="border-l text-right">
                  <span class="font-mono">{{ column.name }}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in rows" :key="row.name" class="group">
                <td :class="TD">{{ row.name }}</td>
                <td v-for="column in columns" :key="column.key" :class="TD" class="border-l text-right">
                  <template v-if="cell(row, column.key).before !== cell(row, column.key).after">
                    <template v-if="column.isNew"
                      ><span class="font-bold text-accent-foreground"
                        >+{{ fmt(cell(row, column.key).after) }}</span
                      ></template
                    >
                    <template v-else
                      >{{ fmt(cell(row, column.key).before) }} → <b>{{ fmt(cell(row, column.key).after) }}</b></template
                    >
                  </template>
                  <template v-else>{{ fmt(cell(row, column.key).after) }}</template>
                </td>
              </tr>
              <tr class="group">
                <td :class="TD" class="text-muted-foreground">계</td>
                <td v-for="column in columns" :key="column.key" :class="TD" class="border-l text-right font-semibold">
                  <template v-if="totals[column.key].before !== totals[column.key].after"
                    >{{ fmt(totals[column.key].before) }} → {{ fmt(totals[column.key].after) }}</template
                  >
                  <template v-else>{{ fmt(totals[column.key].after) }}</template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="flex flex-wrap gap-x-4 gap-y-1 border-t px-4 py-2.5 text-meta text-muted-foreground">
          <template v-if="preview">
            <span
              >옮김 <b class="text-foreground tabular-nums">{{ fmt(preview.moved) }}</b></span
            >
            <span v-if="preview.leaks_after" class="font-semibold text-warning-ink"
              >누수 {{ fmt(preview.leaks_after) }}묶음</span
            >
            <span v-else class="font-semibold text-success-ink">누수 0</span>
          </template>
          <template v-else>
            <span v-if="summary.leak_groups" class="font-semibold text-warning-ink"
              >누수 {{ fmt(summary.leak_groups) }}묶음 · {{ fmt(summary.leak_items) }}{{ itemWord }}</span
            >
            <span v-else class="font-semibold text-success-ink">누수 0</span>
          </template>
        </div>
      </section>

      <section class="card overflow-clip" aria-label="기록" data-split-logs>
        <div class="flex min-h-11 items-center gap-3 border-b px-4">
          <b class="text-body font-semibold">기록</b>
          <span class="ml-auto text-meta text-muted-foreground">새것 먼저</span>
        </div>
        <div v-if="!summary.logs.length" class="px-4 py-6 text-center text-meta text-muted-foreground">기록 없음</div>
        <div
          v-for="log in summary.logs"
          :key="log.id"
          class="grid grid-cols-[6.5rem_minmax(0,1fr)_auto] items-center gap-3 border-t px-4 py-2.5 text-ui first:border-t-0"
          :data-split-log="log.kind"
        >
          <span class="text-meta text-muted-foreground tabular-nums">{{ relativeTime(log.created_at) }}</span>
          <span class="grid min-w-0">
            <b class="font-semibold"
              >{{ log.summary.title ?? LOG_NAMES[log.kind]
              }}<span v-if="log.undone_at" class="ml-2 text-meta font-normal text-muted-foreground">되돌림</span></b
            >
            <span class="truncate text-meta text-muted-foreground">{{ log.summary.detail }}</span>
          </span>
          <Button
            v-if="log.undoable"
            variant="outline"
            size="xs"
            :disabled="busy !== null"
            data-action="undo-split"
            @click="act(`undo-${log.id}`, () => api.undo(datasetId, log.id))"
          >
            <RotateCcw />되돌리기
          </Button>
          <span v-else />
        </div>
      </section>
    </template>
  </div>

  <Teleport defer to="#dataset-side">
    <SplitPanel
      v-if="panelOpen && summary"
      :api="api"
      :dataset-id="datasetId"
      :summary="summary"
      :item-word="itemWord"
      @close="closePanel"
      @preview="preview = $event"
      @applied="onApplied"
    />
  </Teleport>
</template>
