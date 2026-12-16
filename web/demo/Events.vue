<!-- 전체 작업과 데이터셋별 변경 내역 -->
<script setup>
import { computed, ref } from 'vue'
import { Download, History, Undo2, CircleCheck } from '@lucide/vue'
import { state, id, download, canUndo, undo, stamp, go, dataset } from './store'
const props = defineProps({ local: Boolean, limit: Number })
const mode = ref('')
const logs = computed(() =>
  state.events
    .filter(
      (e) =>
        (!props.local || e.key === id.value) &&
        (!mode.value || (mode.value === 'file' ? e.file : mode.value === 'import' ? e.imported : canUndo(e))),
    )
    .slice(0, props.limit),
)
</script>
<template>
  <div v-if="!limit" class="subtabs">
    <button
      v-for="(name, key) in { '': '전체', import: '가져오기', file: '결과 파일', undo: '복원 가능' }"
      :key="key"
      :aria-pressed="mode === key"
      @click="mode = key"
    >
      {{ name }}
    </button>
  </div>
  <div class="panel">
    <div v-for="e in logs" :key="e.id" class="entry">
      <History v-if="e.undone" /><CircleCheck v-else class="teal" />
      <div class="grow">
        <b>{{ e.text }} {{ e.undone ? ' · 되돌림' : '' }}</b
        ><small>{{ e.set }} · {{ stamp(e.id) }} {{ e.file ? ' · ' + e.file : '' }}</small>
      </div>
      <button class="text" v-if="e.helper && state.changes[e.key]" @click="go(e.key + '/ai/' + e.id)">처리 결과</button>
      <button class="btn" v-if="canUndo(e)" @click="undo(e)"><Undo2 />되돌리기</button>
      <button class="btn" v-if="e.file" @click="download(e)"><Download />다시 받기</button>
    </div>
    <div v-if="!logs.length" class="empty">
      {{ mode ? '해당 기록이 없습니다.' : '아직 적용한 변경이 없습니다.'
      }}<button class="text" @click="go(dataset?.id || 'classify')">진단 둘러보기</button>
    </div>
  </div>
</template>
