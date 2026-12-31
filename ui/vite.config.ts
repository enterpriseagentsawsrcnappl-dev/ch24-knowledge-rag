import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

// The browser only talks to this origin. Dev and preview servers forward API traffic
// (REST, OpenAPI and Swagger) to the FastAPI service. Locally that is port 19024; in
// compose the UI container sets API_PROXY_TARGET=http://api:8000.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:19024';

const apiRoutes = ['/v1', '/health', '/openapi.json', '/docs'];

const proxy = Object.fromEntries(
  apiRoutes.map((route) => [route, { target: apiTarget, changeOrigin: true }]),
);

export default defineConfig({
  plugins: [react()],
  server: { port: 18024, proxy },
  preview: { port: 18024, proxy },
  test: {
    environment: 'jsdom',
    setupFiles: ['src/test/setup.ts'],
    include: ['src/**/*.test.ts', 'src/**/*.test.tsx'],
  },
});
