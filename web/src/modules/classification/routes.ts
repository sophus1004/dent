// 분류 모듈의 화면 주소. 모두 /classification으로 시작한다(#/classification/...).
//   #/classification/new               새 데이터셋 가져오기. ?source=file 또는 ?source=huggingface로 가져올 곳을 미리 고른다.
//   #/classification/<id>              데이터셋 화면. 첫 탭인 진단으로 보낸다.
//   #/classification/<id>/add          데이터 추가: 가져오기 네 단계로 이 데이터셋에 더한다(ImportPage).
//   #/classification/<id>/diagnosis    진단 탭
//   #/classification/<id>/data         데이터 탭. 거르기 · 쪽 · 연 문장은 주소 뒤 ?에 둔다(data/filters.ts).
//   #/classification/<id>/suggestions  제안 탭
//   #/classification/<id>/labels       라벨 탭
//   #/classification/<id>/trash        휴지통 탭. 쪽은 ?page=
//   #/classification/<id>/imports      가져온 기록 탭
//   학습 모드 (머리 줄의 [데이터 | 학습 | 모델]로 오간다, meta.mode = 'training'): 학습을 돌린다.
//   #/classification/<id>/training         진행 탭(학습 준비 · 자동 개선 · 판 목록). 고른 판은 ?model=
//   #/classification/<id>/training/eval    평가셋 탭(잠근 평가셋과 판의 예측)
//   모델 모드 (meta.mode = 'models'): 학습한 결과(판)를 보고 쓰고 지운다.
//   #/classification/<id>/models           판 탭(이 데이터의 리더보드, 줄을 누르면 판 자세히: 로드 · 지우기 · 곡선 · 헷갈린 쌍 · 라벨별 · 설정)
//   #/classification/<id>/models/wrong     틀린 것 탭. 판은 ?model=, 칸은 ?bucket=(data · model · unsure)
//   #/classification/<id>/models/try       써 보기 탭(판을 로드해 문장 하나를 추론, ?model=)
//   옛 주소 training/models · training/wrong · training/try는 새 주소로 보낸다(? 뒤는 그대로).
// 번호가 숫자가 아니면 '없는 화면'으로 간다.
import type { RouteRecordRaw } from 'vue-router'

import DataTab from '@/modules/classification/pages/DataTab.vue'
import DatasetLayout from '@/modules/classification/pages/DatasetLayout.vue'
import DiagnosisTab from '@/modules/classification/pages/DiagnosisTab.vue'
import ImportPage from '@/modules/classification/pages/ImportPage.vue'
import ImportsTab from '@/modules/classification/pages/ImportsTab.vue'
import LabelsTab from '@/modules/classification/pages/LabelsTab.vue'
import SuggestionsTab from '@/modules/classification/pages/SuggestionsTab.vue'
import ModelsTab from '@/modules/classification/pages/ModelsTab.vue'
import ModelsTryTab from '@/modules/classification/pages/ModelsTryTab.vue'
import TrainingRunTab from '@/modules/classification/pages/TrainingRunTab.vue'
import TrainingWrongTab from '@/modules/classification/pages/TrainingWrongTab.vue'
import TrashTab from '@/modules/classification/pages/TrashTab.vue'

// 학습 · 모델 모드의 탭 표시 (DatasetLayout이 머리 · 탭 · 도우미를 그 모드로 바꾼다)
const TRAINING = { mode: 'training' }
const MODELS = { mode: 'models' }

export const routes: RouteRecordRaw[] = [
  { path: '/classification/new', name: 'classification-new', component: ImportPage },
  { path: '/classification/:datasetId(\\d+)/add', name: 'classification-add', component: ImportPage },
  {
    path: '/classification/:datasetId(\\d+)',
    component: DatasetLayout,
    children: [
      { path: '', name: 'classification-dataset', redirect: { name: 'classification-diagnosis' } },
      { path: 'diagnosis', name: 'classification-diagnosis', component: DiagnosisTab },
      { path: 'data', name: 'classification-data', component: DataTab },
      { path: 'suggestions', name: 'classification-suggestions', component: SuggestionsTab },
      { path: 'labels', name: 'classification-labels', component: LabelsTab },
      { path: 'trash', name: 'classification-trash', component: TrashTab },
      { path: 'imports', name: 'classification-imports', component: ImportsTab },
      { path: 'training', name: 'classification-training', component: TrainingRunTab, meta: TRAINING },
      {
        path: 'training/eval',
        name: 'classification-training-eval',
        component: TrainingWrongTab,
        props: { mode: 'eval' },
        meta: TRAINING,
      },
      { path: 'models', name: 'classification-models', component: ModelsTab, meta: MODELS },
      {
        path: 'models/wrong',
        name: 'classification-models-wrong',
        component: TrainingWrongTab,
        props: { mode: 'wrong' },
        meta: MODELS,
      },
      { path: 'models/try', name: 'classification-models-try', component: ModelsTryTab, meta: MODELS },
      {
        path: 'training/models',
        redirect: (to) => ({ name: 'classification-models', params: to.params, query: to.query }),
      },
      {
        path: 'training/wrong',
        redirect: (to) => ({ name: 'classification-models-wrong', params: to.params, query: to.query }),
      },
      {
        path: 'training/try',
        redirect: (to) => ({ name: 'classification-models-try', params: to.params, query: to.query }),
      },
    ],
  },
]
