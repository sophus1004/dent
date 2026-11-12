<!--
  설정 › 시스템 모델의 추천 LLM 한 줄: 공급자 · 주소 · 모델은 정해져 있고 키만 넣는다.
    미연결  키 칸 · [연결]
  [연결]은 먼저 확인하고, 되면 등록한다(되지 않으면 등록하지 않고 까닭을 보인다). 등록하면 등록한 모델 줄로 바뀐다.
-->
<script setup lang="ts">
import { Plug } from '@lucide/vue'
import { computed, ref } from 'vue'

import { checkConnection, createConnection } from '@/system/api'
import { providerAddress, providerName, ROW_GRID, type LlmPreset } from '@/system/connections/connections'
import StarButton from '@/system/connections/StarButton.vue'
import StatusWord from '@/system/connections/StatusWord.vue'
import { errorMessage } from '@/system/http'
import SourceTag from '@/system/pages/SourceTag.vue'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'

const props = defineProps<{
  preset: LlmPreset
  // 기본 자리인지(아직 기본이 없을 때 첫 줄)
  isDefault: boolean
}>()

const emit = defineEmits<{
  // 등록했다. 목록을 다시 읽게 한다.
  changed: []
}>()

const apiKey = ref('')
const isBusy = ref(false)
const failure = ref<string | null>(null)

const cleanKey = computed(() => apiKey.value.trim())

async function connect(): Promise<void> {
  if (!cleanKey.value || isBusy.value) return
  isBusy.value = true
  failure.value = null
  const body = {
    role: 'llm',
    name: props.preset.name,
    base_url: providerAddress(props.preset.provider),
    model: props.preset.model,
    provider: props.preset.provider,
    api_key: cleanKey.value,
  } as const
  try {
    const check = await checkConnection(body)
    if (check.ok) {
      await createConnection(body)
      emit('changed')
    } else {
      failure.value = check.detail
    }
  } catch (error) {
    failure.value = errorMessage(error)
  } finally {
    isBusy.value = false
  }
}
</script>

<template>
  <li :data-preset="preset.model">
    <form :class="ROW_GRID" :aria-label="`${preset.name} 연결`" @submit.prevent="connect">
      <StarButton :on="isDefault" disabled />
      <span class="flex min-w-0 items-center gap-2">
        <b class="truncate font-semibold">{{ preset.name }}</b>
        <SourceTag :label="providerName(preset.provider)" :embedded="false" />
      </span>
      <span class="text-muted-foreground tabular-nums @max-[46rem]:hidden" title="100만 토큰 입력 · 출력">{{ preset.price }}</span>
      <StatusWord v-if="isBusy" tone="run" word="확인 중" />
      <StatusWord v-else-if="failure" tone="bad" word="실패" :rest="failure" />
      <StatusWord v-else tone="off" word="미연결" />
      <Input
        v-model="apiKey"
        type="password"
        class="h-7 font-mono text-meta"
        :placeholder="preset.keyShape"
        :aria-label="`${preset.name} API 키`"
        autocomplete="off"
        spellcheck="false"
        data-field="api-key"
      />
      <span class="flex justify-end">
        <Button type="submit" variant="outline" size="xs" :disabled="!cleanKey || isBusy" data-action="connect">
          <Plug />연결
        </Button>
      </span>
    </form>
  </li>
</template>
