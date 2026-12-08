# UI approval record

The UI gate is closed until this file records an explicit user approval.

Current status: **approved**
Current implementation target: **UI v0.2**

| Version | Status | Approved by | Date | Mockup | Notes |
|---|---|---|---|---|---|
| v0.1 | approved (historical) | Repository owner (in-chat approval) | 2026-11-25 | Removed after v0.2 approval; see Git history | Initial dark direction; implemented realtime slice |
| v0.2 | approved | Repository owner (in-chat approval) | 2026-12-08 | `docs/design/mockups/crypto-strategy-lab-v0.2.html` | Light instrument-ledger redesign; neutral tag borders; borderless icons; current target |

## UI v0.2

- Status: approved
- Approved by: Repository owner (in-chat approval)
- Date: 2026-12-08
- Mockup: `docs/design/mockups/crypto-strategy-lab-v0.2.html`
- Components and states: `docs/design/mockups/crypto-strategy-lab-v0.2-spec.html`
- Tokens: `docs/design/design-tokens-v0.2.json`
- Screens: realtime, discovery, backtest, news
- Notes: Approved in chat on 2026-12-08. The approved component rules include light
  drafting-paper surfaces, neutral tag and badge borders, ink-underlined tabs and segments,
  no pill badges, no letter icons, borderless/backgroundless icon glyphs, metric tiles with
  metric-specific 30px sparklines and period labels, a 60px command bar with icon mode tabs
  and command search, a 44px context bar with an evidence details popover, and a news
  sentiment filter with counts and percentages. The shell is fixed; component panes, tables,
  lists, and compacted control strips scroll instead of the page. The page and active view
  never scroll. The React implementation remains the v0.1 dark slice until implementation
  work is authorized.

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
- Shared styles: `docs/design/mockups/crypto-strategy-lab-v0.2.css`
- Screenshots: `docs/design/mockups/screens-v0.2/`
- Direction and research: `docs/design/redesign-research-v0.2.md`,
  `docs/design/component-research-v0.2.md`, `docs/design/metric-card-research-v0.2.md`
- Prompt: `docs/design/component-prompt-v0.2.md`, `docs/design/design-prompt-v0.2.md`
- Tokens: `docs/design/design-tokens-v0.2.json`
- Process: `docs/design/figma-workflow.md`

### UI v0.1 (historical)

- The v0.1 mockup and screenshots were removed after v0.2 approval; Git history retains
  them.
- Direction and tokens: `docs/design/ui-audit.md`, `docs/design/design-tokens.json`

## Review checklist

- [x] The primary decision and action are obvious within three seconds.
- [x] The chart is the largest element on Realtime; no more than three nested panel levels.
- [x] Green and red are reserved for market direction and P&L; petrol is the selection accent.
- [x] Text contrast is at least 4.5:1; icon-only controls have labels.
- [x] Loading, empty, error, stale, disconnected, and disabled states are designed.
- [x] 1440, 1280, and 768 layouts are specified.
- [x] Every screen maps to an approved spec; no out-of-scope feature is in the primary flow.
- [x] Tag and badge borders are neutral; no tinted border is lighter than its text.
- [x] Icons are bare glyphs; no letter icons, icon circles, or tinted icon tiles.
- [x] Metric tiles use the sparkline type that fits the metric, with a period label.
- [x] The command bar uses icon mode tabs, command search, and a run/feed status cluster.
- [x] The context bar is human-readable; technical provenance lives in the Details popover.
- [x] News uses a sentiment filter with counts and percentages, not a separate distribution card.
- [x] The page and active view never scroll; panes, tables, lists, and compacted control strips do.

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
