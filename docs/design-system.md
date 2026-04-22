# Design system — Kinetic Precision

Slice 1 audit of `.design/` (Stitch export). Single source of truth for the token set and component inventory. See ADR-0006 (self-hosted fonts), ADR-0007 (Next 16 + Tailwind 4 CSS-first), and `skills/nextjs-frontend` for the runtime rules.

## 1. North star

The design-export DESIGN.md calls the system "Kinetic Precision": a dark, tonally-layered command-center aesthetic rooted in ClickHouse's charcoal-and-gold heritage, elevated through Material 3-style surface tiers. The aesthetic priority: **tonal depth over structural lines**. We never draw 1px borders for sectioning — boundaries are expressed through surface-colour shifts.

## 2. Hard rules

- **No sectioning borders.** Containers, cards, panels: distinguish via `surface-container-*` fills, not `border`. Borders are reserved for (a) `outline-variant` ghost borders on interactive inputs when required for focus affordance, and (b) 4px accents on active nav items.
- **No 100% black.** `#000` is banned; use `--background` (#131313).
- **Dark-first, always.** `<html class="dark">` is permanent. The `@custom-variant dark` exists to keep `dark:*` syntax available for hypothetical light-mode previews — not because we support a light mode.
- **Tokens-only** UI. No hardcoded hex, no arbitrary Tailwind values (`text-[14px]`, `bg-[#1b1b1b]`). Reviewer greps for these. See `skills/nextjs-frontend` § "Tokens-only UI rule".
- **`color-scheme: dark` on `:root`.** Native form controls (select, scrollbar, date picker) theme correctly.
- **Icons are semantic, not decoration.** DESIGN.md: "icons should only be used if they represent an action or a status — avoid visual fluff."

## 3. Token reference

All tokens live as CSS custom properties on `:root` in `frontend/src/styles/tokens.css`. The `@theme inline` block in `globals.css` exposes them to Tailwind utilities.

### Surfaces

| Token | Hex | Used for |
|---|---|---|
| `--background` / `--surface` / `--surface-dim` | `#131313` | Page background, sidebar, topbar |
| `--surface-container-lowest` | `#0e0e0e` | Alternating table row (odd) |
| `--surface-container-low` | `#1b1b1b` | Main workspace panels, alternating table row (even), search input |
| `--surface-container` | `#1f1f1f` | Card, side panel, secondary button |
| `--surface-container-high` | `#2a2a2a` | Modal, active-state surface |
| `--surface-container-highest` | `#353535` | Avatar placeholder, small badge bg, glass-panel underlay |
| `--surface-bright` | `#393939` | Header row of tables (at 10% opacity) |
| `--surface-variant` | `#353535` | Glassmorphism base (at 40–60% opacity with backdrop-blur) |

### On-surface

| Token | Hex |
|---|---|
| `--on-background` / `--on-surface` | `#e2e2e2` |
| `--on-surface-variant` | `#d2c5ab` (warm grey for meta/labels) |
| `--inverse-surface` / `--inverse-on-surface` | `#e2e2e2` / `#303030` |

### Primary (ClickHouse gold)

| Token | Hex | Role |
|---|---|---|
| `--primary` | `#ffedc3` | Headline accent text, subtle emphasis |
| `--primary-container` | `#ffcc01` | Primary-button background, brand moments |
| `--on-primary` / `--on-primary-container` | `#3d2f00` / `#6f5700` | Text on the above |
| `--primary-fixed` / `-fixed-dim` / `on-*` | — | Alternate tonal steps from Material 3 |
| `--surface-tint` | `#f1c100` | Elevation tint for floating surfaces |
| `--inverse-primary` | `#745b00` | Primary when inverted |

### Secondary (orange-pink action accent)

`--secondary` `#ffb5a0`, `--secondary-container` `#c73401`, `--on-secondary-container` `#ffe7e1`, plus fixed/variant siblings.

### Tertiary (cool cyan — health / performance)

`--tertiary` `#c6f7ff`, `--tertiary-container` `#00e7fe`, `--on-tertiary-container` `#00646e`, plus fixed/variant siblings.

### Error

`--error` `#ffb4ab`, `--error-container` `#93000a`, `--on-error` `#690005`, `--on-error-container` `#ffdad6`.

### Outline (ghost borders only)

`--outline` `#9a9078`, `--outline-variant` `#4e4632`.

### Status (accents for health indicators)

`--status-ok` `#4ade80` (Tailwind green-400), `--status-ok-bg` `#22c55e` (green-500 for translucent pills), `--status-warn` `#fb923c` (orange-400 for "rebalancing / degraded").

## 4. Typography

- **Headline — Space Grotesk Variable (300–700).** Self-hosted at `public/fonts/space-grotesk-variable.woff2`. Page titles, stat numerals, `<h1>`–`<h4>`. Variable via `next/font/local` (`src/lib/fonts.ts`) which exposes `--font-space-grotesk` on `<html>`.
- **Body — Inter Variable (100–900).** Self-hosted at `public/fonts/inter-variable.woff2`. Default body font. Exposes `--font-inter` on `<html>`.
- **Mono — system stack** (`ui-monospace, SFMono-Regular, Menlo, Consolas, monospace`). Used for identifiers, hostnames, query snippets.
- **Icons — Material Symbols Outlined (Variable).** Self-hosted at `public/fonts/material-symbols-outlined.woff2`. Declared directly via `@font-face` in `globals.css` (not via `next/font`) because it's a global icon font, not content-scoped.

Semantic slots: `--font-headline` / `--font-body` / `--font-mono` resolve to the above via `var(--font-space-grotesk)` / `var(--font-inter)` / system-mono. Tailwind utilities: `font-headline`, `font-body`, `font-mono`.

### Size / weight tokens

For slice 1 we use Tailwind's default type scale (`text-xs` through `text-5xl`) rather than introducing a custom `display-*` / `headline-*` / `body-*` / `label-*` scale from DESIGN.md. Reason: DESIGN.md's named scales (`display-lg: 3.5rem`, `body-md: 0.875rem`, etc.) overlap cleanly with Tailwind defaults; the naming-decision section below records this. Revisit if we need true editorial-grade type scale management.

## 5. Radius scale — naming decision recorded

DESIGN.md prose and the HTML export's `tailwind.config` disagreed on radius names. Per ADR-0007, **HTML export wins on values**, but naming is up to us. Decision: adopt Tailwind-standard names (xs/sm/md/lg/xl/full) with values spanning the union of both sources:

| Slot | Value | Source | Use |
|---|---|---|---|
| `--radius-xs` | `0.125rem` | HTML `DEFAULT` | Tiny accents, mini badges |
| `--radius-sm` | `0.25rem` | HTML `lg` | Small chips, pill edges |
| `--radius-md` | `0.375rem` | DESIGN.md prose | Buttons, inputs (standard) |
| `--radius-lg` | `0.5rem` | HTML `xl` / DESIGN.md prose | Cards, containers |
| `--radius-xl` | `0.75rem` | HTML `full` | Hero panels, glass cards |
| `--radius-full` | `9999px` | (pills) | Circle avatars, round buttons |

## 6. Spacing scale

Tailwind's default scale stays active for most padding/margin (`p-4`, `gap-6`, etc.). DESIGN.md's named values (4/8/16/24/48 px) are exposed under the `--spacing-ks-*` namespace for cases where we specifically want the Kinetic scale — e.g. the "embrace space" hero separations at 48 px. Day-to-day code should reach for Tailwind defaults; reach for `ks-*` only when a design spec explicitly demands one of those values.

## 7. Component inventory

Slice 1 builds a core set. Fuller set is annotated by status.

### Primitives (`src/components/ui/`)

| Component | Slice 1 status | Notes |
|---|---|---|
| `Button` | ✅ built | Variants: `primary`, `secondary`, `ghost`, `destructive`, `icon`. Primary = `bg-primary-container text-on-primary-container`. Destructive = `bg-error/10 text-error border border-error/20`. |
| `Input` | ✅ built | Underline-on-focus style per DESIGN.md; `bg-surface-container-low` base; `rounded-md`. |
| `Textarea` | ✅ built | Mirrors Input style. |
| `Label` | ✅ built | Uppercase tracking-wider for form labels; also plain-text variant. |
| `FormField` | ✅ built | Wraps `<Label> + control + <Error>`; ties them together via `htmlFor` / `aria-describedby`. |
| `Card` | ✅ built | Surface-tiered variants: `default` (`container`), `low`, `high`, `glass`. `rounded-xl`. |
| `Badge` | ✅ built | Small label pill for metadata; variants for neutral / primary / secondary / tertiary / error. |
| `Chip` | ✅ built | Nav-chip / filter-chip with active state via colour shift. |
| `StatusDot` | ✅ built | 6px dot for status rows (`ok` / `warn` / `error` / `primary` / `muted`). |
| `Avatar` | ✅ built | 32–40 px circle with image or initials fallback on `surface-container-highest`. |
| `Spinner` | ✅ built | Small animated SVG for async states. |
| `Toast` | deferred | Use browser `alert` or FormField error until slice 2.5. |
| `Tooltip` | deferred | Glass style specced; postpone until Radix-tooltip or simple CSS-only lands. |
| `Dialog` / `Modal` | deferred | Arrives with user-management UI in slice 3. |
| `Select` / `Combobox` | deferred | First real need is in slice 4 cluster CRUD. |
| `Checkbox` / `Switch` | deferred | First real need is slice 3. |
| `DataTable` | deferred | Real table arrives in slice 6 fleet dashboard; slice 1 uses hand-laid `<table>` inside design-system page. |
| `BentoGrid` | deferred | Layout primitive; inlined for slice 6 dashboard. |
| `StatBentoCard` | deferred | Dashboard-specific, slice 6. |
| `MeterBar` | deferred | Dashboard-specific, slice 6. |

### Shell (`src/components/shell/`)

| Component | Slice 1 status | Notes |
|---|---|---|
| `AppShell` | ✅ built | Layout: sidebar + topbar + content, full-viewport. |
| `Sidebar` | ✅ built | Fixed left, nav links with active state; "Coming soon" items rendered as disabled with a "Soon" Chip per slice-0 user decision. |
| `Topbar` | ✅ built | Logo + optional search + actions + avatar. |
| `NavItem` | ✅ built | Sidebar nav row; active state applies `bg-primary/10` + right-edge accent. |
| `Breadcrumbs` | deferred | First real need is slice 3 (nested pages). |

### Pages

- `/design-system` — gallery page that renders every built component and every token, for visual audit.

## 8. Font licensing

Bundled fonts in `public/fonts/` with `LICENSE`:

- **Space Grotesk** (Florian Karsten) — SIL OFL 1.1.
- **Inter** (Rasmus Andersson) — SIL OFL 1.1.
- **Material Symbols Outlined** (Google) — Apache 2.0.

All three permit redistribution in this form.

## 9. Slice 1 — what's deferred and why

- **Toast / Tooltip / Dialog / DataTable / BentoGrid** — not needed for slice 2's login flow or the `/design-system` gallery. Each arrives in the slice where its first real consumer exists (3 for Dialog, 6 for DataTable/BentoGrid, etc.). This keeps slice 1 from bloating into a speculative primitives library.
- **Custom type scale (`display-*` / `body-*` / `label-*` from DESIGN.md)** — Tailwind's default scale covers our needs; adding a second scale duplicates without benefit. Revisit if a real layout demands something Tailwind's scale can't express.
- **Gradient button `:hover`** — DESIGN.md describes "subtle gradient from `primary` to `primary-container`" for primary buttons; we implement the solid-container variant and leave gradient for a v2 polish pass.
- **Glassmorphism toasts** — specced, no consumer; utility class `.glass-card` can be added when Toast lands.
