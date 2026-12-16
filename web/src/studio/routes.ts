// 스튜디오의 주소. 스튜디오는 자기 페이지(/studio/)라 주소는 그 뒤의 # 뒤에 둔다(/studio/#/flows/3).
// 틀(머리)은 StudioApp → StudioLayout이 늘 그리고, 여기 화면은 그 본문에 들어간다.
import { KeyRound, List, UserCheck } from '@lucide/vue'
import { createRouter, createWebHashHistory, type Router, type RouteRecordRaw } from 'vue-router'

import EmptyPage from '@/studio/pages/EmptyPage.vue'
import FlowPage from '@/studio/pages/FlowPage.vue'
import FlowsPage from '@/studio/pages/FlowsPage.vue'
import ModelsPage from '@/studio/pages/ModelsPage.vue'
import RequestPage from '@/studio/pages/RequestPage.vue'

const routes: RouteRecordRaw[] = [
  { path: '/', name: 'studio-flows', component: FlowsPage },
  { path: '/new', name: 'studio-request', component: RequestPage },
  { path: '/flows/:id(\\d+)', name: 'studio-flow', component: FlowPage },
  {
    path: '/runs',
    name: 'studio-runs',
    component: EmptyPage,
    props: { title: '실행 기록', icon: List, note: '배포한 워크플로우가 불리면 쌓임 · 입력 · 라벨 · 확률 · 길 · 시간' },
  },
  {
    path: '/review',
    name: 'studio-review',
    component: EmptyPage,
    props: { title: '사람 확인', icon: UserCheck, note: '문턱 아래 · 사람이 넣은 것 → 라벨 고르기' },
  },
  { path: '/models', name: 'studio-models', component: ModelsPage },
  {
    path: '/keys',
    name: 'studio-keys',
    component: EmptyPage,
    props: { title: '키', icon: KeyRound, note: '배포한 워크플로우를 부를 때 씀 · 화면에는 앞뒤 4글자만' },
  },
  // 없는 주소는 워크플로우 목록으로 보낸다.
  { path: '/:pathMatch(.*)*', redirect: { name: 'studio-flows' } },
]

/** 스튜디오 화면들의 라우터를 만든다. */
export function createStudioRouter(): Router {
  return createRouter({
    history: createWebHashHistory(),
    routes,
    // 다른 화면으로 가면 맨 위부터 보여 준다. 같은 화면에서 주소 뒤 ?만 바뀌면(버전 고르기) 그대로 둔다.
    scrollBehavior: (to, from, savedPosition) => {
      if (savedPosition) return savedPosition
      return to.path === from.path ? false : { top: 0 }
    },
  })
}
