import { defineConfig, devices } from '@playwright/test'

// End-to-end tests run against a real bench site with demo data:
//   CLINIC_SITE_URL=http://clinic.localhost:8000 CLINIC_ADMIN_PASSWORD=... npx playwright test
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  use: {
    baseURL: process.env.CLINIC_SITE_URL || 'http://127.0.0.1:8000',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'tablet', use: { ...devices['iPad (gen 7) landscape'] }, testMatch: /clinic-flow/ },
  ],
})
