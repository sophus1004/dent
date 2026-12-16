// 이 데이터셋의 버전들(리더보드): 모델 그래프(GET /api/v1/models/graph)에서 이 데이터셋의 버전을 고르고, 부모 버전은 다른 데이터셋의
// 것도 찾을 수 있게 모든 버전을 byId에 둔다(이어 학습한 버전의 다시 만드는 시간을 부모까지 더한다).
// 모델 모드 버전 탭 · 버전 페이지가 쓴다. 학습 상태(useTraining)의 버전이 바뀌면(새 버전 · 끝남 ·
// 파일 지움) 다시 읽는다.
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { getGraph } from '@/system/api'
import { errorMessage, isAbortError } from '@/system/http'
import { dataGroups, topOf } from '@/system/models/board'
import type { GraphRead, GraphVersionRead } from '@/system/types'

import { useTraining } from '@/modules/retrieval/training/useTraining'

export function useBoard(datasetId: () => number) {
  const { state } = useTraining(datasetId)
  const graph = ref<GraphRead | null>(null)
  const error = ref<string | null>(null)
  let controller: AbortController | null = null

  // 학습 상태에서 버전이 바뀐 것을 알아보는 열쇠. 상태를 아직 못 읽었으면 null
  const signature = computed(() =>
    state.value
      ? state.value.models.map((model) => `${model.number}:${model.status}:${model.score}:${model.has_files}`).join(',')
      : null,
  )

  async function load(): Promise<void> {
    controller?.abort()
    controller = new AbortController()
    try {
      graph.value = await getGraph(controller.signal)
      error.value = null
    } catch (failure) {
      if (!isAbortError(failure)) error.value = errorMessage(failure)
    }
  }

  watch(
    [datasetId, signature],
    ([, key]) => {
      if (key !== null) void load()
    },
    { immediate: true },
  )
  onBeforeUnmount(() => controller?.abort())

  const versions = computed<GraphVersionRead[]>(
    () => graph.value?.versions.filter((version) => version.dataset_id === datasetId()) ?? [],
  )
  const byId = computed(() => new Map((graph.value?.versions ?? []).map((version) => [version.id, version])))
  // 데이터 묶음(같은 데이터 지문의 버전들), 가장 최근 묶음부터
  const groups = computed(() => dataGroups(versions.value))
  // 가장 최근 데이터의 1위(주 지표가 가장 큰 버전, 같으면 빠른 버전)
  const latestTop = computed(() => (groups.value[0] ? topOf(groups.value[0], byId.value) : null))
  const busy = computed(() => graph.value?.busy_dataset_ids.includes(datasetId()) ?? false)

  return { graph, error, versions, byId, groups, latestTop, busy, reload: load }
}
