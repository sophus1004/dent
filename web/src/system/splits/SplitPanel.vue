<!--
  나누기 곁 패널(#dataset-side): 대상 · 받을 분할 · 단위 · 방법(값) · 시드를 고르면 미리 보기를 다시 읽어 위(분할 탭)에 넘긴다.
    대상     모두 다시 · 분할에서 떼기(뗄 분할) · 분할 없는 것
    나눌 분할 떼기: 받을 분할 하나(새 분할 이름 또는 있는 분할)
             모두 · 분할 없는 것: 줄마다 분할(있는 분할 · 새 이름), 마지막 줄은 나머지 · [+ 분할]
    단위     모듈이 준 단위(분류 묶음 · 문장 / 검색 질의 · 묶음 · 정답 문서 · 원문), 옆에 그 단위면 생길 누수 수
    방법     [비율 | 개수] → 아래에 분할마다 값(% · 개, 나머지 줄은 값 없음) · [✓ 라벨별](라벨이 있는 모듈, 기본 켬)
             라벨별이면 라벨마다 같은 비율 · 개수로(서버 label_share · label_count), 끄면 라벨 상관없이(random).
    시드(랜덤 시드) · AI가 만든 항목(그대로 둠 · 함께 나눔, 있을 때만)
    바닥     까닭(틀린 입력) · [취소] · [나누기 · n 옮김]
  미리 보기는 고를 때마다 0.3초 기다렸다 서버에 묻는다(바꾸지 않음). 적용하면 applied로 새 요약을 넘긴다.
-->
<script setup lang="ts">
import { Check, LoaderCircle, PanelRightClose, Plus, Split, TriangleAlert, X } from '@lucide/vue'
import { computed, reactive, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage } from '@/system/http'
import type {
  SplitApi,
  SplitMethod,
  SplitOutputCreate,
  SplitPreviewRead,
  SplitRequestCreate,
  SplitsRead,
} from '@/system/types'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'
import { NativeSelect } from '@/system/ui/native-select'

const props = defineProps<{
  api: SplitApi
  datasetId: number
  summary: SplitsRead
  // 항목 이름 (문장 · 질의)
  itemWord: string
}>()

const emit = defineEmits<{
  close: []
  preview: [value: SplitPreviewRead | null]
  applied: [value: SplitsRead]
}>()

// 방법: 비율 · 개수 (라벨별 체크로 라벨마다 · 라벨 상관없이)
type Way = 'share' | 'count'
const WAYS: Way[] = ['share', 'count']
const WAY_NAMES: Record<Way, string> = { share: '비율', count: '개수' }

// 받을 분할 줄의 '새 분할' 값
const NEW = 'new'

interface OutputRow {
  // 있는 분할 번호(글) 또는 NEW
  pick: string
  name: string
  amount: string
}

const target = ref<SplitRequestCreate['target']>('all')
const sourceId = ref<string | null>(null)
const way = ref<Way>('share')
// 라벨별: 라벨마다 같은 비율 · 개수로 (라벨이 있는 모듈에서 기본 켬)
const perLabel = ref(true)
const fromRow = reactive<OutputRow>({ pick: NEW, name: 'validation', amount: '10' })
const rows = ref<OutputRow[]>([])
const unit = ref(props.summary.default_unit)
const seed = ref('42')
const synthetic = ref<'keep' | 'split'>(
  props.summary.synthetic && props.summary.total === props.summary.synthetic ? 'split' : 'keep',
)
const preview = ref<SplitPreviewRead | null>(null)
const loading = ref(false)
const applying = ref(false)
const error = ref<string | null>(null)

const splits = computed(() => props.summary.splits)
const named = (name: string) => splits.value.find((split) => split.name === name)

resetRows()

function trainingPreset(): void {
  target.value = 'all'
  unit.value = 'answer'
  const amounts = byCount.value
    ? [Math.round(props.summary.total * 0.8), Math.round(props.summary.total * 0.1)]
    : [80, 10]
  rows.value = ['train', 'validation', 'test'].map((name, index) => {
    const existing = named(name)
    return {
      pick: existing ? String(existing.id) : NEW,
      name: existing ? '' : name,
      amount: String(amounts[index] ?? ''),
    }
  })
}

function resetRows(): void {
  // 처음 줄은 규칙과 같은 두 분할 train · test (없으면 새로 만듦)
  const train = named('train')
  const test = named('test')
  rows.value = [
    train
      ? { pick: String(train.id), name: '', amount: String(100 - props.summary.eval_share) }
      : { pick: NEW, name: 'train', amount: String(100 - props.summary.eval_share) },
    test ? { pick: String(test.id), name: '', amount: '' } : { pick: NEW, name: 'test', amount: '' },
  ]
  if (props.summary.default_unit === 'answer' && named('validation')) {
    rows.value[0]!.amount = '80'
    rows.value.splice(1, 0, { pick: String(named('validation')!.id), name: '', amount: '10' })
  }
  sourceId.value = train ? String(train.id) : splits.value[0] ? String(splits.value[0].id) : null
}

// 라벨별을 고를 수 있는지 (라벨이 있는 모듈: 분류)
const labelsOk = computed(() => props.summary.methods.includes('label_share'))
const byCount = computed(() => way.value === 'count')
const usesLabels = computed(() => labelsOk.value && perLabel.value)
// 서버의 나누기 방법: 라벨별이면 label_share · label_count, 아니면 random(비율 · 개수는 받을 분할마다 값으로)
const method = computed<SplitMethod>(() => {
  if (usesLabels.value) return byCount.value ? 'label_count' : 'label_share'
  return 'random'
})
// 값을 넣는 줄: 떼기면 받을 분할 하나, 아니면 나머지 줄(마지막)을 뺀 줄들
const amountRows = computed(() => (target.value === 'from' ? [fromRow] : rows.value.slice(0, -1)))

// 비율 ↔ 개수를 바꾸면 적힌 값을 맞는 값으로 바꾼다(85%가 85개로 남지 않게). 라벨별이면 라벨 하나의 개수로 어림한다.
watch(way, (next) => {
  const labels = usesLabels.value ? Math.max(1, props.summary.breakdown.rows.length) : 1
  const pool = Math.max(1, Math.round(props.summary.total / labels))
  for (const row of amountRows.value) {
    const value = Number(row.amount)
    if (!row.amount.trim() || !Number.isFinite(value)) continue
    row.amount =
      next === 'count'
        ? String(Math.round((pool * value) / 100))
        : String(Math.min(100, Math.round((value * 100) / pool)))
  }
})

function output(row: OutputRow, isRest: boolean): SplitOutputCreate {
  const picked = row.pick === NEW ? { name: row.name.trim() } : { split_id: Number(row.pick) }
  const value = Number(row.amount)
  const hasAmount = !isRest && row.amount.trim() !== '' && Number.isFinite(value)
  if (!hasAmount) return picked
  return byCount.value ? { ...picked, count: Math.round(value) } : { ...picked, share: value }
}

const request = computed<SplitRequestCreate>(() => {
  const outputs =
    target.value === 'from'
      ? [output(fromRow, false)]
      : rows.value.map((row, index) => output(row, index === rows.value.length - 1))
  return {
    target: target.value,
    source_split_id: target.value === 'from' && sourceId.value ? Number(sourceId.value) : null,
    outputs,
    unit: unit.value,
    method: method.value,
    seed: Number(seed.value) || 0,
    synthetic: synthetic.value,
  }
})

// 입력이 바뀌는 즉시 적용을 잠근다. 이전 요청의 결과를 새 설정에 쓰지 않는다.
watch(
  [request, () => props.datasetId],
  ([data, id], previous, onCleanup) => {
    const controller = new AbortController()
    loading.value = true
    preview.value = null
    error.value = null
    emit('preview', null)
    const timer = setTimeout(
      async () => {
        try {
          const result = await props.api.preview(id, data, controller.signal)
          if (!controller.signal.aborted) {
            preview.value = result
            emit('preview', result)
          }
        } catch (failure) {
          if (!controller.signal.aborted) error.value = errorMessage(failure)
        } finally {
          if (!controller.signal.aborted) loading.value = false
        }
      },
      previous.length ? 300 : 0,
    )
    onCleanup(() => {
      clearTimeout(timer)
      controller.abort()
    })
  },
  { immediate: true },
)

async function apply(): Promise<void> {
  if (applying.value || loading.value || !preview.value?.moved) return
  const data = request.value
  const id = props.datasetId
  applying.value = true
  try {
    const latest = await props.api.preview(id, data)
    if (id !== props.datasetId || request.value !== data) return
    if (JSON.stringify(latest) !== JSON.stringify(preview.value)) {
      preview.value = latest
      emit('preview', latest)
      error.value = '데이터가 바뀌어 다시 계산했습니다. 이동 수를 확인해 주세요.'
      return
    }
    const summary = await props.api.apply(id, data)
    if (id === props.datasetId) emit('applied', summary)
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    applying.value = false
  }
}

function addRow(): void {
  rows.value.splice(rows.value.length - 1, 0, { pick: NEW, name: '', amount: '10' })
}

function removeRow(index: number): void {
  if (rows.value.length > 1) rows.value.splice(index, 1)
}

// 받을 분할 줄의 이름 (값 칸 옆에 보인다)
function rowName(row: OutputRow): string {
  if (row.pick === NEW) return row.name || '새 분할'
  return splits.value.find((split) => String(split.id) === row.pick)?.name ?? ''
}

const chip =
  'inline-flex h-[30px] items-center gap-1.5 rounded-lg border px-2.5 text-ui whitespace-nowrap transition-colors'
const chipOn =
  'border-[color-mix(in_oklab,var(--primary)_45%,transparent)] bg-accent font-semibold text-accent-foreground'
const chipOff = 'bg-card text-foreground hover:bg-muted'
const rowLabel = 'pt-1.5 text-meta text-muted-foreground'
</script>

<template>
  <aside
    class="sticky top-[52px] flex h-[calc(100vh-52px)] w-[min(30rem,100vw)] shrink-0 flex-col border-l bg-card shadow-(--shadow-panel)"
    aria-label="나누기"
    data-panel="split"
  >
    <div class="flex shrink-0 items-center gap-2 border-b py-2.5 pr-2 pl-4">
      <span class="grid size-8 shrink-0 place-items-center rounded-lg bg-accent text-accent-foreground"
        ><Split class="size-4"
      /></span>
      <b class="flex-1 text-body font-semibold">나누기</b>
      <LoaderCircle v-if="loading" class="size-4 animate-spin text-muted-foreground" />
      <Button variant="quiet" size="icon-sm" aria-label="닫기" :disabled="applying" @click="emit('close')"
        ><PanelRightClose
      /></Button>
    </div>

    <div class="flex-1 space-y-4 overflow-y-auto px-4 py-4" :inert="applying">
      <div v-if="summary.default_unit === 'answer'" class="space-y-2 rounded-lg bg-muted px-3 py-3 text-ui">
        <p>
          정답 문서 단위를 선택하면 같은 정답을 가진 질문을 함께 배정합니다. 검증은 학습 중 모델을 고를 때, 테스트는
          최종 평가에 씁니다.
        </p>
        <Button v-if="summary.total >= 25" size="sm" variant="outline" @click="trainingPreset"
          >학습 80% · 검증 10% · 테스트 10% 미리보기</Button
        >
        <p v-if="target === 'all'" class="text-warning-ink">
          모두 다시 나누면 기존 평가 질문이 학습 쪽으로 이동할 수 있습니다.
        </p>
      </div>
      <div class="grid grid-cols-[5rem_minmax(0,1fr)] items-start gap-x-3 gap-y-3.5 text-ui">
        <span :class="rowLabel">대상</span>
        <span class="flex flex-wrap gap-1.5" data-split-target>
          <button type="button" :class="[chip, target === 'all' ? chipOn : chipOff]" @click="target = 'all'">
            모두 다시
          </button>
          <button type="button" :class="[chip, target === 'from' ? chipOn : chipOff]" @click="target = 'from'">
            분할에서 떼기
          </button>
          <button
            type="button"
            :class="[chip, target === 'unassigned' ? chipOn : chipOff]"
            :disabled="!summary.unassigned"
            class="disabled:opacity-45"
            @click="target = 'unassigned'"
          >
            분할 없는 것 <small class="text-meta">{{ fmt(summary.unassigned) }}</small>
          </button>
        </span>

        <template v-if="target === 'from'">
          <span :class="rowLabel">뗄 분할</span>
          <NativeSelect v-model="sourceId" aria-label="뗄 분할" data-split-source>
            <option v-for="split in splits" :key="split.id" :value="String(split.id)">
              {{ split.name }} · {{ fmt(split.count) }}
            </option>
          </NativeSelect>
          <span :class="rowLabel">받을 분할</span>
          <span class="grid gap-1.5" data-split-from-output>
            <NativeSelect v-model="fromRow.pick" aria-label="받을 분할">
              <option :value="NEW">새 분할</option>
              <option
                v-for="split in splits.filter((item) => String(item.id) !== sourceId)"
                :key="split.id"
                :value="String(split.id)"
              >
                {{ split.name }}
              </option>
            </NativeSelect>
            <Input
              v-if="fromRow.pick === NEW"
              v-model="fromRow.name"
              class="h-8 w-36"
              placeholder="이름"
              aria-label="새 분할 이름"
            />
          </span>
        </template>

        <template v-else>
          <span :class="rowLabel">나눌 분할</span>
          <span class="grid gap-2" data-split-outputs>
            <span v-for="(row, index) in rows" :key="index" class="grid gap-1.5 rounded-[10px] border px-2.5 py-2">
              <span class="flex items-center gap-1.5">
                <NativeSelect v-model="row.pick" class="flex-1" :aria-label="`받을 분할 ${index + 1}`">
                  <option :value="NEW">새 분할</option>
                  <option v-for="split in splits" :key="split.id" :value="String(split.id)">
                    {{ split.name }}
                  </option>
                </NativeSelect>
                <span v-if="index === rows.length - 1" class="text-meta text-muted-foreground">나머지</span>
                <Button
                  v-if="rows.length > 1"
                  variant="quiet"
                  size="icon-sm"
                  aria-label="빼기"
                  @click="removeRow(index)"
                  ><X
                /></Button>
              </span>
              <Input
                v-if="row.pick === NEW"
                v-model="row.name"
                class="h-8 w-40"
                placeholder="이름"
                aria-label="새 분할 이름"
              />
            </span>
            <span class="flex">
              <Button variant="outline" size="xs" @click="addRow"><Plus />분할</Button>
            </span>
          </span>
        </template>

        <span :class="rowLabel">단위</span>
        <span class="flex flex-wrap gap-1.5" data-split-unit>
          <button
            v-for="item in summary.units"
            :key="item.key"
            type="button"
            :class="[chip, unit === item.key ? chipOn : chipOff]"
            :title="item.hint"
            @click="unit = item.key"
          >
            {{ item.name }}
            <small v-if="preview && preview.unit_leaks[item.key]" class="text-meta text-warning-ink"
              >누수 {{ fmt(preview.unit_leaks[item.key]) }}</small
            >
            <small v-else class="text-meta opacity-70">{{ item.hint }}</small>
          </button>
        </span>

        <span :class="rowLabel">방법</span>
        <span class="grid gap-2" data-split-method>
          <span class="flex flex-wrap gap-1.5">
            <button
              v-for="item in WAYS"
              :key="item"
              type="button"
              :class="[chip, way === item ? chipOn : chipOff]"
              :data-split-way="item"
              @click="way = item"
            >
              {{ WAY_NAMES[item] }}
            </button>
          </span>
          <span class="grid gap-1.5 rounded-[10px] border px-3 py-2.5" data-split-amounts>
            <span v-for="(row, index) in amountRows" :key="index" class="flex items-center gap-2">
              <span class="min-w-0 flex-1 truncate font-mono">{{ rowName(row) }}</span>
              <Input
                v-model="row.amount"
                class="h-8 w-20 text-right tabular-nums"
                inputmode="decimal"
                :aria-label="`${rowName(row)} ${byCount ? '개수' : '비율'}`"
              />
              <span class="w-4 text-meta text-muted-foreground">{{ byCount ? '개' : '%' }}</span>
            </span>
            <span v-if="target !== 'from'" class="flex items-center gap-2 text-muted-foreground">
              <span class="min-w-0 flex-1 truncate font-mono">{{
                rows.length ? rowName(rows[rows.length - 1]) : ''
              }}</span>
              <span class="text-meta">나머지</span>
            </span>
            <label v-if="labelsOk" class="flex items-center gap-2 border-t pt-2 text-ui" data-split-per-label>
              <input v-model="perLabel" type="checkbox" class="size-3.5 accent-(--primary)" />
              라벨별
              <span class="text-meta text-muted-foreground">{{
                perLabel ? `라벨마다 같은 ${byCount ? '개수' : '비율'} · 남는 쪽에 최소 5` : '라벨 상관없이'
              }}</span>
            </label>
          </span>
        </span>

        <span :class="rowLabel">시드</span>
        <span class="flex items-center gap-2">
          <Input v-model="seed" class="h-8 w-20 tabular-nums" inputmode="numeric" aria-label="랜덤 시드" />
          <span class="text-meta text-muted-foreground">같은 시드 = 같은 결과</span>
        </span>

        <template v-if="summary.synthetic">
          <span :class="rowLabel">AI {{ itemWord }}</span>
          <span class="flex flex-wrap gap-1.5">
            <button type="button" :class="[chip, synthetic === 'keep' ? chipOn : chipOff]" @click="synthetic = 'keep'">
              그대로 둠
            </button>
            <button
              type="button"
              :class="[chip, synthetic === 'split' ? chipOn : chipOff]"
              @click="synthetic = 'split'"
            >
              함께 나눔
            </button>
          </span>
        </template>
      </div>

      <div
        v-if="preview"
        class="flex flex-wrap gap-x-4 gap-y-1 rounded-[10px] border px-3 py-2 text-meta text-muted-foreground"
        data-split-preview-facts
      >
        <span
          >옮김 <b class="text-foreground tabular-nums">{{ fmt(preview.moved) }}</b></span
        >
        <span
          >단위 <b class="text-foreground tabular-nums">{{ fmt(preview.units) }}</b></span
        >
        <span v-if="preview.leaks_after" class="font-semibold text-warning-ink"
          >누수 {{ fmt(preview.leaks_after) }}묶음</span
        >
        <span v-else class="font-semibold text-success-ink"><Check class="inline size-3.5" /> 새 누수 0</span>
      </div>
      <div v-if="error" class="flex items-start gap-2 text-ui" role="alert">
        <TriangleAlert class="mt-0.5 size-4 shrink-0 text-warning" />
        <span class="text-muted-foreground">{{ error }}</span>
      </div>
    </div>

    <div class="flex shrink-0 items-center justify-end gap-2 border-t px-4 py-3">
      <Button variant="outline" :disabled="applying" @click="emit('close')">취소</Button>
      <Button :disabled="!preview?.moved || applying || loading" data-action="apply-split" @click="apply">
        <LoaderCircle v-if="applying" class="animate-spin" />나누기 · {{ fmt(preview?.moved ?? 0) }} 옮김
      </Button>
    </div>
  </aside>
</template>
