---
id: 0171-a-plan-waits-for-an-overlapping-plan-to-merge
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: fleet-watch holds a plan whose paths overlap an in-flight plan's until that plan's pull request merges or closes, reported through the existing plan-blocked event and page with form 'overlap'. No event type, lease shape or table changes."
paths:
  - "bin/fleet-watch"
  - "tests/test_plan_overlap_hold.py"
  - "docs/plan-dependencies.md"
  - "plans/0171-a-plan-waits-for-an-overlapping-plan-to-merge.md"
depends_on: []
---

# A plan waits for an overlapping plan to merge

## 1. Goal

Two plans that change the same file are never in flight at once, so the second
one branches from a `main` that already holds the first, and nothing has to be
re-landed or reviewed twice because of a merge conflict.

## 2. Deliverables

### What is true on `main` today (2026-10-28)

- A plan's `paths:` list becomes its own path lease and its lane's scope, but
  dispatch never compares one plan's paths with another's. `fleet-watch`
  dispatches any `ready` plan whose `depends_on` is met.
- Plan 0160 opened #1137 at 21:47 on 10-27, both leasing `bin/orchestrator`.
  Plan 0156 was dispatched at 04:08 on 10-28 onto the same file, merged first
  (#1165), and #1137, already approved, no longer merged: it was re-landed as
  #1172 and reviewed again by both reviewers.
- `fleet-watch` `_plan_dependency_block` returns the first unmet edge, and
  `_report_blocked` emits `plan-blocked` once per change and pages once per plan.

### D1. In flight, and overlapping

A plan Q in the same repository is **in flight** when either holds:

- a dispatch of Q is not terminal; or
- a pull request carrying `Plan: <Q>` is open (a re-land counts).

Q stops being in flight when its last such pull request is merged or closed and
no dispatch of Q is running.

Plans P and Q **overlap** when some entry of P's `paths:` and some entry of Q's,
other than each plan's own `plans/<id>.md`, can name the same file: they are
equal, one matches the other as a glob (`fnmatch` both ways), or one is a
directory prefix of the other.

### D2. The hold

Before dispatching P, `fleet-watch` checks every in-flight Q in P's repository.
If one overlaps, P is not dispatched this cycle. It is reported through
`_report_blocked` with form `overlap`, the dependency text `overlap:<Q>`, and a
detail naming the first shared path and Q's pull request. The page is the
existing one-per-plan page. The hold clears by itself when Q stops being in
flight.

### D3. Two ready plans that overlap

When two `ready` plans overlap and neither is in flight, the lower plan id
dispatches first and the other is held by D2 from then on. Within one cycle the
lower id is considered first, so both are never dispatched in the same cycle.

### D4. Docs

`docs/plan-dependencies.md`: the overlap hold, what counts as in flight, what
counts as overlap, and that it needs nothing in `depends_on`.

### D5. Tests

`tests/test_plan_overlap_hold.py`, with the forge and the dispatch table stubbed:

- P and Q both listing `bin/orchestrator`, Q's pull request open: P is held,
  `plan-blocked` names Q and the path; Q's pull request merges: P dispatches;
- Q's pull request closed unmerged: P dispatches;
- a glob (`tests/**`) against a file (`tests/test_x.py`), and a directory
  prefix (`docs/` against `docs/a.md`): overlap; disjoint paths: no hold;
- each plan's own plan file alone never overlaps;
- two ready overlapping plans in one cycle: only the lower id dispatches;
- a re-land pull request carrying `Plan: <Q>` keeps Q in flight;
- a plan in another repository never holds P.

## 3. Boundaries

- **Do not hold on anything but `paths:`**, because the declared paths are the
  only reviewed statement of what a plan will touch; inferring from a diff
  would hold or free plans on a guess.
- **Do not hold plans already in flight**, because the overlap is checked
  before dispatch; a plan already running keeps running, as today.
- **Do not add a `depends_on` form for this**, because the hold is automatic and
  temporary; an edge would have to be written and later deleted by hand.
- **Do not change the lease**, because the dispatch and path leases keep their
  meaning; the hold reads in-flight state, it is not a new lock.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_plan_overlap_hold.py` passes with
   `pytest-randomly`.
2. A full `pytest` run shows no new failures.

## 5. Handoff

- The first plan held for an overlap, and how long it waited.
- How often eunomia plans overlap in the first week, as input to splitting
  `bin/orchestrator` (roadmap).

## 6. Resources

- `bin/fleet-watch` `_plan_dependency_block`, `_report_blocked`, `_plans_for`;
  #1137, #1165, #1172 (the case); `docs/plan-dependencies.md`.
