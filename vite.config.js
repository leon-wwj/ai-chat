import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    watch: {
      // 编辑器保存时会先写临时文件（xxx.tmpdir/ / *.tmp），
      // watcher 撞上被锁的临时文件会直接崩溃（EBUSY），所以要忽略掉。
      ignored: ['**/*.tmpdir/**', '**/*.tmp'],
    },
  },
})
