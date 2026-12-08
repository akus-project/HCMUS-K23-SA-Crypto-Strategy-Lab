# Component research v0.2 — instrument ledger

**Status:** Proposal. Not approved. Frontend implementation remains gated by
[approvals.md](approvals.md) and `x-ui-approval`.
**Scope:** the component language for UI v0.2. No new product capabilities.

## What shadcn/ui actually is

shadcn/ui is not a package you install and import. It is a code-distribution system:
the CLI copies component source into the repository, and the team owns the code. The
current project describes three layers:

1. **A headless base** — Base UI (default since 2026), Radix Primitives, or React Aria.
   These provide focus management, keyboard behaviour, ARIA, and overlay mechanics.
2. **A style layer** — Tailwind CSS variables for semantic colours and `class-variance-authority`
   (CVA) for variants.
3. **A composition layer** — small, predictable parts (`CardHeader`, `CardTitle`,
   `TableRow`, `TableHead`, `TabsTrigger`) rather than monolithic components.

The useful ideas are **composition**, **semantic tokens**, **variants**, **open code**, and
**accessibility as a default**. The visual skin is replaceable.

Sources: [shadcn/ui introduction](https://ui.shadcn.com/docs),
[shadcn/ui blocks](https://ui.shadcn.com/blocks),
[Anatomy of shadcn/ui](https://manupa.dev/blog/anatomy-of-shadcn-ui).

## Why default shadcn now reads as AI slop

Default shadcn has become its own visual cliché: the same `rounded-lg` cards, the same
zinc surfaces, the same Inter/Geist type, the same muted violet or blue accent, pill badges,
soft shadows, and a dashboard layout assembled from the same blocks. The components are good;
the default skin is not a brand.

The lesson is not "avoid shadcn". It is **keep the anatomy, replace the skin**. The three
decisions that carry most of the personality are radius, colour roles, and type. A tighter
radius, a light drafting-paper palette, a technical mono for data, and rules instead of
cards make the same component structure feel like an instrument rather than a SaaS template.

Sources: [Which React UI library to pick (2026)](https://griffinwooldridge.com/blog/best-react-ui-component-libraries),
[shadcn design-system page principles](https://github.com/shadcn-ui/ui/blob/main/skills/shadcn/design-system-page.md).

## Principles for this product

1. **Structure over skin.** Adopt shadcn's anatomy and accessibility; do not adopt its
   default zinc/violet/rounded-card look.
2. **One canvas, rules not cards.** Sections are separated by 1px rules and spacing, not
   nested cards. Cards are reserved for chart wells, overlays, and the one primary surface.
3. **Square, not pill.** Controls use 2px radii; panels use 0; pills are banned. Status is
   a small square marker plus text, not a coloured capsule.
4. **Pinned states.** Default, hover, focus, active, selected, disabled, loading, invalid,
   empty, stale, and error are visible in the component sheet, not implied.
5. **Semantic roles, not raw colours.** Components consume tokens such as `panel`, `line`,
   `muted`, `positive`, `negative`, `warning`, `accent`; they never contain raw hex values.
6. **Composition over monoliths.** `Table` + `TableHeader` + `TableRow` + `TableCell`; not
   one `DataTable` with twenty props.
7. **Accessibility is part of the component.** Focus rings, labels, keyboard order, ARIA,
   reduced motion, and disabled semantics ship with the component.
8. **Vector marks, not letters.** The app mark and market badges use SVG marks or neutral
   square markers; never a letter in a circle.
9. **Icons are bare glyphs.** No border, background, circle, or tinted tile around an icon.
   The glyph alone carries the meaning.
10. **Fixed shell, local scrollers.** The command bar, context bar, and run ledger never
    scroll. Each chart grid, discovery pane, leaderboard table, trade table, article list,
    and reader owns its own scroll area. At short heights the metric band scrolls
    horizontally, the filter compacts, and the provenance strip folds into Details; the page
    and the active view never scroll.
11. **No decorative motion.** Motion only confirms a state change; 150-200ms ease-out.

## Component inventory and anatomy

| Component | Anatomy | Variants | States | Notes for this product |
|---|---|---|---|---|
| Button | root, label, optional icon | primary, secondary, ghost, destructive, link | default, hover, focus, active, disabled, loading | Primary is ink-filled with light text, not an accent fill. No `isLoading` prop; compose with `Spinner` + `disabled`. |
| Tag / Badge | root, optional square marker, label | neutral, live, warn, positive, negative, accent, outline | default, focus, selected | 2px radius, 1px neutral border, transparent fill. No pills and no tinted borders. Use mono for data tags. |
| Field / Input / Select | label, control, description, error | text, select, date, number, search | default, focus, invalid, disabled, read-only | Labels above the control. Dense filters use a 1px bottom rule, not a box. |
| Tabs / ToggleGroup | list, trigger, content | underline tabs, compact tabs | default, hover, active, focus, disabled | Active state is a 2px ink underline. ToggleGroup for 2-5 exclusive options. |
| Table / DataTable | table, header, body, row, head cell, cell, caption | default, compact, ledger | default, hover, selected, focus, empty, loading | Ledger style: no outer card, sticky header, 1px row rules, right-aligned tabular numbers, selected row gets a 2px petrol accent left rule. |
| Metric band | band, item, label, value, sparkline, period label, delta | default, positive, negative, neutral | default, stale, no-history | One horizontal band divided by vertical rules. Each item has a 30px metric-specific sparkline; not six identical cards or six identical lines. |
| Chart panel | header, body, footer, overlays, crosshair | default, stale, empty, error, loading | default, hover, focus, stale, disconnected | Header holds symbol, source, price, interval tabs. Footer holds volume, MA, OHLC. No card-on-card nesting. |
| Drawer / Sheet | overlay, content, header, title, description, close, body | context drawer, pipeline drawer | closed, opening, open, closing | Must have a title; focus trap; Escape closes; return focus to trigger. |
| Command bar | brand, icon mode tabs, command search, run/feed status, help | default, search-open | default, focus, open | One navigation surface. Active mode uses a raised surface and a 2px ink rule, not a pill. No duplicate rail + tabs. |
| Context bar | active context label, symbol switcher, range, strategy, dataset, run, Change, Details | default, compact | default, details-open | Human-readable always-visible context. Full hash, seed, engine, revision, parameters, and fees live in the Details popover, not a dense ribbon. |
| News filter | tab list, tab, count, snapshot label | all, positive, neutral, negative, unclassified | default, active, focus | Counts and percentages replace a separate distribution card. The filter scopes the article list. |
| Empty state | icon or rule, title, description, action | chart, table, search, news | empty | Say what is missing, why, and what to do next. |
| Skeleton | block, line, circle | text, chart, table | loading | Reserve space; no custom `animate-pulse` divs outside the primitive. |
| Alert / Inline error | root, icon, title, description, action | info, warning, error | default, dismissed | Error near the action, not at the top of the page. |
| Tooltip / Popover | trigger, content, arrow | tooltip, popover | closed, open | Use for definitions such as null metrics and dataset hashes. |
| Progress | root, track, indicator, label | determinate, indeterminate | idle, running, paused, complete, failed | Show tested/total and a stop reason. |
| Switch / Checkbox | root, indicator, label | switch, checkbox | off, on, focus, disabled | Square check, not an iOS pill. |
| Command menu | dialog, input, group, item, empty | default | closed, open, filtering, no-results | Use for the command bar/search; keyboard first. |

## What to borrow from popular systems

| System | Borrow | Avoid |
|---|---|---|
| **shadcn/ui** | Composition, CVA variants, semantic tokens, open code, accessibility defaults | Default zinc/violet skin, pill badges, rounded-lg cards |
| **Linear** | Surface ladder, hairline borders, one restrained accent, negative tracking at display sizes, no gradients | Proprietary type, marketing-page scale |
| **Vercel Geist** | Surface discipline, tabular numbers, tight spacing, quiet controls | The default Geist/Inter signature if it makes the product anonymous |
| **Radix / Base UI** | Headless keyboard, focus, ARIA, overlay mechanics | Unstyled primitives shipped without a visual system |
| **GitHub Primer / IBM Carbon** | Data-table density, form validation, empty states, accessibility documentation | Enterprise chrome and heavy navigation |
| **Stripe Dashboard** | Ledger-like tables, numeric alignment, restrained status colour | Card-heavy marketing surfaces |

Sources: [Linear design system](https://www.shadcn.io/design/linear),
[design system patterns](https://www.designsystems.one/design-systems/patterns),
[Radix Primitives](https://www.radix-ui.com/primitives),
[Base UI](https://base-ui.com/).

## Mapping to Crypto Strategy Lab

| App need | Component | Adaptation |
|---|---|---|
| Run a search or backtest | Button | Ink-filled primary; outline secondary; no gradient or shadow. |
| Show status | Tag | Square outline; live/warn/positive/negative/accent variants. |
| Filter strategies | Tabs | Underline tabs, not category pills. |
| Select a strategy | Toggle / Tag | Square check; selected tag is an outline, not a filled chip. |
| Enter a backtest context | Field / Select | Label above, value on a bottom rule. |
| Compare experiments | Table | Ledger, sticky header, numeric right alignment, selected row rule. |
| Summarise a backtest | Metric band | One band with vertical rules; each item has a metric-specific sparkline and period label. |
| Know the active experiment | Context bar + Details | Human-readable context; full technical evidence in a popover. |
| Filter news sentiment | News filter | Tabs with counts and percentages; scopes the article list. |
| Inspect a chart | Chart panel | Symbol, source, price, interval tabs, footer, overlays. |
| Inspect context | Drawer | Context and pipeline drawers, titled, focus-trapped. |
| Show no data | Empty state | Evidence copy: what is missing, why, and the next action. |
| Show loading | Skeleton | Chart, table, and text variants. |
| Show a failed run | Alert | Inline near the action; no experiment record. |
| Explain a null metric | Tooltip | Text definition, not a fake value. |

## Metric sparklines

A metric tile without variation is a number with no context. Each backtest metric gets a
30px sparkline with a period label, and the mark depends on the metric:

| Stat | Mark | Baseline | Colour | Period |
|---|---|---|---|---|
| Total return | equity line + area | 0% | positive | 3 months |
| Net P/L | cumulative line + area | $0 | positive | cumulative |
| Win rate | rolling line | 50% dashed | signal | rolling 10 |
| Max drawdown | underwater area | 0% | negative | underwater |
| Trades | weekly columns | 0 | signal | weekly |
| Sharpe ratio | rolling histogram | — | accent | rolling 20 |

Keep the headline value louder than the sparkline. No axes, gridlines, or legends; one
baseline and one last-point marker at most. Missing history is an explicit no-history state,
not a flat line. See [metric-card-research-v0.2.md](metric-card-research-v0.2.md).

## State matrix requirements

Every interactive component must pin these states in the design sheet:

- default
- hover
- focus-visible
- active/pressed
- selected (where applicable)
- disabled
- loading (where applicable)
- invalid (fields)
- empty / stale / error (data components)

The state name belongs in the specimen label, not inside the component. Render states side
by side so reviewers do not have to interact to see them.

## Component token contract

| Token | Value | Use |
|---|---|---|
| `canvas` | `#EEF0EB` | App background |
| `surface` | `#FBFBF7` | Panels, chart wells |
| `raised` | `#F4F5F0` | Hover, raised rows |
| `strong` | `#E6E9E2` | Selected surfaces |
| `rule` | `#D2D7CF` | 1px rules and neutral borders |
| `rule-strong` | `#AEB6AE` | Focused or selected borders |
| `text` | `#161A1D` | Primary text; primary button fill |
| `on-text` | `#F7F7F3` | Text on the ink-filled primary button |
| `muted` | `#5C666B` | Secondary text |
| `faint` | `#6E797E` | Metadata; minimum 12px |
| `accent` | `#1F6B66` | Selection, focus, selected-row rule, chart last-price line |
| `signal` | `#2F6F8F` | Secondary data line and links |
| `positive` | `#1E7A52` | Profit and buy direction |
| `negative` | `#B23A48` | Loss and sell direction |
| `warning` | `#8A5A12` | Stale, degraded, caution |
| `truncate` | — | Use the truncate primitive, not manual overflow classes |

**Borders:** tag and badge borders are always the neutral `rule` colour. Status colour
lives in the text and the 4px square marker. Never tint a border to match the status colour,
and never make a border lighter than the content it surrounds.
**Radii:** 0 for panels, tables, chart cards, drawers; 2px for controls, tags, inputs;
999px only if a future approved component specifically requires a pill (currently none).
**Type:** Instrument Sans for UI; IBM Plex Mono for numbers, hashes, seeds, and table
figures. 12px minimum; 14px body; 16px section; 20px panel title; 28px page title; 36px hero.
**Spacing:** 4, 8, 12, 16, 24, 32, 48, 64. **Borders:** 1px; no shadows except overlays.
**Motion:** 150–200ms ease-out; respect `prefers-reduced-motion`.

## Verification

- Contrast: text 4.5:1; large text and UI boundaries 3:1.
- Keyboard: every control reachable, visible focus, Escape closes overlays, focus returns.
- States: every variant and state in the matrix is rendered and reviewed.
- Composition: one real screen assembled only from the component set.
- Metric band: each item has the sparkline type that fits the metric, with a period label.
- Shell: the page and workspace never scroll; only component panes, tables, and lists do.
- No raw colours, no default shadcn skin, no pills, no gradients, no emoji icons.
- Tag and badge borders are neutral; no tinted border is lighter than its text.
- No fake live data; stale and disconnected states are explicit.

## Next step

Use [component-prompt-v0.2.md](component-prompt-v0.2.md) to generate or review the component
library. The product mockup at
[mockups/crypto-strategy-lab-v0.2.html](mockups/crypto-strategy-lab-v0.2.html) is the
composition proof; the component sheet is
[mockups/crypto-strategy-lab-v0.2-spec.html](mockups/crypto-strategy-lab-v0.2-spec.html).
