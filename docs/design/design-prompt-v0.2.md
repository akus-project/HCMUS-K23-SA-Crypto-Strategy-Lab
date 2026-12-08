# UI v0.2 design prompt

**Status:** Approved UI v0.2 (2026-12-08). Use this prompt to implement the approved
mockup; any material change still requires a new approval.
**Direction:** A — Instrument Panel, from [redesign-research-v0.2.md](redesign-research-v0.2.md).
**Use with:** Figma Make, v0, Claude, or a human product designer.

Attach these files when the tool supports attachments:

- `docs/design/redesign-research-v0.2.md`
- `docs/design/component-research-v0.2.md`
- `docs/design/metric-card-research-v0.2.md`
- `docs/design/component-prompt-v0.2.md`
- `docs/design/design-tokens-v0.2.json`
- `docs/design/mockups/crypto-strategy-lab-v0.2.html`
- `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`
- `docs/design/ui-audit.md` (v0.1 historical material; current note at top)
- `openspec/changes/bootstrap-crypto-strategy-lab/specs/`
- `docs/architecture/decision-gates.md`

## Long prompt

Copy everything between the two rules into the design tool.

---

### Task

Redesign **Crypto Strategy Lab**, a single-user research dashboard for crypto strategies,
as a precision research instrument rather than a trading terminal.

Produce a complete desktop design system and four workspace screens:

1. Realtime
2. Discovery
3. Backtest
4. News

Create the primary frames at **1440 × 900**, responsive variants at **1280 × 800** and
**768 × 1024**, plus a component sheet and a state sheet. The design must be
Figma-importable and use the token contract below.

### Context

**Who uses it:** one researcher — a student or architect — working on a desktop for long
sessions. They are evaluating software architecture, not trading real money.

**What the product does:** it composes strategies, runs bounded backtests and random
searches, ranks results within a market context, and reads news sentiment. It does **not**
place orders, hold a portfolio, show an order book, or execute trades.

**The primary loop:** compose → run → compare → inspect evidence → adjust.

**What the screen must make obvious:** what is being tested, what happened, and whether the
result is trustworthy. The experiment — not a buy/sell button — is the centre of gravity.

**Current problems to fix:**

- The old mockup reads like an execution terminal: "Binance live", buy/sell controls, and
  trade language imply capabilities the product does not have.
- Near-black plus acid lime is the generic AI-crypto look and competes with P&L colour.
- Labels are 9–10px; the minimum is 12px.
- The 2×2 chart grid mixes same-asset timeframes and different assets without saying which
  job it is doing.
- A permanent 320px inspector steals space from the charts.
- Dataset hashes, strategy versions, parameters, seeds, engine versions, and code
  revisions — the product's evidence trail — are invisible.
- A left rail and a tab bar both switch the same four workspaces.
- Empty states say "no data" without saying what is missing or what to do.

### Elements

#### Shell

One 60px command bar, one 44px context bar, one central workspace, one collapsible
300px context drawer, and one 44px run ledger.

```text
+----------------------------------------------------------------------------------+
| CSL   Realtime  Discovery  Backtest  News   [Search ... ⌘K]   Run idle | Feed live |
+----------------------------------------------------------------------------------+
| Active context  BTCUSDT 5m-4h  MA+RSI v3  Dataset 9f2c...  Run #142 | Change | Details |
+----------------------------------------------------------------------------------+
|                                                                                  |
|   workspace                                                     context drawer  |
|                                                                                  |
+----------------------------------------------------------------------------------+
| Runs  #142 completed 12:04   #141 failed 11:58   #140 completed 11:42            |
+----------------------------------------------------------------------------------+
```

- **Command bar:** product mark, four mode tabs with line icons, global run state
  (`idle`, `running`, `paused`, `failed`), a command/search field, feed freshness, and help.
  The active mode uses a raised surface and a 2px ink rule, not a pill. No second
  navigation rail.
- **Context bar:** human-readable active context: symbol, range, strategy, dataset, and
  run. `Change context` is visible; full technical provenance (hash, seed, engine, revision,
  parameters, fees) opens in a `Details` popover. Do not put a dense provenance ribbon in
  the always-visible chrome.
- **Context drawer:** 300px, collapsible; on widths at or below 1280px it overlays instead
  of pushing the workspace. It shows the selected chart's overlay, feed freshness, and
  experiment provenance.
- **Run ledger:** 44px horizontal strip of recent runs with status and completion time.
  Clicking a run opens its result. It can collapse.

#### Screen 1 — Realtime

The primary question: **what is the market doing right now?**

