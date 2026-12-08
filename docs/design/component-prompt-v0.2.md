# Component design prompt v0.2 — instrument ledger

**Status:** Proposal. Not approved. Do not implement frontend code until the resulting
component sheet and product mockup are approved in [approvals.md](approvals.md).
**Use with:** Figma Make, v0, Claude, or a human designer. Later implementation target:
shadcn/ui anatomy on Base UI or Radix, Tailwind CSS, CVA, Lucide icons.

Attach:

- [Component research](component-research-v0.2.md)
- [UI v0.2 product mockup](mockups/crypto-strategy-lab-v0.2.html)
- [UI v0.2 component sheet](mockups/crypto-strategy-lab-v0.2-spec.html)
- [Design tokens](design-tokens-v0.2.json) and the token table below
- [Capability specs](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/)

## Long prompt

Copy everything between the two rules.

---

### Task

Build a component library and a pinned state matrix for **Crypto Strategy Lab**, a
single-user crypto strategy research instrument. Use the anatomy and accessibility
patterns of shadcn/ui, but do **not** use the default shadcn skin.

Deliver:

1. A component sheet with real content, variants, sizes, and pinned states.
2. A state matrix that renders default, hover, focus, active, selected, disabled, loading,
   invalid, empty, stale, and error states side by side.
3. One composition screen assembled only from the approved components: the Realtime
   dashboard with four chart contexts.
4. Desktop frames at 1440 × 900, with 1280 × 800 and 768 × 1024 variants for the composition
   screen.

### Context

**User:** one researcher working at a desktop for long sessions. They compose strategies,
run bounded backtests and searches, compare experiment evidence, and read news sentiment.
They do not place orders.

**Visual identity:** a precision laboratory instrument, not a SaaS dashboard and not a
trading terminal. Light drafting-paper surfaces, ink text, a petrol selection detail, and
hairline rules. One canvas; few containers; no decorative colour.

**What is wrong with the current components:** they use too many rounded cards, pill
badges, status dots, and boxed fields. The result reads like a default AI-generated
dashboard. Keep the shadcn composition and accessibility; replace the radius, colour roles,
type, and container logic.

### Elements

#### Foundations

- **Colour roles:** `canvas` `#EEF0EB`, `surface` `#FBFBF7` chart wells and overlays,
  `raised` `#F4F5F0` hover/raised rows, `rule` `#D2D7CF` rules, `rule-strong` `#AEB6AE`
  focused borders, `text` `#161A1D` primary text and primary button fill, `on-text`
  `#F7F7F3`, `muted` `#5C666B`, `faint` `#6E797E`, `accent` `#1F6B66` selection and focus,
  `signal` `#2F6F8F` secondary data and links, `positive` `#1E7A52`, `negative` `#B23A48`,
  `warning` `#8A5A12`.
- **Type:** Instrument Sans for UI; IBM Plex Mono for prices, metrics, hashes, seeds, and
  table figures. 12px label, 14px body, 16px section, 20px panel title, 28px page title,
  36px hero value. Tabular figures. No 9–10px text.
- **Shape:** 0 radius for panels, tables, chart cards, drawers; 2px for controls, tags,
  inputs. No pills. 1px rules; no shadows except overlays.
- **Spacing:** 4, 8, 12, 16, 24, 32, 48, 64. Minimum 44 × 44px hit area.
- **Motion:** 150–200ms ease-out; state changes only; respect `prefers-reduced-motion`.

#### Components

Build these as composable parts, not monoliths:

1. **Button** — root, label, optional icon. Variants: primary (ink fill, light text),
   secondary (outline), ghost (text), destructive (negative text/outline), link. Sizes:
   sm, default, lg, icon. States: default, hover, focus-visible, active, disabled, loading.
   Loading composes a spinner and `disabled`; no `isLoading` prop.
2. **Tag / Badge** — root, optional 4px square marker, label. Variants: neutral, live
   (signal), warn (amber), positive, negative, accent, outline. 2px radius, transparent
   fill, always a neutral `rule` border. No pills and no tinted borders. Mono for data.
3. **Field / Input / Select / Date range** — label, control, description, error. Dense
   filters use a label above and a value on a 1px bottom rule, not a box. Focus uses a
   petrol bottom rule and a visible ring. Invalid uses `aria-invalid` plus a description.
4. **Tabs / ToggleGroup** — underline tabs for workspace modes and strategy categories;
   active state is a 2px ink underline. ToggleGroup for 2–5 exclusive options. Arrow-key
   navigation and focus.
