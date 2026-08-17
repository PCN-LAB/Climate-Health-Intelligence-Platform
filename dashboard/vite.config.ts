import { defineConfig, loadEnv, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

/**
 * Mounts the CHIP mock API (mock/handlers.mjs) directly into the Vite dev
 * server's middleware stack, so `npm run dev` alone serves both the SPA and
 * /api/* with zero extra processes. Controlled by VITE_USE_MOCK (default
 * "true"); set VITE_USE_MOCK=false to instead let requests fall through to
 * a real backend at VITE_API_BASE.
 */
function mockApiPlugin(useMock: boolean): Plugin {
  return {
    name: 'chip-mock-api',
    apply: 'serve',
    async configureServer(server) {
      if (!useMock) {
        server.config.logger.info('[chip-mock-api] disabled (VITE_USE_MOCK=false); expecting a real backend');
        return;
      }
      const { handleApiRequest } = await import('./mock/handlers.mjs');
      server.middlewares.use((req, res, next) => {
        if (!req.url?.startsWith('/api/')) return next();
        const handled = handleApiRequest(req, res);
        if (!handled) next();
      });
      server.config.logger.info('[chip-mock-api] mounted at /api/* (synthetic Pakistan data)');
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const useMock = (env.VITE_USE_MOCK ?? 'true') !== 'false';

  return {
    plugins: [react(), mockApiPlugin(useMock)],
    css: {
      preprocessorOptions: {
        scss: {
          // Carbon's SCSS uses the modern @use/@forward module system and
          // emits a lot of (harmless) deprecation noise on some sass
          // versions; keep output readable.
          quietDeps: true,
          silenceDeprecations: ['import', 'global-builtin', 'color-functions'],
        },
      },
    },
    server: {
      host: true,
      port: 5173,
      fs: {
        // allow the dev server to read the geo/ folder one level up, purely
        // as a defensive fallback — the primary path is the synced copy in
        // public/geo/.
        allow: ['..'],
      },
    },
    build: {
      chunkSizeWarningLimit: 900,
    },
  };
});
