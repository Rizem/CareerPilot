import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://127.0.0.1:8765' },
  projects: [
    { name: 'full-hd', use: { viewport: { width: 1920, height: 1080 } } },
    { name: 'ultrawide', use: { viewport: { width: 3440, height: 1440 } } },
  ],
})
