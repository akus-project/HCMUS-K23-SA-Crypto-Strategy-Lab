# Issue #62 — separate native trial

At merged-main SHA `5f2c38b9e27812d0683e66e73b268b15d8d0a6c8`,
the production Vite assets, native FastAPI/worker and an isolated private
PostgreSQL cluster were exercised on 2026-12-26. **This was not Docker
packaging proof.** Use the [packaged trial](issue62-packaged-acceptance.md)
for the packaged browser gate and [verification index](issue62-closeout-verification.md)
for exact-SHA CI and focused negative tests. Recreate preparation with the
[local runbook](../../operations/local-runbook.md#prepare-the-pinned-historical-demo-issue-62-tasks-11-13);
do not reuse the trial's ephemeral database.

- Two imports returned exactly **25,920** final BTCUSDT 5m bars from
  2026-01-01 00:00 to 2026-03-31 23:55 UTC and the same canonical hash
  `60f7de055e3440c0bb8c422ce4a50040128b91ab662e7b2246a329e6bb0a216b`;
  the live minute cursor did not move.
- The normal endpoint rejected an incomplete range (HTTP 400, **0.273 s**)
  and accepted short/full/repeated-full requests (HTTP 200, respectively
  **0.300/1.499/1.317 s**). Repeated full trades matched hash
  `9f86d28c25ae429f299cf3b1bf3a04bf2b2655d43d5d909bcca2cdbce391456c`.
- Four independent live BTCUSDT/ETHUSDT panels were observed. MA v1
  remained `8/21` after v2 saved `10/21`.
- Native search `330bcf25-ded8-4c2c-8d77-98bcfa3019f8` completed
  11/11 after a host interruption and worker lease reclaim; its wall time
  is **not** a performance figure. Native search
  `24d9725f-54fe-46a6-9767-82df3c665b66` paused at four tested,
  resumed on the same ID and completed 11/11, zero failures, in
  **81.895 s wall** (reported active **28.433 s**). Both used seed 42
  and the same version **set**, but the version selection order differs:
  the serialized inputs are not byte-identical. The 11 combinations,
  ranking and scores match; nine were eligible and two had zero trades.
- A selected final trade persisted `end_of_data` at
  `2026-04-01T00:00:00Z` after the final 23:55 candle. Browser replay of
  original v1 returned experiment
  `b17c25c3-56e3-4204-a1de-28cd52e2ba06` and the same 25,920-bar
  hash. Keyboard search/pause/resume/inspect/trade/replay and dark-to-light
  theme activation were observed.

**Limits:** Other historical symbol/timeframe ranges were not seeded, and
no packaged route or GHCR image was verified by this native run. Focused
checksum, rollback and context tests are CI evidence, not separate native
negative-case claims. The native search IDs must not be used as packaged
run IDs.
