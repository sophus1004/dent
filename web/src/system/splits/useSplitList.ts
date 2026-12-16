// 데이터셋의 분할 목록(이름 · 수)을 화면 어디서나 같게 읽는다: 패널의 [옮기기] · 데이터 탭 거르기.
// 분할이 바뀌었다는 알림(splitsChanged)이 오면 다시 읽는다.
import { computed, ref, watch, type Ref } from 'vue'

import { splitChanges } from '@/system/splits/words'
import type { SplitApi, SplitRead } from '@/system/types'

/** 데이터셋의 분할 목록. 실패하면 빈 목록(거르기 · 옮기기만 비고 화면은 그대로). */
export function useSplitList(api: SplitApi, datasetId: Ref<number>) {
  const splits = ref<SplitRead[]>([])
  const unassigned = ref(0)
  let controller: AbortController | null = null

  async function load(): Promise<void> {
    controller?.abort()
    if (datasetId.value <= 0) {
      splits.value = []
      return
    }
    controller = new AbortController()
    try {
      const body = await api.get(datasetId.value, controller.signal)
      splits.value = body.splits
      unassigned.value = body.unassigned
    } catch (failure) {
      if ((failure as Error).name !== 'AbortError') splits.value = []
    }
  }

  watch([datasetId, () => splitChanges(datasetId.value)], () => void load(), { immediate: true })

  const byId = computed(() => new Map(splits.value.map((split) => [split.id, split])))
  return { splits, unassigned, byId, reload: load }
}
