// Post-`generate-api` hook: prepend `// @ts-nocheck` to the generated
// runtime files in `src/lib/api/{core,client}/`. Those files use TS
// patterns that hey-api hasn't aligned with `exactOptionalPropertyTypes:
// true` yet (see frontend/tsconfig.json). The leaf files
// (sdk.gen.ts / types.gen.ts / client.gen.ts at the top level of
// `src/lib/api/`) remain fully typed — they're what our wrapper
// `src/lib/api-client.ts` actually imports.
//
// Run automatically by `pnpm run generate-api`. Re-run safely (script
// is idempotent — it short-circuits if the pragma already exists).
//
// Track upstream: https://github.com/hey-api/openapi-ts/issues — once
// the runtime is `exactOptionalPropertyTypes`-clean, this script can
// go. Until then, this is the cleanest containment.

import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const PRAGMA = "// @ts-nocheck — hey-api runtime; see scripts/patch-generated.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "src", "lib", "api");
const TARGETS = ["core", "client"];

let patched = 0;
let skipped = 0;

for (const dir of TARGETS) {
  const dirPath = join(ROOT, dir);
  for (const entry of readdirSync(dirPath)) {
    if (!entry.endsWith(".gen.ts")) continue;
    const file = join(dirPath, entry);
    const src = readFileSync(file, "utf8");
    if (src.startsWith(PRAGMA)) {
      skipped++;
      continue;
    }
    writeFileSync(file, `${PRAGMA}\n${src}`, "utf8");
    patched++;
  }
}

console.log(
  `patch-generated: patched ${patched}, already-patched ${skipped}`,
);
