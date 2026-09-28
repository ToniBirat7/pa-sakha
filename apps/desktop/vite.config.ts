import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Tauri serves the built files; in development it loads this dev server (tauri.conf.json).
export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  build: { target: 'es2022' },
})
