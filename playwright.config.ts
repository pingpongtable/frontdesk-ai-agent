import { defineConfig, devices } from "@playwright/test";

// End-to-end tests for the admin and the chat widget against a real API (offline models,
// fresh SQLite database). `pnpm e2e` starts all three servers; install the browser once
// with `pnpm exec playwright install chromium`.
const API = "http://localhost:8766";
export const ADMIN_URL = "http://localhost:5273";
export const WIDGET_URL = "http://localhost:5274";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1, // the tests share one database and build on each other's data
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: { trace: "retain-on-failure", baseURL: ADMIN_URL },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: "node scripts/e2e-api.mjs",
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 180_000,
      stdout: "ignore",
    },
    {
      command: "pnpm --filter @workspace/admin exec vite --port 5273 --strictPort",
      url: ADMIN_URL,
      reuseExistingServer: !process.env.CI,
      env: { VITE_API_URL: API, VITE_WIDGET_URL: WIDGET_URL },
      timeout: 120_000,
    },
    {
      command: "pnpm --filter @workspace/widget exec vite --port 5274 --strictPort",
      url: WIDGET_URL,
      reuseExistingServer: !process.env.CI,
      env: { VITE_API_URL: API },
      timeout: 120_000,
    },
  ],
});
