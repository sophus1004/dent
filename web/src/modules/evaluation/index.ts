// 평가 모듈: 도구를 쓰는 에이전트의 실행 기록을 시험지(과제 · 사람 정답)와 채점기 학습 데이터로 정리한다.
// system에 이 모양(DentModule)으로 내놓는다.
import { Plus } from '@lucide/vue'

import type { DentModule } from '@/system/module'

import { startAnalysis } from '@/modules/evaluation/api'
import { ANALYSIS_PHASE_NAMES } from '@/modules/evaluation/analysis'
import { loadDatasets } from '@/modules/evaluation/datasets'
import HomeSection from '@/modules/evaluation/HomeSection.vue'
import { notifyJobFinished } from '@/modules/evaluation/jobEvents'
import RecentCard from '@/modules/evaluation/RecentCard.vue'
import { routes } from '@/modules/evaluation/routes'
import SidebarSection from '@/modules/evaluation/SidebarSection.vue'

const evaluation: DentModule = {
  id: 'evaluation',
  name: '평가',
  routes,
  SidebarSection,
  HomeSection,
  RecentCard,
  commands: [{ label: '평가 데이터셋 가져오기', icon: Plus, to: '/evaluation/new' }],
  jobKinds: {
    // 가져오기는 끝나면(실패해도) 원본을 지우므로 다시 할 수 없다. 새로 가져온다.
    import: { name: '가져오기' },
    analysis: {
      name: '분석',
      phases: ANALYSIS_PHASE_NAMES,
      // 다시 하면 캐시에 남은 임베딩은 건너뛰고 이어서 계산한다.
      retry: async (job) => {
        if (job.dataset_id !== null) await startAnalysis(job.dataset_id)
      },
    },
    // 도우미 실행(AI로 고치기 포함). 다시 하기는 도우미 창의 [다시 시작]으로 한다.
    helper: { name: '도우미' },
    export: { name: '내보내기', phases: { writing: '쓰기' } },
  },
  // 가져오기가 끝나면 새 데이터셋 · 수가 사이드바와 홈에 보이게 목록을 다시 읽는다.
  // 그 밖의 작업이 끝나면 데이터셋 화면(머리 · 진단)이 다시 읽게 알린다.
  onJobFinished: (job) => {
    if (job.kind === 'import') void loadDatasets()
    notifyJobFinished(job)
  },
}

export default evaluation
