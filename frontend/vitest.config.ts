import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "node:path";

// Vitest 4 config. The basic shape (`test.environment`, `setupFiles`, `globals`) is unchanged
// from v3; see journal entry 2026-04-22 for the v4 staleness note on `skills/testing`.
export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
    // Playwright specs live under e2e/ and import from @playwright/test —
    // Vitest can't execute them. Exclude so `pnpm test` picks up unit
    // tests only; `pnpm test:e2e` runs the Playwright suite.
    exclude: ["node_modules/**", "e2e/**", ".next/**"],
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
