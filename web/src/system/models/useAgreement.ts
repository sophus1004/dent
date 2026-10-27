// 리더보드의 '1위와 비슷한 판': 판의 모듈이 평가셋 항목마다 1위와 견줘 정한다(DentModule.versions.agreement).
// 결론 줄의 권함과 그림의 빈 점(1위보다 나쁨)이 같은 값을 쓴다. 데이터 묶음이나 1위가 바뀌면 다시 묻는다.
// 모듈이 견주지 못한 판(함께 예측한 평가셋 항목이 없음)은 판정에 없다: 나쁨도 비슷함도 아니다.
import { onBeforeUnmount, type Ref, ref, watch } from 'vue'

import { errorMessage, isAbortError } from '@/system/http'
import type { DataGroup } from '@/system/models/board'
import type { ModuleVersionTools } from '@/system/module'
import type { GraphVersionRead } from '@/system/types'

export function useAgreement(
  group: Ref<DataGroup | null>,
  top: Ref<GraphVersionRead | null>,
  tools: Ref<ModuleVersionTools | null>,
): { verdicts: Ref<Map<number, boolean> | null>; error: Ref<string | null> } {
  // 판 번호 → 1위와 우연과 가를 수 없는지. 아직 모르거나 견주기가 없으면 null
  const verdicts = ref<Map<number, boolean> | null>(null)
  const error = ref<string | null>(null)
  let controller: AbortController | null = null

  async function load(): Promise<void> {
    controller?.abort()
    verdicts.value = null
    error.value = null
    const base = top.value
    if (!tools.value || !base || !group.value) return
    controller = new AbortController()
    const others = group.value.versions.filter((version) => version.status === 'done' && version.id !== base.id).map((version) => version.number)
    try {
      const rows = others.length ? await tools.value.agreement(base.dataset_id, base.number, others, controller.signal) : []
      verdicts.value = new Map(rows.map((row) => [row.number, row.same]))
    } catch (failure) {
      if (!isAbortError(failure)) error.value = errorMessage(failure)
    }
  }

  watch(() => [group.value?.key, group.value?.versions.length, top.value?.id, tools.value], load, { immediate: true })
  onBeforeUnmount(() => controller?.abort())
  return { verdicts, error }
}
