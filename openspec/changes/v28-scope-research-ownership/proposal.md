# Proposal

## Why

Definitions, runs, experiments and historical projections currently have no owner. Before multi-user access, private research must be attributed, foreign reads denied and legacy graphs quarantined without falsifying provenance.

## What Changes

- Assign server-derived owner lineage to new research and completed jobs, and isolate old records under a dedicated legacy principal.
- Authorize all research REST reads, references, lists, counts, nested traces and mutations by ownership; preserve shared read-only market and provider news.
- Require explicit audited attribution for any legacy graph claim; retain old hashes, events and trusted-demo access through a rollback.
- No public sharing, operator research browsing by default, first-login assignment, score rewrite, cleanup or dependency upgrade.

## Capabilities

### New Capabilities

- `research-ownership`: private research and legacy-quarantine contract.

### Modified Capabilities

None.

## Impact

Future additive schema and REST repository changes, migration/rollback verification and role policy. Depends on `v28-validate-research-identity`; `Analyze Code / integration`, `unit`, `lint`, `build` and `docs` are later evidence. This plan authorizes no migration or new API now.
