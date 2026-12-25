import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv, type Plugin } from 'vite'

/**
 * Адреса сайту в index.html: `%SITE_URL%` і og:image (соцмережі приймають лише повну адресу).
 * Те саме `SITE_URL`, що й у бекенді, з `backend/.env`; інших змінних звідти не беремо.
 */
function siteUrl(mode: string): Plugin {
  const site = new URL(loadEnv(mode, '../backend', 'SITE_URL').SITE_URL || 'http://localhost:5173').href.replace(/\/$/, '')
  return {
    name: 'site-url',
    transformIndexHtml: {
      order: 'post',
      handler: (html) =>
        // під час збірки тут ще позначка файла, яку Vite потім замінить на `/assets/…`
        html.replaceAll('%SITE_URL%', site).replace(/(<meta property="og:image" content=")(?!https?:)/, `$1${site}`),
    },
  }
}

export default defineConfig(({ mode }) => ({
  plugins: [react(), siteUrl(mode)],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': loadEnv(mode, '.', '').VITE_API_TARGET || 'http://localhost:8001',
      '/media': loadEnv(mode, '.', '').VITE_API_TARGET || 'http://localhost:8001',
    },
  },
}))
