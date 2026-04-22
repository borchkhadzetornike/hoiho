import { defineConfig } from "@hey-api/openapi-ts";

// @hey-api/openapi-ts config — ADR-0004.
// Slice 2+ run: `pnpm run generate-api` with the backend running at :8000.
// The generated client lands in `src/lib/api/`.
export default defineConfig({
  input: "http://localhost:8000/openapi.json",
  output: "src/lib/api",
});
