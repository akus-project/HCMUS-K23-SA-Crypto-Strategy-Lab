# UI approval record

The full UI gate is open for the version and revisions recorded below.

Current status: **approved** — Coinbase design system + UI enhancement approved on 2026-12-20
Current implementation target: **Coinbase design system (Light / Dark) on UI v0.2 structure**

## Issue #99 — Research sign-in mockup v0.2 (synthetic-only approval)

- Approved by: Khoa, explicitly at 09:48 ICT on 2026-12-29; `x-ui-approval: approved`
  for the synthetic-only browser flow represented by this mockup.
- Mockup: `docs/design/mockups/v28-research-sign-in-review.html`.
- Scope: six static frames (ready, redirecting, expired, verification unavailable,
  disconnected, disabled), with Coinbase Light/Dark preview using the current
  `web/src/style.css` palette and component geometry.
- Trade-off: this approval does not select a real issuer/client, approve deployed
  browser authentication, or authorize public access. The reviewed HTML is the
  Figma-importable visual artifact; no native Figma file is claimed.

## Issue #62 — Backtest edit and search correction (2026-12-25)

- Approved by: Khoa, explicitly at 20:07 ICT: “Approve updated UI and search fix”.
- Current approved Backtest design: `openspec/changes/redesign-backtest-discovery-flow/design.md`;
  Figma-importable base: `docs/design/mockups/crypto-strategy-lab-v0.2.html`;
  existing Coinbase Light/Dark tokens and current `Backtest` layout stay unchanged.
- In the current Backtest built-in strategy form, Edit on an existing saved
  definition fills its name and parameters; strategy type stays fixed. Save new
  version appends via the existing definition API; Cancel restores the prior
  create draft and focus. Existing versions and experiment replay remain intact.
  Existing search status, pause/resume and stale-response behavior may be
  corrected against the actual API contract without a new layout.
- No deleted workbench, new screen, schema, endpoint or unrelated redesign is
  approved. This approval supersedes the old workbench-specific interaction
  description for this narrow port only.

## Approval on 2026-12-20

- Approved by: Repository owner (explicit in-chat requests).
- Scope:
  - Adopt Tailwind CSS v4, shadcn/ui primitives (`web/src/components/ui/`), and `lucide-react` icons in `web/`.
  - Apply the Coinbase institutional design system documented in [Coinbase design](coinbase-design.md) (`#ffffff` / `#f7f7f7` light surfaces, `#0a0b0d` / `#121417` dark mode surfaces, `#0052ff` Coinbase Blue accent, `#05b169` / `#cf202f` semantic trading colors, `Inter` + tabular `JetBrains Mono`, pill CTAs, and `16px` rounded cards with `20px` spacing).
  - Add persistent Light / Dark mode toggle (`csl-theme` in `localStorage` + `prefers-color-scheme` fallback) with dynamic Lightweight Charts re-theming.
  - Enable natural vertical page scrolling, sliding active tab/sub-tab underlines, slower page/modal fade transitions, standalone **Backtest** workspace (`#backtest`), and client-side pagination on **Runs in range** and **Experiment details** trades; remove the secondary context bar and `"Go to workspace"` header button.
- Historical v0.2 and v0.1 records are retained below.

## Approval on 2026-12-13

- Approved by: Repository owner (in-chat response: "approve").
- Scope: UI v0.2, including the Discovery and compact-header refinements, full UI
  review, interaction flows, motion studies, UX revision, and consistency fixes below.
- Mockup: [UI v0.2](mockups/crypto-strategy-lab-v0.2.html).
- Components: [component/state sheet](mockups/crypto-strategy-lab-v0.2-spec.html).
- Supplements: [flows](mockups/crypto-strategy-lab-v0.2-flows.html),
  [motion](mockups/crypto-strategy-lab-v0.2-motion.html), and
  [UX revision](mockups/crypto-strategy-lab-v0.2-ux.html).
