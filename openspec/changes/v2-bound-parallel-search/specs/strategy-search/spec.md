# Spec Delta

## ADDED Requirements

### Requirement: Bounded parallel candidate window

A parallel run SHALL have a finite per-run outstanding-candidate limit and a finite system-wide active-evaluation limit. Reservations SHALL have unique run/index identities; a second active run and other eligible job classes SHALL retain dispatch opportunities. Reserved work SHALL NOT be reported as evaluated work.

#### Scenario: Shared capacity

- **GIVEN** two running searches and another eligible job class
- **WHEN** candidate evaluations are admitted concurrently
- **THEN** no run exceeds its outstanding limit, the global active limit is not exceeded, and the other waiting class receives a dispatch opportunity

### Requirement: Ordered acceptance and terminal outcomes

Parallel results SHALL be accepted by contiguous candidate index, independent of completion order. Only accepted indices SHALL affect tested count, best result, no-improvement and ranking; failed candidate outcomes consume their index, infrastructure retries do not. Work above a recorded ordered stop index SHALL be discarded without experiment or rank effect.

#### Scenario: Out-of-order finish and tie

- **GIVEN** the same frozen indexed candidates and tied metrics
- **WHEN** two runs finish their evaluations in different orders
- **THEN** they accept the same indexed results, stop at the same index and report the same winner under the existing tie rule

#### Scenario: Failed candidate and late speculative completion

- **GIVEN** an accepted failed candidate followed by a stop decision at index K
- **WHEN** a previously evaluated index greater than K finishes
- **THEN** failure is counted once, the later index is reported as discarded and it creates no experiment or leaderboard entry

### Requirement: Parallel pause and recovery

Pause SHALL stop new reservations, drain or fence already admitted work, preserve remaining active duration and prevent a stale owner from committing after resume. Completion at a duration cutoff SHALL retain only contiguous accepted results before that cutoff and SHALL NOT persist unfinished work as an experiment. Restart SHALL recover the same reserved identities without duplicate acceptance; a changed dataset SHALL still fail resume.

#### Scenario: Pause with outstanding work

- **GIVEN** multiple reserved indices and a pause request
- **WHEN** an old lease expires and the run later resumes
- **THEN** no new reservation occurs during pause, no stale completion commits, and remaining indices resume without retesting accepted results

#### Scenario: Deadline mid-window

- **GIVEN** one unfinished index at the persisted active-duration cutoff
- **WHEN** an evaluation later returns
- **THEN** the run reports max_duration with already accepted progress and no experiment for unfinished or higher speculative indices
