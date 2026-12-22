import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  build: {
    outDir: '../backend/static',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: 'index.html',
        docs: 'docs.html'
      }
    }
  },
  server: {
    port: 6130,
    proxy: {
      '/api': {
        target: 'http://localhost:6100',
        changeOrigin: true
      },
      '/openapi.json': {
        target: 'http://localhost:6100',
        changeOrigin: true
      }
    }
  }
})
