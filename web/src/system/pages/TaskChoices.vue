<!-- 첫 화면과 새 작업 대화상자가 같은 실제 가져오기 경로를 사용한다. -->
<script setup lang="ts">
import { FileUp } from '@lucide/vue'
import { RouterLink } from 'vue-router'
import DatasetTile from '@/system/layout/DatasetTile.vue'
import { useModules } from '@/system/module'
const modules = useModules()
</script>
<template>
  <div class="grid gap-2.5">
    <RouterLink
      v-for="m in modules"
      :key="m.id"
      :to="m.commands[0].to"
      class="flex items-center gap-3 rounded-xl border bg-card px-4 py-3.5 hover:border-primary hover:bg-accent/40"
    >
      <DatasetTile :kind="m.id" />
      <div class="min-w-0 flex-1">
        <strong class="text-[15px]">{{ m.name }}</strong>
        <p class="mt-0.5 text-ui text-muted-foreground">{{ m.workspace.description }}</p>
      </div>
      <FileUp class="size-[18px] shrink-0" />
    </RouterLink>
  </div>
</template>
