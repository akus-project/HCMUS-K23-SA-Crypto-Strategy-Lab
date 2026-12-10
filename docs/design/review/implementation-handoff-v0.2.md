# UI v0.2 implementation handoff

**Status:** design handoff for review. The UI gate remains `changes-requested`; the React
app is unchanged. This document turns the approved-direction mockup into implementable
detail. It does not authorize frontend code until [approvals.md](../approvals.md) records an
approval.

**Precedence when documents disagree:**

1. Capability specs under `openspec/changes/bootstrap-crypto-strategy-lab/specs/` own
   behavior and data semantics.
2. [approvals.md](../approvals.md) and
   [ui-requirements-trace-v0.2.md](ui-requirements-trace-v0.2.md) own approved scope and
   open decisions.
3. The mockup and [crypto-strategy-lab-v0.2-spec.html](../mockups/crypto-strategy-lab-v0.2-spec.html)
   own visual composition.
4. This document owns measurements, component contracts, fixtures, and implementation
   order. Stop and ask when it conflicts with 1–3.

## Source map

| Artifact | Use |
|---|---|
| `../mockups/crypto-strategy-lab-v0.2.html` | Interactive product composition and sample fixtures |
| `../mockups/crypto-strategy-lab-v0.2-spec.html` | Component/state sheet, layout, formatting, keyboard |
| `../mockups/crypto-strategy-lab-v0.2.css` | Tokens and the current visual implementation |
| `../mockups/crypto-strategy-lab-v0.2-flows.html` | Interaction storyboard with deep-linked prototype states |
| `../mockups/crypto-strategy-lab-v0.2-flows.css` | Flow page layout and status markers |
| `../mockups/design-tokens-v0.2.json` | Color, type, spacing, radius, motion, shell sizes |
| `ui-review-v0.2.md` | Visual audit and the changes that removed template artifacts |
| `ui-requirements-trace-v0.2.md` | Requirement-by-requirement status and open decisions |
| `../approvals.md` | Gate status, approval record, review checklist |

Open the mockup directly in a browser; there is no build step. Routes are
`#realtime`, `#discovery`, `#discovery/leaderboard`, `#backtest`, and `#news`. Deep-link
states append a step segment, such as `#discovery/paused`,
`#discovery/leaderboard/wins`, `#realtime/details`, `#backtest/trade`, `#news/pipeline`, or
`#realtime/command`. The [interaction flows](../mockups/crypto-strategy-lab-v0.2-flows.html) page links
to each state.

## 1. Shell

Measured at 1440 × 900. Desktop shell rows are fixed; only the workspace flexes.

| Region | Height | Contents | Scroll |
|---|---|---|---|
| Command bar | 48px | Brand, four mode tabs, workspace command, sample-data notice, guide | Never |
| Context bar | 36px | Active symbol, range, strategy, `Change context`, `Details` | Never |
| Workspace | `minmax(0, 1fr)` | Active page | Never |
| Run ledger | 44px | Recent runs and `Open Discovery` | Never |
| Workspace gutter | 12px | Top, right, bottom, left | — |

- At standard desktop sizes, the shell stays fixed and each page owns local scrollers.
  At widths ≤380px or heights ≤480px, the page may scroll vertically so headers and
  content remain reachable. This is the owner's requested exception to the fixed-shell rule.
- Command and context bars use 12px horizontal padding.
- Mode tabs are 44px tall; the active tab is ink text with a 2px ink bottom rule. No filled
  tab tile.
- The workspace command is 44px tall and opens a native dialog. On Windows/Linux the hint
  reads `Ctrl K`; on macOS `⌘K`.
- `Sample data` is a plain notice, not a badge.
- The guide link opens the component/state sheet.

### Breakpoints

| Range | Shell | Notes |
|---|---|---|
| ≥ 1281px | 48 / 36 / 44 | Full desktop layout |
| 1101–1280px | 48 / 36 / 44 | Realtime drawer overlays; Discovery narrows; metric band scrolls |
| 821–1100px | 48 / 36 / 44 | Discovery shows one pane at a time; Backtest filters 4 columns |
| 641–820px | auto / auto / hidden ledger | Header rows wrap; chart controls move below the symbol; Backtest/News stack |
| ≤ 640px | auto / auto / hidden ledger | Same as 820 with wrapped leaderboard context |

