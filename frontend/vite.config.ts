import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': loadEnv(mode, '.', '').VITE_API_TARGET || 'http://localhost:8001',
      '/media': loadEnv(mode, '.', '').VITE_API_TARGET || 'http://localhost:8001',
    },
  },
}))