- Tokens: [design tokens](mockups/design-tokens-v0.2.json).
- This supersedes the earlier pending visual-review statuses below. Capability specs
  still own behavior; approval does not complete implementation tasks or CI gates.
- The owner also approved an experiment-overlay response extension in chat. After
  discovering the independently merged historical trace implementation, the owner
  explicitly selected "Port the remaining UI changes onto main, using its existing
  trace API". That later decision supersedes the alternative response extension:
  retain the bounded, immutable trace contract in
  [the trace API design](review/historical-overlay-trace-api-contract.md).
  No second overlay API or replay in the experiment-detail handler is introduced.

### News 24-hour real-data window — approved 2026-12-20

- Approved by: Repository owner (in-chat response: "Use 24 hours").
- Scope: the News workspace requests and displays a 24-hour window. Stored articles retain
  their actual publication times and remain explicitly unclassified when the model is unavailable.
- Mockup: the existing UI v0.2 artifact with the News window label updated to 24h.

The dated decisions below are historical records of their original approval scope.

On 2026-12-10, the owner explicitly requested design-folder cleanup and merging PR #22
into `main`. This authorized merging the design artifacts while the separate production
UI approval gate remained `changes-requested`; it was not approval to implement the revised UI.

| Version | Status | Approved by | Date | Mockup | Notes |
|---|---|---|---|---|---|
| v0.1 | approved (historical) | Repository owner (in-chat approval) | 2026-11-25 | Removed after v0.2 approval; see Git history | Initial dark direction; implemented realtime slice |
| v0.2 | approved | Repository owner (in-chat approval) | 2026-12-13 | `docs/design/mockups/crypto-strategy-lab-v0.2.html` | Current mockup and listed revisions approved; narrower earlier decisions retained below |

## UI v0.2 — chart-only approval; full gate remains closed

- Status: changes-requested for the full review set; chart-only exception recorded below
- Approved by: Repository owner (in-chat approval)
- Date: 2026-12-08 (original direction); 2026-12-12 (chart-only exception)
- Mockup: `docs/design/mockups/crypto-strategy-lab-v0.2.html`
- Components and states: `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`
- Tokens: `docs/design/mockups/design-tokens-v0.2.json`
- Screens: realtime, discovery, backtest, news
- Notes: The original v0.2 direction was approved in chat on 2026-12-08. Its component
  rules include light drafting-paper surfaces, neutral tag and badge borders,
  ink-underlined tabs and segments,
  no pill badges, no letter icons, borderless/backgroundless icon glyphs, metric tiles with
  metric-specific 30px sparklines and period labels, a 60px command bar with icon mode tabs
  and command search, a 44px context bar with an evidence details popover, and a news
  sentiment filter with counts and percentages. Subsequent revisions and implementation
  remain subject to their own approvals; the chart-only exception below does not approve
  those revisions or their production implementation.

### Four-chart base in draft PR #30 — approved 2026-12-12

- Approved by: Khoa (repository owner), at 10:50 ICT on 2026-12-12
  (03:50 UTC), as explicitly reported by the owner.
- Scope: the light v0.2 four-chart UI as a **partial** implementation in draft
  PR #30, based on the Figma-importable product mockup
  `docs/design/mockups/crypto-strategy-lab-v0.2.html` and
  `docs/design/mockups/design-tokens-v0.2.json`. This applies to four
  independent charts, candle/volume rendering, live and stale states, and
  same-page reconnect in the chart PR only.
- Not approved by this decision: trade markers, indicator/strategy overlays,
  Discovery, other UI, future refinements, full task 3.3 completion, PR
  readiness, or merge. The global `x-ui-approval` remains
  `changes-requested`; it cannot express this narrow exception and is not
  permission for further UI implementation.

### Leaderboard-only Discovery in PR #31 — approved 2026-12-12