Short-height rule: at `max-height: 900px` and `max-width: 820px`, the Backtest input strip
scrolls horizontally and `Run backtest` stays outside it. At `max-height: 820px`, metric
tiles compact to 190px, sparklines to 18px, and metric labels/deltas hide.

## 2. Page layout

### Realtime

```text
workspace
├── heading row (Realtime · link controls · Context)
└── realtime-layout (1fr / 300px, gap 12)
    ├── chart-grid (2 × 2, gap 12, row min 300px)
    │   └── chart-card × 4
    └── context-drawer (300px, scrolls)
```

- Chart card header: symbol select, source/overlay label, last price, change, interval tabs.
  Minimum height 68px; measured 83px with the current content.
- Chart body: candles, volume, overlays, signal/entry/exit markers, price axis, sample-bar
  axis. Body height flexes; at short heights the chart grid scrolls.
- Chart footer: volume, MA, OHLC, stale/connection copy. Minimum 46px; measured 52px.
- Chart 1: MA 20 + BUY marker. Chart 2: Bollinger Bands 20,2. Chart 3: stale. Chart 4:
  support/resistance zone.
- Price axis is fixed-size HTML text, not stretched SVG text. Four levels.
- The sample-bar axis reads `Bar 1`, midpoint, and last index; do not invent clock times
  for fixtures without timestamps.
- The drawer shows selected chart, feed state, last update, strategy overlay, weights,
  evidence, and `Inspect result`. It overlays at ≤1280px.

### Discovery

Two full-height views: **Build & run** and **Leaderboard**. Never stack them.

```text
Build & run
├── toolbar: title · Build & run / Leaderboard · search window · run summary
├── pane tabs (≤1100 only): Library / Composer / Run inspector
└── discovery-grid
    ├── library 280px (240px at ≤1280)
    ├── composer 1fr
    └── run inspector 320px (280px at ≤1280)

Leaderboard
└── full-height table + ranking note + null-metric note
```

- Desktop panes are 280 / fluid / 320 at ≥1281; 240 / fluid / 280 at 1101–1280.
- At ≤1100, one full-width pane is visible; the library is never permanently hidden.
- Pane head 48px; pane body padding 16px; body scrollers. Composer footer holds `Reset` and
  `Run search` outside the scroller; both are 44px.
- Library: 44px filter input, category pressed buttons, strategy rows (about 62px) with a
  square enable control.
- Composer: selected tags, weights, policy, signal preview, stop conditions. The draft
  signal reads `Not evaluated`; do not fabricate a score.
- Run inspector: run title/state, method and seed, progress, tested/failures/elapsed,
  current candidate, pause, top-five preview.
- Leaderboard: 10 columns (rank, strategy, score, total return, net P/L, win rate, max DD,
  trades, PF, Sharpe), about 41px rows, sticky header, experiment detail row, ranking explanation,
  null-metric note. The sort select reorders rows but does not renumber official ranks.
- `Top 10` is a label, not a K control. See open decisions.

### Backtest

```text
workspace
├── heading row (Backtest · search window)
├── filter-shell (7 fields + Run backtest)
├── metric-strip (6 tiles)
└── backtest-grid (1.65fr / 1fr, gap 0)
    ├── chart panel
    └── trade panel (PF in header, table scrolls)
```

- Filter: symbol, timeframe, date range, capital, strategy, fees, slippage, run action.
  7 columns + auto at >1100; 4 columns at ≤1100; 2 columns at ≤820; short-height strip
  scrolls.
- Metric tiles: total return, net P/L, win rate, max drawdown, trades, Sharpe. Headline value
  20px, label 12px, sparkline 30px, period label. At ≤1280 the band is a horizontal
  scroller with 190px tiles.
