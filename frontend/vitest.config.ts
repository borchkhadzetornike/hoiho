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
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
});
