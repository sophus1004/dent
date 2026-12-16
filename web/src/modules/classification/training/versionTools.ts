// 모델 모드 버전 탭의 리더보드에 넘기는 견주기 도구: 두 버전 견주기 · 1위와 견줘 권함 · 문장으로 보기
// (라벨 바꾸기, 데이터 탭에서 그 문장 열기). 시스템 리더보드 부품이 받는 모양(ModuleVersionTools)이다.
import type { ModuleVersionTools } from '@/system/module'

import {
  compareTrainedModels,
  getRecord,
  trainedModelAgreement,
  trainedModelItems,
  updateRecord,
} from '@/modules/classification/api'

export const versionTools: ModuleVersionTools = {
  compare: compareTrainedModels,
  agreement: trainedModelAgreement,
  itemName: '문장',
  items: trainedModelItems,
  relabel: async (recordId, labelId) => {
    // 수정 번호를 읽어 함께 보낸다(그사이 다른 곳에서 고쳤으면 409)
    const record = await getRecord(recordId)
    await updateRecord(recordId, { label_id: labelId, row_version: record.row_version })
  },
  itemPath: (datasetId, recordId) => `/classification/${datasetId}/data?record=${recordId}`,
}
