---
id: 0137-a-lane-lands-only-where-ci-will-not-run-it
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-lane refuses a target repository whose CI would run a pushed lane branch or its pull request, before it spends anything; and a result with no test files ends `no-tests` and opens no pull request instead of failing at `git commit`. No event type, lease shape or table changes."
paths:
  - "bin/fleet-lane"
  - "tests/test_fleet_lane.py"
  - "docs/test-lane.md"
  - "plans/0137-a-lane-lands-only-where-ci-will-not-run-it.md"
depends_on: []
---

# A lane lands only where CI will not run it

## 1. Goal

`bin/fleet-lane` never pushes vendor-written tests to a repository whose CI
would execute them before a person has read them, and a lane whose tester
returns no test files is recorded as that, not as a landing failure.

## 2. Deliverables

### What is true on `main` today (2026-10-15)

- `bin/fleet-lane` pushes a lane's files to `agent/tests/<plan>/<runner>` in
  whatever repository the plan names and opens a pull request into `main`.
  Nothing checks that repository's CI triggers (issue #618, HIGH).
- Only eunomia's own workflows ignore the lane branch: `ci.yml` and
  `plans.yml` carry `branches-ignore: ['agent/tests/**']` under `on.push`, and
  no eunomia workflow runs on `pull_request`.
- Read from each repository's `.forgejo/workflows/*.yml` on `main`,
  2026-10-15:
  - `operator/talos` `tests.yml`: `on: push` with no filter. A pushed lane
    branch runs vendor code on the cihost runner.
  - `operator/lynceus` `ci.yml` and `plans.yml`: `on: push`, no filter.
  - `operator/ares` `ci.yml`: `pull_request` with `branches: [main]`. Opening
    the lane's pull request runs it.
- The first `sub-codex` lane (plan 0130, 2026-10-15) returned a valid document
  with `files: []` and 7 gaps. `fleet-lane` went on to land it, `git commit`
  failed with nothing to commit, and the run was recorded `landing-failed`
  with the detail `git commit failed: ` (empty). The 7 gaps are recorded
  nowhere but the kept stdout.

### D1. Gate 7: the target's CI would not run the lane

After gate 6 and before the cap is reserved (so a refused run spends nothing),
`fleet-lane` reads every workflow file the target repository has on `main`:
`.forgejo/workflows/*.yml` and `*.yaml`, and `.github/workflows/*` when there
is no `.forgejo/workflows/` (Forgejo's own fallback). It reads them through
the reader store already fetched for the bundle, at `main`'s tip, not at
`--sha`.

A workflow **would run the lane** when either holds:

- it has a `push` trigger whose branch filters admit `agent/tests/<plan>/<runner>`;
- it has a `pull_request` or `pull_request_target` trigger whose branch filters
  admit `main` (the lane pull request's base).

Filters follow Forgejo's documented semantics: `branches` and
`branches-ignore` are glob lists where `*` does not cross `/` and `**` does;
a trigger with neither admits every branch. `paths` and `paths-ignore` are
treated as admitting, because the lane's files are not known before the run;
that can refuse a repository that would in fact have been safe, never the
reverse. `on` given as a string or a list means the trigger with no filters.

If any workflow would run the lane, the lane is refused with a message naming
the file and the trigger (`refused: .forgejo/workflows/tests.yml runs on push
to agent/tests/0130-…/sub-codex`), logged and paged like every other gate.

**Fail closed.** A workflow file that cannot be read, or whose `on` block uses
anything this evaluator does not handle, refuses the lane. The evaluator must
not depend on a package `bin/` does not already import: `bin/` uses the
standard library, and CI installs only pytest. A small reader for the subset
of YAML a trigger block uses (block and flow mappings and sequences of plain
or quoted scalars) is enough; anchors, tags, multi-document files and block
scalars inside `on` refuse.

### D2. A result with no files ends `no-tests`

A document that validates and has `files: []` ends with a new outcome,
`no-tests`, before any landing worktree or branch is made. No pull request is
opened. The run's `detail` carries the gap count and as many of the gaps as
fit the existing detail limit, redacted as `detail` already is. It pages once
(`test lane wrote no tests: <plan> (<runner>), N gaps`). Exit code is `1`.
`no-tests` joins `OUTCOMES` and the outcome list in `docs/test-lane.md`.

### D3. Tests

In `tests/test_fleet_lane.py`:

- gate 7 against literal copies of the four real workflow sets above: talos
  refuses (push, no filter), lynceus refuses (push, no filter), ares refuses
  (pull_request to main), eunomia admits;
- the filter semantics: `branches: ['main']` under push admits nothing for
  the lane branch; `branches-ignore: ['agent/**']` excludes it;
  `branches-ignore: ['agent/*']` does not (`*` stops at `/`); `on: push` as a
  string and `on: [push, pull_request]` as a list both refuse;
- fail closed: an anchor, a block scalar in `on`, and an unreadable file each
  refuse;
- gate 7 refuses before the cap is reserved: the `lane_run` row is `refused`
  with `spawned = 0`, and the vendor double was never started;
- D2: a vendor double returning `{"files": [], "gaps": ["a", "b"], "notes": ""}`
  ends `no-tests`, makes no landing worktree, opens no pull request, and the
  row's detail names both gaps.

### D4. Docs

`docs/test-lane.md`: gate 7 in "The gates, in order", the evaluator's subset
and its fail-closed rule, and `no-tests` in the outcome list. The paragraph
under "The landing pull request" that says both eunomia workflows ignore
`agent/tests/**` says that every target now has to, and why.

## 3. Boundaries

- **Do not make the lane safe by changing other repositories' workflows.**
  Adding `branches-ignore: ['agent/tests/**']` to talos or lynceus is a
  `deploy` change in another repository (ADR-0014), and it would protect only
  the repositories someone remembered. The gate protects every repository,
  including ones enrolled later.
- **Do not treat `paths` filters as excluding**, because the lane's file
  names are the vendor's, chosen after the gate runs. A gate that reasoned about them
  would be answering a question it cannot know the answer to yet.
- **Do not add a YAML package.** `bin/` runs under launchd with whatever
  `python3` the host has, and CI installs only pytest; a dependency that is
  missing on one of them turns into either a crash or, worse, a gate that
  silently does not run. A narrow reader that refuses what it does not
  understand is the safer shape.
- **Do not evaluate the workflows at `--sha`**, because CI runs the workflow
  files of the pushed branch, and the lane branch is cut from `main`'s tip at landing
  time; `--sha` may be older.
- **Do not open a pull request for an empty result**, because a `WIP:` pull
  request with no files asks the owner to read nothing, and `fleet-meet` would list
  it as a lane.
- **Do not change `bin/orchestrator`, `bin/fleet-watch` or `bin/fleet-meet`**,
  because this is wholly inside `fleet-lane` and plan 0104 is changing those
  three programs.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_lane.py` passes with
   `pytest-randomly`, as CI runs it.
2. `bin/fleet-lane operator/eunomia <a public plan> --sha <main> --dry-run`
   passes gate 7 against eunomia's real workflows. Record the line it logs.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- The four repositories' gate-7 verdicts as measured, with the message each
  gave.
- Any workflow construct found on a fleet repository that the evaluator
  refuses, so it can be supported deliberately rather than by loosening.

## 6. Resources

- issue #618 (the finding, and its two fix directions).
- plan 0070 (the lane, and why its own repository's workflows ignore
  `agent/tests/**`).
- the plan 0130 `sub-codex` lane run, 2026-10-15, for D2.
