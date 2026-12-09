import { defineConfig, devices } from "@playwright/test";

// Stub: end-to-end tests live in ./e2e. Start the API and apps first (see README),
// install browsers once with `pnpm exec playwright install chromium`, then `pnpm e2e`.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  retries: process.env.CI ? 2 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: process.env.E2E_WIDGET_URL ?? "http://localhost:5174",
    trace: "on-first-retry",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  // webServer: [{ command: "pnpm dev:widget", url: "http://localhost:5174", reuseExistingServer: true }],
});