- Repository owner Khoa approved the implemented leaderboard-only UI on
  2026-12-12 at 11:34 ICT after viewing the actual PR head `b8c05b7` with synthetic
  data and a selected experiment.
- Scope: symbol, timeframe, and date filters; sortable ranked results with
  live updates; and selected experiment details showing strategy version,
  parameters, and dataset.
- Not approved: the Build & run workbench, trade markers, overlays, broader
  Discovery revisions, or merge. The full UI gate remains closed; tasks
  3.3 and 3.11 are not marked complete by this approval.

### Trade selection and matching Realtime markers — approved 2026-12-12

- Approved by: Khoa (repository owner), explicitly reported at 12:24 ICT.
- Scope: only the revised trade-marker states previewed from merged main
  `46073c450ec31bb8de7c1fa96ed54c6fded769c0`: a selected stored trade
  in Discovery experiment details with **View on Realtime**, and **Entry**,
  **Exit**, and **Clear** in a chart matching both symbol and timeframe.
- Review captures: `screenshots/v0.2/20-discovery-selected-trade-46073c4.png`
  and `screenshots/v0.2/21-realtime-trade-markers-46073c4.png`; the
  Figma-importable base is `mockups/crypto-strategy-lab-v0.2.html`.
  Tokens: `mockups/design-tokens-v0.2.json`.
- This does not approve indicator/strategy overlays, the wider UI review,
  completion of task 3.3, or changing the global `x-ui-approval:
  changes-requested` gate. Unmapped trades must not be placed on unrelated
  candles.

### Historical experiment overlays — chart-only approval

- Approved by: Khoa (repository owner), explicitly selected “Approve overlay
  design” on 2026-12-12 at 14:50 ICT.
- Review captures shown for this decision: `realtime-overlays-matching.png`,
  `realtime-overlays-context-mismatch.png`, and
  `realtime-overlays-series-unavailable.png` from the offline
  `issue12-overlays-preview/preview/exports/` set.
- Scope: chart overlays and inspector, including matching, context-mismatch,
  and unavailable states.
- Not approved: demo controls, illustrative overlays on unrelated charts,
  broader UI work, task 3.3 completion, or global UI approval. The global
  `x-ui-approval` remains `changes-requested`. A public trace API requires its
  own contract review and approval.

#### Historical trace data scope — 90 days selected

- On 2026-12-12 at 16:31 ICT, Khoa selected “Support 90 days before shipping”
  for issue 12 / task 3.3.
- Scope decision: replace the rejected one-day proposal with the complete
  default BTCUSDT 5m range, 2026-01-01T00:00:00Z through
  2026-03-31T23:55:00Z inclusive: exactly 25,920 final candles, only when
  the full stored sequence and its recorded dataset hash are verified.
- This is a data-range decision only. It does not approve the proposed API
  contract, any endpoint, worker/queue change, schema or migration, proxy
  change, or production UI implementation. The later local implementation
  approval below is separate. The chart-only visual approval above and global
  `x-ui-approval: changes-requested` status remain unchanged.

### Selected historical trace — isolated local implementation

- Approved by: Khoa (repository owner), explicitly at 19:43 ICT on 2026-12-12.
  No approval ID was supplied.
- Scope: implement and verify the selected-experiment trace for the exact
  25,920-candle BTCUSDT/5m range above, using the bounded worker, immutable
  paged storage/API, provenance checks, and viewport-first chart behavior in
  `docs/design/review/historical-overlay-trace-api-contract.md`. This includes
  isolated real-Binance-data and browser acceptance.
- UI reference: the existing Figma-importable
  `docs/design/mockups/crypto-strategy-lab-v0.2.html`, component/state sheet
  `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`, and
  `docs/design/mockups/design-tokens-v0.2.json`; the historical overlay
  matching, mismatch, and unavailable captures are listed above.