- Chart panel header 45px; body flexes; footer 46px. Trade rows 44px; table font 14px.
- Profit factor is in the trade panel header, not the six-tile band.
- Selecting a trade updates entry, exit, and return. The chart is illustrative and supplies
  no matching candle times for these trades, so trade markers are withheld and labelled
  `Markers not mapped`. Matching entry/exit highlighting remains a runtime requirement.
- Provenance stays in Details and the leaderboard detail row. Do not add a second strip.

### News

```text
workspace
├── heading row (News · coin/window · Pipeline)
├── news-filter (All / Positive / Neutral / Negative / Unclassified + snapshot)
└── news-grid (360px / 1fr)
    ├── article-list (scrolls)
    └── reader (scrolls, body max 60ch)
```

- Filter buttons are 44px tall, 14px text, counts and percentages in mono. Counts describe
  the snapshot, not the filtered subset.
- Snapshot shows window, generation time, aggregate label and score.
- Article rows are native buttons, 16px padding, about 100px tall; selected row uses a
  petrol left rule and panel surface.
- Reader shows source, published time, symbols, label, signed score, confidence, model
  version, mapping version, and content. Missing sample text is explicit.
- `About this classification` is a disclosure below the body, not an interrupting callout.
- Pipeline is a non-modal drawer: collected, stored/deduplicated, analyzed, snapshot, last
  run, provider retry note.
- At ≤980 the grid stacks; the article list is capped at 260px and scrolls.

### Workspace command

- Native `<dialog>`; 440px max width; 44px filter input; 44px options.
- Opens with the command button or Ctrl/Cmd+K; filters as you type; Enter chooses the first
  visible option; ArrowDown focuses it; Escape closes; focus returns to the trigger.

## 3. Component contracts

| Component | Anatomy | Sizes | States | Keyboard / ARIA |
|---|---|---|---|---|
| Button | root, optional icon, label | 44px default; 32px dense context action | default, hover, focus, active, disabled, loading | Native button; loading = spinner + disabled |
| Selectable tag | root, label | 26px high, 2px radius | default, selected, focus | `aria-pressed`; neutral outline no lighter than text |
| Status / metadata | square marker, label | 12px text | neutral, live, warn, positive, negative, accent | Text carries meaning; no color-only |
| Field | label, control, error | 28px control, 1px bottom rule | default, focus, invalid, disabled, read-only | Label above; `aria-invalid` + description |
| Tabs | tablist, tabs, panel | 44px tab, 2px ink underline | default, hover, active, focus | Arrow/Home/End; `aria-selected`; roving tabindex |
| Table | caption, head, body, row, cell | 41–44px rows; 14px cells | default, hover, selected, focus, empty, loading | Sticky head; region label; keyboard-scrollable wrapper |
| Metric tile | label, value, sparkline, period, delta | 190px min at ≤1280; 30px spark; 20px value | default, stale, no-history | Value is text; sparkline has an aria-label |
| Chart panel | header, body, footer | header 68px min; footer 46px min | default, loading, empty, error, stale, disconnected | Chart aria-label; markers are decorative |
| Drawer / popover | header, title, close, body | context 300px; details 560px max | closed, open, focus | Escape closes; focus returns; trap only for modal dialogs |
| Command bar | brand, modes, command, notice, guide | 48px | default, command-open | `aria-current="page"`; command `aria-haspopup="dialog"` |
| Context bar | label, symbol, range, strategy, actions | 36px | default, details-open | Human-readable; provenance in Details |
| News filter | buttons, counts, snapshot | 44px | default, active, focus | `aria-pressed`; scopes the list |
| Progress | track, fill, meta | 6px track | running, paused, complete, failed | Text states tested/total and stop reason |
| Switch / check | square indicator | 16px | off, on, focus, disabled | Native checkbox preferred; label required |
| Empty / skeleton / alert | title, description, action | 140px min body | empty, loading, error, stale | Copy says what happened and what to do next |
| Sort select | label, select | 32px | default, focus | Native select; official rank unchanged |
| Select menu | trigger, listbox, group, option | 44px trigger; 36px options | default, hover, focus, selected, disabled, no-results | Arrow keys, Enter, Escape; `role="listbox"`/`option` |
| Overflow menu | trigger, menu, item, separator | 36–44px items | default, hover, focus, danger, disabled | `role="menu"`/`menuitem`; Escape returns focus |
| Toast | marker, title, message, close | 380px max; max 3 | info, success, warning, error, dismissed | `role="status"` or `role="alert"`; close is 44px |
| Tooltip | trigger, content | 240px max | hover, focus, dismissed | `role="tooltip"`; `aria-describedby`; Escape |
| Weight control | label, range, value, scale, error | full width; 0–1 step .05 | default, focus, disabled, invalid | Native range or `role="slider"`; arrows/Home/End |
| Switch | native checkbox, square indicator | 18px indicator; 44px row | off, on, focus, disabled | Native checkbox semantics; label required |
| Progress | track, fill, meta | 6px track | idle, running, paused, failed | Text states tested/total and stop reason |
| Date range | trigger, popover, two dates, presets, actions | 420px max | default, focus, invalid, disabled | Native date inputs; validate end after start |

