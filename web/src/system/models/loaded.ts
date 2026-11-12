// 로드한 판(메모리에 로드한 학습한 판)의 상태를 화면 어디서나 같은 값으로 읽는다: 사이드바 '모델' 점 · 모델 화면 · 판 자세히 ·
// 그래프 · 스튜디오. 서버(GET /models/loaded)에 묻고, 띄우거나 불러오는 판이 있으면 1.5초, 없으면 10초마다 다시 묻는다.
// 처음 쓰는 곳이 묻기를 시작한다. 로드 · 언로드는 서버에 적은 뒤 바로 다시 읽는다(관리 프로세스가 몇 초 안에 서버를 띄움).
import { computed, ref } from 'vue'

import { getDevices, getLoaded, loadVersion, unloadVersion } from '@/system/api'
import type { DeviceRead, LoadedRead, LoadPhase } from '@/system/types'

// 띄우거나 불러오는 판이 있을 때 · 없을 때 다시 묻는 간격(밀리초)
const BUSY_POLL_MS = 1500
const IDLE_POLL_MS = 10_000
// 곧 바뀔 단계(짧게 다시 묻는다)
const BUSY_PHASES: LoadPhase[] = ['starting', 'loading']

// 로드한 판(로드한 순서) · 로드할 수 있는 최대 수 · 이 PC의 장치
export const loadedItems = ref<LoadedRead[]>([])
export const maxLoaded = ref(0)
export const deviceList = ref<DeviceRead[]>([])

let timer: ReturnType<typeof setTimeout> | undefined
let isStarted = false

/** 서버에 다시 묻는다. 실패하면(서버가 잠깐 바쁨) 지난 값을 둔다. */
export async function refreshLoaded(): Promise<void> {
  try {
    const body = await getLoaded()
    loadedItems.value = body.items
    maxLoaded.value = body.max_loaded
  } catch {
    // 다음 차례에 다시 묻는다.
  }
  clearTimeout(timer)
  const isBusy = loadedItems.value.some((item) => BUSY_PHASES.includes(item.phase))
  timer = setTimeout(() => void refreshLoaded(), isBusy ? BUSY_POLL_MS : IDLE_POLL_MS)
}

/** 묻기를 시작한다(한 번만). 장치 목록도 한 번 읽는다. */
export function startLoadedPolling(): void {
  if (isStarted) return
  isStarted = true
  void refreshLoaded()
  void getDevices()
    .then((devices) => (deviceList.value = devices))
    .catch(() => undefined)
}

/** 판 기록 번호로 로드한 판을 찾는다. 로드되어 있지 않으면 null. */
export function loadedOf(modelId: number): LoadedRead | null {
  return loadedItems.value.find((item) => item.model_id === modelId) ?? null
}

/** 판을 로드하고 다시 읽는다. 실패하면 ApiError(한국어 문장)를 던진다. */
export async function loadModel(datasetId: number, number: number, device: string): Promise<void> {
  await loadVersion(datasetId, number, device)
  await refreshLoaded()
}

/** 판을 언로드하고 다시 읽는다. */
export async function unloadModel(datasetId: number, number: number): Promise<void> {
  await unloadVersion(datasetId, number)
  await refreshLoaded()
}

// 로드한 판 수 · 장치 메모리 합(바이트, 아는 것만)
export const loadedCount = computed(() => loadedItems.value.length)
export const loadedMemory = computed(() => loadedItems.value.reduce((sum, item) => sum + (item.memory_bytes ?? 0), 0))

/** 처음 고를 장치: GPU가 있으면 첫 GPU, 없으면 CPU. */
export function defaultDevice(): string {
  return (deviceList.value.find((device) => device.is_gpu) ?? deviceList.value[0])?.key ?? 'cpu'
}

/** 단계의 색(점): 로드됨 초록 · 띄우거나 불러오는 중 보라 · 실패 · 멈춤 빨강 · 그 밖 회색. */
export function phaseTone(phase: LoadPhase): 'ok' | 'busy' | 'bad' | 'off' {
  if (phase === 'ok') return 'ok'
  if (BUSY_PHASES.includes(phase)) return 'busy'
  if (phase === 'failed' || phase === 'stopped') return 'bad'
  return 'off'
}
