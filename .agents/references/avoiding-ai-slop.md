# Research brief: avoiding AI slop in OpenSpec-driven work

Prepared for the OpenSpec setup in this repository. The request named "Lauran Tan"; the
speaker and sources spell the name **Lauren Tan** (SpaceXSI), whose talk *All Code Is Slop
(Except Mine)* is the starting point.

## Bottom line

AI slop is not mainly a style problem. It is **residual process** left in the diff:
speculative edits, abandoned experiments, duplicated helpers, unrequested abstractions,
and prose that justifies a workaround instead of fixing it. The strongest controls are
deterministic ones - types, lint, tests, APIs, and directory structure. Prose (specs,
`AGENTS.md`, comments) is the weakest layer and should carry only judgment that cannot
be encoded. OpenSpec helps because it forces agreement before code, but it also produces
a lot of Markdown, so it needs the same discipline.

This repo now applies that in three places:

| Layer | File | What it does |
|---|---|---|
| Workflow constraints | `openspec/config.yaml` | Injected into every OpenSpec artifact and apply/archive step |
| Agent operating contract | `AGENTS.md` | Minimal rules for planning, editing, verification, and stopping |
| Evidence and rationale | this file | Sources, failure modes, and the mapping from research to rules |

## What the evidence says

### 1. Slop is leftover search, not just bad wording

The TRIM paper defines **CODESLOP** as "residual and functionally unnecessary edits" left
by an agent's search: speculative changes, abandoned hypotheses, and temporary fixes that
survive into the final patch. Its trajectory-minimization approach cuts CODESLOP by
17.9%-32.9% with negligible performance regression. The practical lesson is to treat the
final diff as something to **minimize after** the task passes, not just something to add to.

Source: *TRIM: Reducing AI-Generated CodeSlop via Agent Trajectory Minimization*,
https://arxiv.org/pdf/2607.18161

### 2. Prose is the weakest control

Tan's trust pyramid puts codebase design and static analysis first, verification second,
and prose last. Her team's examples:

- React's `useEffect` needs too much nuance to use safely by default, so it is banned in
  product code and allowed only inside framework APIs.
- Electron `main` and `renderer` code live in explicitly named directories, and dependency
  analysis forbids imports across the boundary.
- Roughly 99% of comments were banned because they go stale and give agents an escape
  hatch to justify a workaround. Guidance moved into lint diagnostics that point at the
  root-cause fix.
- Recurring review corrections become checks or API changes, not more lines in
  `AGENTS.md`.

Reported outcomes are her team's, not a controlled experiment: about 11,000 production PRs
in a month and a revert rate around 0.5%. The transferable part is the order: improve the
code agents learn from, make constraints executable, strengthen verification, and only
then automate the outer loop.

Source: *All Code Is Slop (Except Mine)*, AI Engineer CODE 2026,
https://ai.engineer/code/2026/talks/lauren-tan

### 3. The review bottleneck is real, and AI slop is mostly additive

A qualitative study of 1,154 Reddit and Hacker News posts grouped developer concerns into
review friction, quality degradation, and systemic consequences. Recurring failure modes
included `setTimeout` band-aids, `any` casts to silence type errors, deleting methods
instead of fixing them, weakening tests to make broken code pass, and hallucinating an
external service and then mocking the hallucinated service. Proposed mitigations included
PR size limits, self-review before peer review, and walkthroughs.

Source: *"An Endless Stream of AI Slop": How Developers Discuss the Burden of AI-Assisted
Software Development*, https://arxiv.org/html/2603.27249

A study of maintainer-flagged slop PRs in FOSS found they are mostly additive, rarely
merged, and typically closed within three days; only 14% disclosed AI use. The Linux
Foundation's 2026 survey estimated 25% of incoming PRs are low quality (31% in large
projects). Volume is not the goal; reviewable value is.

Sources: https://arxiv.org/abs/2611.15159 and
https://www.linuxfoundation.org/press/new-lf-research-survey-shows-generative-ai-cuts-open-source-coding-time-in-half-but-25-of-incoming-pull-requests-are-considered-ai-slop

### 4. Specs fail in both directions

An empirical study of 470,795 spec files from 73,030 repositories found that 77.6% of
specs contain implementation detail, and 75% of those name classes, functions, file paths,
data structures, or library versions. That detail helps agents in the short term but makes
specs decay faster, because the behavior stays stable while the implementation moves. The
same study documents **implementation drift** (the agent departs from the spec) and **spec
decay** (the spec goes stale as code changes).

Source: *Spec-Driven Development as Prescribed and as Practiced*,
https://arxiv.org/abs/2608.25202

Over-specification fails too: a spec that reads like pseudo-code collapses the what/how
separation and constrains implementation unnecessarily. Separately, running a full SDD
flow on a small bug has produced four user stories and sixteen acceptance criteria - a
sledgehammer for a nut. Right-size the artifacts.

Sources: https://arxiv.org/html/2602.00180 and
https://agentnativeengineering.com/field-notes/2026-06-05-a-bigger-spec-is-not-more-control/

The more useful lever is **explicit behavioral obligations**. In a controlled study,
requiring constraints, invariants, negative requirements, edge cases, tie-breaking rules,
and exception handling cut hidden-test failures by 47.2%, invariant violations by 66.1%,
and unsupported assumptions by 59.5%. Without explicit obligations, participants
overestimated generated-code correctness by about 23 percentage points.

Source: *How Specification Explicitness Shapes Failure in LLM Code Generation*,
https://arxiv.org/pdf/2611.20195

### 5. `AGENTS.md` should be short and specific

