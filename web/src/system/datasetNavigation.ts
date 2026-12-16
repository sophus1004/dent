// 기존 상세 주소를 작업별 탭에 묶는다. 특정 버전과 직접 검토도 상위 작업에 표시한다.
export function datasetSection(tab: string) {
  if (tab === 'model' || tab === 'models' || tab.startsWith('models-')) return 'models'
  if (['work', 'review', 'suggestions'].includes(tab)) return 'work'
  if (['diagnosis', 'labels', 'validation'].includes(tab)) return 'diagnosis'
  if (tab === 'training' || tab === 'activity') return tab
  return 'data'
}