### Additional components and when to use them

- **Select menu:** use for searchable or grouped choices (symbol, strategy). Use a native
  select for short static lists (sort order, top-K). The menu is a listbox, not a grid of
  cards. Group headings are not options. The product mockup still uses native selects for
  chart symbols and sort; the custom menu is a specimen until the context model is wired.
- **Overflow menu:** secondary chart or row actions only. The primary action stays visible.
  Do not hide `Run search`, `Run backtest`, or navigation in it.
- **Toast:** transient acknowledgements only, such as a pause request or a completed copy.
  Max three, top-right below the context bar so it does not cover the primary action.
  Success/info dismiss after 6s without hover or focus; interaction restarts that interval.
  Dismissing a focused notice returns focus to the active workspace tab. Errors persist.
  Persistent failures stay inline or in the
  pipeline drawer.
- **Tooltip:** definitions for null metrics, truncated hashes, and icon-only controls.
  Never put essential-only information in a tooltip. The trigger must be focusable.
- **Weight control:** editable 0–1 weights with a visible total. Inline error when the sum
  is not 1.00. The mockup's weight bars are display-only specimens.
- **Switch:** native checkbox with a square indicator. The library enable control uses it.
- **Progress:** determinate tested/total with a stop reason. Paused and failed states are
  different from running.
- **Date range:** compact popover with native start/end inputs, presets, and Apply/Cancel.
  Validate a closed range with the end after the start; no calendar grid is required.
- **Spinner and loading button:** 14px ring, 700ms linear. The button stays disabled and its
  label says what is happening. Reduced motion stops the rotation.
- **Search clear:** 32px control inside a 44px field; it appears only with a query, and
  Escape clears the field.
- **Removable tag:** 22px remove control inside a 26px tag. Removing a strategy also removes
  its weight row.
- **Table skeleton:** reserve the header and five rows so the panel does not collapse.
  Announce loading in text for assistive technology.
- **Toast action:** one optional action plus the 44px close control; never two actions.
- **Inline error:** place it next to the failed control with one recovery action, not a toast.
- **No-history metric:** show `—` and “No history”; never draw a flat line.
- **Empty state with action:** say what is missing and the next action. The leaderboard empty
  state offers `Run backtest`.

**Not added:** notification center/bell, pagination, confirmation dialog, or a global
search results page. The run ledger, pipeline drawer, toasts, scrolling lists, and workspace
command already cover those needs. Add a confirmation dialog only when a destructive action
enters scope.

### Motion studies — awaiting approval

Review [the motion studies](../mockups/crypto-strategy-lab-v0.2-motion.html). Each section has a deep
link: `#motion-tabs`, `#motion-details`, `#motion-notice`, `#motion-progress`,
`#motion-loading`, and `#motion-trade`. The HTML is the motion reference; import its static
endpoints into Figma. A screenshot cannot convey timing.

