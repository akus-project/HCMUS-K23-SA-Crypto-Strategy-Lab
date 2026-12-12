# UI v0.2 requirements trace

Scope: the Figma-importable mockup at
[crypto-strategy-lab-v0.2.html](../mockups/crypto-strategy-lab-v0.2.html), the
component/state sheet, and the design rules. This is a design review, not evidence that the
production React app implements these behaviors. Implementation measurements and contracts
are in [implementation-handoff-v0.2.md](implementation-handoff-v0.2.md); deep-linked
interaction states are in
[crypto-strategy-lab-v0.2-flows.html](../mockups/crypto-strategy-lab-v0.2-flows.html).

Status values:

- **Match** — visible and consistent with the requirement.
- **Partial** — the surface exists, but a required state or behavior is only a specimen.
- **Not demonstrable** — backend or runtime behavior; the mockup does not claim it.
- **Open decision** — the mockup and the current spec disagree, or the owner must choose.
- **Fixed in review** — the earlier revision was missing it; this review added it.

## Owner design requirements

| Requirement | Evidence | Status |
|---|---|---|
| Light theme, not dark | Canvas `#EEF0EB`, surface `#FBFBF7`, ink text | Match |
| No AI-slop tags: neutral borders, no border lighter than its text, no pills | Status and metadata are unboxed; selectable strategy tags use a neutral outline equal to their text; radii are 0–2px | Match |
| No letter icons; icons borderless and backgroundless | Bar-chart app mark and trend coin glyphs; no icon containers | Match |
| Metric tiles lead with the current value and show change in a small chart; chart type varies by metric | Six metric tiles: weekly return columns, weekly P/L columns, rolling win-rate line with 50% baseline, drawdown area, weekly trade columns, Sharpe histogram | Match |
| Remove the news sentiment distribution card; use a sentiment filter with counts and percentages | Filter row: All 128, Positive 54/42%, Neutral 41/32%, Negative 28/22%, Unclassified 5/4%; no distribution card | Match |
| Header feels modern and provenance is user-friendly | 48px command bar with icon modes, workspace command, sample-data notice; Details popover with plain labels | Match |
| Fixed shell with reachable content | Fixed at standard sizes; owner-requested vertical-scroll fallback at ≤380px width or ≤480px height | Revised in UX consistency pass |
| Give Discovery components enough space | Full-height Build & run and Leaderboard views; all library items, composer controls, and five run rows visible at 1440×900 and 1280×900 | Match |
| Compact header and wider main section on all pages | 48/36px header, 20px page titles, 12px gutters, one compact heading row on desktop | Match |
| Record UI approval before implementation | `x-ui-approval: changes-requested` for the full v0.2 review set; only the four-chart base in draft PR #30 was approved as a partial implementation on 2026-12-12 | Partial: other UI remains gated |

## Realtime dashboard

