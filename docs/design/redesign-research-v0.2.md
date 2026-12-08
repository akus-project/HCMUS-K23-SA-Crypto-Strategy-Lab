# UI v0.2 redesign research

**Status:** Proposal. Not approved. Frontend implementation stays gated by
[approvals.md](approvals.md) and `x-ui-approval` until a new mockup is explicitly approved.
**Scope:** product shell and the four approved workspaces; no new product capabilities.

## What the product actually is

Crypto Strategy Lab is a single-user research instrument. The user composes strategies,
runs bounded backtests and searches, compares results in a context-scoped leaderboard, and
reads news sentiment. It does **not** place orders, hold a portfolio, or show an order book.
The primary loop is:

```text
compose -> run -> compare -> inspect evidence -> adjust
```

The current v0.1 mockup borrows too heavily from an execution terminal. The redesign should
make the research loop and the experiment evidence the centre of the interface.

## What v0.1 gets right

- Four charts on Realtime and a token-driven dark theme.
- A thin frontend with no strategy, backtest, or ranking logic.
- Four clear workspaces: Realtime, Discovery, Backtest, News.
- An explicit approval workflow and a documented state inventory.

## What no longer fits

1. **Execution-terminal identity.** "Binance live", buy/sell signals, and trade language
   imply order execution the product does not have. Research provenance is missing.
2. **The default AI-terminal palette.** Near-black plus acid lime is the generic
   "AI crypto" look. It competes with green/red P&L semantics.
3. **Tiny typography.** The mockup uses 9–10px labels even though the audit asks for a
   12/14/16 scale. Long research sessions need calmer, larger type.
4. **A chart grid with no stated job.** The 2×2 grid mixes same-asset timeframes and
   different assets. A multi-chart layout should do one job: one asset at several
   resolutions, or several assets at one moment.
5. **A permanent inspector.** The 320px right rail takes space from the charts and repeats
   connection, strategy, and leaderboard content.
6. **No visible evidence trail.** Dataset hashes, strategy versions, parameters, seeds,
   engine versions, and code revisions are the product's differentiator; they are absent
   from the visual language.
7. **Navigation duplication.** A left rail and a tab bar both switch the same four
   workspaces.
8. **Generic empty states.** "No data" does not say what is missing, why, or what to do.

## Research findings

### 1. Research instrument, not trading cockpit

Trading-terminal research consistently favours a dense, three-zone layout: execution in the
centre, context at the edges, awareness in the periphery. Crypto Strategy Lab has no
execution zone. Its equivalent is the **experiment**: the active run, its inputs, and its
result. The centre should belong to the evidence, not to buy/sell controls.

