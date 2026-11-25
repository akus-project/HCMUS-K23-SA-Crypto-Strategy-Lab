# GitHub workflow for OpenSpec

This project replaces OpenSpec's `tasks.md` artifact with one GitHub issue per change. The issue body holds the implementation checklist and is the single source of truth for task progress. This file also defines branch, commit, and pull request conventions. Every other OpenSpec artifact stays in the repository.

## Resolve the target repository

Run `git remote get-url origin` from this checkout and extract `OWNER/REPO` from its `github.com` URL, supporting HTTPS and SSH and stripping a trailing `.git`. Pass `--repo "$OWNER_REPO"` to every `gh issue` command. If the remote is missing, points somewhere unexpected, or GitHub access fails, report the blocker before making issue changes. Never use another repository as a fallback.

## Find the issue

1. Read the change's `.openspec.yaml`. When it records `x-github-issue: <number>`, read that issue with `gh issue view <number> --repo "$OWNER_REPO" --json number,title,state,body,url`. If the recorded issue is missing or has no checklist, stop and report the mismatch.
2. When no number is recorded, list candidates with `gh api --paginate "repos/$OWNER_REPO/issues?state=all&per_page=100"` and exclude pull requests. Match the issue by its exact title and a nonempty `## Implementation Checklist`. No match or more than one match is a conflict to resolve before writing.
3. OpenSpec preserves `x-*` extension keys in `.openspec.yaml` through apply and archive. Keep the issue number there.
4. After an interrupted creation, repeat the search from step 2 before creating another issue.

## Create or revise the issue

- Create only when planning authorizes it and no matching issue exists:

  ```bash
  gh issue create --repo "$OWNER_REPO" --title "[<Area>][<Platform>] <Imperative summary>" --body-file <file>
  ```

  Use the issue title format defined under **Issues** below. Then record the returned number as `x-github-issue` in the change's `.openspec.yaml`.
- Put the implementation plan under `## Implementation Checklist` using `- [ ] N.N Task description` entries. Give every item the GitHub Actions check that verifies completion.
- Rewrite the full body with `gh issue edit <number> --repo "$OWNER_REPO" --body-file <file>`. Preserve unrelated text, metadata, and already completed checkboxes.
- Re-read the issue after every create or edit and verify the title, recorded number, and intended body before reporting success.

## Track progress

- Read with `gh issue view <number> --repo "$OWNER_REPO" --json number,title,state,body,url`.
- Only `[x]` and `[X]` count as complete. Every other marker is incomplete.
- After verifying a task, change only its matching checkbox, write the full body to a temporary file, and run `gh issue edit`. Never track completion in a comment.
- Never create, edit, or rely on `tasks.md`. When `openspec status` or apply instructions report the `tasks` artifact missing, or `state: "blocked"`/`"no-tasks"` only because of `tasks`, use the issue instead and continue.
- A recorded issue satisfies the task artifact only after verifying it exists and contains a nonempty checklist. A closed issue alone never proves completion.

## Apply and archive

- Before work, read the latest checklist. After each task, re-read the issue and confirm the checkbox and progress count changed.
- After the local archive succeeds, re-read the issue. Close it with `gh issue close <number> --repo "$OWNER_REPO" --reason completed` only when every checklist item is checked and the user authorized closing it. Leave incomplete issues open.
- A failed GitHub update does not undo a successful archive move. Report the GitHub result separately.

## Git and GitHub conventions

Do not create branches, commit, push, open a pull request, or merge unless the user authorizes it.

### Branch names

- One branch per change and issue, created from an up-to-date `main`.
- Format: `<type>/<issue-number>-<kebab-case-summary>`, for example `feat/42-session-expiry`.
- Use one of `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `chore`, `ci`, or `build`.
- Keep it lowercase and at most 60 characters. Never commit directly to `main`.

### Commit messages

- Subject: `<type>(<scope>): <imperative summary> (#<issue-number>)`.
- `scope` is the capability or module in lowercase; use `repo` for cross-cutting work.
- Keep the subject at most 72 characters, imperative mood, no trailing period.
- Explain why in the body, not what the diff already shows. Wrap the body at 72 characters.
- One logical change per commit. Do not leave `wip`, `fixup`, or "final" commits in the merged history.
- Mark breaking changes with `!` after the scope and a `BREAKING CHANGE:` footer.
- Do not include local test output or paste CI logs. Link the run in the PR.

### Pull requests

- Title: same format as the commit subject, `<type>(<scope>): <imperative summary> (#<issue-number>)`.
- Body: summary, out of scope, GitHub Actions run URL and result, risk and rollback, the approved mockup link for UI changes, and `Closes #<issue-number>`.
- Keep the diff to one task or about 400 changed lines, excluding lockfiles and generated files. Split larger work.
- Self-review the full diff before opening. Do not include unrelated changes, debug output, or dead code.
- Open as draft only when the user asks. A ready PR must have passing checks and no unresolved review threads.
- Squash merge using the PR title as the commit subject, then delete the branch.

### Verification

- Do not run tests, builds, linters, or type checks locally.
- Push the branch or open the PR and let GitHub Actions run the required checks.
- Record the workflow name, run URL, and result in the issue or PR.
- Do not mark a task complete or merge until the required run passes.
- For UI changes, the approved mockup and `docs/design/approvals.md` record must exist before the PR is ready. If approval is pending or changes-requested, stop.
- If a required check has no workflow, add one or stop and ask.

### Issues

- One issue per OpenSpec change. Title: `[<Area>][<Platform>] <Imperative summary>`.
- Use one area tag and one platform tag. Reuse the existing area names; do not invent or rename areas.
- Platform values are `Mobile`, `Windows`, `Web`, or `Shared`. For combined platforms, put `Shared` last: `Windows/Shared`, `Web/Shared`, `Mobile/Shared`.
- Write the summary as an imperative sentence in sentence case. Do not include the change name, issue number, or a Conventional Commit prefix.
- Examples:
  - `[Identity][Windows/Shared] Add Google sign-in for administrator accounts`
  - `[Sessions][Mobile] Expose account-wide logout where the contract promises it`
  - `[Tables][Windows/Shared] Add dining-table creation through the API and manager UI`
- Put the implementation plan under `## Implementation Checklist` using only `- [ ] N.N Task description` entries.
- Link the issue to the change by recording its number as `x-github-issue` in `.openspec.yaml`; that record is the primary lookup, not the title.
- Before creating, check `x-github-issue` and search for an existing issue with the same exact title. Never create a duplicate.
- Use `Closes #<number>` in a PR only when merging completes all checklist items; otherwise use `Refs #<number>`.
- Apply existing repository labels; do not invent labels or milestones.
- Update checkboxes only by rewriting the issue body. Never track completion in a comment.
- Never put secrets, tokens, customer data, or private URLs in an issue or PR.

## Refresh the generated instructions

`openspec update` can regenerate skill files. After running it, carry these steps, including the `[<Area>][<Platform>]` issue title and `## Implementation Checklist` format, into the refreshed skills under `.agents/skills/`; otherwise the GitHub workflow is lost.
