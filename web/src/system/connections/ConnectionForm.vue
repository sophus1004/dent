<!--
  시스템 모델 하나를 등록하거나 고치는 칸(설정 › 시스템 모델의 줄 아래에 펼친다).
    이름 · (공급자) · 주소 · (API 키) · 모델 · [연결 확인] [등록 | 저장] 상태 … [닫기] [지우기]
  [연결 확인]은 저장하지 않고 지금 입력만 확인한다. [등록] · [저장]은 저장하고 바로 확인한다(다시 실행할 필요 없음).
  입력을 바꾸면 전의 결과는 지금 입력의 것이 아니므로 '확인 전'으로 보인다.
  LLM이면 공급자(OpenAI · Anthropic · Google · xAI · vLLM)와 API 키 칸이 더 있다.
    공급자를 바꾸면 주소가 비었거나 앞 공급자의 주소일 때 새 공급자의 주소로 바꿔 넣는다.
    API 키는 가려서 받고, 저장된 키는 앞뒤 몇 글자(힌트)만 빈 글자로 보인다. 비워 두면 저장된 키를 쓴다.
    모델은 비워 두고 [연결 확인]을 누르면 모델 목록을 받아 고를 수 있다(등록할 때는 모델이 있어야 한다).
-->
<script setup lang="ts">
import { LoaderCircle, Plug, Trash2 } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { checkConnection, createConnection, deleteConnection, updateConnection } from '@/system/api'
import {
  checkLine,
  DOT_CLASS,
  isAddress,
  LLM_PROVIDERS,
  providerAddress,
  WORD_CLASS,
  type RoleInfo,
  type RowTone,
} from '@/system/connections/connections'
import { errorMessage } from '@/system/http'
import type { ConnectionCheckRead, ConnectionRead, ConnectionUpdate, LlmProvider } from '@/system/types'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'
import { NativeSelect } from '@/system/ui/native-select'

const props = defineProps<{
  info: RoleInfo
  // 고칠 모델. 새로 등록하면 null
  initial: ConnectionRead | null
}>()

const emit = defineEmits<{
  // 등록하거나 고쳤다
  saved: [connection: ConnectionRead]
  // 지웠다
  deleted: []
  // 닫기
  close: []
}>()

// 연결 값 한 벌 (결과가 지금 입력의 것인지 견줄 때 쓴다). key는 새로 친 키(비었으면 저장된 키를 쓴다).
interface Target {
  address: string
  model: string
  provider: LlmProvider | null
  key: string
}

// 확인 결과와 그때의 입력
interface ShownResult {
  check: ConnectionCheckRead
  target: Target
}

// LLM 공급자를 처음 고를 때의 값
const DEFAULT_PROVIDER: LlmProvider = 'openai'

const name = ref('')
const address = ref('')
const model = ref('')
const provider = ref<LlmProvider | null>(null)
// 새로 치는 API 키. 저장된 키는 화면에 오지 않는다(hint만).
const apiKey = ref('')
const result = ref<ShownResult | null>(null)
// 지금 하는 일. 하는 동안 버튼을 막는다.
const busy = ref<'check' | 'save' | 'delete' | null>(null)
const failure = ref<string | null>(null)

// 서버가 저장할 모양: 앞뒤 공백과 끝의 /를 뗀다
const cleanAddress = computed(() => address.value.trim().replace(/\/+$/, ''))
const cleanModel = computed(() => model.value.trim())
const cleanKey = computed(() => apiKey.value.trim())

const isNew = computed(() => props.initial === null)
const keyHint = computed(() => props.initial?.api_key_hint ?? null)

const isAddressWrong = computed(() => cleanAddress.value !== '' && !isAddress(cleanAddress.value))
// 확인은 주소만 있으면 된다(LLM은 모델을 비우면 목록을 받는다). 등록은 모델도 있어야 한다(임베딩 · LLM).
const canCheck = computed(
  () => isAddress(cleanAddress.value) && (!props.info.modelRequired || cleanModel.value !== ''),
)
const canSave = computed(() => canCheck.value && (!props.info.llm || cleanModel.value !== ''))
// 보이는 결과가 지금 입력의 것인지
const isResultCurrent = computed(() =>
  sameTarget(result.value?.target ?? null, currentTarget(cleanAddress.value)),
)

