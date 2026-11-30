# Archify source and rendered views

This directory is the single version-controlled home for 27 proposed product and architecture diagrams. Start at the [documentation hub](../../README.md) for an annotated catalog. These diagrams explain the active OpenSpec design and approved UI; they do not show implemented services.

| Directory | Concern |
|---|---|
| `product/` | Use cases and user journeys |
| `structure/` | C4 context, containers, and API/worker components |
| `process/` | Interaction sequences and lifecycle states |
| `data/` | Data movement, domain concepts, and proposed storage |
| `operations/` | Local deployment, trust, and capacity |
| `capabilities/` | Proposal scope and strategy composition |

Each stem has one editable `.json`, one standalone interactive `.html`, and one exported `.png` in the same directory. The `meta.output` value in the JSON points to its HTML path. Markdown embeds the PNG and links to the JSON and HTML. Link to this canonical copy rather than copying a diagram elsewhere.

The JSON sources cite committed repository content at `a31e6724cf5abaeb6d6808b3616a71988b1cb345`, before the PNG embeds were added. Archify 3.2 generated the views. The dense storage ERD uses the `standard` profile; other views use `showcase`. When changing a diagram, recheck its cited revision, update the JSON, rerender and export the PNG, then verify document links. The original Mermaid and PlantUML blocks remain in the owning Markdown pages for exact paths, cardinality, and UML relationships.
