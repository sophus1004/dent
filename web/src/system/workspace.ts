// 모듈별 목록을 한 곳에 모은다. 브라우저에는 즐겨찾기와 마지막으로 연 화면의 경로만 남긴다.
import { useStorage } from '@vueuse/core'
import { computed } from 'vue'
import { workspaceRows } from '@/system/workspaceRows'
import { useModules } from '@/system/module'

export const pinned = useStorage<string[]>('dent-pinned-datasets', [])
export const recent = useStorage('dent-last-dataset', '')

export function togglePin(path: string) {
  pinned.value = pinned.value.includes(path) ? pinned.value.filter((item) => item !== path) : [path, ...pinned.value]
}

export function useWorkspace() {
  const modules = useModules()
  const groups = computed(() =>
    modules.map((module) => ({
      module,
      rows: module.workspace.list(),
      failed: module.workspace.failed(),
    })),
  )
  const failed = computed(() => groups.value.filter((group) => group.failed).map((group) => group.module))
  const loading = computed(() => groups.value.some((group) => !group.rows && !group.failed))
  const datasets = computed(() => workspaceRows(groups.value))
  const favorites = computed(() => pinned.value.flatMap((path) => datasets.value.filter((d) => d.path === path)))
  return { modules, groups, datasets, favorites, failed, loading }
}