Sources: [Lazarev crypto dashboard layouts](https://www.lazarev.agency/articles/crypto-dashboard-design),
[NexusFi trading workspace design](https://nexusfi.com/a/platforms/trading-workspace-design).

### 2. Multi-chart layouts need one job

A second chart earns its space only when it removes a frequent switch. Layouts should do
one of two things: the same asset at several resolutions, or several assets at the same
moment. Mixing both makes the user re-orient on every glance. The current 2×2 grid does
not say which job it is doing.

Source: [How professional traders use multi-chart layouts](https://entry.fi/blog/how-professional-traders-use-multi-chart-layouts).

### 3. Density needs hierarchy, not decoration

High-density interfaces work when primary values are large and full-opacity, supporting
data recedes, and numbers use tabular figures. Decorative colour competes with price data.
Green/red must be paired with a sign or arrow, never colour alone. Twelve-pixel labels are
the floor; 16–20px primary values are the target.

Sources: [What trading UIs actually need](https://www.nuzair.com/blog/what-trading-uis-actually-need),
[Wandr trading dashboard guide](https://www.wandr.studio/blog/fintech-trading-dashboard-design),
[uiskillbook Webull breakdown](https://www.uiskillbook.com/design-md/webull.md).

### 4. Live data is a UI state

A changing number is information. Freshness, staleness, reconnects, and feed failures need
explicit treatments. Never present a frozen price as live. The interface should show the
age of the last update and keep the last closed candle visible when the stream drops.

Source: [Wandr on real-time trust](https://www.wandr.studio/blog/fintech-trading-dashboard-design).

### 5. Provenance is the product's identity

The specs require every experiment to record symbol, timeframe, date range, dataset hash,
strategy version, parameters, fees, slippage, seed, engine version, and code revision. A
research tool should make that evidence visible, not bury it in a detail page. This is the
most distinctive visual opportunity in the product.

Sources: [backtesting spec](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md),
[leaderboard spec](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md).

### 6. Prompt shape for design tools

The strongest prompt frameworks converge on five parts:

- **Task** — the artifact and the outcome.
- **Context** — who uses it, in what moment, and why.
- **Elements** — named components, data, copy, and layout.
- **Behaviour** — states, transitions, and interactions.
- **Constraints** — tokens, scope, accessibility, and what must not change.

Sources: [Figma TC-EBC framework](https://www.figma.com/blog/designer-framework-for-better-ai-prompts/),
[v0 prompting guide](https://vercel.com/blog/how-to-prompt-v0),
[Superdesign prompt library](https://superdesign.dev/blog/ui-design-prompts).

## Design principles

1. **Research instrument, not trading cockpit.** The experiment is the centre of gravity.
2. **One question per workspace.** Realtime asks what the market is doing; Discovery asks
   what to test; Backtest asks whether it worked; News asks what context surrounds it.
3. **Provenance as a first-class surface.** Dataset, version, seed, and revision are always
   one glance away.
4. **Density with a spine.** 12px labels, 14px body, 16–20px data, 28–36px hero values.
5. **Chart context must be explicit.** Show whether charts are linked by symbol or interval.
6. **Calm colour.** One petrol action accent for actions and selection, and a quiet signal
   colour for secondary chart lines and links. Green/red only for market direction and P&L.
   Amber only for stale or degraded states.
7. **States are evidence.** Every empty, stale, error, and disconnected state says what
   happened and what the user can do next.
8. **Progressive disclosure.** The context drawer collapses; the run ledger can be hidden.
9. **Fixed shell, local scrollers.** The command bar, context bar, and run ledger never
   scroll. Each chart grid, discovery pane, leaderboard table, trade table, article list,
   and reader owns its scroll. At short heights the metric band scrolls horizontally, the
   filter compacts, and the provenance strip folds into Details. Never scroll the whole page
   or the active view.

## Directions

### Direction A — Instrument Panel (recommended, light)

**Idea:** a precision lab instrument on drafting paper. Light canvas, ink text, a petrol
selection detail, and a quiet **context bar** that keeps the active experiment readable.
Technical evidence sits one click away in a Details popover.

- **Palette:** canvas `#EEF0EB`, surface `#FBFBF7`, raised `#F4F5F0`, strong `#E6E9E2`,
  rule `#D2D7CF`, text `#161A1D`, muted `#5C666B`, faint `#6E797E`, accent `#1F6B66`,
  signal `#2F6F8F`, positive `#1E7A52`, negative `#B23A48`, warning `#8A5A12`.
- **Type:** Instrument Sans for UI; IBM Plex Mono for prices, metrics, hashes, and seeds.
- **Header:** one 60px command bar with the brand, icon mode tabs, a command search, a
  run/feed status cluster, and help. Active mode uses a raised surface and a 2px ink rule,
  not a pill.
- **Structure:** a 44px context bar with the active symbol, range, strategy, dataset, and
  run; a central workspace; a collapsible 300px context drawer; and a 44px run ledger.
  `Change context` is visible; full provenance lives in `Details`.
- **Realtime:** 2×2 chart grid with explicit `Link symbol` / `Link interval` controls; the
  grid is either one asset at four intervals or two assets at two intervals, never an
  accidental mix.
- **Risk:** petrol can read as a link colour; keep it for selection and focus, not body
  links. Warning is a separate dark amber and always paired with text.

### Direction B — Research Notebook

**Idea:** a lab notebook. Warm paper shell, ink text, serif section titles, charts as dark
plates, and margin annotations that record why a run mattered.

- **Palette:** paper `#F2EEE5`, ink `#15191C`, rule `#D8D2C6`, vermilion `#C2543D`,
  teal `#3F7F73`, positive `#2F7D5C`, negative `#B23A48`, warning `#B7791F`.
- **Type:** Newsreader for headings; Public Sans for UI; IBM Plex Mono for data.
- **Structure:** 12-column editorial grid, left margin for notes, 2×2 dark chart plates,
  bottom run timeline.
- **Risk:** the bright shell may fatigue during long chart sessions, and the serif voice
  can read as a blog rather than an instrument.

### Direction C — Signal Atlas

**Idea:** a cartographic view of markets and strategies. Charts are plates on an atlas;
experiments form a timeline; a left index holds saved strategies and datasets.

- **Palette:** midnight `#0A1220`, bone `#E9E4D8`, brass `#C9A227`, sea glass `#7FB7A8`,
  coral `#E06C5A`.
- **Type:** Manrope for UI; Spline Sans Mono for data.
- **Structure:** index rail, central chart atlas, bottom experiment timeline.
- **Risk:** the map metaphor can become ornament and slow down reading. It is the most
  expensive direction to execute well.

## Recommendation

Choose **Direction A — Instrument Panel**. It keeps the density and chart focus of v0.1,
removes the generic acid-lime terminal identity, and makes the product's research evidence
the memorable element. It is also the lowest-risk direction for the existing React and
Lightweight Charts shell.

## Wireframes

### Shell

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

### Realtime

```text
+----------------------------------------------------------------------------------+
| Realtime              Link symbol [ ]   Link interval [x]              Drawer  |
+--------------------------------+-------------------------------------------------+
| BTCUSDT  5m     68,412 +0.42%  | BTCUSDT  15m    68,410 +0.31%                  |
| candles / volume / MA / S/R    | candles / volume / MA / S/R                     |
+--------------------------------+-------------------------------------------------+
| BTCUSDT  1h     68,388 +0.18%  | BTCUSDT  4h     68,201 +0.07%                   |
| candles / volume / MA / S/R    | candles / volume / MA / S/R                     |
+--------------------------------+-------------------------------------------------+
```

### Discovery

```text
+ Library 280 -------+ Composer ----------------------+ Run inspector 320 --------+
| search / category  | selected strategies / weights  | method / stop conditions  |
| strategy list      | policy / signal preview        | progress / failures       |
|                    | [Run search]                   | pause / resume            |
+--------------------+--------------------------------+---------------------------+
| Leaderboard: BTCUSDT 5m / 2026-01-01 to 2026-03-31                              |
| rank  strategy  score  return  win  maxDD  trades  PF  Sharpe                  |
+----------------------------------------------------------------------------------+
```

### Backtest

```text
+ symbol | timeframe | range | capital | strategy | fees | slippage | [Run backtest] +
+ return | net P/L | win rate | max drawdown | trades | Sharpe ----------------------+
| chart 65%                                                | trades 35%             |
| selected trade markers                                   | compact table          |
+-------------------------------------------------------------------------------+
| Dataset hash / strategy version / parameters / seed / engine / revision         |
+-------------------------------------------------------------------------------+
```

### News

```text
+ All 128 | Positive 54 / 42% | Neutral 41 / 32% | Negative 28 / 22% | Unclassified 5 |
| articles 360                                    | reader                         |
| list / selected row                             | title / source / published     |
|                                                 | coins / label / score / body   |
+----------------------------------------------------------------------------------+
| pipeline status drawer: collected / stored / analyzed / snapshot / last run      |
+----------------------------------------------------------------------------------+
```

## Screen-by-screen changes

### Realtime

- Remove the duplicated rail; one top command bar owns navigation.
- Add the context bar with human-readable context and a Details popover for provenance.
- Add the run ledger.
- Replace the permanent inspector with a collapsible context drawer.
- Add `Link symbol` and `Link interval` controls; show the active lock state.
- Use 12px labels, 14–16px chart data, 20px last price, and 36px only for the page hero.
- Keep last candles and show an amber stale rule with elapsed time when the feed drops.

### Discovery

- Make the three-pane layout explicit: library, composer, run inspector.
- Move stop conditions, progress, failure count, and pause/resume into the run inspector.
- Keep the leaderboard below as a full-width table with a sticky header and sortable
  metrics.
- Show null metrics as `—` with an explanation; never invent values.
- Put the experiment provenance in an expandable row, not a separate screen.

### Backtest

- Lead with the filter bar and six-metric strip. Each tile has a 30px metric-specific
  sparkline and a period label; the headline is the current value, and the graph shows the
  change. The charts differ by metric: weekly return columns, weekly P/L columns, rolling
  win-rate line with a 50% baseline, drawdown area, weekly trade columns, and Sharpe
  histogram. See [metric-card-research-v0.2.md](metric-card-research-v0.2.md).
- Keep the chart and trade table split at 65/35.
- Highlight entry and exit only when the trade context matches the chart.
- Show a real no-trade state and defined null metrics.
- Make the provenance block a quiet, copyable strip.

### News

- Lead with a compact sentiment filter row with counts and percentages, not a separate
  distribution card.
- Keep the two-pane reader.
- Mark unclassified articles explicitly; never map failure to neutral.
- Keep pipeline status in a drawer, not in the primary canvas.

## Risks and open questions

- **New controls:** chart linking, the context bar/Details popover, and the run ledger are
  UI affordances, not new backend capabilities. They need explicit approval before
  implementation.
- **Colour semantics:** petrol is the selection/focus accent; warning is a separate dark
  amber. Tag and badge borders stay neutral; no tinted border is lighter than its text.
- **Theme:** v0.2 is light-first. A dark variant is out of scope for this review.
- **Density:** 12px labels and 44px hit areas will make the interface larger than v0.1;
  confirm the trade-off between density and readability.
- **Scope:** no order execution, order book, portfolio, stop-loss/take-profit, SMC,
  Wyckoff, prompt-to-strategy, or additional exchanges.
- **Gate:** v0.1 remains the approved version for the current implementation. v0.2 needs a
  new approval record and a new `x-ui-approval` state.

## Mockup artifacts (proposal)

- Product screens: [crypto-strategy-lab-v0.2.html](mockups/crypto-strategy-lab-v0.2.html)
- Components and states: [crypto-strategy-lab-v0.2-spec.html](mockups/crypto-strategy-lab-v0.2-spec.html)
- Shared tokens and styles: [crypto-strategy-lab-v0.2.css](mockups/crypto-strategy-lab-v0.2.css)
- Component research and prompt:
  [component-research-v0.2.md](component-research-v0.2.md) and
  [component-prompt-v0.2.md](component-prompt-v0.2.md)
- Screenshots: [screens-v0.2](mockups/screens-v0.2/)
  - [Realtime 1440](mockups/screens-v0.2/01-realtime-1440.png)
  - [Discovery 1440](mockups/screens-v0.2/02-discovery-1440.png) ([full content reference](mockups/screens-v0.2/02-discovery-1440-tall.png))
  - [Backtest 1440](mockups/screens-v0.2/03-backtest-1440.png)
  - [News 1440](mockups/screens-v0.2/04-news-1440.png)
  - [Realtime 1280](mockups/screens-v0.2/05-realtime-1280.png)
  - [Backtest 1280](mockups/screens-v0.2/08-backtest-1280.png)
  - [Discovery 1280](mockups/screens-v0.2/09-discovery-1280.png)
  - [Realtime 768](mockups/screens-v0.2/06-realtime-768.png)
  - [Components and states](mockups/screens-v0.2/07-spec-1440-tall.png)

## Next step

Review the v0.2 artifacts above and answer explicitly: **"Approve UI v0.2"** or
**"Changes requested: <list>"**. A recorded approval is required before any frontend code
changes. The copy-paste prompt remains in [design-prompt-v0.2.md](design-prompt-v0.2.md).
