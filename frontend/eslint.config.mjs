import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettierConfig from "eslint-config-prettier/flat";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Must come AFTER next configs so it can turn off rules that conflict with Prettier.
  prettierConfig,
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // @hey-api/openapi-ts generated client — we don't author it.
    // Our thin wrapper src/lib/api-client.ts is the only file we lint
    // that imports from here.
    "src/lib/api/**",
  ]),
]);

export default eslintConfig;
