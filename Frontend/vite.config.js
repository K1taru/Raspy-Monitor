import { defineConfig, loadEnv } from 'vite'
import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const envDir = fileURLToPath(new URL('..', import.meta.url))
  const backendPort = loadEnv(mode, envDir, '').PORT || '8001'

  return {
    envDir,
    plugins: [react()],
    server: {
      port: 3000,
      proxy: {
        '/auth': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/metrics': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/processes': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/system': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/capabilities': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
        '/health': {
          target: `http://localhost:${backendPort}`,
          changeOrigin: true,
        },
      },
    },
  }
})