- Limits: approval is for this isolated local implementation and acceptance
  only. It does not authorize production/shared databases or volumes, live
  deployment, merge, unrelated UI work, completion of task 3.3, or changing
  the global `x-ui-approval: changes-requested` status. Do not commit the
  downloaded market-data fixture.

### Discovery reorganization and shared compact headers — awaiting review

- Owner feedback: the spacing-only revision still made each component too small to read
  all its information. That attempt is superseded by this structural revision.
- Reuse: the existing mockup, shared CSS, light v0.2 tokens, panes, and leaderboard.
- Revision: separate **Build & run** and **Leaderboard** into full-height views instead of
  stacking them. The run summary remains visible in both views. Switching preserves the
  composer and selected workbench pane; arrow keys, Home, and End operate the view tabs.
- Keep context editing in the shared context bar, label the page's search window, and
  replace the header's unrelated idle-run label with the workspace's active-run summary.
- Header follow-up: all four pages use a shared 48px command bar and 36px context bar on
  desktop, with 12px outer gutters. Titles use the existing 20px type size, controls share
  a compact wrapping heading row, and page descriptions remain available to screen readers.
  Discovery also includes its workspace tabs and run summary in that row. Mobile headers
  remain content-sized. News retains its sentiment filter without a duplicated top rule.
- Above 1100px, the workbench has three full-height panes. At smaller widths, Library,
  Composer, and Run inspector are selectable full-width panes; the library is no longer
  hidden. Only pane bodies and the leaderboard table scroll.
- Increase strategy and weight text to 14px, panel headings to 16px, run figures to 18px,
  and leaderboard text to 14px. Restore 16–24px grouping space and keep Reset / Run search
  outside the composer scroller. Existing tokens are reused.
- Rejected alternative: keep compacting a stacked workbench and leaderboard. The trade-off
  is that building and inspecting the full ranking require a view switch, rather than
  competing for the same height. No information is removed.
- No new dependencies, APIs, palette/type tokens, or product capabilities. Shared layout
  tokens now record the 48/36px header, replacing the Discovery-only exceptions. The React
  app is unchanged.
  New artifacts are only the leaderboard and tablet review screenshots:
  `screenshots/v0.2/10-discovery-leaderboard-1440.png` and
  `screenshots/v0.2/11-discovery-composer-768.png`.
- Approval: pending explicit owner review; do not implement this revision yet.
- Verification: the prior layout failed visibility checks for the final run-preview and
  leaderboard rows at 1440×900. Both now pass at 1440×900 and 1280×900, with every library
  item and composer control visible in Build & run, and every sample result visible in
  Leaderboard. The full-height reorganization increased the workbench from about 394px
  to 589px before the compact-header follow-up.
- Local browser checks also cover 1280×800, 912×686, 800×686, 768×1024, and 390×844:
  all panes and table rows/columns remain reachable through component scrollers, view
  switching preserves composer selection, and neither page nor active view scrolls.
  Keyboard tab navigation and reloading the leaderboard link were exercised. These are
  local checks, not a new GitHub Actions result.
- Compact-header verification: at 1440×900 the main workbench now measures about
  1416×691px, versus 1408×589px before this follow-up. The title, tabs, search window,
  and run summary fit one toolbar row at 1440 and 1280. The same seven viewport sizes
  pass page/view overflow and component-reachability checks.
- All-page verification: Realtime, Discovery (both views), Backtest, and News pass
  header/heading visibility and no page/view scrolling checks at all seven viewport sizes
  above. Desktop pages use 48/36px shell rows and a single compact page-heading row.
  Existing screenshots for Realtime, Backtest, and News are refreshed.

### Full UI review — awaiting approval