- Workspace header: `Realtime`, `Link symbol` toggle, `Link interval` toggle, context
  drawer toggle.
- 2×2 chart grid. The grid must do one job: one asset at four intervals, or two assets at
  two intervals. The link controls must make the active job obvious.
- Each chart header: symbol select (16px semibold), source label (12px), last price
  (20px mono), change with sign and arrow (12px mono), five interval chips (1m, 5m, 15m,
  1h, 4h), and a small link indicator.
- Chart body: candlesticks, volume histogram at 40% opacity, MA/Bollinger/support-
  resistance overlays, strategy signals, and entry/exit markers. Leave a visible empty
  state when there is no data.
- Chart footer: volume, MA value, and O/H/L/C in 12px mono with separate labels; do not
  join metadata with decorative dots.
- Stale state: keep the last known candles, add an amber rule at the top of the affected
  chart, and show `Stale 00:42` with the last update time. Never label stale data live.
- Error state: identify the unsupported symbol or timeframe, and show no unrelated data.
- Context drawer: selected chart's strategy overlay, feed status, last update, and the
  experiment provenance. If no overlay is selected, say so.

#### Screen 2 — Discovery

The primary question: **what should I test next?**

- Three panes: strategy library (280px), composer (fluid), run inspector (320px).
- Library: search, category chips, strategy rows with an enable toggle and parameter
  summary.
- Composer: selected strategy chips, weight sliders, majority/weighted policy control, and
  a signal preview. The primary action is `Run search`.
- Run inspector: method (random), stop conditions, progress bar, tested count, failure
  count, current candidate, pause/resume, and run state.
- Leaderboard: full-width table below the composer, scoped by symbol, timeframe, and
  dataset range. Columns: rank, strategy, score, total return, win rate, max drawdown,
  trades, profit factor, Sharpe.
- Null metrics display as `—` with an explanation. Do not invent values or hide the
  distinction between a defined null and an invalid result.
- Entry detail: expand a row to show experiment ID, strategy version, parameters, dataset
  hash, seed, engine version, and completion time.

#### Screen 3 — Backtest

The primary question: **did this strategy work?**

- One filter bar: symbol, timeframe, date range, capital, strategy, fees, slippage,
  `Run backtest`.
- Six-metric strip: total return, net P/L, win rate, max drawdown, trades, Sharpe. Use
  16–20px tabular numbers. Each tile includes a 30px metric-specific sparkline with a period
  label: equity area for return, cumulative area for P/L, rolling line with a 50% baseline
  for win rate, underwater area for drawdown, weekly columns for trade count, and a rolling
  histogram for Sharpe. The headline value stays louder than the chart.
- Main split: chart 65%, trade table 35%. Selecting a trade highlights its entry and exit
  only when the symbol and timeframe match the chart.
- No-trade state: show defined null metrics and the message "No trades in this range",
  not fake zeros.
- Provenance strip: dataset hash, strategy version, parameters, fees, slippage, seed,
  engine version, code revision. Make it copyable.
- Failure state: show the error next to the run action and do not create an experiment row.

#### Screen 4 — News

The primary question: **what context surrounds this market?**

- Sentiment filter row: `All` plus positive / neutral / negative / unclassified tabs with
  counts and percentages for the selected coin and window. A window with no news is a
  neutral zero snapshot. Do not repeat the distribution in a separate card.
- Two-pane reader: article list (360px) and article detail. Detail includes source,
  published time, related coins, sentiment label, score, and content.
- Unclassified articles are labeled `Unclassified`; a model failure is never mapped to
  neutral.
- Pipeline status lives in a collapsible drawer: collected, stored, analyzed, snapshot, last
  run, and provider failure message.
- Controls: coin selector and window selector. Do not add a "Use in strategy" action unless
  the approved specs define it.

#### Component inventory

Design variants for default, hover, focus, disabled, selected, loading, empty, error,
stale, and disconnected where applicable:

`AppShell`, `CommandBar`, `ModeTabs`, `ContextBar`, `EvidencePopover`, `RunLedger`,
`ChartPanel`, `ChartHeader`, `ChartBody`, `ChartFooter`, `ContextDrawer`, `StrategyChip`,
`WeightSlider`, `PolicySegmentedControl`, `RunProgress`, `LeaderboardTable`, `MetricStrip`,
`TradeTable`, `NewsFilter`, `ArticleList`, `ArticleReader`, `EmptyState`, `ErrorState`,
`StaleBanner`, `ConnectionBadge`, `Button`, `IconButton`, `Select`, `Input`, `Tabs`,
`TableRow`, `Badge`, `Tooltip`.