| Transition | Timing | State and focus contract |
|---|---|---|
| Workspace tabs | 150ms | Underline moves; panel enters 4px; arrows/Home/End select and focus tabs |
| Evidence panel | 200ms | Panel slides in; Close/Escape returns focus; hidden panel is inert |
| Acknowledgement | 150ms | Notice fades/slides 8px; status is announced; close restores trigger focus |
| Progress update | 200ms | Fill follows supplied count; text and ARIA update immediately |
| Loading to rows | 150ms | Two sample rows fade in; table height stays fixed; busy state clears |
| Trade selection | 150ms | Entry/exit highlights move together; series and prices stay fixed |

- Reuse inventory: `../mockups/crypto-strategy-lab-v0.2.css` provides surfaces, buttons, toast,
  progress, typography, and focus rules; `../mockups/design-tokens-v0.2.json` provides 150/200ms
  durations and `cubic-bezier(.2,.8,.2,1)`. No palette, type, or spacing scale changes.
- New file: `../mockups/crypto-strategy-lab-v0.2-motion.html`, isolating replay controls from product
  actions. Rejected: adding automatic run simulations to the product mockup; that could
  imply backend execution. No dependencies, APIs, or production code changes; nothing deleted.
- All transitions are user-triggered and reversible. Reset restores initial samples.
  No timers or autonomous progress. The toast persists for inspection; the product's
  six-second dismissal contract remains in the component section above.
- System reduced motion or the review checkbox removes all animation while preserving
  state, keyboard behavior, and announcements. The checkbox cannot override the system.
- This supplement refines existing components and task 3.3; it does not complete that
  implementation task or authorize frontend changes. Approval remains changes-requested.

### UX revision — awaiting approval

The [interactive UX supplement](../mockups/crypto-strategy-lab-v0.2-ux.html) presents three review
views: Chart context, Search run, and Leaderboard. The existing product mockup remains the
full four-workspace reference. These review tabs are not a new product navigation proposal.

- Reuse: `../mockups/crypto-strategy-lab-v0.2.css`, v0.2 tokens, experiment #142 evidence, the first
  three complete leaderboard fixtures, the existing long-trade fixture, and the motion
  sheet's illustrative price path. No new dependencies, APIs, palette, or type scale.
- New file: the UX supplement; three endpoint captures under `../screenshots/v0.2/` support
  review. Rejected: adding fake asynchronous jobs or market feeds to the product mockup.
  Explicit preview events distinguish design review from runtime execution. Nothing deleted.
- Context mismatch withholds the overlay and unrelated sample chart. Recovery restores
  the experiment context and focus to its selector. Costs and experiment context remain
  visible; native disclosures expose technical evidence and textual trade data.
- Pause request and paused are distinct. Resume retains the tested count; no next candidate
  is invented. Cap completion shows 120/120; time/no-improvement completion keeps its actual
  sample count and stop reason. Preview events supply these endpoints, not an engine.
- Top-K first selects existing official ranks, then the display sort reorders that subset.
  Sort direction is explicit; official ranks never change. Editing invalid K retains the
  last applied subset; display sorting still applies to that subset. Errors appear on blur
  or Enter, not while replacing the value. The experiment identity column stays visible
  during horizontal scrolling.
  If K excludes the inspected entry, selection moves to the first visible row and is
  announced. Missing fixture metadata is identified rather than inferred.
- The run summary persists across views independently of polite action announcements.
  Feedback never auto-dismisses or steals focus. Native tabs, controls, and disclosures
  remain keyboard accessible; the existing reduced-motion rule suppresses fill animation.
- This review sheet reflows and may scroll at zoom; the data table has its own labelled,
  keyboard-scrollable region. It does not establish zoom conformance of the production
  fixed shell. The broader 44px project touch target remains unchanged.
