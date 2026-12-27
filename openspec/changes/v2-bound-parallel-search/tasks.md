# Tasks

## 1. Bounded reservation

- [x] 1.1 Add failing two-run admission/lease fixtures, implement unique indexed reservations with per-run outstanding and global active limits, and verify fair dispatch. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [x] 1.2 Stage terminal candidate outcomes and accept contiguous indices in order; verify shuffled completion order yields the same best result, ties and no-improvement stop. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.

## 2. Recovery and resource evidence

- [x] 2.1 Fence outcomes beyond stop or duration cutoff and expose distinct counters; verify no discarded experiment or downstream result appears. Required checks — `Analyze Code / unit`, `Analyze Code / integration`.
- [x] 2.2 Exercise pause, expired leases, process restart and changed-dataset rejection with multiple admitted indices; verify old-owner commits fail and active-time budget survives pause. Required checks — `Analyze Code / integration`.
- [x] 2.3 Compare W=1/W=4 with frozen inputs and two concurrent runs, retain serial rollback, and remove dead single-window-only code and temporary probes after compatibility proof. Required checks — `Analyze Code / integration`, `Analyze Code / build`.
