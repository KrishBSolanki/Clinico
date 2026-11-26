/// <reference types="vitest" />
import { defineConfig, type Plugin } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'
import { copyFileSync, mkdirSync } from 'node:fs'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const SITE = process.env.CLINIC_SITE_URL || 'http://127.0.0.1:8000'

// After build, the generated index.html becomes the Jinja page served at /clinic.
function frappeEntry(): Plugin {
  return {
    name: 'clinic-frappe-entry',
    apply: 'build',
    closeBundle() {
      const out = resolve(here, '../clinic_hub/www')
      mkdirSync(out, { recursive: true })
      copyFileSync(resolve(here, '../clinic_hub/public/frontend/index.html'), resolve(out, 'clinic.html'))
    },
  }
}

export default defineConfig(({ command }) => ({
  base: command === 'build' ? '/assets/clinic_hub/frontend/' : '/clinic/',
  plugins: [vue(), frappeEntry()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: '../clinic_hub/public/frontend',
    emptyOutDir: true,
    target: 'es2020',
    sourcemap: false,
    chunkSizeWarningLimit: 600,
  },
  server: {
    port: 8080,
    fs: { allow: ['..'] },
    proxy: {
      '^/(app|api|assets|files|private|login|logout|printview|socket.io)': {
        target: SITE,
        ws: true,
        changeOrigin: false,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['src/**/*.spec.ts'],
  },
}))
