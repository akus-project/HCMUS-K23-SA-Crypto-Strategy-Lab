# Figma mockup and UI approval workflow

This workflow prevents the agent from jumping from a text spec straight into UI code. A
screen is implemented only after the user approves a Figma-importable mockup.

## When it applies

Any change that adds or materially changes a screen, layout, navigation, visual system, or
interaction. Purely backend changes do not need it.

## Artifacts

| Artifact | Purpose |
|---|---|
| `docs/design/README.md` | Entry point for mockups, reviews, screenshots, and browser checks |
| `docs/design/ui-audit.md` | Current-screen audit, direction, tokens, screen blueprints |
| `docs/design/mockups/crypto-strategy-lab-v0.2.html` | High-fidelity, Figma-importable mockup |
| `docs/design/mockups/crypto-strategy-lab-v0.2-flows.html` | Interaction storyboard with deep-linked prototype states |
| `docs/design/mockups/design-tokens-v0.2.json` | Color, type, spacing, radius, and motion tokens |
| `docs/design/approvals.md` | Approval record with version, date, and approver |
| `openspec/changes/<change>/design.md` | Change-level UI gate and link to the approved mockup |
| `.openspec.yaml` `x-ui-approval` | Machine-readable gate: `pending`, `approved`, or `changes-requested` |

## Workflow

### 0. Check the gate

Before designing or coding UI, read the change's `.openspec.yaml` and
`docs/design/approvals.md`.

- `x-ui-approval: pending` → design only; do not write frontend code.
- `x-ui-approval: changes-requested` → revise the mockup; do not code.
- `x-ui-approval: approved` → implementation may start against that exact version.

If the field is missing, treat it as `pending`.

### 1. Write the design brief

Start from the specs, not the old screens. State:

- Primary user and job to be done
- The one decision the screen must make obvious
- Data density and reading distance
- Must-have states: loading, empty, error, stale, disconnected, disabled
- What is out of scope for this change

The current demo screens are a feature inventory, not a visual reference.

### 2. Low-fidelity wireframes

Sketch the layout before styling:

- 1440 x 900 desktop first
- 1280 x 800 and 768 x 1024 responsive variants
- One frame per primary state
- Mark the primary action, the data-heavy region, and the inspector/drawer

Do not add color or branding yet.

### 3. High-fidelity mockup in Figma

Create a Figma file named `<project> — UI v<version>`. Use the frames listed in
`docs/design/ui-audit.md`:

1. Realtime / inspector closed
2. Realtime / inspector open
3. Realtime / focus mode / stale
4. Discovery / run in progress
5. Discovery / completed leaderboard
6. Backtest / selected trade
7. Backtest / empty or invalid result
8. News / article + sentiment distribution
9. Component sheet
10. State sheet

Requirements:

- Use `docs/design/mockups/design-tokens-v0.2.json` for color, type, spacing, radius, and motion.
- Build components for chips, buttons, inputs, tabs, table rows, metric tiles, and chart
  headers. Use variants for default/hover/focus/disabled/selected.
- Show real content, not lorem ipsum.
- Show the stale and disconnected states; they are part of the product.
- Use SVG icons, not emoji.
- Ensure body text is at least 12px, primary data at 14-16px, and targets are at least
  44 x 44px.
- Do not add screens or features that are outside the approved specs.

#### If Figma is not directly available

Use the HTML mockup at `docs/design/mockups/crypto-strategy-lab-v0.2.html`:

1. Open it in a browser at 1440 x 900.
2. Import it into Figma with the `html.to.design` plugin, or rebuild the frames from the
   HTML and tokens.
3. Capture screenshots for the approval request.
4. The approval requirement does not change because the artifact is HTML.

Do not claim a Figma file exists unless it does. Report the actual artifact path or link.

### 4. Review checklist

Before asking for approval, verify:

- **Hierarchy:** the primary decision and primary action are obvious in under three
  seconds.
- **Density:** no more than three levels of nested panels; the chart is the largest
  element on Realtime.
- **Contrast:** text meets 4.5:1; green/red is not the only carrier of buy/sell or P&L.
- **Typography:** one UI family and one data family; tabular numbers in tables and metrics.
- **Color:** one accent for action; green/red reserved for market direction and P&L.
- **States:** loading, empty, error, stale, disconnected, and disabled are designed.
- **Responsive:** 1440, 1280, and 768 layouts are specified; no horizontal scroll.
- **Accessibility:** keyboard order, visible focus, labels for icon-only controls, reduced
  motion.
- **Scope:** every screen maps to an approved spec; no SMC, LLM strategy generation, or
  stop-loss UI unless that change is approved.

### 5. Get explicit approval

Send the user:

- Figma link or mockup path
- Version number
- Screen list
- Known trade-offs
- A direct question: “Approve this UI version, or request changes?”

Approval must be explicit. “Looks fine” is not approval; silence is not approval. Use one
of:

- `Approved: UI v1.0`
- `Changes requested: <specific list>`

### 6. Record the approval

Update `docs/design/approvals.md`:

```markdown
## UI v1.0

- Status: approved
- Approved by: <name>
- Date: YYYY-MM-DD
- Mockup: <Figma link or path>
- Screens: realtime, discovery, backtest, news
- Notes: <conditions or follow-ups>
```

Update the change's `.openspec.yaml`:

```yaml
x-ui-approval: approved
```

If changes are requested, set `x-ui-approval: changes-requested` and record the requested
changes. Do not start implementation.

### 7. Implement against the approved mockup

- Use the approved tokens and components; do not invent new colors, fonts, or spacing.
- Implement every approved state, including stale and disconnected.
- Keep the frontend a thin view; no strategy, backtest, or ranking logic.
- If implementation reveals a missing state or a design conflict, stop and request a
  mockup revision. Do not silently improvise.
- The PR body must link the approved mockup and approval record for UI changes.

### 8. Re-approval

A new approval is required when:

- A screen, layout, or navigation pattern changes materially
- A new color, type family, or component variant is introduced
- A new user-visible feature is added
- The implementation deviates from the approved mockup

Small spacing or copy fixes do not need a new approval, but they must stay within the
approved design system.

## What not to do

- Do not start UI code while the gate is `pending` or `changes-requested`.
- Do not use the current demo screens as the visual source of truth.
- Do not add screens that are not in the approved specs.
- Do not ship a mockup without loading, empty, error, stale, and disconnected states.
- Do not use emoji as icons.
- Do not treat an AI-generated image as an approved Figma mockup.
- Do not claim a Figma link exists if only an HTML mockup exists.
