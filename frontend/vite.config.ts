import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const publicLandingOnly = env.VITE_PUBLIC_LANDING_ONLY === 'true'
  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      proxy: { '/api': 'http://127.0.0.1:8000' },
    },
    ...(publicLandingOnly ? { build: { rollupOptions: { input: { index: 'public.html' } } } } : {}),
  }
})
