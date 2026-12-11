# UI approval record

The UI gate is closed until this file records an explicit user approval.

Current status: **approved** — full UI v0.2 review set
Current implementation target: **UI v0.2**

On 2026-12-10, the owner explicitly requested design-folder cleanup and merging PR #22
into `main`. At that time, this authorized merging the design artifacts while the separate
production UI approval gate remained `changes-requested`; the owner approved the full v0.2
review set separately on 2026-12-11.

| Version | Status | Approved by | Date | Mockup | Notes |
|---|---|---|---|---|---|
| v0.1 | approved (historical) | Repository owner (in-chat approval) | 2026-11-25 | Removed after v0.2 approval; see Git history | Initial dark direction; implemented realtime slice |
| v0.2 | approved | Repository owner (in-chat approval) | 2026-12-11 | `docs/design/mockups/crypto-strategy-lab-v0.2.html` | Full UI v0.2 review set approved, including the product mockup, component/state sheet, interaction flows, motion study, UX supplement, consistency revisions, and implementation handoff |

## UI v0.2 — approved

- Status: approved; full v0.2 review set
- Approved by: Repository owner (in-chat approval)
- Date: 2026-12-11
- Mockup: `docs/design/mockups/crypto-strategy-lab-v0.2.html`
- Components and states: `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`
- Tokens: `docs/design/mockups/design-tokens-v0.2.json`
- Screens: realtime, discovery, backtest, news
- Notes: The owner approved the full v0.2 review set in chat on 2026-12-11. This includes the
  product mockup, component/state sheet, interaction flows, motion studies, UX revision,
  consistency fixes, and implementation handoff. The approved component rules include light
  drafting-paper surfaces, neutral tag and badge borders, ink-underlined tabs and segments,
  no pill badges, no letter icons, borderless/backgroundless icon glyphs, metric tiles with
  metric-specific 30px sparklines and period labels, a 60px command bar with icon mode tabs
  and command search, a 44px context bar with an evidence details popover, and a news
  sentiment filter with counts and percentages. The approved consistency revision permits
  page scrolling at narrow/short viewports; component panes, tables, lists, and compacted
  control strips scroll at other sizes. The React implementation remains the v0.1 dark slice
  until implementation work is completed.

### Discovery reorganization and shared compact headers — approved 2026-12-11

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
- Approval: the owner approved this revision as part of the full UI v0.2 review set on 2026-12-11.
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

### Full UI review — approved 2026-12-11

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
- Approval: the owner approved this revision as part of the full UI v0.2 review set on 2026-12-11.

### Motion studies — approved 2026-12-11

- Requested: additional animation mockups for PR #22.
- Version: UI v0.2 motion revision, 2026-12-10; approved as part of the full review set on 2026-12-11.
- Artifact: [motion studies](mockups/crypto-strategy-lab-v0.2-motion.html).
- Coverage: workspace tabs, evidence panel, acknowledgement toast, measured progress,
  loading-to-results, and linked trade selection. Controls replay both endpoints; Reset
  restores all samples. System and manual reduced motion preserve state changes.
- Reuses the v0.2 tokens and components. Timings, focus behavior, reuse inventory, and
  rejected alternative are in the [handoff](review/implementation-handoff-v0.2.md).
- No new capability or production frontend changes in this revision. The earlier frontend
  commit already present in PR #22 is separate from these artifacts; it is not UI approval.
- Approval: approved as part of the full UI v0.2 review set; the implementation gate is open.
- Verification: 36 browser assertions pass at 1440×900, 1280×800, 912×686, 800×686,
  768×1024, and 390×844, including keyboard/focus, fixed table geometry, and both reduced
  motion preferences. No browser console errors. Ubuntu/Docker `make docs` and `make spec`
  pass. Static endpoints: [desktop capture](screenshots/v0.2/14-motion-1440.png).

### UX research revision — approved 2026-12-11

- Requested: mock up the researched UX recommendations, 2026-12-10.
- Version: UI v0.2 UX revision; approved as part of the full review set on 2026-12-11.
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
- Approval: approved as part of the full UI v0.2 review set on 2026-12-11.
- Local gates: Ubuntu/Docker `make docs` (75 Markdown files) and `make spec` pass.

### UX consistency fixes — approved 2026-12-11

- Requested by the owner: fix the nine audited mockup issues; UI v0.2 was
  changes-requested on 2026-12-10. This request authorizes the narrow/short-window scrolling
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
- Approval: the owner approved this revision as part of the full UI v0.2 review set on 2026-12-11.
- Refreshed Backtest/selected-trade/Details and result captures; new review captures:
  [320px reflow](screenshots/v0.2/18-reflow-320.png) and
  [390px sticky identity](screenshots/v0.2/19-sticky-results-390.png).
- Reuse inventory, rejected alternative, and contracts are in the
  [handoff](review/implementation-handoff-v0.2.md). No new dependencies, tokens, APIs,
  production code, or implementation checkboxes. The owner approved this revision as part
  of the full UI v0.2 review set on 2026-12-11.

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
