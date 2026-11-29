---
id: 0091-a-respawn-of-a-plan-with-a-pr-resumes-it
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "tests/test_fleet_orphans.py"
  - "plans/0091-a-respawn-of-a-plan-with-a-pr-resumes-it.md"
depends_on: []
---

# A `respawn` of a plan whose pull request exists resumes it instead of rebuilding it

## 1. Goal

When `orphan_sweep` dispatches a successor for a dead orchestrator whose marked
pull request is open, it starts `orchestrator --resume`. The successor then adopts
the existing branch and re-enters the review loop. Today it tries to create the
branch again and stops.

## 2. Deliverables

Measured on `main` 2026-09-27:
- `spawn()` (`bin/fleet-watch:1941`) builds `argv = [orch, repo, plan_path,
  lease_id]` (`:2003`) with no flag, and `orphan_sweep` calls it (`:2630`).
- `bin/orchestrator` accepts `--resume` (`:3525`) and adopts `origin/<branch>`.
- A successor started without it reaches `create_branch`, finds the branch on
  origin, and raises `branch … already exists ON ORIGIN — refusing to reset it … resume the run instead` (`bin/orchestrator:1249`).

So the owner's documented `respawn` on a plan whose PR exists cannot work. Nothing
automates it either, because of that same stop. This is D1 of the parked
`docs/plans-need-parsing/0035-a-stranded-pr-is-visible.md`, filed alone. That
note's D2 and D3 (surfacing a released lease) stay parked.

- **D1. `spawn()` has a resume mode.** A keyword argument, `resume=False`. When
  it is true, `--resume` goes before the repo in the orchestrator's argv, and
  nothing else about the spawn changes: the lease, the cap, the spawn mode and
  the event.
- **D2. `orphan_sweep` chooses the mode from the PR it read.** It passes
  `resume=True` exactly when the marked PR it has just read in that cycle is
  open and its head branch exists on origin. Otherwise it passes `resume=False`.
- **D3. The primary dispatch loop never resumes.** A first dispatch has no
  branch to adopt, and `marked_pr`'s dedupe already refuses a plan with a marked
  PR.

## 3. Boundaries

- **Don't decide the mode from anything but the PR read this cycle.** `--resume`
  checks out `origin/<branch>`, and on a branch that never reached origin there
  is nothing to adopt, so the run fails at the worktree. That is the same
  stranding as the bug being fixed, in a place with no PR to page about. The
  parked 0035 names this as its third boundary, for this reason.
- **Don't change who may respawn, or when.** `respawn` is still the owner's
  comment, bound to `FLEET_OPERATOR_UID`, newer than the dispatch it replaces, and
  consumed by one successful dispatch. This plan changes what that dispatch
  does, not what authorises it. ADR-0016's automated trigger is plan 0090's.
- **Don't widen `marked_pr`'s contract.** Dedupe gates spend, and a change that
  makes a historical marked PR invisible re-dispatches finished work. Its
  `sort=oldest` behaviour and its `"unreadable"` sentinel were each a review
  finding. Read what it returns; do not change what it means.
- **An unreadable forge never selects resume.** If the PR or branch read fails,
  the sweep skips the plan for that cycle, as it does today. A guessed mode is
  worse than a skipped cycle, because either wrong guess strands the plan.
- **Don't touch `docs/plan-dispatch.md` here.** It is the flow spec the test
  lane writes from, and ADR-0014 §1 puts a flow-spec change in its own `docs`
  pull request. Its respawn section is already named as that follow-up by
  ADR-0016's `Spec-impact` line.

## 4. Definition of done

1. `spawn(…, resume=True)` produces an argv whose second element is `--resume`,
   and `spawn(…)` produces today's argv exactly.
2. `orphan_sweep` is given a fresh owner `respawn`, a dead lease, and a marked
   PR stubbed open with its branch on origin. It calls `spawn` with
   `resume=True`.
3. The same case with the branch absent from origin calls `spawn` with
   `resume=False`. With the forge read failing, it calls `spawn` not at all.
4. The primary dispatch path never passes `resume=True`.
5. The full suite passes.

## 5. Handoff

Record the first real resume: the plan, the PR, and whether the successor reached
the review loop. Record that 0035's D2 and D3 remain parked.

**Implementation note.** The origin-branch check reads `get_contents(repo,
path, ref=branch)` — the plan file itself, at the candidate branch — rather
than the more obvious `fleetforge.Forge.get_branch(repo, branch)`. Both are
equally valid reads of "does this ref exist on origin" (a nonexistent ref 404s
either way); `get_contents` was chosen because `tests/test_fleet_watch.py`'s
shared `_ForgeDouble` — out of this plan's `paths` lease — implements
`get_contents` but not `get_branch`, and that file's own 7 respawn tests
exercise `orphan_sweep` through `cycle()`. Calling an unmodeled verb there
raised `AttributeError` rather than a routed 404, failing DoD 5 for a reason
that had nothing to do with this plan's own logic. If plan 0090 (or a later
one) gets a lease on `tests/test_fleet_watch.py`, swapping this read for
`get_branch` — the more direct verb — is a clean, low-risk follow-up, not a
correctness fix.

## 6. Resources

The `paths` lease above. `bin/fleet-watch` is also leased by several `draft`
plans and by plan 0090, which depends on this one.
