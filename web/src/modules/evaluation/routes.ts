// 평가 모듈의 화면 주소. 모두 /evaluation으로 시작한다(#/evaluation/...).
//   #/evaluation/new               새 데이터셋 가져오기. ?source=file 또는 ?source=huggingface로 가져올 곳을 미리 고른다.
//   #/evaluation/<id>              데이터셋 화면. 첫 탭인 진단으로 보낸다.
//   #/evaluation/<id>/add          데이터 추가: 실행 기록 · 대조할 학습 데이터를 이 데이터셋에 더한다(ImportPage).
//   #/evaluation/<id>/diagnosis    진단 탭. ?stage=1|2 이면 그 단계 카드를 보인다.
//   #/evaluation/<id>/review       검토(진단 탭 아래): ?check=<검사>의 문제를 한 건씩 보고 판정 · 결정한다.
//   #/evaluation/<id>/data         데이터 탭. 거르기 · 쪽 · 연 실행은 주소 뒤 ?에 둔다(data/filters.ts).
//   #/evaluation/<id>/validation   채점기 검증 탭
//   #/evaluation/<id>/trash        휴지통 탭 (평가에서 뺀 과제)
//   #/evaluation/<id>/imports      가져온 기록 탭
// 번호가 숫자가 아니면 '없는 화면'으로 간다.
import type { RouteRecordRaw } from 'vue-router'

import DataTab from '@/modules/evaluation/pages/DataTab.vue'
import DatasetLayout from '@/modules/evaluation/pages/DatasetLayout.vue'
import DiagnosisTab from '@/modules/evaluation/pages/DiagnosisTab.vue'
import ImportPage from '@/modules/evaluation/pages/ImportPage.vue'
import ImportsTab from '@/modules/evaluation/pages/ImportsTab.vue'
import ReviewPage from '@/modules/evaluation/pages/ReviewPage.vue'
import TrashTab from '@/modules/evaluation/pages/TrashTab.vue'
import ValidationTab from '@/modules/evaluation/pages/ValidationTab.vue'

export const routes: RouteRecordRaw[] = [
  { path: '/evaluation/new', name: 'evaluation-new', component: ImportPage },
  { path: '/evaluation/:datasetId(\\d+)/add', name: 'evaluation-add', component: ImportPage },
  {
    path: '/evaluation/:datasetId(\\d+)',
    component: DatasetLayout,
    children: [
      { path: '', name: 'evaluation-dataset', redirect: { name: 'evaluation-diagnosis' } },
      { path: 'diagnosis', name: 'evaluation-diagnosis', component: DiagnosisTab },
      { path: 'review', name: 'evaluation-review', component: ReviewPage },
      { path: 'data', name: 'evaluation-data', component: DataTab },
      { path: 'validation', name: 'evaluation-validation', component: ValidationTab },
      { path: 'trash', name: 'evaluation-trash', component: TrashTab },
      { path: 'imports', name: 'evaluation-imports', component: ImportsTab },
    ],
  },
]