Use SVG icons, not emoji. Icon-only buttons need accessible labels.

#### Token contract

Use these values. Do not reuse the old lime accent or the old v0.1 token values for new
work.

| Token | Value | Use |
|---|---|---|
| `canvas` | `#EEF0EB` | App background |
| `surface` | `#FBFBF7` | Panels, chart wells |
| `raised` | `#F4F5F0` | Rows, hover, inputs |
| `strong` | `#E6E9E2` | Selected surfaces |
| `rule` | `#D2D7CF` | 1px separators and neutral borders |
| `rule-strong` | `#AEB6AE` | Focused or selected borders |
| `text` | `#161A1D` | Primary text; primary button fill |
| `on-text` | `#F7F7F3` | Text on the ink-filled primary button |
| `muted` | `#5C666B` | Secondary text |
| `faint` | `#6E797E` | Metadata; never below 12px |
| `accent` | `#1F6B66` | Selection, focus, selected-row rule |
| `signal` | `#2F6F8F` | Secondary data line, links |
| `positive` | `#1E7A52` | Profit, buy direction only |
| `negative` | `#B23A48` | Loss, sell direction only |
| `warning` | `#8A5A12` | Stale, degraded, caution |
| `overlay` | `#161A1D61` | Drawers and modals |

**Type:** Instrument Sans for UI; IBM Plex Mono for prices, metrics, hashes, seeds, and
table numbers. Type scale: 12px label, 14px body, 16px section, 20px panel title, 28px page
title, 36px hero value. Line height 1.3 for data, 1.5 for prose. Tabular figures only.

**Spacing:** 4, 8, 12, 16, 24, 32, 48, 64. **Radii:** 0 panels and tables, 2px controls and
tags; no pills. **Borders:** 1px neutral rules; no shadows except drawers and modals. Tag
and badge borders stay neutral; never tint a border to match its text.
**Motion:** 150–200ms ease-out for state changes; respect `prefers-reduced-motion`.

**Layout:** 1440 × 900 primary; 1280 × 800 and 768 × 1024 variants. Minimum 44 × 44px hit
area. No horizontal scroll. Charts are the largest elements on Realtime.

#### Content

Use real labels and sentence case. Do not use lorem ipsum. Use these examples as the voice:

- Empty chart: "No candles for BTCUSDT 5m. The feed is offline."
- Stale feed: "Feed stalled 42s ago. Showing the last closed candle."
- Invalid chart: "BTCUSDT 30m is outside the supported scope. Choose 1m, 5m, 15m, 1h, or 4h."
- Empty leaderboard: "No completed experiments in this context. Run a backtest to create
  the first entry."
- Null metric: "Profit factor is not defined when there are no losing trades."
- Search running: "Testing candidate 37 of 120. 2 failures. Paused at the next candidate
  boundary."
- Empty news window: "No published articles in this 1h window. Sentiment is neutral by
  definition."

### Behaviour

- Changing one chart's symbol or interval must not change the other three unless the
  corresponding link toggle is on.
- Linked controls must show their state; an accidental mix of jobs is a defect.
- Drawers open and close without losing chart state.
- Stale and disconnected states keep the last known data and state the age.
- Selecting a trade highlights entry/exit only on the matching chart.
- Selecting a leaderboard row opens its experiment evidence.
- New experiment completion updates the leaderboard without a page reload.
- Keyboard order follows the visual order; focus is always visible.
- Live updates do not steal focus.

### Constraints

- Do not add order execution, order book, portfolio, authentication, billing, mobile app,
  stop-loss/take-profit, SMC, Wyckoff, prompt-to-strategy, or additional exchanges.
- Do not add fake live data. Show empty, loading, stale, error, and disconnected states.
- Do not use acid green, neon gradients, glassmorphism, gradient washes, glowing text, or
  emoji icons.
- Do not use 9–10px text. Do not use all-caps labels as decoration.
- Do not join metadata with decorative middle dots or em dashes.
- Green and red are reserved for market direction and P&L; always pair them with a sign or
  arrow.
- One action accent: petrol (`accent`). `signal` is a secondary data colour for chart lines
  and links, never for primary actions. Warning is a separate dark amber and always has text
  or an icon.
- Tag and badge borders stay neutral; never tint a border to match its text. Never use
  letters as app or market icons; use vector marks or neutral square markers.
- Icons never sit in a bordered or tinted container. Use the glyph alone; no icon chips,
  circles, or tinted tiles.
- Fixed shell, local scrollers. The command bar, context bar, and run ledger never scroll.
  The chart grid, discovery panes, leaderboard table, trade table, article list, and reader
  each own their scroll. At short heights the metric band scrolls horizontally, the filter
  compacts, and the provenance strip folds into Details; the page and the active view never
  scroll.
