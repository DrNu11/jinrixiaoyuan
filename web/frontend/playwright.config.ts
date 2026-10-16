import { defineConfig } from '@playwright/test'

/**
 * 端到端：需要本地同时跑起后端(8000)与前端(5173)。
 * 未配置 E2E_BASE_URL 时默认指向本地开发地址。
 */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    trace: 'on-first-retry',
    viewport: { width: 1280, height: 800 },
  },
})