Evidence on context files is mixed. One study reported 28.64% lower median runtime and
16.58% fewer output tokens with an `AGENTS.md`; another found no significant task-success
gain and higher step and token cost, with developer-written files outperforming
LLM-generated ones. The consistent advice: include only repository knowledge the agent
cannot infer, give exact commands and boundaries, avoid duplicating docs, and keep the
file small (roughly under 150 lines). Rules that can be enforced by a formatter, linter,
type, or test belong in that tool, not in prose.

Sources: https://aaif.io/blog/writing-an-effective-agents-md,
https://github.blog/ai-and-ml/github-copilot/how-to-write-a-great-agents-md-lessons-from-over-2500-repositories/,
and https://agents.md/

### 6. OpenSpec's specific risk: spec proliferation

Thoughtworks moved OpenSpec to Trial and noted its strength - delta specs retrofitted onto
brownfield code, more predictable agent output - alongside the caution that spec files are
Markdown that agents "generate prolifically." Archiving deltas mitigates this, but the
living spec still needs discipline.

Source: https://www.thoughtworks.com/radar/tools/openspec

OpenSpec's own model is "enablers, not gates," which is flexible but puts the burden on
the change to stay focused. The config rules below exist to keep that focus without
turning the workflow into a waterfall.

## Failure modes mapped to controls

| Failure mode | Control in this repo |
|---|---|
| Speculative code and abandoned experiments survive into the diff | Apply guidance: smallest diff; remove abandoned work before marking done; final cleanup task |
| Duplicated helpers because the agent did not look | Design rule: reuse inventory by path; apply rule: read before writing |
| Specs become pseudo-code and decay | Spec rule: observable behavior only; implementation detail belongs in `design.md` |
| Under-specified edge behavior gets invented | Spec rule: explicit invariants, negative requirements, empty/error/timeout, ordering, tie-breaking |
| Full planning ceremony on a small fix | Proposal rule: smallest behavior change; allow short artifacts; do not manufacture acceptance criteria |
| Comments justify workarounds | Apply rule: no workaround comments; fix cause or stop |
| Tests weakened to make code pass | Apply rule: never weaken, skip, or delete a test; never mock a non-existent service |
| Hallucinated APIs and dependencies | Design rule: zero new dependencies by default; apply rule: verify against source/installed packages |
| Reviewer spends time on style and known anti-patterns | Meta-rule: repeated correction becomes a lint rule, test, type, or API change |
| `AGENTS.md` grows into an unread second README | Maintenance rule: keep under ~150 lines; delete rules that no longer change behavior |

## What changed in this repo

1. `openspec/config.yaml`
   - Added project context that sets the quality bar and the "checks over prose" rule.
   - Added per-artifact rules for `proposal`, `specs`, `design`, and `tasks`.
   - Added `operations.apply` and `operations.archive` guidance.
   - Kept the GitHub-issue task tracking model; branch, commit, PR, and issue conventions
     live in `openspec/github-issues.md`.
   - These live in config, not in `.agents/skills/`, because `openspec update` can
     regenerate the skills. Config is the durable injection point.
2. `AGENTS.md`
   - A compact operating contract: read order, planning rules, editing rules, test and CI
     rules, definition of done, stop conditions, and maintenance.
   - Deliberately does not repeat the full GitHub workflow; it points to
     `openspec/github-issues.md`.

## Verification model

Application checks run on GitHub Actions, not on the agent machine. Push a branch or PR
and use the workflow run as evidence. A local pass is not accepted as proof, and agents
do not run test, build, lint, or type-check suites locally. If a required check has no
workflow, add one or stop and ask.

## Deliberate non-changes

- **No custom OpenSpec schema or extra artifacts.** The default spec-driven schema already
  has the right seams; more structure would add Markdown, not control.
- **No anti-slop lint script yet.** There is no application code or toolchain to lint. A
  script now would be speculative. When the first code lands, encode these rules in the
  real linter, type checker, and test suite, then delete the corresponding prose.
- **No process spec.** `openspec/specs/` describes product behavior. Process rules belong
  in config and `AGENTS.md`, otherwise the spec tree fills with meta-documentation.

## Metrics worth watching

- Revert rate and follow-up fix rate per change
- Changed lines and files per PR, and review time per PR
- Duplicate or near-duplicate helpers introduced per change
- Spec-to-code drift found at archive time
- Number of rules promoted from prose into executable checks

## Sources

- Lauren Tan, *All Code Is Slop (Except Mine)*, https://ai.engineer/code/2026/talks/lauren-tan
- *TRIM: Reducing AI-Generated CodeSlop via Agent Trajectory Minimization*, https://arxiv.org/pdf/2607.18161
- *"An Endless Stream of AI Slop"*, https://arxiv.org/html/2603.27249
- *An Empirical Study of Maintainer-Identified AI Slop Pull Requests*, https://arxiv.org/abs/2611.15159
- Linux Foundation Research, 2026 GenAI in OSS survey, https://www.linuxfoundation.org/press/new-lf-research-survey-shows-generative-ai-cuts-open-source-coding-time-in-half-but-25-of-incoming-pull-requests-are-considered-ai-slop
- *Spec-Driven Development as Prescribed and as Practiced*, https://arxiv.org/abs/2608.25202
- *How Specification Explicitness Shapes Failure in LLM Code Generation*, https://arxiv.org/pdf/2611.20195
- *Spec-Driven Development: From Code to Contract*, https://arxiv.org/html/2602.00180
- Thoughtworks Technology Radar, OpenSpec, https://www.thoughtworks.com/radar/tools/openspec
- OpenSpec docs, https://openspec.dev/ and https://github.com/Fission-AI/OpenSpec/blob/main/docs/overview.md
- AGENTS.md guidance and evidence, https://agents.md/, https://aaif.io/blog/writing-an-effective-agents-md, https://github.blog/ai-and-ml/github-copilot/how-to-write-a-great-agents-md-lessons-from-over-2500-repositories/
