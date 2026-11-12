// 작업 실행기의 바탕: 어디서든 설정 › 작업 실행기로 가는 길(홈의 시스템 칸 · 설정 › 상태의 작업 실행기 줄),
// 번호마다 상태 낱말과 색.
import { openSettings } from '@/system/settings'
import type { WorkerSlotState } from '@/system/types'

/** 설정 › 작업 실행기를 연다. */
export function openWorkerSettings(): void {
  openSettings('workers')
}

// 번호마다 상태: 낱말과 글자색
export const SLOT_STATES: Record<WorkerSlotState, { word: string; class: string }> = {
  running: { word: '실행 중', class: 'text-success-ink' },
  starting: { word: '띄우는 중', class: 'text-muted-foreground' },
  draining: { word: '끝나면 종료', class: 'text-warning-ink' },
  restarting: { word: '다시 띄우는 중', class: 'text-warning-ink' },
  failed: { word: '멈춤', class: 'text-danger-ink' },
  stopped: { word: '종료됨', class: 'text-muted-foreground' },
}
