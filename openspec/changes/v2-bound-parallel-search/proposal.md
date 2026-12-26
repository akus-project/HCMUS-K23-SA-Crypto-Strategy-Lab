# Proposal

## Why

Search currently has one in-flight candidate per run. Additional workers can serve different runs, but cannot demonstrate bounded parallel evaluation within a run without changing stop/recovery semantics.

## What Changes

- Admit a bounded outstanding candidate window per run and a global active-evaluation limit, with fair sharing across concurrent runs.
- Stage terminal outcomes and accept indices in order, fencing speculative work after an ordered stop; preserve pause, active-duration and dataset-hash guarantees.
- Report reserved, evaluated, accepted, discarded and failed counts separately, and compare serial and parallel results on frozen inputs.
- No unbounded pre-generation, new broker, genetic optimizer, UI controls, unrelated refactor or dependency upgrade.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `strategy-search`: bounded concurrent admission, deterministic ordered acceptance, pause/stop/recovery and progress.

## Impact

PostgreSQL search reservation/leases, orchestration and run status; compatible schema change requires approval before implementation. Backend defaults may exercise the profile; frontend controls are not authorized. Evidence: `Analyze Code / unit`, `integration`, `build`. Depends on the versioned source/lineage slice; #64 retains baseline one/three-worker trials.
