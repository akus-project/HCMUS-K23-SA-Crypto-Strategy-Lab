# UI approval record

The UI gate is closed until this file records an explicit user approval.

Current status: **approved**

| Version | Status | Approved by | Date | Mockup | Notes |
|---|---|---|---|---|---|
| v0.1 | approved | Repository owner (in-chat approval) | 2026-11-25 | `docs/design/mockups/crypto-strategy-lab.html` | Initial modern direction; approved for implementation |

## UI v0.1

- Status: approved
- Approved by: Repository owner (in-chat approval)
- Date: 2026-11-25
- Mockup: `docs/design/mockups/crypto-strategy-lab.html`
- Screens: realtime, discovery, backtest, news
- Notes: Approved as the visual source of truth for the first frontend implementation. Any material layout, component, or feature change requires a new approval.

## Review artifacts

- Interactive mockup: `docs/design/mockups/crypto-strategy-lab.html`
- Realtime: `docs/design/mockups/screens/01-realtime.jpg`
- Discovery: `docs/design/mockups/screens/02-discovery.jpg`
- Backtest: `docs/design/mockups/screens/03-backtest.jpg`
- News: `docs/design/mockups/screens/04-news.jpg`
- Direction and tokens: `docs/design/ui-audit.md`, `docs/design/design-tokens.json`
- Process: `docs/design/figma-workflow.md`

## Review checklist

- [ ] The primary decision and action are obvious within three seconds.
- [ ] The chart is the largest element on Realtime; no more than three nested panel levels.
- [ ] Green and red are reserved for market direction and P&L; one accent is used for action.
- [ ] Text contrast is at least 4.5:1; icon-only controls have labels.
- [ ] Loading, empty, error, stale, disconnected, and disabled states are designed.
- [ ] 1440, 1280, and 768 layouts are specified.
- [ ] Every screen maps to an approved spec; no out-of-scope feature is in the primary flow.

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

Approval must be explicit. “Looks fine” or silence is not approval. If changes are
requested, set the status to `changes-requested`, list them here, and set
`x-ui-approval: changes-requested` in the change's `.openspec.yaml`.
