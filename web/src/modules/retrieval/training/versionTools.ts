// 모델 모드 버전 탭의 리더보드에 넘기는 검색 견주기 도구: 두 버전 견주기 · 1위와 견줘 권함 · 질의로 보기
// (모든 버전이 같은 다른 문서를 1위로 고른 질의 = 판정 의심 → 그 문서를 정답으로 붙이기, 데이터 탭에서 그 질의 열기).
// 맞혔는지는 '1위가 정답인가'로 잰다(백엔드 retrieval/comparing.py). 시스템 리더보드 부품이 받는 모양(ModuleVersionTools)이다.
import type { ModuleVersionTools } from '@/system/module'

import { compareTrainedModels, setJudgment, trainedModelAgreement, trainedModelItems } from '@/modules/retrieval/api'

// 정답으로 붙일 때의 등급(1~3 가운데 가장 낮은 정답)
const POSITIVE_GRADE = 1

export const versionTools: ModuleVersionTools = {
  compare: compareTrainedModels,
  agreement: trainedModelAgreement,
  itemName: '질의',
  items: trainedModelItems,
  // 질의 번호 · 1위 문서 번호 → 그 쌍을 정답으로 판정한다
  relabel: async (queryId, documentId) => {
    await setJudgment(queryId, documentId, POSITIVE_GRADE)
  },
  itemPath: (datasetId, queryId) => `/retrieval/${datasetId}/data?open=${queryId}`,
  suspectName: '판정 의심',
  relabelText: () => '1위 문서를 정답으로',
  // 검색 학습은 평가 질의만 잰다(교차 검증 예측이 없다)
  hasTrainSet: false,
}
