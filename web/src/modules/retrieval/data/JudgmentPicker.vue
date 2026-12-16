<!-- 임베딩이나 순위가 없어도 질문별로 문서를 검색해 새 판정을 추가할 수 있다. -->
<script setup lang="ts">
import { Search } from '@lucide/vue'
import { computed, ref, watch } from 'vue'

import { fmt } from '@/system/format'
import { errorMessage, isAbortError } from '@/system/http'
import { Button } from '@/system/ui/button'
import { Input } from '@/system/ui/input'

import { listDocuments } from '@/modules/retrieval/api'
import type { DocumentPageRead, DocumentRead, QueryDetailRead, RankedDocumentRead } from '@/modules/retrieval/types'

const props = defineProps<{ detail: QueryDetailRead; busy: boolean }>()
const emit = defineEmits<{ judge: [item: RankedDocumentRead, grade: number] }>()
const size = 5
const open = ref(false)
const keyword = ref('')
const offset = ref(0)
const page = ref<DocumentPageRead | null>(null)
const error = ref<string | null>(null)
const known = computed(
  () =>
    new Map(
      [...props.detail.ranked, ...props.detail.outside]
        .filter((item) => item.grade !== null)
        .map((item) => [item.document.id, item]),
    ),
)

watch(keyword, () => {
  offset.value = 0
})
watch([open, keyword, offset], ([enabled, term, start], _prev, cleanup) => {
  page.value = null
  error.value = null
  if (!enabled) return
  const controller = new AbortController()
  const timer = setTimeout(
    async () => {
      try {
        const result = await listDocuments(
          props.detail.query.dataset_id,
          {
            q: term.trim() || null,
            status: 'active',
            limit: size,
            offset: start,
          },
          controller.signal,
        )
        if (!controller.signal.aborted) page.value = result
      } catch (err) {
        if (!isAbortError(err)) error.value = errorMessage(err)
      }
    },
    term ? 250 : 0,
  )
  cleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
})

function add(row: DocumentRead, grade: number) {
  if (known.value.has(row.id)) return
  emit(
    'judge',
    {
      document: { id: row.id, title: row.title, snippet: row.text.slice(0, 120), token_count: row.token_count },
      grade: null,
      source: null,
      conflict: false,
      rank: null,
      similarity: null,
      flag: null,
      decision_model_probability: null,
    },
    grade,
  )
}
</script>

<template>
  <div class="mb-2 space-y-2">
    <Button
      type="button"
      variant="outline"
      size="sm"
      :aria-expanded="open"
      data-action="find-judgment"
      @click="open = !open"
    >
      <Search />{{ open ? '문서 검색 닫기' : '문서 찾아 정답·오답 추가' }}
    </Button>
    <div v-if="open" class="space-y-2 rounded-lg border bg-muted/30 p-2 text-ui">
      <Input v-model="keyword" placeholder="문서 제목 또는 본문 검색" aria-label="문서 제목 또는 본문 검색" />
      <p v-if="error" role="alert" class="text-danger-ink">{{ error }}</p>
      <p v-else-if="!page" role="status">검색 중…</p>
      <p v-else-if="!page.items.length">일치하는 문서가 없습니다.</p>
      <template v-else>
        <div v-for="doc in page.items" :key="doc.id" class="space-y-1 border-b pb-2">
          <details>
            <summary class="cursor-pointer break-words">
              {{ doc.title || doc.text.slice(0, 60) }} · #{{ doc.id }}
            </summary>
            <p class="max-h-48 overflow-auto py-2 break-words whitespace-pre-wrap text-muted-foreground">
              {{ doc.text }}
            </p>
          </details>
          <span v-if="known.has(doc.id)" class="text-muted-foreground">
            {{
              known.get(doc.id)?.conflict
                ? '판정 충돌 · 아래에서 검토하세요'
                : known.get(doc.id)?.grade
                  ? '이미 정답으로 지정됨'
                  : '이미 오답으로 지정됨'
            }}
          </span>
          <div v-else class="flex gap-2">
            <Button size="xs" type="button" variant="outline" :disabled="busy" @click="add(doc, 1)">정답으로</Button>
            <Button size="xs" type="button" variant="outline" :disabled="busy" @click="add(doc, 0)">오답으로</Button>
          </div>
        </div>
        <div class="flex items-center justify-between">
          <Button size="xs" type="button" variant="quiet" :disabled="!offset" @click="offset -= size">이전</Button>
          <span>{{ fmt(offset + 1) }}~{{ fmt(offset + page.items.length) }} / {{ fmt(page.total) }}</span>
          <Button
            size="xs"
            type="button"
            variant="quiet"
            :disabled="offset + size >= page.total"
            @click="offset += size"
            >다음</Button
          >
        </div>
      </template>
    </div>
  </div>
</template>
