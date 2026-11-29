# State machines

**Scope:** required lifecycle behavior, not an assertion of exact database enum values. Sources: [search](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/strategy-search/spec.md), [market](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/market-data/spec.md), [backtest](../../openspec/changes/bootstrap-crypto-strategy-lab/specs/backtesting/spec.md), [design](../../openspec/changes/bootstrap-crypto-strategy-lab/design.md).

## Search run

**Archify presentation view.** The original diagram source below preserves the detailed labels and paths for requirements review.

![State Machines 1 Archify diagram](../diagrams/state-machines-1.png)

[Explore state machines 1](../diagrams/state-machines-1.html) | [Archify source](../diagrams/state-machines-1.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
stateDiagram-v2
  [*] --> Running: valid request with stop condition
  Running --> Paused: pause request; stop new submissions
  Paused --> Running: resume from untested candidate
  Running --> Completed: stop condition reached
  Running --> Failed: cannot make progress
  Running --> Running: candidate succeeds or isolated failure
  Completed --> [*]
  Failed --> [*]
```

</details>

The spec requires state, tested count, current candidate and failure count. A failed candidate does not necessarily fail the run. Cancellation is not specified and is not drawn.

## Market stream and durable job

**Archify presentation view.** The original diagram source below preserves the detailed labels and paths for requirements review.

![Market stream Archify diagram](../diagrams/state-machines-2-market.png)

[Explore market stream](../diagrams/state-machines-2-market.html) | [Archify source](../diagrams/state-machines-2-market.json)

![Durable job Archify diagram](../diagrams/state-machines-2-job.png)

[Explore durable job](../diagrams/state-machines-2-job.html) | [Archify source](../diagrams/state-machines-2-job.json)

<details>
<summary>Original Mermaid source</summary>

```mermaid
stateDiagram-v2
  state Market {
    [*] --> Live
    Live --> Stale: disconnect
    Stale --> Recovering: reconnect and request gap
    Recovering --> Live: backfill complete; no duplicate final candle
    Recovering --> Stale: source still unavailable
  }
  state Job {
    [*] --> Queued
    Queued --> Claimed: worker lease
    Claimed --> Succeeded: result committed once
    Claimed --> Queued: retry after failure or expired lease
    Claimed --> DeadLetter: retry limit reached
  }
```

</details>

The job states are a logical reading of the active design's retries/dead-letter handling, not a committed schema. Lease duration and retry policy are unspecified. An experiment is accepted, running, then completed or failed; failed/incomplete records cannot enter the leaderboard. A news item may remain stored but unclassified after model failure. UI stale state retains the last known candle and clears after recovery.