- Research basis: [NN/g heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/),
  [long waits](https://www.nngroup.com/articles/designing-for-waits-and-interruptions/),
  [progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/),
  [Carbon tables](https://www.carbondesignsystem.com/building-blocks/core/components/data-table/guidelines),
  and W3C guidance on [reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html),
  [status messages](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html),
  [complex images](https://www.w3.org/WAI/tutorials/images/complex/), and
  [motion](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html).

## 4. Fixture shapes

These are illustrative shapes for deterministic fixtures and tests, not API schemas.

```json
// Candle
{ "openTime": "2026-03-31T11:55:00Z", "open": 68120.4, "high": 68455.8,
  "low": 68102.1, "close": 68412.4, "volume": 1240 }

// Chart view
{ "symbol": "BTCUSDT", "timeframe": "5m", "source": "Binance spot",
  "overlays": ["MA20"], "lastPrice": 68412.4, "changePct": 0.42,
  "stale": false, "candles": ["…"] }

// Experiment
{ "id": 142, "strategy": "MA+RSI+S/R", "version": 3,
  "parameters": { "ma": [20, 50], "rsi": 14, "sr": 20 },
  "symbol": "BTCUSDT", "timeframe": "5m",
  "range": ["2026-01-01", "2026-03-31"], "datasetHash": "9f2c…a71e",
  "feesBps": 10, "slippageBps": 5, "seed": 42, "engine": "0.1",
  "codeRevision": "6d47c18", "completedAt": "12:04" }

// Leaderboard entry
{ "rank": 1, "experimentId": 142, "strategy": "MA + RSI + S/R",
  "score": 92.4, "totalReturnPct": 24.2, "netPnl": 2420.0,
  "winRatePct": 58.3, "maxDrawdownPct": 8.4, "trades": 36,
  "profitFactor": 1.87, "sharpe": 1.42 }

// Search run
{ "id": 143, "state": "running", "method": "random", "seed": 42,
  "tested": 37, "total": 120, "failures": 2,
  "currentCandidate": "MA 20/50 + RSI 14 + S/R 20",
  "stopConditions": { "maxCandidates": 120, "maxDurationMinutes": 10,
  "noImprovement": 50 }, "elapsed": "02:14" }

// Backtest result
{ "experiment": "…", "metrics": { "totalReturnPct": 24.2, "netPnl": 2420.0,
  "winRatePct": 58.3, "maxDrawdownPct": 8.4, "trades": 36,
  "profitFactor": 1.87, "sharpe": 1.42 }, "trades": ["…"] }

// News item
{ "id": "…", "source": "CoinDesk", "title": "…", "publishedAt": "12:02",
  "crawlTime": "12:03", "symbols": ["BTCUSDT", "ETHUSDT"], "url": "…",
  "sentiment": { "label": "POSITIVE", "score": 0.62, "confidence": 0.78,
  "modelVersion": "finbert-v2", "mappingVersion": "v1" } }

// Sentiment snapshot
{ "symbol": "BTCUSDT", "window": "1h", "label": "POSITIVE", "score": 0.18,
  "generatedAt": "12:00", "distribution": { "positive": 54, "neutral": 41,
  "negative": 28, "unclassified": 5 } }
```

## 5. Formatting

| Value | Rule | Example |
|---|---|---|
| Price | 2 decimals, thousands separators | `68,412.40` |
| Currency P/L | Sign, `$`, 2 decimals | `+$2,420.00` |
| Percent | 1 decimal, sign for P/L and change | `+24.2%`, `−8.4%` |
| Score | 1 decimal | `92.4` |
| Profit factor / Sharpe | 2 decimals | `1.87`, `1.42` |
| Win rate | 1 decimal | `58.3%` |
| Sentiment score | 2 decimals, sign, range −1…1 | `+0.62`, `−0.55`, `0.00` |
| Confidence | 2 decimals, 0…1 | `0.78` |
| Null metric | `—` with an explanation | `—` |
| Timestamp | UTC, `HH:MM` in the UI; ISO in fixtures | `12:04 UTC` |
| Hash | Truncate the middle | `9f2c…a71e` |
| Rank | Official score rank; do not renumber when sorting | `1` |

Use U+2212 minus for displayed negative values. Keep ASCII hyphen in code, URLs, and
machine-readable fixtures.

## 6. Interaction and keyboard

| Action | Trigger | Result | Focus |
|---|---|---|---|
| Navigate | Mode tab | Shows page, updates hash, `aria-current="page"` | Stays on tab |
| Open command | Button or Ctrl/Cmd+K | Native dialog opens, filter focused | Filter |
| Choose workspace | Enter/ArrowDown + Enter | Navigates, closes dialog | Returns to command button |
| Switch Discovery view | Tab click / arrows / Home / End | Build or Leaderboard; hash updates | Selected tab |
| Switch pane | Library/Composer/Run at ≤1100 | One pane visible; `aria-pressed` | Stays on button |
| Filter strategies | Typing / category | Rows filter; empty message appears | Input |
| Filter news | Sentiment button | Rows filter; if selection hides, first visible article loads | Stays on button |
| Select article | Click / Enter / Space | Reader updates title, source, time, symbols, sentiment, confidence | Article button |
| Select trade | Click / Enter / Space | Footer updates; unmapped markers withheld; `aria-selected` | Trade row |
| Sort leaderboard | Select change | Rows reorder; detail row follows #142; ranks unchanged | Select |
| Details | Button | Popover opens; hidden on Discovery/News | Close button |
| Pipeline | Button | Drawer opens; does not block charts | Close button |
| Close overlay | Escape | Closes Details/Pipeline/drawer; focus returns | Trigger |
| Chart interval | Interval tab | Specimen only in the mockup | Tab |
| Run search/backtest | Primary button | Specimen only; no backend call | Button |

## 7. State copy

| State | Where | Copy |
|---|---|---|
| Loading | Chart | `Loading candles for BTCUSDT 5m.` with skeleton |
| Empty | Chart | `No candles in this range.` / `Choose a range with stored market data.` |
| Error | Chart | `BTCUSDT 30m is outside the supported scope.` / `Choose 1m, 5m, 15m, 1h, or 4h.` |
| Stale | Chart | `Feed stalled 42s ago.` / `Showing the last closed candle. Reconnect is automatic.` |
| Disconnected | Workspace | `Market stream disconnected.` / `Other charts continue. Last update 12:03:58.` |
| Disabled | Action | `Add a stop condition before running.` |
| Volume gap | Chart | `Volume is missing for 2 candles.` / `The candles remain visible; the gap is marked instead of inventing volume.` |
| No trades | Backtest | `No trades in this range.` / `Trade count is zero. Return, win rate, drawdown, profit factor, and Sharpe are not defined.` |
| Null metric | Table row | `Profit factor is not defined.` / `There are no losing trades in this result. Ranking eligibility is a decision gate.` |
| Unclassified | News | `Sentiment inference failed.` / `The article is stored and visible. It is not mapped to neutral.` |
| Provider failure | Pipeline | `One RSS provider is unavailable.` / `Charts and backtests continue. Last successful run 11:58.` |

## 8. Scroller ownership

| Region | Owns scroll | Fixed |
|---|---|---|
| Page / body | At ≤380px width or ≤480px height | Fixed shell otherwise |
| Realtime chart grid | At short heights | Chart headers |
| Context drawer | Always | Drawer header |
| Discovery pane bodies | Always | Pane heads, composer footer |
| Leaderboard table | Always | Head, sort, notes |
| Backtest trade table | Always | Panel head |
| Backtest grid | ≤980 | Filter and metric band |
| Backtest input strip | Short + narrow | Run action |
| News article list | Always | Filter |
| News reader | Always | Heading |
| News grid | ≤980 | Page heading |
| Workspace command | Dialog body | Dialog head |

## 9. Accessibility

- Visible focus: 2px petrol outline, 2px offset; row focus uses an inset outline.
- Text contrast: 4.5:1 minimum. Secondary text is `#5E6A6F` (4.86:1 on canvas, 4.54:1 on
  the strong surface). Do not use the old `#6E797E`.
- Touch layouts: 44px targets. Dense desktop fields/tabs are 28–36px; keep them keyboard
  reachable. This is a documented exception to the 44px rule.
- Status is never color-only: pair markers with words or signs.
- Tables: caption, region label, sticky header, keyboard-scrollable wrapper.
- Dialogs: native `<dialog>` or equivalent focus trap; Escape closes; focus returns.
- Non-modal drawers/popovers: do not trap focus; Escape closes; focus returns.
- Charts: `role="img"` with a descriptive aria-label; markers are decorative.
- Motion: 150–200ms ease-out for state changes; respect `prefers-reduced-motion`.

## 10. Implementation order

1. Tokens, shell, routing, command dialog.
2. Realtime chart panel, overlays, price axis, stale/disconnected states.
3. Discovery library, composer, run inspector, full-height view switching.
4. Leaderboard table, sorting, detail row, null note.
5. Backtest filter, metric band, chart/trade split, PF, trade selection.
6. News filter, list, reader, classification disclosure, pipeline drawer.
7. Additional components and small states as each surface needs them: select menu, overflow,
   toast, tooltip, weight control, switch, progress, date range, spinner, search clear,
   removable tag, table skeleton, inline error, and no-history metric.
8. State matrix, empty/loading/error specimens, keyboard/focus pass.
9. Capture the key interaction states and update the interaction flows page.
10. Browser acceptance at 1440, 1280, 912, 800, 768, and 390 widths.

## 11. Acceptance checks

- `CI / spec`, `CI / lint`, `CI / typecheck`, `CI / unit`, `CI / integration`, `CI / build`,
  `CI / web`, `CI / docs` as applicable.
- Fixed shell outside the narrow/short-window fallback; every scroller reachable by keyboard.
- 1440×900, 1280×900, 1280×800, 912×686, 800×686, 768×1024, and 390×844 reviewed.
- Every state in the component sheet rendered and reviewed.
- Additional components are present where used, or explicitly deferred: select menu,
  overflow menu, toast, tooltip, weight control, switch, progress, date range, spinner,
  search clear, removable tag, table skeleton, inline error, and no-history metric.
- No raw hex in components; tokens only.
- No pills, gradients, glass, emoji, letter icons, or tinted tag borders.
- Ranking scores and news labels stay neutral; signed P/L keeps green/red.
- No fake live data; sample fixtures labeled.
- Open decisions resolved or explicitly deferred before coding the affected surface.

### UX consistency fixes and regression recipe

The owner's request to fix the nine audit findings authorizes the narrow/short-window
scrolling exception above, not production UI implementation. Reuse inventory: the existing
product/UX HTML, shared CSS, fixture rows, routing, and toast lifecycle. No new dependencies,
APIs, tokens, or sample market data. The new [browser recipe](../tests/verify-ux-v0.2.js) runs against
a freshly loaded mockup through `playwright-cli run-code --filename` and the full path to
that file; run it once for the product mockup and once for the UX supplement. It uses the
existing CLI's `page`, with no test-framework installation or production build changes.

- Review scenarios initialize only on document load; Back/Forward changes views without
  replaying an old pause, recovered context, or sort preset.
- Drawdown magnitude sorts low to high in both mockups. Official ranks remain unchanged.
- Policy choices expose radio semantics and arrow/Home/End navigation. Majority hides
  unused weights; switching back preserves the configured values.
- Rejected: add arbitrary marker coordinates for unmatched trades. Delete the invalid
  marker-index mapping and rendering branch instead; keep truthful textual evidence.
- The recipe captures the previously failing cases, including focused toast expiry,
  invalid-K/sort interactions, sticky identity, and all four views at 320×225. Static
  screenshot review complements it; these checks do not prove production conformance.

## 12. Open decisions

See [ui-requirements-trace-v0.2.md](ui-requirements-trace-v0.2.md). The implementation must
not guess these:

1. Null-metric leaderboard eligibility versus the current spec exclusion.
2. Configurable Top-K control.
3. Live chart independence, reconnect, and context mismatch behavior.
4. Desktop target-size exception.
5. Which static actions become real in the next change. `Run search`, `Run backtest`,
   `Change context`, the context symbol switcher, chart focus/overflow, and weight controls
   are specimens; the pause toast is a local acknowledgement, not a backend pause.
6. Whether article identifier, crawl time, and URL appear in the reader.

## 13. Non-goals

No backend, market ingestion, strategy engine, backtest engine, ranking service, auth,
order execution, stop-loss/take-profit, SMC/Wyckoff, prompt-to-strategy, or production
frontend changes are authorized by this handoff.
