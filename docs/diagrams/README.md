# Archify diagram assets

These diagrams present the **proposed** Crypto Strategy Lab design. They do not claim that the application or deployment exists. The source requirements, OpenSpec change, and approved UI decisions linked from the parent documents remain authoritative.

Each diagram has an editable Archify JSON source, an interactive standalone HTML view, and a PNG exported through the Archify viewer. The Markdown documents embed the PNGs and retain their original Mermaid or PlantUML blocks in expandable sections. Some presentation views group steps or split a dense diagram; the captions identify those cases. Use the original blocks when checking exact paths, cardinalities, or UML `include`/`extend` relationships.

| Document | Archify views |
|---|---|
| [Product use cases](../design/use-case-diagram.md) | [Capability map](use-case-diagram.html) |
| [User flows](../design/user-flows.md) | [Navigation](user-flows-1.html), [realtime](user-flows-2.html), [strategy setup](user-flows-3.html), [backtest](user-flows-4.html), [leaderboard](user-flows-5.html), [news](user-flows-6.html) |
| [Context](../architecture/context-view.md), [containers](../architecture/logical-view.md), [components](../architecture/component-view.md) | [C4 L1](context-view.html), [C4 L2](logical-view.html), [API role](component-view-1.html), [worker role](component-view-2.html) |
| [Process](../architecture/process-view.md), [states](../architecture/state-machines.md) | [Live chart](process-view-1.html), [search and backtest](process-view-2.html), [news](process-view-3.html), [search run](state-machines-1.html), [market stream](state-machines-2-market.html), [job](state-machines-2-job.html) |
| [Data flow](../architecture/data-flow.md), [domain](../architecture/domain-model.md), [storage](../architecture/storage-view.md) | [Market](data-flow-market.html), [experiments](data-flow-experiments.html), [news](data-flow-news.html), [conceptual model](domain-model.html), [logical storage](storage-view.html) |
| [Deployment](../architecture/deployment-view.md), [security](../architecture/security-view.md), [scalability](../architecture/scalability-view.md) | [Local topology](deployment-view.html), [trust boundaries](security-view.html), [bounded workers](scalability-view.html) |
| [Proposal summary](../proposal/proposal_overview_architecture_summary.md) | [Capability tree](proposal-feature-tree.html), [strategy composition](proposal-strategy-composition.html), plus linked views above |

The JSON sources cite repository content at commit `a31e6724cf5abaeb6d6808b3616a71988b1cb345`, before the PNG links were added. Archify 3.2 generated the HTML and PNG assets. The storage view uses the `standard` quality profile because it retains every proposed field; the other views passed the `showcase` profile. Exact keys and foreign keys remain open design decisions in the storage document.