watch(
  () => props.initial,
  (connection) => {
    provider.value = props.info.llm ? (connection?.provider ?? DEFAULT_PROVIDER) : null
    name.value = connection?.name ?? ''
    address.value = connection?.base_url ?? (props.info.llm ? providerAddress(provider.value) : '')
    model.value = connection?.model ?? ''
    apiKey.value = ''
    const savedTarget = connection?.base_url ? currentTarget(connection.base_url) : null
    result.value = savedTarget && connection?.check ? { check: connection.check, target: savedTarget } : null
    failure.value = null
  },
  { immediate: true },
)

// 공급자를 바꾸면: 주소가 비었거나 앞 공급자의 주소였으면 새 공급자의 주소로
watch(provider, (next, previous) => {
  if (!props.info.llm || previous === undefined || previous === null) return
  const wasDefault = cleanAddress.value === '' || cleanAddress.value === providerAddress(previous)
  if (wasDefault) address.value = providerAddress(next)
})

// 마지막 확인이 알려 준 모델 목록 (LLM). 모델 칸의 고를 것으로 쓴다.
const modelOptions = computed(() => {
  const models = result.value?.check.facts.models
  return Array.isArray(models) ? models : []
})

// 이름 칸의 빈 글자: 비우면 모델 이름(없으면 역할 이름)
const namePlaceholder = computed(() => cleanModel.value || props.info.name)

// 키 칸의 빈 글자: 저장된 키가 있으면 힌트, vLLM은 없어도 됨
const keyPlaceholder = computed(() => {
  if (keyHint.value) return `저장됨 · ${keyHint.value} · 비우면 그대로`
  return provider.value === 'vllm' ? '없어도 됨' : '필수'
})

// [연결 확인] 옆 상태
const status = computed((): { tone: RowTone | 'busy'; word: string; rest: string } => {
  if (busy.value === 'check' || busy.value === 'save') return { tone: 'busy', word: '확인 중', rest: '' }
  if (failure.value) return { tone: 'bad', word: '오류', rest: failure.value }
  if (isAddressWrong.value) return { tone: 'bad', word: '주소', rest: 'http:// · https://' }
  if (result.value && isResultCurrent.value) {
    const line = checkLine(result.value.check, result.value.target.model)
    return { tone: result.value.check.ok ? 'good' : 'bad', word: line.word, rest: line.rest }
  }
  return { tone: 'off', word: '확인 전', rest: '' }
})

// 칸 id의 앞머리 (한 화면에 칸이 여럿 열릴 수 있다)
const fieldId = computed(() => `connection-${props.info.role}-${props.initial?.id ?? 'new'}`)

function currentTarget(forAddress: string): Target {
  return { address: forAddress, model: cleanModel.value, provider: provider.value, key: cleanKey.value }
}

function sameTarget(a: Target | null, b: Target | null): boolean {
  if (!a || !b) return false
  return a.address === b.address && a.model === b.model && a.provider === b.provider && a.key === b.key
}

function body(): ConnectionUpdate {
  const data: ConnectionUpdate = {
    name: name.value.trim() || null,
    base_url: cleanAddress.value,
    model: cleanModel.value || null,
  }
  if (props.info.llm) {
    data.provider = provider.value
    data.api_key = cleanKey.value || null
  }
  return data
}

/** 저장하지 않고 지금 입력으로 연결을 확인한다. 키를 비웠으면 이 줄의 저장된 키를 쓴다. */
async function runCheck(): Promise<void> {
  if (!canCheck.value || busy.value) return
  busy.value = 'check'
  failure.value = null
  const tried = currentTarget(cleanAddress.value)
  try {
    const check = await checkConnection({ ...body(), role: props.info.role, connection_id: props.initial?.id ?? null })
    result.value = { check, target: tried }
  } catch (error) {
    failure.value = errorMessage(error)
  } finally {
    busy.value = null
  }
}

/** 등록하거나 고치고 바로 확인한다. */
async function runSave(): Promise<void> {
  if (!canSave.value || busy.value) return
  busy.value = 'save'
  failure.value = null
  try {
    const id = props.initial?.id
    const connection =
      id === undefined || id === null
        ? await createConnection({ ...body(), role: props.info.role })
        : await updateConnection(id, body())
    emit('saved', connection)
  } catch (error) {
    failure.value = errorMessage(error)
  } finally {
    busy.value = null
  }
}

/** 등록한 모델을 지운다(저장한 키도 함께). */
async function runDelete(): Promise<void> {
  const id = props.initial?.id
  if (id === undefined || id === null || busy.value) return
  busy.value = 'delete'
  failure.value = null
  try {
    await deleteConnection(id)
    emit('deleted')
  } catch (error) {
    failure.value = errorMessage(error)
  } finally {
    busy.value = null
  }
}
</script>

