# UI v0.2 review — less chrome, clearer evidence

Scope: the Figma-importable HTML mockup and its component sheet, not `web/src/`.
Status: revision in review; the owner has not approved these changes.
Implementation details: [implementation-handoff-v0.2.md](implementation-handoff-v0.2.md).
Interaction mockup: [crypto-strategy-lab-v0.2-flows.html](../mockups/crypto-strategy-lab-v0.2-flows.html).

## Direction

Keep the owner's light instrument-ledger identity, compact header, bare SVG glyphs, square
controls, metric-specific sparklines, full-height Discovery views, and local scrolling.
The distinctive element is the experiment and its evidence, not a decorative dashboard kit.

Use the existing canvas `#EEF0EB`, surface `#FBFBF7`, ink `#161A1D`, muted `#5C666B`,
and petrol `#1F6B66`. Darken secondary text to `#5E6A6F`; do not add a new palette.
Keep Instrument Sans for interface text and IBM Plex Mono for numeric evidence.
Use plain metadata, legible chart scales, and 12/14/16/20px hierarchy, not more cards.

Rejected: another theme, display font, gradient, animation pass, numbered sections, or
larger card kit. These would change the approved identity without fixing the reading task.

```text
Shared header: navigation / workspace command / sample-data notice
Context: pair / interval / strategy                         Details
Realtime: four readable chart plots / selected-chart evidence
Discovery: Build & run OR Leaderboard, using the full available height
Backtest: inputs / metrics / chart + trades; provenance stays in Details
News: sentiment filters / article choices / matching article preview
```

## Findings and remedies

| Aspect | Evidence in the previous mockup | Revision |
|---|---|---|
| Hierarchy | Dates, counts, status, and coin names all wear the same `.badge` frame. | Use plain metadata and unboxed status labels; keep outlines for selectable strategy tags. |
| Readability | `--faint: #6E797E` measures 3.89:1 on the canvas and 4.31:1 on the surface. | Darken the secondary token and verify contrast against the actual surfaces. |
| Data typography | Trade numbers and table headings are small; numeric headings inherit mono. | Use 14px data tables, UI-font headings, and mono for values rather than every label. |
| Color semantics | `.mini-table .metric` makes ranking scores green; cell/value specificity suppresses P/L colors. | Keep ranking scores neutral; explicitly preserve signed profit/loss colors. |
| Realtime charts | `renderChart` draws candles without a visible price scale or horizontal reference. | Show computed price levels and sample-bar indices in fixed-size HTML text, not stretched SVG text. |
| Discovery | A draft claims BUY and a precise 0.62 score without an evaluated experiment; the preview has another frame and running dots have a halo. | Show “Not evaluated” for the draft. Remove the unearned numeric score, nested frame, and halo; retain the full-height workbench. |
| Backtest | The seven-cell provenance strip repeats Details and consumes chart height. | Remove that strip and its unused styles. Keep traceability in Details and row evidence. |
| News | Every row repeats BTCUSDT; sentiment is another boxed badge; the model explanation interrupts article prose. | Use unboxed classification text, remove repeated list coin tags, and put the explanation in a disclosure. |
| News interaction | Selecting an article only changes row tint; the reader still shows the first article. | Update the reader from the chosen sample. Explicitly state when its full text is not supplied. |
| Navigation | `modeButtons` includes the body, `aria-current` stays on Realtime, and hash links do not update the view. | Target navigation buttons, synchronize the current-page state, and handle route changes. |
| Header command | “Search experiments” and the shortcut have no behavior. | Make this a working workspace command, without claiming experiment search exists. |
| Context | A single Realtime range and shortened strategy version are reused everywhere, including News. | Match each page's supplied range and strategy name. News uses its reader classification and Pipeline metadata, not an unrelated trading experiment popover. |
| Keyboard and focus | News choices are clickable divs; popovers do not consistently return focus. | Use native buttons, accurate states, Escape and focus return, keyboard-scrollable tables, and 44px touch variants for navigation, chart controls, and trade rows. |
| Copy and honesty | “Feed live” presents generated sample candles as a live connection; Help is inert. | Identify sample data and link Help to the actual component/state guide. |
| Responsive layout | At 800×686, Backtest leaves only 26px for its chart. Its narrow nested grid also permits overlapping panels and a zero-height trade scroller at 390px. | Bound the input strip, keep the run action outside it, and give stacked chart/trade rows useful minimum heights. Check the actual inner panes, not just page overflow. |
| Short-screen charts | Realtime's two rows can squeeze actual plots below 80px even when its main grid is tall enough. | Give chart rows a 300px minimum and let the chart grid, not the page, scroll. |
| States and motion | Empty/error/stale states are useful and reduced-motion support exists. | Preserve them; do not introduce decorative entrances, pulses, blur, or fake loading. |

## Reuse and scope

- Reuse `../mockups/crypto-strategy-lab-v0.2.html`, shared CSS, the existing sample rows and
  candles, `renderChart`, page routing, component sheet, tokens, and screenshots.
- New file: this review record. Native HTML supplies the workspace command dialog.
- No dependencies, APIs, strategy/backtest/ranking engines, or new market/news sample
  datasets. Price, OHLC, and existing MA labels now reflect the existing candle fixtures;
  the visible-window percentage is labeled as sample-candle change, not a live quote.
  No production frontend changes.
- Remove the duplicate Backtest provenance block and its unused CSS. Remove decorative
  wrappers rather than introducing a second set of component abstractions.
- Run execution, symbol/timeframe loading, context editing, and backend sorting remain design specimens. This
  review does not claim they are implemented, or that this mockup is a live trading app.

## Verification

Local browser checks, not a GitHub Actions result:

- 35 page/viewport cases across Realtime, Discovery (both views), Backtest, and News at
  1440×900, 1280×900, 1280×800, 912×686, 800×686, 768×1024, and 390×844. All 295
  assertions pass: page and view bounds, usable main-component height, current-page
  semantics, unboxed status, readable chart scales, overlay presence, reachable table
  rows/columns, visible sort control and run action, and Discovery's full-height content.
- Short Backtest inner panes, not just page overflow: 912×686 keeps a 223px grid,
  800×686 keeps 207px, and 390×844 keeps 309px. The input strip scrolls locally.
- 40 interaction assertions pass: News filter and reader agree, sample text is explicit,
  strategy text/category filters and empty state work, trade preview updates from keyboard
  or pointer and moves the chart marker, leaderboard sorting reorders rows while keeping
  official ranks, signed P/L colors survive table styling, drawer/Details/Pipeline focus
  returns, the workspace command navigates and restores focus, each page's context range is
  correct, and Details is hidden where the page has its own evidence surface.
- The requirement-by-requirement result is recorded in
  [ui-requirements-trace-v0.2.md](ui-requirements-trace-v0.2.md), including the open
  null-metric, Top-K, overlay, and target-size decisions.
- Contrast: secondary text `#5E6A6F` measures 4.86:1 on the canvas and 4.54:1 on the strong
  surface, above the 4.5:1 normal-text threshold.
- No console errors on the reviewed pages.

Approval remains in [approvals.md](../approvals.md). The production React app is unchanged.
