// 스튜디오의 주소(#/studio…). DENT와 따로 된 페이지라 meta.shell = 'bare'로 DENT 틀(사이드바) 없이 StudioLayout이 자기 틀을 그린다.
// main.ts가 이 목록을 라우터에 넘긴다(system은 스튜디오를 모른다).
import { KeyRound, List, UserCheck } from '@lucide/vue'
import type { RouteRecordRaw } from 'vue-router'

import EmptyPage from '@/studio/pages/EmptyPage.vue'
import FlowsPage from '@/studio/pages/FlowsPage.vue'
import ModelsPage from '@/studio/pages/ModelsPage.vue'
import RequestPage from '@/studio/pages/RequestPage.vue'
import StudioLayout from '@/studio/StudioLayout.vue'

export const studioRoutes: RouteRecordRaw[] = [
  {
    path: '/studio',
    component: StudioLayout,
    meta: { shell: 'bare' },
    children: [
      { path: '', name: 'studio-flows', component: FlowsPage },
      { path: 'new', name: 'studio-request', component: RequestPage },
      {
        path: 'runs',
        name: 'studio-runs',
        component: EmptyPage,
        props: { title: '실행 기록', icon: List, note: '배포한 워크플로우가 불리면 쌓임 · 입력 · 라벨 · 확률 · 길 · 시간' },
      },
      {
        path: 'review',
        name: 'studio-review',
        component: EmptyPage,
        props: { title: '사람 확인', icon: UserCheck, note: '문턱 아래 · 사람이 넣은 것 → 라벨 고르기' },
      },
      { path: 'models', name: 'studio-models', component: ModelsPage },
      {
        path: 'keys',
        name: 'studio-keys',
        component: EmptyPage,
        props: { title: '키', icon: KeyRound, note: '배포한 워크플로우를 부를 때 씀 · 화면에는 앞뒤 4글자만' },
      },
    ],
  },
]
