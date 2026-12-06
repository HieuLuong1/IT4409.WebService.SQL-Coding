import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [
    react(),
    {
      name: 'demo-preview-guard',
      configurePreviewServer(server) {
        server.middlewares.use((req, res, next) => {
          let path: string
          try {
            path = decodeURIComponent((req.url ?? '/').split('?')[0])
          } catch {
            res.statusCode = 400
            res.end()
            return
          }
          if (
            /(^|\/)\./.test(path) ||
            /^\/(?:@|src\/|node_modules\/)/.test(path) ||
            /^\/api\/(?:docs|redoc|openapi\.json)(?:\/|$)/.test(path)
          ) {
            res.statusCode = 404
            res.end()
            return
          }
          next()
        })
      },
    },
  ],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 5173,
    // Local: chuyển /api (kể cả WebSocket) sang backend => không cần cấu hình CORS
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true, ws: true } },
  },
  preview: {
    headers: {
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'same-origin',
      'X-Frame-Options': 'DENY',
      'Cache-Control': 'no-store',
    },
  },
  test: { environment: 'jsdom', globals: true, setupFiles: './src/test/setup.ts' },
})
