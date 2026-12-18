import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

// https://vitejs.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  // Dockerコンテナ内では http://backend:8000、ローカル直下では http://127.0.0.1:8000
  const target = env.VITE_API_TARGET || process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'

  return {
    plugins: [
      react(),
      VitePWA({
        registerType: 'autoUpdate',
        includeAssets: ['pwa-icon.svg'],
        manifest: {
          name: 'bicycle-log',
          short_name: 'bicycle-log',
          description: 'Strava Activity & Stop Detection Manager',
          theme_color: '#0284c7',
          background_color: '#ffffff',
          display: 'standalone',
          start_url: '/',
          icons: [
            {
              src: '/pwa-icon.svg',
              sizes: 'any',
              type: 'image/svg+xml',
              purpose: 'any maskable',
            },
          ],
        },
        workbox: {
          globIgnores: ['**/mockServiceWorker.js'],
          navigateFallback: '/index.html',
          navigateFallbackDenylist: [
            /^\/api\/auth\//,
            /^\/api\/strava\/oauth\//,
            /^\/_gcp_iap\//,
            /^\/api\//,
            /^\/static\//,
          ],
          runtimeCaching: [
            {
              urlPattern: /\/(?:api\/auth|api\/strava\/oauth|_gcp_iap)(?:\/|$)/,
              handler: 'NetworkOnly',
            },
            {
              urlPattern: /\/api\/(?:analytics|activities|places|routes|bikes|tags|place-categories|system)\b/,
              handler: 'NetworkFirst',
              options: {
                cacheName: 'api-read-cache',
                networkTimeoutSeconds: 5,
                expiration: {
                  maxEntries: 100,
                  maxAgeSeconds: 60 * 60 * 24,
                },
                cacheableResponse: {
                  statuses: [0, 200],
                },
              },
            },
          ],
        },
      }),
    ],
    server: {
      port: 3000,
      host: true,
      proxy: {
        '/api': {
          target: target,
          changeOrigin: true,
        },
        '/static': {
          target: target,
          changeOrigin: true,
        }
      }
    }
  }
})
