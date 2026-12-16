// 기존 서비스의 빌드 결과를 보존하고 데모만 별도로 갱신한다.
import vue from '@vitejs/plugin-vue'
import { build } from 'vite'
import { fileURLToPath } from 'node:url'
await build({
  root: fileURLToPath(new URL('.', import.meta.url)),
  configFile: false,
  base: './',
  plugins: [vue()],
  build: { outDir: '../dist/demo', emptyOutDir: false },
})
