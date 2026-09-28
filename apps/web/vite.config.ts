import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The browser only ever talks to its own origin: /v1 is proxied to the API, so the session
// cookie is first-party and the sign-in callback lands on this origin (ADR 0019).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/v1': process.env.PA_SAKHA_API ?? 'http://127.0.0.1:8000',
    },
  },
})
