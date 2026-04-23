import { defineConfig, devices } from "@playwright/test";

// Slice 9 golden-path E2E. One test, runs against the live compose
// stack (`docker compose up -d --wait` first). No webServer block
// because we deliberately exercise the deployed-shape — backend,
// frontend, Postgres, ClickHouse — not a single-process stub.
//
// Retries = 0 locally because the bar is "green from a fresh compose";
// CI can bump via the PLAYWRIGHT_RETRIES env var if flakes show up.
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.PLAYWRIGHT_RETRIES
    ? Number(process.env.PLAYWRIGHT_RETRIES)
    : 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