5. **Table / DataTable** — table, header, body, row, head cell, cell, caption. Ledger
   style: no outer card, sticky header, 1px row rules, right-aligned tabular numbers,
   selected row with a 2px petrol accent left rule. Empty and loading states.
6. **Metric band** — one horizontal band, six items, vertical 1px rules. Label, value,
   30px metric-specific sparkline, period label, delta. No six cards and no single reused
   line shape: equity area for return, cumulative area for P/L, rolling line with a 50%
   baseline for win rate, underwater area for drawdown, weekly columns for trade count,
   rolling histogram for Sharpe. Missing history is a no-history state, not a flat line.
7. **Chart panel** — header, body, footer. Header: symbol, source, price, change, interval
   tabs. Body: candles, volume, overlays, signals, markers. Footer: volume, MA, OHLC.
   States: default, loading, empty, stale, disconnected, error.
8. **Drawer / Sheet** — context drawer and pipeline drawer. Overlay, content, title,
   description, close, body. Focus trap, Escape to close, return focus. 2px radius on the
   overlay panel only.
9. **Command bar** — brand, icon mode tabs, command search, run/feed status cluster, help.
   One navigation surface; active mode uses a raised surface and a 2px ink rule. States:
   default, search open, no results.
10. **Context bar** — active context label, symbol switcher, range, strategy, dataset, run,
    `Change context`, and `Details`. Human-readable always-visible context; full hash, seed,
    engine, revision, parameters, and fees live in the Details popover. States: default,
    compact, details-open.
11. **News filter** — tab list with All, Positive, Neutral, Negative, and Unclassified,
    counts and percentages, and a snapshot label. Scopes the article list; replaces a
    separate distribution card.
12. **Empty state** — rule, title, description, action. Say what is missing, why, and what
    to do next. Chart, table, search, and news variants.
13. **Skeleton** — text, chart, table. Reserve space; no custom pulse divs.
14. **Alert / inline error** — icon, title, description, action. Info, warning, error.
    Place errors near the action.
15. **Tooltip / Popover** — definitions only: null metric, dataset hash, seed. No hidden
    primary actions.
16. **Progress** — track, indicator, label. Show tested/total and stop reason.
17. **Switch / Checkbox** — square 16px check, not an iOS pill.
18. **Command menu** — dialog, input, group, item, empty. Keyboard first.

#### State matrix

Render these side by side, with the state name in the specimen label, not inside the
component:

| Component | States |
|---|---|
| Button | default, hover, focus, active, disabled, loading |
| Tag | neutral, live, warn, positive, negative, accent |
| Field | default, focus, invalid, disabled, read-only |
| Tabs | default, hover, active, focus, disabled |
| Table row | default, hover, selected, focus |
| Chart panel | default, loading, empty, stale, disconnected, error |
| Context bar | default, compact, details-open |
| News filter | default, active, focus |
| Drawer | closed, opening, open, closing |
| Empty state | chart, table, search, news |

### Behaviour

- Every interactive component is keyboard reachable and has a visible focus state.
- Overlays trap focus, close on Escape, and return focus to the trigger.
- Tabs and toggle groups support arrow keys, Home, and End.
- Tables support row focus and selection without losing column alignment.
- Loading, empty, error, stale, and disabled states preserve layout and do not invent data.
- Live updates do not steal focus.
- Buttons expose busy state through text and disabled semantics, not only a spinner.
- Tags and status markers never rely on colour alone; pair them with a word or a sign.

### Constraints

- Do not use the default shadcn skin: no zinc surfaces, no violet/blue primary, no
  `rounded-lg` cards, no default shadows, no pill badges.
- No gradients, glassmorphism, neon glows, or decorative illustrations.
- No emoji icons. Use SVG icons (Lucide) with accessible labels on icon-only controls.
- No letter icons for the app mark, coin badges, or any other icon. Use a vector mark or a
  neutral square marker.
- Icons never sit in a bordered or tinted container. Use the glyph alone; no icon chips,
  circles, or tinted tiles.
- No raw hex values inside components; consume semantic tokens.
- No nested cards. One canvas, rules and spacing do most of the structure.
- Fixed shell, local scrollers. The command bar, context bar, and run ledger never scroll.
  The chart grid, each discovery pane, the leaderboard table, the trade table, the article
  list, and the reader each own their scroll. At short heights the metric band scrolls
  horizontally, the filter compacts, and the provenance strip folds into Details; the page
  and active view never scroll.
