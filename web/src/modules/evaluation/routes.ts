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

const DataTab = () => import('@/modules/evaluation/pages/DataTab.vue')
const DatasetLayout = () => import('@/modules/evaluation/pages/DatasetLayout.vue')
const DiagnosisTab = () => import('@/modules/evaluation/pages/DiagnosisTab.vue')
const ImportPage = () => import('@/modules/evaluation/pages/ImportPage.vue')
const ImportsTab = () => import('@/modules/evaluation/pages/ImportsTab.vue')
const ReviewPage = () => import('@/modules/evaluation/pages/ReviewPage.vue')
const TrashTab = () => import('@/modules/evaluation/pages/TrashTab.vue')
const ValidationTab = () => import('@/modules/evaluation/pages/ValidationTab.vue')

export const routes: RouteRecordRaw[] = [
  { path: '/evaluation/new', name: 'evaluation-new', component: ImportPage },
  { path: '/evaluation/:datasetId(\\d+)/add', name: 'evaluation-add', component: ImportPage },
  {
    path: '/evaluation/:datasetId(\\d+)',
    component: DatasetLayout,
    children: [
      {
        path: 'work',
        name: 'evaluation-work',
        component: () => import('@/system/pages/DatasetWorkPage.vue'),
        props: {
          steps: '중복 과제, 도구 호출 형식, 사람과 채점기의 판정 차이를 검토합니다.',
          tasks: [
            { title: '실행 결과 직접 검토', detail: '문제가 있는 실행을 한 건씩 확인하고 판정합니다.', path: 'review' },
            { title: '과제와 실행 확인', detail: '실행 기록과 사람의 정답을 비교합니다.', path: 'data' },
            {
              title: '채점기 검증',
              detail: '채점 결과와 사람의 판정이 얼마나 일치하는지 확인합니다.',
              path: 'validation',
            },
          ],
          offlineRules: false,
        },
      },
      {
        path: 'activity',
        name: 'evaluation-activity',
        component: () => import('@/system/pages/DatasetActivityPage.vue'),
      },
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