- Requested by the owner: review all aspects of the UI and remove AI-template artifacts.
- Review and reuse inventory: [ui-review-v0.2.md](review/ui-review-v0.2.md).
- Requirement trace: [ui-requirements-trace-v0.2.md](review/ui-requirements-trace-v0.2.md).
- Implementation handoff: [implementation-handoff-v0.2.md](review/implementation-handoff-v0.2.md)
  with measured shell/layout values, component contracts, fixture shapes, formatting,
  keyboard behavior, state copy, scroller ownership, and acceptance checks.
- Interaction mockup: [crypto-strategy-lab-v0.2-flows.html](mockups/crypto-strategy-lab-v0.2-flows.html)
  with 13 deep-linked states across Discovery, Realtime, Backtest, News, and shared patterns.
  Wired, representative, and backend-required steps are labelled.
- Spec gaps closed in this pass: leaderboard Net P/L and entry parameters, Backtest profit
  factor, sortable leaderboard, trade-selection chart marker, sentiment score/confidence/
  model/mapping separation, snapshot aggregate, random-search method and seed, no-trade and
  volume-gap states, documented ranking, and Bollinger/support-resistance overlays.
- Additional components designed: select/dropdown menu, overflow menu, toast, tooltip,
  weight control, square switch, progress, and date range picker. Small states now cover
  spinner/loading buttons, search clear, removable tags, table skeletons, toast actions,
  inline retry, no-history metrics, and empty states with an action. Notification center,
  pagination, confirmation dialog, and a global search results page are deliberately not
  added because existing surfaces already cover them.
- Status and metadata are unboxed; selectable strategy tags retain neutral outlines.
  Table values and headings are 14px, with mono reserved for numeric evidence.
- Secondary text changes from `#6E797E` to `#5E6A6F`; the former failed normal-text
  contrast on the canvas. Ranking scores and news classifications stay neutral; signed
  profit/loss retains its semantic color.
- Remove duplicated provenance chrome, the nested signal-preview frame, running-dot halos,
  filled navigation tiles, and nonfunctional copy/search/help affordances. Provenance is
  still available in Details and the existing result row.
- Charts gain readable price scales and sample-bar indices. Headline and OHLC/MA labels
  use the existing generated candles, rather than unrelated hard-coded values. No live
  market data or clock timestamps are fabricated.
- The workspace command uses a native dialog and actual local navigation. Native article
  buttons, strategy filters, current-page semantics, route/history handling, and popover
  focus are exercised as prototype UI. News selection updates the reader; missing sample
  text is explicitly identified instead of reusing another article's body.
- At short narrow viewports, Backtest inputs scroll inside their own strip and Run backtest
  stays visible. Run execution, market-data loading, context editing, and ranking remain
  unimplemented design specimens; no backend behavior is claimed.
- New file: the review record. No new dependencies or production frontend changes.
- Approval: pending explicit owner approval of this revision.

### Motion studies — awaiting approval

- Requested: additional animation mockups for PR #22.
- Version: UI v0.2 motion revision, 2026-12-10; status: changes-requested, awaiting review.
- Artifact: [motion studies](mockups/crypto-strategy-lab-v0.2-motion.html).
- Coverage: workspace tabs, evidence panel, acknowledgement toast, measured progress,
  loading-to-results, and linked trade selection. Controls replay both endpoints; Reset
  restores all samples. System and manual reduced motion preserve state changes.
- Reuses the v0.2 tokens and components. Timings, focus behavior, reuse inventory, and
  rejected alternative are in the [handoff](review/implementation-handoff-v0.2.md).
- No new capability or production frontend changes in this revision. The earlier frontend
  commit already present in PR #22 is separate from these artifacts; it is not UI approval.
- Approval: pending explicit owner review; the full UI implementation gate stays closed.
- Verification: 36 browser assertions pass at 1440×900, 1280×800, 912×686, 800×686,
  768×1024, and 390×844, including keyboard/focus, fixed table geometry, and both reduced
  motion preferences. No browser console errors. Ubuntu/Docker `make docs` and `make spec`
  pass. Static endpoints: [desktop capture](screenshots/v0.2/14-motion-1440.png).

