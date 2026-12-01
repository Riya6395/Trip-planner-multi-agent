/// <reference types="vitest/config" />
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // Read the repo-root .env (and the container env in Docker); only GOOGLE_MAPS_* and VITE_* reach the browser.
  // The Maps JavaScript API key is public by design: restrict it to your site's referrers in Google Cloud.
  envDir: '..',
  envPrefix: ['VITE_', 'GOOGLE_MAPS_'],
  server: {
    host: true,
    proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.ts'],
  },
})
