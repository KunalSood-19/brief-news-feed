import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

const target = (port: number) => ({
  target: `http://127.0.0.1:${port}`,
  changeOrigin: true,
})

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '^/api/v1/posts/[^/]+/like': target(8006),
      '^/api/v1/posts/[^/]+/comments': target(8006),
      '^/api/v1/posts/[^/]+/interactions': target(8006),
      '^/api/v1/comments': target(8006),
      '^/api/v1/posts': target(8004),
      '^/api/v1/feed': target(8005),
      '^/api/v1/auth': target(8001),
      '^/api/v1/users/[^/]+/posts': target(8004),
      '^/api/v1/users': target(8002),
      '^/api/v1/follows': target(8003),
      '^/api/v1/blocks': target(8003),
      '^/api/v1/media': target(8007),
      '^/api/v1/reports': target(8008),
      '^/api/v1/moderation': target(8008),
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.{test,spec}.ts'],
    css: false,
  },
})
