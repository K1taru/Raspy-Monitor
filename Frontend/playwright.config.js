import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.js',
  forbidOnly: Boolean(process.env.CI),
  reporter: process.env.RASPY_REQUIRE_BROWSER_COVERAGE === '1'
    ? [['list'], ['./tests/playwright-coverage.cjs']]
    : 'list',
  projects: ['chromium', 'firefox', 'webkit'].map(browserName => ({
    name: browserName,
    use: { browserName },
  })),
  use: {
    baseURL: process.env.PUBLIC_ORIGIN || process.env.OTP_TEST_ORIGIN || 'http://127.0.0.1:3000',
    ignoreHTTPSErrors: true,
    viewport: { width: 1280, height: 720 },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
});
