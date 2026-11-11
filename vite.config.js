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
    // 前端用相对路径发请求，开发时把这几个后端前缀转发到本地 8000
    proxy: {
      '/chat': 'http://127.0.0.1:8000',
      '/models': 'http://127.0.0.1:8000',
      '/conversations': 'http://127.0.0.1:8000',
      '/knowledge': 'http://127.0.0.1:8000',
    },
  },
})
