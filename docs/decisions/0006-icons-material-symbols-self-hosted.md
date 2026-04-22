# ADR 0006: Self-hosted Material Symbols Outlined for icons

- **Status:** Accepted
- **Date:** 2026-04-22
- **Deciders:** Tornike, orchestrator (Claude Code)

## Context

The Stitch design export (`.design/`) uses **Material Symbols Outlined** extensively — every icon in every screen of the export references the Material Symbols variable font. The initial `nextjs-frontend` skill mentioned Lucide. The brief is explicit: match the design export.

Additionally, the design export's HTML loads Material Symbols via the Google Fonts CDN (`fonts.googleapis.com` + `fonts.gstatic.com`). That's fine for a static preview but unacceptable for a production internal tool: it introduces a runtime dependency on an external CDN, can be blocked in restricted-egress or air-gapped environments, and adds variable latency to first render.

## Decision

Use **Material Symbols Outlined**, **self-hosted** — variable font file bundled under `frontend/public/fonts/` and registered via a local `@font-face` rule in `frontend/src/styles/globals.css`. No runtime requests to Google Fonts CDN.

Shape:

- File: `frontend/public/fonts/material-symbols-outlined.woff2` (variable font, single file, covers all weights and fill states).
- `@font-face` declared in `globals.css` with `font-display: block` (acceptable for an internal dark-theme app where a brief icon-less flash is preferable to falling-back glyphs).
- Default `font-variation-settings` set once in CSS: `'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24`.
- React wrapper `<Icon name="dns" />` in `frontend/src/lib/icon.tsx` renders `<span class="material-symbols-outlined">dns</span>` with `aria-hidden`.
- The variable font's licence (Apache 2.0, via Google Material Icons) is documented in `frontend/public/fonts/LICENSE`.
- CSP config reflects this: no `font-src` or `style-src` allowlist for `fonts.gstatic.com` / `fonts.googleapis.com`; everything is `'self'`.

## Alternatives considered

- **Lucide (the previous skill's suggestion).** Rejected. Replacing every icon in the design export would be busywork, would drift the implementation from the spec, and would force per-icon audits for future design exports.
- **Material Symbols via Google Fonts CDN.** Rejected. External dep at render time; blocked in some customer networks; adds a third-party beacon to every page load.
- **A custom icon set.** Rejected. Scope creep.

## Consequences

**Positive**

- Zero external runtime font deps. Hoiho renders identically online and air-gapped.
- Icons match the design export exactly — the design system audit at slice 1 is faithful, not a translation.
- Single variable font file is ~500 KB, cached indefinitely after first load. Network cost is paid once.
- `<Icon>` wrapper is a one-file component and easily extended (e.g. to add a `filled` prop later by adjusting `font-variation-settings`).

**Negative**

- +~500 KB in the frontend container image. Trivial; acceptable.
- Self-hosting means we have to refresh the font file when Google publishes new icons (rare; we'll upgrade deliberately alongside design-export refreshes).

**Follow-ups**

- Slice 1: fetch the variable font into `frontend/public/fonts/`, add `LICENSE`, wire `@font-face`, write `<Icon>`.
- `skills/nextjs-frontend` updated to point at Material Symbols as the icon source, self-hosted.
- Document the upgrade procedure (how to refresh the font file) in the slice-1 journal entry.
