// 생성 모듈의 화면 주소. 모두 /generation으로 시작한다(#/generation/...).
//   #/generation/new              새 데이터셋 가져오기. ?source=file 또는 ?source=huggingface로 가져올 곳을 미리 고른다.
//   #/generation/<id>             데이터셋 화면. 첫 탭인 진단으로 보낸다.
//   #/generation/<id>/add         데이터 추가: 가져오기 네 단계로 이 데이터셋에 더한다(ImportPage).
//   #/generation/<id>/diagnosis   진단 탭. ?stage=1|2 이면 그 단계 카드를 보인다.
//   #/generation/<id>/review      검토(진단 탭 아래): ?check=<검사>의 문제를 한 건씩 보고 결정한다.
//   #/generation/<id>/data        데이터 탭. 거르기 · 쪽 · 연 대화는 주소 뒤 ?에 둔다(data/filters.ts).
//   #/generation/<id>/trash       휴지통 탭
//   #/generation/<id>/imports     가져온 기록 탭
// 번호가 숫자가 아니면 '없는 화면'으로 간다.
import type { RouteRecordRaw } from 'vue-router'

const DataTab = () => import('@/modules/generation/pages/DataTab.vue')
const DatasetLayout = () => import('@/modules/generation/pages/DatasetLayout.vue')
const DiagnosisTab = () => import('@/modules/generation/pages/DiagnosisTab.vue')
const ImportPage = () => import('@/modules/generation/pages/ImportPage.vue')
const ImportsTab = () => import('@/modules/generation/pages/ImportsTab.vue')
const ReviewPage = () => import('@/modules/generation/pages/ReviewPage.vue')
const TrashTab = () => import('@/modules/generation/pages/TrashTab.vue')

export const routes: RouteRecordRaw[] = [
  { path: '/generation/new', name: 'generation-new', component: ImportPage },
  { path: '/generation/:datasetId(\\d+)/add', name: 'generation-add', component: ImportPage },
  {
    path: '/generation/:datasetId(\\d+)',
    component: DatasetLayout,
    children: [
      {
        path: 'work',
        name: 'generation-work',
        component: () => import('@/system/pages/DatasetWorkPage.vue'),
        props: {
          steps:
            '대화 구조와 중복 지시, 개인정보, 도구 호출 형식을 점검합니다. 데이터 유형에 따라 응답과 선호 쌍도 확인합니다.',
          tasks: [
            {
              title: '문제별 직접 검토',
              detail: '진단에서 발견된 대화를 한 건씩 확인하고 처리합니다.',
              path: 'review',
            },
            { title: '대화 원문 확인', detail: '메시지와 응답을 직접 열어 검토합니다.', path: 'data' },
            { title: '의미 지도', detail: '내용이 가까운 대화를 찾아 비교합니다.', path: 'data?view=map' },
          ],
          offlineRules: false,
        },
      },
      {
        path: 'activity',
        name: 'generation-activity',
        component: () => import('@/system/pages/DatasetActivityPage.vue'),
      },
      { path: '', name: 'generation-dataset', redirect: { name: 'generation-diagnosis' } },
      { path: 'diagnosis', name: 'generation-diagnosis', component: DiagnosisTab },
      { path: 'review', name: 'generation-review', component: ReviewPage },
      { path: 'data', name: 'generation-data', component: DataTab },
      { path: 'trash', name: 'generation-trash', component: TrashTab },
      { path: 'imports', name: 'generation-imports', component: ImportsTab },
    ],
  },
]
