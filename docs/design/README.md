# Product design

Start with the [Coinbase design system](coinbase-design.md) (current visual tokens, Light/Dark palette, and components), the [product mockup](mockups/crypto-strategy-lab-v0.2.html) (workspace structure), and the
[approval record](approvals.md).

| Directory | Contents |
|---|---|
| [mockups/](mockups/) | Interactive HTML, shared styles, and design tokens |
| [review/](review/) | Handoff, visual review, requirement coverage, and open decisions |
| [screenshots/v0.2/](screenshots/v0.2/) | Captures cited by the reviews and product flows; interaction captures are under `flows/` |
| [tests/](tests/) | Browser regression recipe for the product mockup and UX supplement |

## Review the design

- [Product workspaces](mockups/crypto-strategy-lab-v0.2.html): Realtime, Discovery, Backtest, News.
- [Components and states](mockups/crypto-strategy-lab-v0.2-spec.html): loading, empty, error, stale, disconnected, and disabled.
- [Interaction storyboard](mockups/crypto-strategy-lab-v0.2-flows.html): deep links and screenshots of key flows.
- [Motion studies](mockups/crypto-strategy-lab-v0.2-motion.html): reversible transitions and reduced motion.
- [UX supplement](mockups/crypto-strategy-lab-v0.2-ux.html): chart context, run lifecycle, and result inspection.
- [Design tokens](mockups/design-tokens-v0.2.json): the existing v0.2 visual system.

Open the HTML directly in a browser; no application build or backend is required.
The fixtures are illustrative. Figma imports capture static endpoints; the HTML supplies
the interactions. Matching trade markers remain an incomplete runtime requirement.

## Handoff and verification

Read the [implementation handoff](review/implementation-handoff-v0.2.md),
[requirement trace](review/ui-requirements-trace-v0.2.md), and
[visual review](review/ui-review-v0.2.md). The [browser recipe](tests/verify-ux-v0.2.js)
accepts a Playwright `page`; run it against a freshly loaded product mockup, then a freshly
loaded UX supplement. It covers the nine audited interaction and reflow defects.

The [use cases](use-case-diagram.md) and [user flows](user-flows.md) describe product scope.
The [UI audit](ui-audit.md) retains the direction history. Follow the
[Figma workflow](figma-workflow.md) and [approval record](approvals.md) before production UI work.
