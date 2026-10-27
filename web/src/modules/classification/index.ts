// 분류 모듈: 문장 한 건에 라벨 하나를 단 학습 데이터. system에 이 모양(DentModule)으로 내놓는다.
import { Plus } from '@lucide/vue'

import type { DentModule } from '@/system/module'

import { notifyAnalysisFinished } from '@/modules/classification/analysisEvents'
import {
  compareTrainedModels,
  getRecord,
  startMap,
  trainedModelAgreement,
  trainedModelItems,
  updateRecord,
} from '@/modules/classification/api'
import { loadDatasets } from '@/modules/classification/datasets'
import HomeSection from '@/modules/classification/HomeSection.vue'
import { PHASE_NAMES } from '@/modules/classification/map/useSemanticMap'
import RecentCard from '@/modules/classification/RecentCard.vue'
import { routes } from '@/modules/classification/routes'
import SidebarSection from '@/modules/classification/SidebarSection.vue'

const classification: DentModule = {
  id: 'classification',
  name: '분류',
  routes,
  SidebarSection,
  HomeSection,
  RecentCard,
  commands: [{ label: '새 데이터셋 가져오기', icon: Plus, to: '/classification/new' }],
  jobKinds: {
    // 가져오기는 끝나면(실패해도) 원본을 지우므로 다시 할 수 없다. 새로 가져온다.
    import: { name: '가져오기' },
    // 도우미 실행 · 허락 뒤 새 문장 만들기. 다시 하기는 도우미 창의 [다시 시작]으로 한다.
    helper: { name: '도우미' },
    helper_generate: { name: '도우미 새 문장' },
    // 학습 도우미의 학습 · 자동 개선. 단계 이름('학습 #2' · '틀린 것 나누기' …)은 백엔드가 적는다. 다시 하기는 학습 화면의 [새 학습]으로 한다.
    train: { name: '학습 도우미' },
    // 내보내기는 창에서 다시 만든다.
    export: { name: '내보내기', phases: { writing: '쓰기' } },
    map: {
      name: '뜻 분석',
      phases: PHASE_NAMES,
      // 다시 하면 캐시에 남은 임베딩은 건너뛰고 이어서 계산한다.
      retry: async (job) => {
        if (job.dataset_id !== null) await startMap(job.dataset_id)
      },
    },
  },
  // 가져오기가 끝나면 새 데이터셋 · 건수가 사이드바와 홈에 보이게 목록을 다시 읽는다.
  // 뜻 분석이 끝나면 제안 탭 이름 옆 대기 수를 다시 읽게 알린다.
  onJobFinished: (job) => {
    if (job.kind === 'import') void loadDatasets()
    if (job.kind === 'map') notifyAnalysisFinished(job)
  },
  // 모델 화면의 [데이터셋]은 학습 모드의 모델 탭으로 간다.
  modelsPath: (datasetId) => `/classification/${datasetId}/training/models`,
  // 모델 화면의 리더보드: 두 판 견주기 · 1위와 견줘 권함 · 문장으로 보기(라벨 바꾸기, 데이터 탭에서 그 문장 열기)
  versions: {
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
  },
}

export default classification