<template>
  <form
    class="bg-muted/40 px-4 py-3.5"
    :aria-label="isNew ? `${info.name} 더하기` : `${initial?.name} 고치기`"
    :data-connection-form="initial?.id ?? 'new'"
    @submit.prevent="runCheck"
  >
    <div class="grid max-w-[40rem] items-center gap-x-3 gap-y-2 grid-cols-[3.25rem_minmax(0,1fr)]">
      <label :for="`${fieldId}-name`" class="text-ui text-muted-foreground">이름</label>
      <Input
        :id="`${fieldId}-name`"
        v-model="name"
        :placeholder="namePlaceholder"
        autocomplete="off"
        data-field="name"
      />
      <template v-if="info.llm">
        <label :for="`${fieldId}-provider`" class="text-ui text-muted-foreground">공급자</label>
        <NativeSelect :id="`${fieldId}-provider`" v-model="provider" data-field="provider">
          <option v-for="item in LLM_PROVIDERS" :key="item.value" :value="item.value">{{ item.name }}</option>
        </NativeSelect>
      </template>
      <label :for="`${fieldId}-address`" class="text-ui text-muted-foreground">주소</label>
      <Input
        :id="`${fieldId}-address`"
        v-model="address"
        :placeholder="info.addressPlaceholder"
        :aria-invalid="isAddressWrong || undefined"
        class="font-mono text-meta"
        autocomplete="off"
        spellcheck="false"
        data-field="address"
      />
      <template v-if="info.llm">
        <label :for="`${fieldId}-key`" class="text-ui text-muted-foreground">API 키</label>
        <Input
          :id="`${fieldId}-key`"
          v-model="apiKey"
          type="password"
          :placeholder="keyPlaceholder"
          class="font-mono text-meta"
          autocomplete="off"
          spellcheck="false"
          data-field="api-key"
        />
      </template>
      <label :for="`${fieldId}-model`" class="text-ui text-muted-foreground">모델</label>
      <Input
        :id="`${fieldId}-model`"
        v-model="model"
        :placeholder="info.modelPlaceholder"
        :list="info.llm && modelOptions.length ? `${fieldId}-models` : undefined"
        class="font-mono text-meta"
        autocomplete="off"
        spellcheck="false"
        data-field="model"
      />
      <datalist v-if="info.llm" :id="`${fieldId}-models`">
        <option v-for="item in modelOptions" :key="item" :value="item" />
      </datalist>
    </div>

    <div class="mt-3 flex flex-wrap items-center gap-2 pl-[4rem]">
      <Button type="submit" variant="outline" size="sm" :disabled="!canCheck || busy !== null" data-action="check">
        <Plug />연결 확인
      </Button>
      <Button
        type="button"
        size="sm"
        :disabled="!canSave || busy !== null"
        data-action="save"
        @click="runSave"
      >
        {{ isNew ? '등록' : '저장' }}
      </Button>
      <span
        class="inline-flex min-w-0 items-center gap-1.5 text-ui"
        :title="status.rest ? `${status.word} · ${status.rest}` : status.word"
        data-status
      >
        <LoaderCircle v-if="status.tone === 'busy'" class="size-3.5 shrink-0 animate-spin text-muted-foreground" />
        <span v-else class="size-1.5 shrink-0 rounded-full" :class="DOT_CLASS[status.tone]" />
        <b class="shrink-0 font-semibold" :class="status.tone === 'busy' ? 'text-muted-foreground' : WORD_CLASS[status.tone]">{{ status.word }}</b>
        <span v-if="status.rest" class="truncate text-muted-foreground">· {{ status.rest }}</span>
        <span v-if="info.llm && modelOptions.length && isResultCurrent" class="shrink-0 text-muted-foreground">
          · 모델 {{ modelOptions.length }}개
        </span>
      </span>
      <span class="ml-auto flex items-center gap-1">
        <Button type="button" variant="quiet" size="sm" data-action="close" @click="emit('close')">닫기</Button>
        <Button
          v-if="!isNew"
          type="button"
          variant="quiet"
          size="sm"
          class="hover:text-danger-ink"
          :disabled="busy !== null"
          data-action="delete"
          @click="runDelete"
        >
          <Trash2 />지우기
        </Button>
      </span>
    </div>
  </form>
</template>
