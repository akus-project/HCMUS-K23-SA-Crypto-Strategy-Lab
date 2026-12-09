---
name: figma-mockup
description: Create or update a Figma-importable UI mockup and obtain explicit user approval before any frontend implementation. Use for new screens, layout changes, visual redesigns, navigation changes, or any UI-facing OpenSpec change.
license: MIT
metadata:
  author: crypto-strategy-lab
  version: "1.0"
---

# Figma mockup and UI approval gate

Use this skill when a change touches UI. The goal is to prevent the agent from turning a
text spec into production UI without an approved visual design.

**Hard gate:** frontend implementation does not start until the user has explicitly
approved a mockup version and the approval is recorded.

## Read before designing

1. The change's `proposal.md`, specs, and `design.md`.
2. `docs/design/ui-audit.md` for the current direction and screen blueprints.
3. `docs/design/mockups/design-tokens-v0.2.json` for the approved token direction.
4. `docs/design/approvals.md` and the change's `.openspec.yaml` for the current gate.
5. `docs/design/figma-workflow.md` for the full process.
6. `docs/design/mockups/implementation-handoff-v0.2.md` for measurements, contracts, and
   acceptance checks once a mockup exists.

Do not use the old demo screens as the visual source of truth. They are a feature
inventory.

## Check the gate

- `x-ui-approval: pending` or missing → design only. Do not edit frontend code.
- `x-ui-approval: changes-requested` → revise the mockup. Do not edit frontend code.
- `x-ui-approval: approved` → implementation may proceed against that exact version.

## Design

- Use the tokens in `docs/design/mockups/design-tokens-v0.2.json`. Do not introduce new colors, fonts,
  radii, or spacing scales without a recorded decision.
- Follow the current direction: light instrument ledger, drafting-paper surfaces, petrol
  selection, square controls, bare icon glyphs, tabular data numbers, one accent, green/red
  only for market direction/P&L. The dark v0.1 direction is historical.
- Design the real states: loading, empty, error, stale, disconnected, disabled.
- Use SVG icons, not emoji.
- Keep the frontend a thin view. Do not add strategy, backtest, or ranking logic to the
  mockup.

## Produce the mockup

Preferred:

1. Create or update a Figma file named `<project> — UI v<version>`.
2. Use `docs/design/mockups/design-tokens-v0.2.json` as Figma variables.
3. Build the frames listed in `docs/design/ui-audit.md`.
4. Build component variants for chips, buttons, inputs, tabs, table rows, metric tiles,
   and chart headers.

If Figma is not directly available:

1. Update `docs/design/mockups/crypto-strategy-lab-v0.2.html`.
2. Open it at 1440 x 900.
3. Import it into Figma with `html.to.design`, or rebuild the frames from the HTML and
   tokens.
4. Capture screenshots for the review request.
5. Capture the key interaction states and update
   `docs/design/mockups/crypto-strategy-lab-v0.2-flows.html` with deep links.
6. Report the actual artifact path. Never claim a Figma link exists if only HTML exists.

## Ask for approval

Send the user:

- Figma link or mockup path
- Version
- Screen list
- Known trade-offs
- A direct question: “Approve this UI version, or request changes?”

Approval must be explicit: `Approved: UI v1.0` or `Changes requested: <list>`. Silence is
not approval.

## Record approval

Update `docs/design/approvals.md` with version, status, approver, date, mockup link, and
notes. Update the change's `.openspec.yaml`:

```yaml
x-ui-approval: approved
```

If changes are requested, set `x-ui-approval: changes-requested` and record the list. Do
not start implementation.

## Implementation handoff

Only after approval:

- Implement against the approved tokens and components.
- Implement every approved state, including stale and disconnected.
- Link the approved mockup and approval record in the PR body.
- If implementation needs a missing state or a material design change, stop and request a
  mockup revision. Do not improvise.

## Guardrails

- Do not start UI code while the gate is pending or changes-requested.
- Do not add screens or features outside the approved specs.
- Do not ship a mockup without loading, empty, error, stale, and disconnected states.
- Do not use emoji as icons.
- Do not treat an AI-generated image as an approved Figma mockup.
- Do not let the implementation drift from the approved mockup.