Source: [realtime-dashboard spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/realtime-dashboard/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Four charts at once, each with independent symbol and timeframe | Four chart cards; each has a symbol select and 1m/5m/15m/1h/4h tabs; shown at 5m, 15m, 1h, 4h | Partial: controls are present, but changing them does not reload a chart in the static mockup |
| Live updates without a page reload | Not simulated; page is labeled Sample data | Not demonstrable |
| Chart overlays: moving averages, Bollinger Bands, support/resistance, signals, entries, exits | Indicator/signal examples remain; Backtest trade markers withheld because matching candle times are absent | Partial: runtime trade mapping required |
| Volume aligned with candles | Volume histogram shares the candle x-axis | Match |
| Missing volume marks the gap instead of inventing a value | State sheet has a Volume gap card | Fixed in review |
| Trade selection highlights entry and exit on the matching chart | Selecting a row updates textual entry/exit/return; unmapped trade markers are explicitly withheld | Partial: runtime matching markers required |
| Trade from another symbol/timeframe is not highlighted | UX supplement withholds the overlay and unrelated series for ETHUSDT 1h; recovery restores BTCUSDT 5m | Local specimen; runtime unverified |
| Stale data stays visible with an indicator and is not presented as live | Chart 3 has an amber top rule, Stale 00:42, last update, and "Showing last closed candle" | Match |
| Chart error state for an invalid symbol/timeframe | Error card in the state sheet | Partial: not shown in a product page |
| Reconnect clears the stale indicator | Not simulated | Not demonstrable |

## Backtesting

Source: [backtesting spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Historical simulation over symbol, timeframe, and closed date range | Filter bar exposes symbol, timeframe, date range, capital, strategy, fees, slippage | Partial: inputs are present; no run is simulated |
| Single-position long and short | Trade table shows Long and Short rows | Partial: display only; the position lifecycle is not simulated |
| Fees and slippage on entry and exit | Filter fields and chart footer show 10/5 bps | Match as display |
| End-of-data closure | Not shown | Not demonstrable |
| Every required metric: return, net P/L, win rate, max drawdown, trades, profit factor, Sharpe | Six-metric band plus Profit factor in the trade panel header | Fixed in review |
| Reproducible experiment inputs | Details popover and leaderboard detail row show dataset hash, version, parameters, fees/slippage, seed, engine, revision | Match |
| No-trade state with defined null values | State sheet has a No trades card | Fixed in review |
| Invalid range or failure creates no experiment and shows an error near the action | Error states exist in the sheet; no Backtest-specific failure specimen | Partial |

## Leaderboard

Source: [leaderboard spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/leaderboard/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Context-scoped ranking by symbol, timeframe, and dataset | Leaderboard header scopes BTCUSDT 5m, 2026-01-01 to 2026-03-31 | Match for one context; cross-context isolation is not demonstrable |
| Documented score with tie-break rules | "How ranking works" explains score order and tie-breaks | Fixed in review |
| Top-K view, default 10, configurable | Main mockup has a Top 10 label; UX supplement has a validated K control with default 10 | Local specimen; runtime unverified |
| Live updates without reload | Not simulated | Not demonstrable |
| Entry traceability: experiment, version, parameters, dataset | Detail row includes #142, MA+RSI+S/R v3, parameters, dataset, seed, engine, completion | Fixed in review |
| Entry metrics: score, return, net P/L, win rate, max drawdown, trades, PF, Sharpe | All columns are present | Fixed in review |
| Missing required metric excludes the entry | Row 4 shows null PF/Sharpe and is labeled a decision gate | Open decision: the current spec says exclude; the mockup shows it for review |
| Sort by return, win rate, drawdown, or Sharpe without re-running | Native sort control reorders rows by score, return, win rate, drawdown, or Sharpe; official rank stays unchanged | Fixed in review |
| Failed or incomplete experiments are excluded | No failed rows appear | Partial: cannot verify exclusion from a static sample |
| Re-rank from stored metrics after a score change | Not simulated | Not demonstrable |

## News sentiment

Source: [news-sentiment spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/news-sentiment/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Normalized news with source, published time, related coins, and content | Article rows show source and time; reader shows symbols and content | Partial: identifier, crawl time, and URL are not shown |
| Provider abstraction and failure isolation | Pipeline drawer reports one provider retry and says charts/backtests were unaffected; unclassified item remains visible | Match as display |
| Sentiment label and signed score between -1 and 1 | Rows show Positive +0.62, Neutral 0.00, Positive +0.41, Negative −0.55 | Fixed in review |
| Confidence distinct from signed score | Reader shows score and confidence separately | Fixed in review |
| Model and score-mapping versions | Reader shows Model finbert-v2 and Mapping v1 | Fixed in review |
| Snapshot with window, aggregate score/label, and generation time | Snapshot 12:00 UTC, Aggregate Positive +0.18, BTCUSDT 1h window | Fixed in review |
| Distribution counts and percentages that sum to 100 | 54/42, 41/32, 28/22, 5/4 | Match |
| Unclassified is explicit and never mapped to neutral | Unclassified row and reader state; no model result | Match |
| Sentiment strategy returns BUY/SELL/HOLD | Not shown on News | Not demonstrable |
| Published-time ordering | Rows descend 12:02, 11:48, 11:21, 10:57, 10:40 | Match |
| Late-crawled items outside the window are excluded | Not simulated | Not demonstrable |

## Strategy search

Source: [strategy-search spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Candidate generation and duplicate suppression | Not simulated | Not demonstrable |
| Random search with a recorded seed | Run inspector shows "Random search, seed 42" | Fixed in review |
| At least one stop condition; no unbounded run | Max candidates 120, max duration 10m, no improvement 50 | Match |
| Progress: state, tested, current candidate, failures | Testing candidates, 37 of 120, current candidate, 2 failures | Match |
| Pause and resume without retesting | UX supplement distinguishes pause requested/paused, resumes at the same tested count, and retains the run summary across views | Local specimen; runtime unverified |
| Candidate failure is recorded and does not stop the run | Failures 2 with the run still active | Match |
| Replaceable search method | Not UI-observable | Not demonstrable |

## Strategy engine

Source: [strategy-engine spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-engine/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Strategy contract and registration | Not UI-observable | Not demonstrable |
| Four built-in strategies with parameters | Library lists MA Crossover, RSI, Bollinger Bands, Support/Resistance with parameter summaries | Match |
| Composite strategy with majority/weighted policy | Selected tags, weights, Weighted policy, ties return HOLD | Match as configuration |
| Weighted combination with thresholds | Weights and policy are visible; threshold inputs are not | Partial |
| Draft signal is not fabricated | Signal preview reads "Not evaluated" | Match |
| Versioned definitions and reproducible old experiments | Context and Details show v3; leaderboard row references the version | Match |

## Market data

Source: [market-data spec](../../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md).

| Requirement | Evidence | Status |
|---|---|---|
| Supported symbols BTCUSDT and ETHUSDT | Symbol selects include both | Match as controls |
| Supported timeframes 1m, 5m, 15m, 1h, 4h | Interval tabs include all five | Match |
| Historical retrieval, aggregation, live ingestion, reconnect, gap recovery | Not UI-observable; the page is labeled sample data | Not demonstrable |

## Design rules

| Rule | Evidence | Status |
|---|---|---|
| One canvas, rules not cards; charts are the largest element on Realtime | Four chart wells; rules and spacing structure the page | Match |
| 12px minimum labels; 14px body; tabular data numbers | Labels are 12px, body/table 14px, mono for numeric evidence | Match |
| Page titles at 20px and pane titles at 14–16px | Page titles are 20px; Discovery pane titles are 16px; other panel titles are 14px | Match |
| 44px touch targets | Mobile nav, chart intervals, menus, trade rows, and article rows use 44px; dense desktop controls are 28–36px | Partial: documented desktop-density exception |
| One accent; green/red only for market direction and P&L | Petrol selection; ranking scores and news labels neutral; signed P/L green/red | Match |
| No pills, gradients, glass, emoji, letter icons, or tinted tag borders | Verified in CSS and screenshots | Match |
| Loading, empty, error, stale, disconnected, disabled states | State sheet covers all; volume gap and no-trade added in this review | Match |
| Fixed shell, local scrollers | Verified at 1440, 1280, 912, 800, 768, and 390 widths | Match |
| No fake live data | Global Sample data notice; stale chart says "Showing last closed candle" | Match |

## Component coverage

| Component | Status | Where it is used |
|---|---|---|
| Select / dropdown menu | Designed | Symbol/strategy pickers; native select retained for sort and short lists |
| Overflow menu | Designed | Secondary chart and row actions; primary actions stay visible |
| Toast | Designed and wired | Pause request in Discovery; async run results; errors persist |
| Tooltip | Designed | Null metric, truncated hash, icon-only control definitions |
| Weight control | Designed | Composite strategy weights; inline sum validation |
| Square switch | Designed | Strategy library enable control |
| Progress | Designed | Search run tested/total and paused/failed states |
| Date range picker | Designed | Backtest range and news window; native dates with validation |
| Loading (spinner / table skeleton) | Designed | Chart and table loading; disabled run actions |
| Search clear | Designed | Library filter and command fields |
| Removable tag | Designed | Composer selected strategies; removes its weight row |
| Toast action / inline retry | Designed | Pause notice; chart and request errors |
| No-history metric | Designed | Metric tile with a missing series; never a flat line |
| Empty state with action | Designed | Leaderboard empty state offers Run backtest |
| Motion and reduced motion | Interactive specimens | [Six motion studies](../mockups/crypto-strategy-lab-v0.2-motion.html): tabs, evidence, notice, progress, loading, and trade selection; no backend behavior claimed |
| Notification center / bell | Not added | Run ledger, pipeline drawer, and toasts already report status |
| Pagination | Not added | Tables and lists scroll; virtualize the news list when needed |
| Confirmation dialog | Not added | No destructive action is in scope; add one when it is |
| Global search results page | Not added | Workspace command covers navigation; experiment search is out of scope |

## Open decisions and limits

1. **Null-metric leaderboard row.** The current spec excludes entries lacking a required
   metric. The mockup shows one row with null PF/Sharpe and labels it a decision gate. This
   needs an owner decision before implementation.
2. **Top-K control.** The UX supplement designs configurable K with default 10; integration
   into the main workspace and runtime request limits remain unverified and unapproved.
3. **Live and independent chart behavior.** Four chart controls exist, but changing one does
   not reload data in the static mockup. Live updates, reconnect, and context mismatch are
   runtime behaviors.
4. **Dense desktop targets.** Desktop fields and some tabs are below 44px; touch layouts use
   44px. The owner's compact-header request and the 44px target rule conflict at desktop
   density.
5. **Static actions.** `Run search`, `Run backtest`, `Change context`, the context symbol
   switcher, chart focus/overflow, and weight controls are specimens. The mockup does not
   claim they execute. The pause toast is a local acknowledgement, not a backend pause.
6. **News fields.** The UI does not show the article identifier, crawl time, or URL. These
   are storage/normalization fields, not necessarily reader content.

## Verification evidence

- Consistency pass: [reusable browser recipe](../tests/verify-ux-v0.2.js) covers the nine audit
  findings. Earlier marker-ring and universal fixed-shell evidence below is historical,
  superseded by truthful marker withholding and the narrow/short-window fallback.
- This pass: all 23 regression assertions, 56 layout cases across seven viewport sizes,
  and two short-window drawer-focus visibility checks pass locally. Reviewed captures:
  [320px reflow](../screenshots/v0.2/18-reflow-320.png) and
  [sticky experiment identity](../screenshots/v0.2/19-sticky-results-390.png).
- UX supplement: [review artifact](../mockups/crypto-strategy-lab-v0.2-ux.html), with 68 local browser
  assertions across context recovery, pause/resume, stop reasons, failure, Top-K-before-sort,
  official ranks, missing evidence, validation, selection consistency, deep links, keyboard,
  reduced motion, and 15 view/viewport cases. The 320×225 case is zoom-equivalent reflow,
  not an actual browser-zoom or production-shell test. All new controls retain 44px targets.
  Three initial failures (SVG hiding, run-summary replacement, and excluded-row selection)
  pass after correction. No console errors. Business tasks remain unchecked.
- Motion supplement: 36 browser assertions across 1440×900, 1280×800, 912×686, 800×686,
  768×1024, and 390×844. Keyboard tabs, panel/notice focus return, status and busy state,
  count consistency, fixed table headers, linked markers, reset, and system/manual reduced
  motion pass. No overflow, clipped study content, or console errors.
  [Desktop endpoint capture](../screenshots/v0.2/14-motion-1440.png). Ubuntu/Docker `make docs`
  and `make spec` pass. These local checks do not complete task 3.3.
- Layout: 35 page/viewport cases, 295 assertions. No page or active-view scrolling; usable
  main-component height; current-page state; unboxed status; reachable table rows/columns;
  visible sort control; visible run action; Discovery full-height content; Realtime overlay
  presence.
- Requirement interactions: 17 assertions. Net P/L and parameters are present; sort by win
  rate and Sharpe reorders rows while keeping official ranks; the detail row follows the
  selected experiment; trade selection moves the marker and footer; PF is visible; sentiment
  score and confidence are distinct; mapping and snapshot aggregate are present; unclassified
  is honest; the run method is visible.
- Page interactions: 23 assertions. News filter and reader agree; native article buttons;
  pipeline and Details focus return; strategy filters and empty state; keyboard trade
  preview; signed P/L colors; drawer focus; workspace command navigation and focus return;
  per-page context range; Details hidden where the page has its own evidence surface.
- Interaction flows: 13 linked states across five journeys; all screenshots load, derived
  context ranges and filters apply, and no console errors appear.
- No console errors. `openspec validate` and the Markdown link check pass.

Approval remains in [approvals.md](../approvals.md). This motion supplement does not change
the production React app; PR #22 also contains an earlier frontend commit outside this pass.