### UX research revision — awaiting approval

- Requested: mock up the researched UX recommendations, 2026-12-10.
- Version: UI v0.2 UX revision; status: changes-requested, awaiting explicit owner review.
- Artifact: [interactive UX revision](mockups/crypto-strategy-lab-v0.2-ux.html).
- Views: chart context and mismatch recovery; run lifecycle and early stopping; leaderboard
  Top-K, explicit display sort, and result evidence. Text alternatives, technical disclosures,
  persistent feedback, and reduced motion are included. The tabs are review navigation.
- Captures: [context](screenshots/v0.2/15-ux-context-1440.png),
  [paused run](screenshots/v0.2/16-ux-paused-1440.png), and
  [results](screenshots/v0.2/17-ux-results-1440.png).
- Reuse, rejected alternative, interaction contracts, research sources, and limitations
  are recorded in the [handoff](review/implementation-handoff-v0.2.md).
- Verification: 68 local browser assertions pass, including three observed regressions
  verified failing before their fixes. All three views fit 1440×900, 1280×800, 768×1024,
  390×844, and the zoom-equivalent 320×225 layout without page-width overflow. New controls
  retain 44px targets. Keyboard, reduced motion, deep links, and persistent feedback pass.
- The 320px check tests reflow, not actual browser zoom or production fixed-shell
  conformance. The price series is illustrative; metadata absent from fixtures is explicit.
  Figma import captures static endpoints. No production changes or business-task completion.
- Approval: pending; `.openspec.yaml` remains `x-ui-approval: changes-requested`.
- Local gates: Ubuntu/Docker `make docs` (75 Markdown files) and `make spec` pass.

### UX consistency fixes — awaiting approval

- Requested by the owner: fix the nine audited mockup issues; UI v0.2 remains
  changes-requested, 2026-12-10. This request authorizes the narrow/short-window scrolling
  exception to the original fixed-shell rule; it does not approve production UI.
- Artifacts: [product mockup](mockups/crypto-strategy-lab-v0.2.html) and
  [UX supplement](mockups/crypto-strategy-lab-v0.2-ux.html). All four workspaces and the
  context, run, and results review views retain the existing design tokens.
- Back/Forward preserves resumed runs and recovered context. Drawdown sorts by magnitude
  in both artifacts. Invalid K retains the last applied subset while sorting; validation
  waits for blur/Enter. The experiment identity column stays visible during table scrolling.
- Combination policy exposes radio state and keyboard selection; Majority hides unused
  weights. Toast expiry pauses during focus/hover, restarts afterward, and focused dismissal
  returns to the active workspace tab. At ≤380px width or ≤480px height, the page can scroll
  vertically instead of collapsing content behind the fixed shell.
- Invalid trade-to-candle mappings are removed. The selected trade still updates its prices
  and return; matching chart markers remain an incomplete runtime requirement, explicitly
  labelled in the mockup and requirement trace. No candle timestamps are invented.
- Verification: the [browser regression recipe](tests/verify-ux-v0.2.js) reproduced the
  audited failures before fixes; all 23 assertions now pass. Another 56 layout cases pass
  across 1440×900, 1280×800, 768×1024, 390×844, 320×225, 320×844, and 1440×400; two
  focused-drawer visibility checks pass at 320×225. The standard shell remains fixed outside
  the fallback. Ubuntu/Docker `make docs` (75 Markdown files), `make spec`, and
  `git diff --check` pass. These local checks do not complete task 3.3.
- Refreshed Backtest/selected-trade/Details and result captures; new review captures:
  [320px reflow](screenshots/v0.2/18-reflow-320.png) and
  [390px sticky identity](screenshots/v0.2/19-sticky-results-390.png).
- Reuse inventory, rejected alternative, and contracts are in the
  [handoff](review/implementation-handoff-v0.2.md). No new dependencies, tokens, APIs,
  production code, or implementation checkboxes. Approval remains pending explicit review.

