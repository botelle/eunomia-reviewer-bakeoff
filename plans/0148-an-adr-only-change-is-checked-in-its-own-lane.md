---
id: 0148-an-adr-only-change-is-checked-in-its-own-lane
status: ready
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: an ADR-only push (every changed path under docs/adr/ or plans/) skips the CI suite and is checked by the light lane instead, which runs the ADR checks the suite ran. No event, lease or table changes."
paths:
  - ".forgejo/workflows/ci.yml"
  - ".forgejo/workflows/plans.yml"
  - "tests/test_ci_workflow.py"
    - "tests/test_adr_status.py"
  - "tests/test_orchestrator_session.py"
  - "docs/ci.md"
  - "plans/0148-an-adr-only-change-is-checked-in-its-own-lane.md"
depends_on: []
---

# An ADR-only change is checked in its own lane

## 1. Goal

A push that changes only ADRs (and optionally plans) gets a real green status from a
lane that checks what such a change can break. The four-minute suite no longer runs on
it, so a red main, or any failure in code the change never touched, can no longer block
an ADR in Minos.

## 2. Deliverables

### What is true on `main` today (2026-10-18)

- `ci.yml` runs on every push except a plans-only one (`paths-ignore: plans/**`).
  `plans.yml` covers plans-only pushes by running the same `fleet-plan lint` the suite
  runs. Its comment states the rule: "an ignored path must be one the SUITE does not
  read". `tests/test_ci_workflow.py::test_nothing_the_suite_reads_is_ignored_by_ci`
  enforces that.
- `docs/**` is not ignored, because the suite executes fenced blocks in
  `docs/launch-preamble.md` and `docs/takeover.md`.
- Two suite tests read real files under `docs/adr/` (found 2026-10-18 by searching
  `tests/` for every `docs/adr` path, string or `"docs" / "adr"` join):
  - `tests/test_adr_status.py`, which checks that an ADR on main is Accepted;
  - `tests/test_orchestrator_session.py::test_the_zone_rule_matches_the_documented_rule`,
    which asserts two sentences of ADR-0006 §7.

  `tests/test_fleet_lane.py` builds temporary ADRs in `tmp_path` and reads no real one.
- The guard test compares directory **roots** (`g.split("/")[0]`, test_ci_workflow.py
  ~179) against `COVERED_BY_THE_FAST_LANE = {"plans"}`.
- On 2026-10-18 the owner could not merge operator/eunomia#977, an ADR-0022 amendment
  approved by both reviewers, from Minos. Minos refuses a red head, and the suite was
  red on a lane test for unbuilt plan 0142. The change could not have caused that.

### D1. The ADR check moves lanes

- `ci.yml`'s `paths-ignore` gains `docs/adr/**`. As today, the suite is skipped only
  when every changed path matches one of the ignored globs.
- `plans.yml`'s `paths` gains `docs/adr/**`. Its job **always** runs both checks, on
  every push it handles: `fleet-plan lint`, as now, and the ADR readers, meaning
  `tests/test_adr_status.py` plus
  `tests/test_orchestrator_session.py::test_the_zone_rule_matches_the_documented_rule`.
  "Only when ADRs changed" is not computable on a push to main without the forbidden
  `github.event.before`, and both checks together take seconds.
- The ADR readers need pytest, and the second imports `bin/orchestrator`. `plans.yml` is
  stdlib-only today, so the lane installs the same pinned test requirements `ci.yml`
  uses, into a venv. Update `plans.yml`'s "no venv" comment to say why that changed.
  The four-minute suite still does not run.
- The workflow's display name and status context stay as they are (`Plans / lint`), so
  Minos and `dispatch-review.py`'s CI gate see the same status they already understand.

### D2. The first-push and force-push cases still hold

`ci.yml`'s comment documents three cases where the push diff is not the change: (a)
plans-tipped first push, (b) merge-commit tip, (c) force push. Extend `plans.yml`'s
existing mitigation for (a) and (c) to ADR-tipped pushes. That mitigation diffs against
the real merge base and runs the suite's own gate when anything outside the ignored
globs changed. (b) keeps today's behaviour: no status, which the dispatcher treats as a
warning.

### D3. The guard compares path prefixes and lists the readers

- `test_nothing_the_suite_reads_is_ignored_by_ci` compares **each ignored glob's full
  prefix** (`plans/`, `docs/adr/`), not its directory root. `docs/adr/**` must never
  cover `docs/launch-preamble.md`.
- `COVERED_BY_THE_FAST_LANE` becomes a map from each prefix to the exact list of suite
  tests the fast lane runs for it. The guard scans `tests/` for every reference to the
  prefix: a string, an f-string, or a `"docs" / "adr"` path join. It fails, naming the
  file and line, when a test reads a real file under an ignored prefix and that test is
  not in the prefix's list. A test that only reads under `tmp_path` does not count. The
  guard must say how it tells the two apart, and its own test must show it catching a
  new reader.
- The same list is what `plans.yml` runs, read from one place, so the lane and the
  guard cannot drift.

### D4. Docs

`docs/ci.md` (create it if absent) states the lane rule once, the two lanes, and why
`docs/**` as a whole stays in the suite.

## 3. Boundaries

- **Do not widen `COVERED_BY_THE_FAST_LANE` to `docs`**, because the root comparison
  would then pass every `docs/` path and switch the guard off for the two executed
  documents. The prefix comparison in D3 is the fix, never a wider root.
- **Do not ignore `docs/**`**, because the suite executes two documents, and a docs-only
  push with a broken command would skip the suite, take a green, merge, and surface as
  a red main under the next author. `ci.yml` records this exact failure. Only
  `docs/adr/**` moves, because only `test_adr_status.py` reads it, and that check moves
  with it.
- **Do not let an ADR-only push end with no status**, because Minos shows a PR with no
  status as still waiting on CI, and the dispatcher only warns. A lane that skips must
  still report a real green from a check that ran.
- **Do not add an owner override for red CI to Minos in this plan**, because the defect
  is that the wrong check ran. An override would also let an owner merge past a red
  that *was* caused by the change. If one is wanted, it belongs in operator/pr-proxy
  with its own plan.
- **Do not fix main's red lane test here.** Plan 0142's lane failing on main is a
  separate defect, with its own fix, and this plan must hold whether or not that one
  lands. A shared PR would tie an ADR-lane change to a lane-landing change that has
  nothing to do with it.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_ci_workflow.py tests/test_adr_status.py` passes with
   `pytest-randomly`.
2. A scratch push touching only one ADR shows `Plans / lint` green and no `CI / tests`
   run. A scratch push touching an ADR and one `bin/` file runs the suite. Show both
   runs' status lists in the PR body.

## 5. Handoff

In `docs/ci.md` and the PR body: the rule "a path leaves the suite only with every
suite check that reads it", how ADRs now satisfy it, and why the rest of `docs/` does
not.

## 6. Resources

The `paths` lease above. No cross-repo calls. Minos is mentioned only as a consumer of
the status, so it needs no evidence.