- The chart is the largest element on Realtime; no more than three nested panel levels.
- Every screen must map to an approved capability spec. If an element implies behaviour
  that is not specified, show it as a static concept and flag it; do not invent contracts.

### Definition of done

1. Four workspace screens plus component and state sheets exist at 1440 × 900.
2. Realtime and Discovery have 1280 × 800 and 768 × 1024 variants.
3. All token values, type sizes, spacing, and radii come from this prompt.
4. Every data element has an empty, loading, error, and stale treatment where applicable.
5. Four charts can be configured independently; link toggles are visible and honest.
6. The context bar, Details popover, run ledger, and experiment detail are present and
   readable.
7. No execution-terminal controls or unapproved features appear.
8. Contrast meets 4.5:1 for text and 3:1 for large text and UI boundaries.
9. Keyboard focus, labels, and reduced motion are specified.
10. The result can be imported into Figma without rebuilding the visual system.
11. Use Figma Auto Layout, variables, and component variants; no detached duplicate
    components.

---

## Short prompt for v0

```text
Build a four-screen research dashboard for a single crypto strategy researcher, in the
style of a precision laboratory instrument, not a trading terminal.

Screens:
1. Realtime: a 2x2 chart grid with symbol and interval controls, link-symbol and
   link-interval toggles, volume, strategy overlays, trade markers, and a collapsible
   context drawer. Include stale and disconnected states.
2. Discovery: strategy library, strategy composer with weights and policy, run inspector
   with stop conditions/progress/pause, and a context-scoped leaderboard table with
   sortable metrics and expandable experiment provenance.
3. Backtest: filter bar, six-metric strip with metric-specific sparklines, 65/35 chart and
   trade table, selected-trade markers, no-trade state, and a provenance strip.
4. News: sentiment filter row with counts and percentages, article list and reader,
   unclassified state, and a pipeline status drawer.

Shell: one 60px command bar with icon mode tabs, a command search, and a run/feed status
cluster; a 44px context bar with the active symbol, range, strategy, dataset, and run plus
`Change context` and `Details`; a 300px collapsible context drawer; and a 44px recent-run
ledger. Full provenance lives in the Details popover, not in the always-visible chrome. The
shell stays fixed; each chart grid, pane, table, and list scrolls internally.

Visual system: canvas #EEF0EB, surface #FBFBF7, rule #D2D7CF, text #161A1D, muted #5C666B,
faint #6E797E, accent #1F6B66, signal #2F6F8F, positive #1E7A52, negative #B23A48,
warning #8A5A12. Instrument Sans for UI, IBM Plex Mono for data. 12/14/16/20/28/36 type
scale. 12px minimum labels. Tabular numbers. 44px hit areas. 1px neutral borders, no
gradients, no glassmorphism, no pills, no tinted borders, no letter icons, no emoji.

Constraints: no order execution, portfolio, order book, authentication, stop-loss, SMC,
Wyckoff, or prompt-to-strategy. No fake live data. Show empty, loading, error, stale, and
disconnected states. Green/red only for P&L and direction, always with a sign or arrow.
Desktop-first at 1440x900, with 1280x800 and 768x1024 variants.
```

## Tool notes

- **Figma Make / Figma Design:** attach the current mockup and the specs. Ask for the
  structure first, then behaviour, then polish. Name the components exactly as listed
  above. Keep the token table in a `tokens.ts` or Figma variables collection.
- **v0:** use the short prompt first. Add one screen at a time and keep the token table in
  a shared CSS file. Do not let it invent backend data.
- **Claude / human designer:** use the long prompt. Ask for the low-fidelity wireframes
  before the high-fidelity screens.
- **Iteration:** change one thing at a time. State what changes and what must stay the same.
  Never re-describe the whole system for a small correction.

## Component library prompt

For component-level generation, use [component-prompt-v0.2.md](component-prompt-v0.2.md)
with the research in [component-research-v0.2.md](component-research-v0.2.md). That prompt
keeps shadcn/ui composition and accessibility but replaces the default shadcn skin with the
instrument-ledger system: 0-radius panels, 2px controls, square tags instead of pills,
ledger tables, and pinned component states.

## Approval request

After the mockup exists, send:

- Artifact path or Figma link
- Version (`UI v0.2`)
- Screen list and states
- Known trade-offs
- The direct question: **"Approve this UI version, or request changes?"**

Record the answer in [approvals.md](approvals.md) and update `x-ui-approval` before any
frontend code changes.
