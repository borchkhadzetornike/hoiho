# ADR 0007: Frontend stack — Next.js 16 + Tailwind 4 (CSS-first)

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

The original brief called for Next.js 15 + Tailwind 3. While scaffolding in slice 0, we discovered the ecosystem had moved: `create-next-app`'s `latest` tag is 16.2.4, Tailwind 4.2.4 is stable, and shadcn/ui's current init procedure emits Tailwind-4-compatible components by default. The Next-15 line is still backport-supported (npm ships a `backport` dist-tag at 15.5.15) but is no longer the default.

Four realistic combinations were on the table:

- **A** — Next 15.5.15 + Tailwind 3.4.19 (faithful to the original brief).
- **B** — Next 16.2.4 + Tailwind 4.2.4 (current default, CSS-first config).
- **C** — Next 16 + Tailwind 3 (off the beaten path; requires `--no-tailwind` then manual v3 install).
- **D** — Next 15 + Tailwind 4 (off the beaten path; manual Tailwind-4 swap post-scaffold).

## Decision

**B — Next.js 16.2.4 + Tailwind 4.2.4.**

Concretely:

- Scaffold via `pnpm dlx create-next-app@16.2.4 frontend --ts --tailwind --eslint --app --src-dir --import-alias "@/*" --use-pnpm --no-turbopack --skip-install`.
- Tailwind 4.2.4 via `@tailwindcss/postcss` in `postcss.config.mjs` (scaffolded automatically by the CLI).
- **No `tailwind.config.ts`.** Tailwind's configuration is CSS-first, via `@theme` directives in `src/styles/globals.css`.
- Design-system tokens live in `src/styles/tokens.css` as CSS custom properties on `:root`; `globals.css` re-exposes them to Tailwind utilities via `@theme inline { --color-x: var(--x); … }`.
- `pnpm` pinned via `"packageManager": "pnpm@10.33.1"` in `package.json` + Corepack.

## Rationale

Tailwind 4's CSS-first model *removes* the duplication our tokens-only rule would otherwise have between `src/styles/tokens.css` and a `tailwind.config.ts` theme extension. Under v3, we would have maintained tokens in two places (CSS custom properties + JS `theme` object) with a manual responsibility to keep them in sync. Under v4, `@theme inline` aliases the CSS custom properties into Tailwind's utility namespace directly — the same `var(--x)` backs both hand-written CSS and every Tailwind utility. The tokens-only rule becomes mechanical (enforced by construction) instead of aspirational (enforced by discipline).

Ecosystem direction is also clear: Next 16 is current, Tailwind 4 is stable, shadcn's v4 init is first-class. Staying on 15/v3 would have required a forced migration later.

## Alternatives considered

- **A (Next 15 + Tailwind 3).** Faithful to the brief, ecosystem-safest. Rejected because it bakes in the token-duplication the tokens-only rule exists to prevent — paying an ongoing-discipline cost instead of the one-time integration cost of v4. Also sets up a forced 15→16 migration when Next 15 EOLs.
- **C (Next 16 + Tailwind 3).** Off the beaten path: `--no-tailwind` then manual v3 install. No benefit over A (still duplicates tokens) while losing the ecosystem-default story.
- **D (Next 15 + Tailwind 4).** Off the beaten path: manual Tailwind-4 swap after scaffolding. No benefit over B.

## Consequences

**Positive**

- **One source of truth** for design tokens (CSS custom properties in `tokens.css`).
- **Tokens-only rule is enforceable by construction** — Tailwind utilities and hand-written CSS both resolve to `var(--x)` at use site.
- **shadcn v4 drop-in compatibility** — when we want shadcn primitives, they install without refactoring our token wiring.
- **No forced 15→16 migration** later.
- **OKLCH color support** (Tailwind 4 default) when we eventually want wider-gamut colour.
- Faster dev-server rebuilds and smaller bundles via the v4 engine rewrite.

**Negative**

- **Plugin ecosystem is less mature** than v3. Some community plugins (older typography add-ons, specialised layout plugins) may lag or require v4 equivalents.
- **shadcn/ui's v4 story is still maturing** in 2026. Some component edges may need fixups if we adopt shadcn primitives directly.
- **Less search/SO coverage** for v4 patterns. We lean on official Tailwind + shadcn docs and read source when unclear.

## Fallback

If a critical plugin we need turns out to be v3-only and unmaintained, we re-evaluate at **slice 1's design-system audit checkpoint** (before the full primitive set is built). Revert options, in increasing cost:

1. **Migrate to Tailwind 3 alongside Next 16** (combo C): write a traditional `tailwind.config.ts`, mirror tokens from `tokens.css` in JS. Small effort; scoped to config files.
2. **Downgrade to Next 15 + Tailwind 3** (combo A): larger, but still scoped to config files + `globals.css` shape. No application-code rewrite if we've followed the tokens-only rule faithfully.

Neither revert requires rewriting application code — components reference semantic utility classes (`bg-primary`, `text-on-surface`, etc.) whose namespace is stable across Tailwind majors.

## Follow-ups

- `skills/nextjs-frontend` rewritten to reflect Tailwind-4 CSS-first semantics (done at ADR acceptance).
- `CLAUDE.md` and `docs/architecture.md` updated to "Next 16 + Tailwind 4" (done at ADR acceptance).
- Slice 1's design-system audit explicitly validates: token-naming convention, `@theme inline` aliasing, dark-mode variant via `@custom-variant`, shadcn v4 compat (if primitives are imported).
- ADR list in `CLAUDE.md` updated with pointer to this ADR.
