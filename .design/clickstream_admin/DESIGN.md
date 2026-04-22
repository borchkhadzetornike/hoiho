# Design System Strategy: Kinetic Precision

## 1. Overview & Creative North Star
The Creative North Star for this design system is **"Kinetic Precision."** 

Database management tools often fall into the trap of "spreadsheet fatigue"—cluttered, grey-on-grey, and rigid. This system breaks that mold by treating ClickHouse's raw power with the elegance of high-end editorial layouts. We are moving away from the "standard dashboard" and toward a "command center" aesthetic.

By leveraging **Kinetic Precision**, we use intentional asymmetry, expansive negative space, and a high-contrast palette to guide the administrator’s eye to what matters most. We prioritize tonal depth over structural lines, ensuring the GUI feels like a living, breathing window into the data engine rather than a flat utility.

---

## 2. Colors & Tonal Depth
The palette is rooted in the ClickHouse heritage—charcoal, orange, and white—but elevated through a sophisticated layering of Material 3-inspired tokens.

### The Palette (Core Tokens)
- **Background:** `#131313` (Deep Charcoal)
- **Primary (Accent):** `#ffedc3` / `#ffcc01` (Signature Orange/Gold)
- **Secondary (Action):** `#ffb5a0` (Tonal Orange-Pink)
- **Surface Tiers:** From `surface_container_lowest` (`#0e0e0e`) to `surface_container_highest` (`#353535`)

### The "No-Line" Rule
**Strict Mandate:** Prohibit the use of 1px solid borders for sectioning or layout containment. 
Boundaries must be defined solely through background color shifts. For example, a User Management table should sit on a `surface_container_low` (`#1b1b1b`) area, while the surrounding navigation stays on the `background` (`#131313`).

### Surface Hierarchy & Nesting
Treat the UI as a series of physical layers. 
- **The Foundation:** Use `surface_dim` for the main workspace.
- **The Nested Layer:** Use `surface_container` for secondary panels (e.g., RBAC detail views).
- **The Elevated Layer:** Use `surface_container_high` for modals or active states.

### The "Glass & Gradient" Rule
To elevate the tool beyond a generic admin panel, use **Glassmorphism** for floating elements (like the SQL query runner or notification toasts). Use `surface_variant` at 60% opacity with a 20px `backdrop-blur`. Apply a subtle gradient transition from `primary` to `primary_container` for primary action buttons to give them "soul."

---

## 3. Typography
We utilize a dual-font strategy to balance technical authority with modern readability.

- **Display & Headlines (Space Grotesk):** This geometric sans-serif is used for data summaries and page titles. It feels engineered and precise.
  - `display-lg`: 3.5rem (Use for high-level metrics like "Total Cluster Nodes")
  - `headline-md`: 1.75rem (Use for section titles like "Role-Based Access Control")
- **Body & Labels (Inter):** A utilitarian, highly legible font for complex data tables and configuration labels.
  - `body-md`: 0.875rem (The workhorse for table data and descriptions)
  - `label-sm`: 0.6875rem (Used for metadata, e.g., "Last Login: 2m ago")

**Editorial Note:** Use wide tracking (0.05em) on `label` styles to enhance the "premium" feel.

---

## 4. Elevation & Depth
In this design system, height is conveyed through **Tonal Layering**, not shadows.

- **The Layering Principle:** Place a `surface_container_lowest` card on a `surface_container_low` section to create a soft, natural lift. This creates "breathable" hierarchy without the visual noise of borders.
- **Ambient Shadows:** Only use shadows for floating components (e.g., dropdowns). Shadows must be extra-diffused: `blur: 40px`, `y-offset: 10px`, and `color: rgba(0, 0, 0, 0.4)`. 
- **The "Ghost Border" Fallback:** If a border is required for accessibility (e.g., input fields), use `outline_variant` at 20% opacity. 

---

## 5. Components

### Buttons
- **Primary:** `primary_container` background with `on_primary_container` text. Use a 2px inner glow (top-down) for a tactile, "lit" effect.
- **Secondary:** Transparent background with a "Ghost Border" using `outline`.
- **Rounding:** Use `md` (0.375rem) for a professional, slightly sharp edge.

### RBAC Management Chips
- **Selection Chips:** Use `secondary_container` for active roles. 
- **Visuals:** Chips should be borderless. The state is communicated by the color shift from `surface_container_highest` (inactive) to `primary_container` (active).

### Data Tables (The Core of ClickHouse)
- **Constraint:** Forbid the use of divider lines between rows.
- **Alternative:** Use alternating row fills (`surface_container_low` vs. `surface_container_lowest`) or simply increase vertical white space (using the `1.5rem` spacing token) to separate records.
- **Header:** Use `label-md` in `on_surface_variant` with 10% opacity `surface_bright` background.

### Input Fields
- **Style:** Underline-only or subtle "Ghost Border." 
- **Focus State:** Transition the background to `surface_container_highest` and animate a 2px bottom-bar in `primary`. No "blue glow" defaults.

### Tooltips
- **The Glass Look:** Dark glass backgrounds (`surface_container_highest` at 80% opacity) with `backdrop-blur`. This ensures they don't block the underlying data entirely.

---

## 6. Do's and Don'ts

### Do:
- **Use Asymmetry:** Place high-level stats (nodes, health) in a non-standard grid to break the monotony.
- **Prioritize Data Color-Coding:** Use `error` (`#ffb4ab`) and `tertiary` (`#c6f7ff`) sparingly but decisively to signal health and performance spikes.
- **Embrace Space:** If a screen feels "empty," don't fill it with lines. Use the `spacing-xl` scale to let the data breathe.

### Don't:
- **Don't use 100% Black:** Always use `background` (`#131313`) to avoid "harsh" contrast that causes eye strain.
- **Don't use Standard Shadows:** Avoid the Material Design "floating card" look with heavy 1px borders or dark, tight shadows.
- **Don't use Icons as Decoration:** Icons should only be used if they represent an action or a status. Avoid "visual fluff."

---

## 7. Design Tokens Reference

### Roundedness Scale
- `sm`: 0.125rem (Tiny accents)
- `md`: 0.375rem (Standard buttons/inputs)
- `lg`: 0.5rem (Cards/Containers)
- `full`: 9999px (Pills/Status indicators)

### Spacing Scale
- `4px`: Micro-adjustments
- `8px`: Tight grouping
- `16px`: Component internal padding
- `24px`: Section spacing
- `48px`: Hero/Major layout separation