## UI v0.1 (historical)

- Status: approved, superseded by v0.2 as the implementation target
- Approved by: Repository owner (in-chat approval)
- Date: 2026-11-25
- Mockup: removed after v0.2 approval; Git history retains the v0.1 artifact
- Screens: realtime, discovery, backtest, news
- Notes: Initial dark research-terminal direction. Any material layout, component, or
  feature change requires a new approval.

## Review artifacts

### UI v0.2

- Interactive product mockup: `docs/design/mockups/crypto-strategy-lab-v0.2.html`
- Component and state sheet: `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`
- Interaction flows: `docs/design/mockups/crypto-strategy-lab-v0.2-flows.html`
- Motion studies: `docs/design/mockups/crypto-strategy-lab-v0.2-motion.html`
- UX revision: `docs/design/mockups/crypto-strategy-lab-v0.2-ux.html`
- Flow styles: `docs/design/mockups/crypto-strategy-lab-v0.2-flows.css`
- Shared styles: `docs/design/mockups/crypto-strategy-lab-v0.2.css`
- Screenshots: `docs/design/screenshots/v0.2/`
- Full UI review: `docs/design/review/ui-review-v0.2.md`
- Requirements trace: `docs/design/review/ui-requirements-trace-v0.2.md`
- Implementation handoff: `docs/design/review/implementation-handoff-v0.2.md`
- Tokens: `docs/design/mockups/design-tokens-v0.2.json`
- Process: `docs/design/figma-workflow.md`

### UI v0.1 (historical)

- The v0.1 mockup, screenshots, and tokens were removed after v0.2 approval; Git history
  retains them.
- Direction: `docs/design/ui-audit.md`

## Review checklist

- [x] The primary decision and action are obvious within three seconds.
- [x] The chart is the largest element on Realtime; no more than three nested panel levels.
- [x] Green and red are reserved for market direction and P&L; petrol is the selection accent.
- [x] Text contrast is at least 4.5:1; icon-only controls have labels.
- [x] Loading, empty, error, stale, disconnected, and disabled states are designed.
- [x] 1440, 1280, and 768 layouts are specified.
- [x] Every screen maps to an approved spec; no out-of-scope feature is in the primary flow.
- [x] Status and metadata are unboxed; selectable tags use neutral outlines no lighter than their text.
- [x] Icons are bare glyphs; no letter icons, icon circles, or tinted icon tiles.
- [x] Metric tiles use the sparkline type that fits the metric, with a period label.
- [x] The command bar uses icon mode tabs, a working workspace command, and a sample-data notice.
- [x] The context bar is human-readable; technical provenance lives in the Details popover.
- [x] Ranking scores and news classifications stay neutral; signed P&L keeps its semantic color.
- [x] News uses a sentiment filter with counts and percentages, not a separate distribution card.
- [x] The standard shell uses local scrollers; at ≤380px width or ≤480px height, vertical page scrolling keeps content reachable.
- [x] At short heights, Backtest keeps a usable chart/trade area and a visible run action.
- [x] Interactions do not show one thing selected while presenting another item's content.
- [x] Additional components are designed only where a spec needs them; redundant patterns are listed as not added.
- [x] Small states cover loading, empty, error, no-history, and recovery actions without fake values.
- [x] Interaction flows link to prototype states and label wired, representative, and backend-required steps.

## Approval template

```markdown
## UI v<version>

- Status: approved
- Approved by: <name>
- Date: YYYY-MM-DD
- Mockup: <Figma link or repository path>
- Screens: realtime, discovery, backtest, news
- Notes: <conditions or follow-ups>
```

Approval must be explicit. "Looks fine" or silence is not approval. If changes are
requested, set the status to `changes-requested`, list them here, and set
`x-ui-approval: changes-requested` in the change's `.openspec.yaml`.
