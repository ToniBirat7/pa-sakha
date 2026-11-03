import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// The browser only ever talks to its own origin: /v1 is proxied to the API, so the session
// cookie is first-party and the sign-in callback lands on this origin (ADR 0019).
export default defineConfig({
  plugins: [react()],
  // packages/ui keeps its own React for its tests; the app and its tests use one copy, or a
  // hook in a shared component (FactRow) runs against a React that is not rendering.
  resolve: { dedupe: ['react', 'react-dom'] },
  server: {
    proxy: {
      // `ws`: the live voice socket (/v1/voice/live) goes the same way.
      '/v1': { target: process.env.PA_SAKHA_API ?? 'http://127.0.0.1:8000', ws: true },
    },
  },
  // Unit tests only: e2e/ is Playwright's (`pnpm --filter @pa-sakha/web e2e`).
  test: { include: ['src/**/*.test.{ts,tsx}'] },
})
