import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  // Only development routing settings are read from the private root file.
  // VIP_APP_SECRET is never exposed through Vite's client environment.
  const env = loadEnv(mode, fileURLToPath(new URL('../../', import.meta.url)), ['VIP_DEV_', 'VIP_API_PROXY_TARGET']);
  const apiPort = process.env.VIP_DEV_API_PORT || env.VIP_DEV_API_PORT || '8000';
  return {
    plugins: [react()],
    server: {
      port: Number(process.env.VIP_DEV_WEB_PORT || env.VIP_DEV_WEB_PORT || '5173'),
      strictPort: true,
      proxy: {
        '/api': {
          target: process.env.VIP_API_PROXY_TARGET || env.VIP_API_PROXY_TARGET || `http://127.0.0.1:${apiPort}`,
          configure(proxy) {
            proxy.on('error', (_error, request, response) => {
              const path = request.url?.split('?', 1)[0];
              if (path !== '/api/v1/auth/feishu/callback') return;
              // Vite's following error listener logs request.url; keep the path only.
              request.url = path;
              if ('writeHead' in response) {
                response.req.url = path;
                if (!response.headersSent) response.writeHead(303, { Location: '/login?error=upstream_unavailable' }).end();
              }
            });
          },
        },
      },
    },
  };
});
