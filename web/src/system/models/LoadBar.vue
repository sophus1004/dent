<!--
  버전 로드 한 줄: 버전을 보는 곳마다(모델 화면 곁 패널 · 버전 자세히 · 그래프 자세히 · 스튜디오) 같은 모양으로 둔다.
    파일 없음  '파일 없음 · 로드할 수 없음' · [로드] 막힘
    언로드됨  장치 고르기(장치가 둘 이상일 때) · [로드]
    로드됨     점(초록) · 로드됨 · 장치 · 메모리 · 불러온 초 · [써 보기](모듈이 tryPath를 주면) · [언로드]
    그 밖      띄우는 중 · 불러오는 중(보라 점) · 실패 · 멈춤(빨강 점, 까닭) · [언로드]
  상태는 loaded.ts가 서버에서 읽은 것을 쓴다(화면 어디서나 같은 값). 실패하면 까닭을 한 줄로 보인다.
  compact면 테두리 · 값 없이 표의 한 칸에 들어가는 모양(점 · 단계 · 버튼)이다(스튜디오 모델 표).
-->
<script setup lang="ts">
import { Download, FlaskConical, LoaderCircle, Upload } from '@lucide/vue'
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import { fileSize } from '@/system/format'
import { errorMessage } from '@/system/http'
import {
  defaultDevice,
  deviceList,
  loadedItems,
  loadModel,
  phaseTone,
  startLoadedPolling,
  unloadModel,
} from '@/system/models/loaded'
import { useModules } from '@/system/module'
import { Button } from '@/system/ui/button'
import { Segmented, type SegmentedOption } from '@/system/ui/segmented'

const props = defineProps<{
  // 버전: 데이터셋 · 버전 번호 · 모듈 이름
  datasetId: number
  number: number
  module: string
  // 파일이 있는지 · 다 학습했는지
  hasFiles: boolean
  done: boolean
  // 표의 한 칸에 넣는 작은 모양
  compact?: boolean
  // [써 보기]를 두지 않는다(이미 써 보기 화면일 때)
  hideTry?: boolean
}>()

const modules = useModules()
const loaded = computed(
  () => loadedItems.value.find((item) => item.dataset_id === props.datasetId && item.number === props.number) ?? null,
)
const tone = computed(() => (loaded.value ? phaseTone(loaded.value.phase) : 'off'))
const tryTo = computed(() => {
  const path = modules.find((module) => module.id === props.module)?.tryPath
  return path && !props.hideTry && loaded.value?.phase === 'ok' ? path(props.datasetId, props.number) : null
})
const device = ref('cpu')
const deviceOptions = computed<SegmentedOption<string>[]>(() =>
  deviceList.value.map((item) => ({ value: item.key, label: item.key })),
)
const busy = ref(false)
const error = ref<string | null>(null)

onMounted(() => {
  startLoadedPolling()
  device.value = defaultDevice()
})
// 장치 목록이 늦게 오면 그때 처음 고를 장치를 정한다.
watch(deviceList, () => {
  if (!deviceList.value.some((item) => item.key === device.value)) device.value = defaultDevice()
})

// 로드됨 줄의 값: 장치 · 메모리 · 불러온 초
const facts = computed(() => {
  const item = loaded.value
  if (!item) return ''
  const parts = [item.device]
  if (item.memory_bytes) parts.push(fileSize(item.memory_bytes))
  if (item.load_seconds !== null) parts.push(`${item.load_seconds.toFixed(1)}초`)
  return parts.join(' · ')
})

async function run(action: () => Promise<void>): Promise<void> {
  busy.value = true
  error.value = null
  try {
    await action()
  } catch (failure) {
    error.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div
    v-if="done"
    class="grid gap-1.5 text-ui"
    :class="
      compact
        ? ''
        : [
            'rounded-[10px] border px-3 py-2',
            tone === 'ok'
              ? 'border-[color-mix(in_oklab,var(--success)_30%,var(--border))] bg-[color-mix(in_oklab,var(--success)_7%,var(--card))]'
              : 'bg-card',
          ]
    "
    data-load-bar
    :data-load-phase="loaded?.phase ?? (hasFiles ? 'off' : 'no_files')"
  >
    <div class="flex flex-wrap items-center gap-x-2 gap-y-1.5">
      <span
        class="size-2 shrink-0 rounded-full"
        :class="{
          'bg-success': tone === 'ok',
          'bg-primary': tone === 'busy',
          'bg-danger': tone === 'bad',
          'ring-[1.5px] ring-border-strong ring-inset': tone === 'off',
        }"
      />
      <template v-if="loaded">
        <b class="font-semibold">{{ loaded.phase_text }}</b>
        <span v-if="tone === 'ok' && !compact" class="text-muted-foreground">· {{ facts }}</span>
        <LoaderCircle v-else-if="tone === 'busy'" class="size-3.5 animate-spin text-primary" />
      </template>
      <span v-else-if="!hasFiles" class="text-muted-foreground">{{ compact ? '파일 없음' : '파일 없음 · 로드할 수 없음' }}</span>
      <span v-else class="text-muted-foreground">언로드됨</span>

      <span class="ml-auto flex flex-wrap items-center gap-1.5">
        <template v-if="loaded">
          <Button v-if="tryTo" variant="quiet" size="xs" as-child>
            <RouterLink :to="tryTo" data-action="load-try"><FlaskConical />써 보기</RouterLink>
          </Button>
          <Button
            variant="outline"
            size="xs"
            :disabled="busy"
            data-action="unload"
            @click="run(() => unloadModel(datasetId, number))"
          >
            <LoaderCircle v-if="busy" class="animate-spin" /><Download v-else />언로드
          </Button>
        </template>
        <template v-else>
          <Segmented v-if="hasFiles && !compact && deviceOptions.length > 1" v-model="device" :options="deviceOptions" label="로드할 장치" />
          <Button
            :variant="hasFiles && !compact ? 'default' : 'outline'"
            size="xs"
            :disabled="!hasFiles || busy"
            data-action="load"
            @click="run(() => loadModel(datasetId, number, device))"
          >
            <LoaderCircle v-if="busy" class="animate-spin" /><Upload v-else />로드
          </Button>
        </template>
      </span>
    </div>
    <span v-if="loaded && tone === 'bad' && loaded.detail" class="text-meta text-danger-ink">{{ loaded.detail }}</span>
    <span v-if="error" class="text-meta text-danger-ink" data-load-error>{{ error }}</span>
  </div>
</template>
