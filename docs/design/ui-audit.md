# UI audit and modern direction

Source: the five demo screens in `crypto_strategy_lab_screens.zip` (realtime,
discovery, backtest, news, strategy builder). Behavior is owned by the OpenSpec change;
this document owns the visual direction.

**Current direction (UI v0.2, original direction approved 2026-12-08):** the light instrument-ledger
system supersedes the dark v0.1 direction described below. The UI pack lives under
[`mockups/`](mockups/): the
[component and state sheet](mockups/crypto-strategy-lab-v0.2-spec.html),
[tokens](mockups/design-tokens-v0.2.json), [review](review/ui-review-v0.2.md),
[requirements trace](review/ui-requirements-trace-v0.2.md),
[implementation handoff](review/implementation-handoff-v0.2.md), and
[interaction flows](mockups/crypto-strategy-lab-v0.2-flows.html). The v0.1 material below
is historical.

The latest full UI review is [ui-review-v0.2.md](review/ui-review-v0.2.md). Its legibility,
metadata, interaction, and responsive refinements await approval. Only the light
four-chart base in draft PR #30 was separately approved as a partial implementation
on 2026-12-12; see [approvals.md](approvals.md).

## Verdict

The demo proves feature coverage, but it reads as a generic SaaS admin template: white
cards on gray, a permanent left sidebar, a subscription card, and a right rail full of
nested panels. The replacement should feel like a **dark research terminal**: one canvas,
fewer borders, stronger hierarchy, and data-first typography.

The current screens are a feature inventory, not the design source of truth.

## What works

- The 2x2 multi-timeframe chart layout matches the task.
- Chart + trade table is the right pairing for backtesting.
- Search progress and the candidate/leaderboard relationship are visible.
- Sentiment distribution is shown as a proportion, not just a label.
- The strategy composer exposes signal direction and weight, which is the right idea.

## What to change

1. **Card overload.** Almost every section is a bordered card, often nested. The eye has
   no primary path. Use a small number of surfaces and separate sections with spacing and
   dividers.
2. **Weak hierarchy.** Titles, labels, values, and metadata often share the same weight
   and size. Prices and decisions should be the loudest elements; labels should recede.
3. **Tiny typography.** Several tables and chart labels sit below a comfortable reading
   size. Use a 12/14/16 scale with tabular numbers for data.
4. **Repeated controls.** Each chart repeats its own load/update controls. Use one shared
   command bar and compact per-chart timeframe controls.
5. **Permanent right rail.** The right rail steals roughly a quarter of the width from
   the charts. Make it a collapsible inspector.
6. **Irrelevant account UI.** The "Pro Student" subscription card and the large account
   footer do not belong in this product demo.
7. **Mixed language and terminology.** The screens alternate Vietnamese and English
   labels. Pick one interface language and one glossary.
8. **Color semantics are overloaded.** Green means connection, buy, and profit; red means
   sell and loss. Reserve green/red for market direction and P&L; use one accent for
   actions and selection.
9. **Feature creep.** The strategy builder with prompt/URL extraction, SMC, Wyckoff, and
   stop-loss/take-profit is beyond the current MVP. Keep it out of the primary flow or
   split it into a separate change.
10. **States are missing.** Loading, empty, error, stale, and disconnected states need
    designed surfaces, not generic spinners or blank charts.

## Direction: dark research terminal

**Personality:** precise, calm, dense, editorial. A trading cockpit for one researcher,
not a marketing dashboard.

### Principles

- One canvas, not a grid of cards.
- Hierarchy through type and space, not borders.
- One accent for action; green/red only for market direction and P&L.
- Dense but breathable: 8px grid, 12/14/16 type, 44px targets.
- Persistent command bar, tabs, and a collapsible inspector.
- Tables and charts share the same typographic rhythm and number formatting.
- Every state is designed: loading, empty, error, stale, disconnected.

### Tokens

| Token | Value | Use |
|---|---|---|
| `bg` | `#07090C` | App background |
| `surface` | `#0D1117` | Panels, chart canvas |
| `surface-2` | `#121821` | Raised rows, hover |
| `border` | `#222A35` | 1px separators and panel edges |
| `text` | `#E6EDF3` | Primary text |
| `text-2` | `#9AA7B8` | Secondary text and labels |
| `text-3` | `#6B7787` | Metadata and disabled |
| `accent` | `#C7F75A` | Primary action, selection, focus |
| `accent-2` | `#5EEAD4` | Secondary data line, MA |
| `positive` | `#2DD4A7` | Buy, profit, connected |
| `negative` | `#FF6B81` | Sell, loss, error |
| `warning` | `#F5B544` | Stale, degraded, caution |
| `info` | `#7DD3FC` | Informational annotation |

- **UI type:** Inter, 400/500/600/700; 12px labels, 14px body, 16px section, 24/32px page
  titles.
- **Data type:** JetBrains Mono, 400/500/600, tabular numbers for prices, metrics, and
  tables.
- **Spacing:** 4, 8, 12, 16, 24, 32, 48, 64.
- **Radii:** 6px controls, 10px panels, 14px modal, 999px chips.
- **Motion:** 150-200ms ease-out for state changes; 300ms for panel expansion; respect
  `prefers-reduced-motion`.