- No tinted borders that are lighter than their text. Tag and badge borders stay neutral;
  status colour lives in the text and the 4px square.
- No text below 12px. No all-caps labels as decoration.
- No fake live data. Empty, stale, and disconnected states are explicit.
- No order execution, order book, portfolio, authentication, stop-loss, SMC, Wyckoff, or
  prompt-to-strategy.
- If an element implies behaviour that is not in the capability specs, show it as a static
  concept and flag it; do not invent contracts.

### Definition of done

1. Component sheet and state matrix exist at 1440 × 900.
2. The composition screen uses only the approved components and tokens.
3. Every component has the states listed in the matrix.
4. Contrast is at least 4.5:1 for text and 3:1 for large text and UI boundaries.
5. Keyboard, focus, Escape, and focus return are specified.
6. No default shadcn skin, pills, gradients, shadows, or raw colours.
7. Buttons, tags, fields, tabs, tables, metric bands, chart panels, drawers, empty states,
   skeletons, alerts, tooltips, progress, and switches are present.
8. The result can be rebuilt with shadcn/ui on Base UI or Radix and Tailwind variables
   without changing the visual system.

---

## Short prompt for v0 / Figma Make

```text
Build a component library for Crypto Strategy Lab, a single-user crypto strategy research
instrument. Use shadcn/ui composition and accessibility, but not the default shadcn skin.

Foundations: canvas #EEF0EB, surface #FBFBF7, rule #D2D7CF, text #161A1D, muted #5C666B,
faint #6E797E, accent #1F6B66 selection/focus, signal #2F6F8F data/links, positive #1E7A52,
negative #B23A48, warning #8A5A12. Instrument Sans for UI; IBM Plex Mono for data.
12/14/16/20/28/36 type scale. 0 radius panels and tables; 2px controls and tags; no pills,
gradients, glass, shadows, tinted borders, letter icons, or emoji. 12px minimum. 44px hit
areas.

Components: Button (ink primary, light text; outline secondary, ghost, destructive, link;
sm/default/lg/icon; default/hover/focus/active/disabled/loading). Tag (square outline,
neutral border; neutral/live/warn/positive/negative/accent). Field/Input/Select (label
above, 1px bottom rule, focus, invalid, disabled). Tabs/ToggleGroup (2px ink underline
active). Table (ledger, sticky header, right-aligned numbers, selected row petrol accent
left rule). Metric band (one band, vertical rules; each item has a metric-specific 30px
sparkline and period label, not six identical lines; not cards). Chart panel (symbol/source/
price/interval tabs, candles/volume/overlays, footer; empty/stale/error states). Drawer
(context and pipeline; focus trap, Escape, return focus). Command bar (one navigation
surface; icon mode tabs, command search, run/feed status). Context bar (active context,
Change, Details; technical evidence in a popover). News filter (sentiment tabs with counts
and percentages). Empty/Skeleton/Alert/Tooltip/Progress/Switch.

Show a pinned state matrix: default, hover, focus, active, selected, disabled, loading,
invalid, empty, stale, error. Compose one Realtime screen with four chart contexts using
only these components. Keep the shell fixed; each chart grid, pane, table, and list scrolls
internally. Never scroll the whole page. No default shadcn zinc/violet skin, no pill badges,
no rounded-lg cards, no fake live data.
```

## shadcn implementation notes

- Use shadcn/ui as source code, not as a package. Start from a custom preset, then edit
  `button.tsx`, `badge.tsx`, `input.tsx`, `select.tsx`, `tabs.tsx`, `table.tsx`,
  `sheet.tsx`, `empty.tsx`, `skeleton.tsx`, `alert.tsx`, `tooltip.tsx`, `progress.tsx`.
- Base UI is the default shadcn base in 2026; Radix and React Aria are alternatives. Pick
  one and keep it consistent.
- Define semantic CSS variables in the global stylesheet; do not hard-code hex values in
  component files.
- Use CVA for variants and `cn()` for conditional classes. Use `data-slot`, `data-state`,
  `data-icon`, and `aria-invalid` where the component supports them.
- Use `FieldGroup`/`Field` for form layout when available; use `ToggleGroup` for 2–5
  exclusive options; use `Badge` for tags; use `Empty` for empty states; use `Skeleton` for
  loading; use `Table` subcomponents for ledger rows.
- Replace default radius and colour tokens first; then adjust control heights and type.
  Changing component classes before tokens creates drift.
- Verify in the browser: typecheck, no console errors, no horizontal overflow, keyboard
  traversal, focus rings, light contrast, and one composition screen.