- **Elevation:** surface color and 1px borders; no drop shadows except modals.

### Layout

```text
+------+--------------------------------------------------------------+
| rail | command bar: pair search, sync, status, latency, UTC clock   |
|      +--------------------------------------------------------------+
|      | tabs: Realtime | Discovery | Backtest | News                 |
|      +---------------------------------------------+----------------+
|      |                                             | inspector      |
|      |              workspace canvas               | (collapsible)  |
|      |                                             |                |
|      +---------------------------------------------+----------------+
|      | strategy dock: selected chips, weights, run search          |
+------+--------------------------------------------------------------+
```

- Left rail: 64px icon rail, expands to 220px on hover/pin. No subscription card.
- Command bar: 56px. Pair search, sync toggle, connection, latency, clock, avatar.
- Tabs: 44px, URL-addressable.
- Inspector: 320px, collapsible; never permanent on smaller widths.
- Strategy dock: 72px, collapsible; selected strategies, combination policy, run action.

## Screen blueprints

### Realtime

- Remove the permanent right rail and the repeated "load 1000" buttons.
- One shared pair/timeframe command bar; each chart keeps a compact timeframe control.
- 2x2 chart grid with a focus action on each chart. One chart at a time can expand to the
  full canvas.
- Chart header: symbol, last price, change with arrow, timeframe chips, focus/overflow.
- Chart body: candles, MA line, volume histogram at 40% opacity, last-price line, optional
  support/resistance bands.
- Footer: volume, MA value, crosshair hint, stale/connection state.
- Inspector: active strategy signal, weight stack, connection health, mini leaderboard.
- Stale state: amber rule and "Stale 00:42" label; never present stale data as live.

### Discovery

- Two full-height views: Build & run and Leaderboard, never a short stacked pair.
- Three-pane workbench instead of three columns of cards:
  - Left: searchable strategy library with category filters and enable toggles.
  - Center: composer with selected strategy tags, weights, combination policy,
    stop-condition configuration, and an unevaluated draft state.
  - Right: run inspector with progress, tested/failure counts, current candidate,
    pause/resume, and top-five preview.
- Leaderboard is a full-height table, not a stack of cards: rank, strategy, return, win
  rate, max drawdown, trades, score.
- SMC/Wyckoff remain disabled or hidden until they are in the approved scope.

### Backtest

- Single toolbar: pair, timeframe, date range, capital, strategy, fees, slippage, run.
- Six-metric strip: return, net P/L, win rate, max drawdown, trades, Sharpe. Tabular
  numbers and sparklines only where they add meaning.
- Main split: chart 65%, trade table 35%. Selected trade highlights entry/exit on chart.
- Move "How profit is calculated" and "Assumptions" into small info popovers, not
  permanent cards.
- Trade table: sticky header, compact rows, row hover, selected row accent.

### News

- Top sentiment strip: positive/neutral/negative distribution with counts and percentages.
- Two-pane reader: news list (left) and article detail (right).
- Article detail: source, published time, related coins, sentiment label, score, content.
- Pipeline status lives in a drawer: collected, stored, analyzed, snapshot, last run.
- Remove the four-step LLM extraction diagram from the primary canvas.

### Strategy builder

The prompt/URL-to-strategy builder, SMC, Wyckoff, and stop-loss/take-profit flows are
beyond the current MVP. Keep them out of the primary navigation. If they return, design
them as a separate "Extensions" workspace with their own approval pass.

## Component inventory

- App shell: rail, command bar, tabs, status bar.
- Market: pair search, timeframe chips, sync toggle, connection badge, latency, clock.
- Chart panel: header, candle canvas, volume, overlays, crosshair, focus mode, stale state.
- Strategy: category chip, strategy tile, weight slider, policy segmented control, signal
  pill, score gauge, composite chip row.
- Search: method selector, stop-condition form, progress bar, candidate counter, run state.
- Leaderboard: sortable table, rank, sparkline, metric cells, selected row.
- Backtest: filter bar, metric tile, equity sparkline, trade table, trade marker.
- News: list row, sentiment pill, distribution bar, article reader, pipeline drawer.
- Feedback: inline error, empty state, skeleton, stale banner, toast.

## Figma frames

Create at 1440 x 900 first, then 1280 x 800 and 768 x 1024:

1. Realtime / four charts / inspector closed.
2. Realtime / four charts / inspector open.
3. Realtime / focus mode / stale state.
4. Discovery / composer / run in progress.
5. Discovery / leaderboard / completed run.
6. Backtest / results / selected trade.
7. Backtest / empty result / invalid range.
8. News / list + article / sentiment distribution.
9. Component sheet: chips, buttons, inputs, tabs, table rows, metric tiles, chart header.
10. State sheet: loading, empty, error, stale, disconnected, disabled.

## Approval gate

No frontend implementation starts until the Figma-importable mockup is explicitly
approved by the user and recorded in `docs/design/approvals.md`. See
`docs/design/figma-workflow.md`.
