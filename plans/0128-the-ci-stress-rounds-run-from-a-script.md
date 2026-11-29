---
id: 0128-the-ci-stress-rounds-run-from-a-script
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: a measurement tool and its records; no event, lease or fleet behaviour changes"
paths:
  - "bin/fleet-ci-stress"
  - "tests/test_fleet_ci_stress.py"
  - "docs/declared-behaviour.md"
  - "docs/ci-stress.md"
  - "plans/0128-the-ci-stress-rounds-run-from-a-script.md"
depends_on: []
---

# Plan 0113's stress rounds run from a script that records its own evidence

## 1. Goal

One command runs a round of plan 0113 D3's concurrency measurement outside any
model session and writes that round's record to `docs/ci-evidence/0113/`. The
operator can then finish the measurement that holds plan 0113, and anyone can
re-run it.

## 2. Deliverables

### What is there now (2026-10-11)

Plan 0113 (eunomia CI runs more than one at a time) is `ready` and held on
`external:0113-d3-evidence-recorded`. Its D3 needs 3 isolated and 3 control
rounds of three overlapping CI runs each. The first dispatch ran isolated
rounds 1 and 2, with 36 jobs all green, and was killed at the 90-minute
implementer bound. A round is mostly waiting on CI, so a session spends its
whole bound polling.

The driver that run improvised lived in `/tmp` and is gone, and the round
records were never committed. Rounds 1 and 2 survive only in the forge's task
history (runs 1258, 1260, 1262 and 1264, 1266, 1268, branches
`ci-stress/0113-r{1,2}-{a,b,c}`, tree `12f421bb`). Nothing can finish the
measurement today without redoing that work by hand.

**D1. `bin/fleet-ci-stress round --kind iso|ctl --tree <sha> --n <k>`.** One
round of 0113 D3 steps 2–6, exactly as that plan states them:
1. Refuse unless the queue is empty (step 5). That means no `pending` status
   among the last 10 commits of `main` and of every branch. Re-check
   immediately before the push.
2. Push `<sha>` to `ci-stress/0113-r<k>-{a,b,c}` in one `git push`.
3. Wait until every job of the three runs has finished, with a wall-clock
   bound (default 60 minutes, `--bound`).
4. Read each job from the actions tasks API. Apply step 4's overlap rule: two
   full-suite jobs from **different** branches, with both
   `A.start + 60 s < B.updated_at` and `B.start + 60 s < A.updated_at`.
5. Delete the three branches, in a `finally`, on every exit path, a kill
   signal included.
6. Write `docs/ci-evidence/0113/round-<kind>-<k>.json` and print its path.

The record holds: kind, round number, scratch sha and tree, the **base commit
the scratch tree was built on**, every task's id, run number, workflow, name,
branch, result, `run_started_at` and `updated_at`, the pair that satisfied the
overlap rule (or `null`), and `counts: true|false`.

**D2. `bin/fleet-ci-stress rebuild --round <k> --kind iso|ctl --runs a,b,c`.**
Writes the same record for a round that already ran, from the tasks API alone,
with no push. It refuses if any named run is missing from the API. This is how
rounds 1 and 2 are recorded.

**D3. `bin/fleet-ci-stress gate`.** Reads the records and prints the Gate's
verdict as 0113 states it: 3 counted isolated rounds, all green in every job
with `Plans / lint` included, plus 3 control rounds recorded. It exits 0 only
when the Gate passes. It never edits a plan.

**D4. `docs/ci-stress.md`.** How to run a round, what a record means, and
where the scratch trees come from. The isolated tree is the D2 commit plus the
group and test change. The control tree is the same without D2. It names the
first run's `feat/0113-…` branch at `3d8e319d` as the D2 source.

**D5. `docs/declared-behaviour.md`** gains `bin/fleet-ci-stress`. The suite
fails on an undeclared program.

**D6. `tests/test_fleet_ci_stress.py`**, against the fake forge:
- the overlap rule: a same-run matrix pair never counts; a one-sided pair
  never counts; a cross-branch two-sided pair counts;
- a non-empty queue refuses before any push, and so does a queue that fills
  between the check and the push;
- the branches are deleted when a round succeeds, when a job goes red, when
  the bound expires, and when the process is interrupted;
- `rebuild` refuses a missing run;
- `gate` passes on 3 counted green isolated rounds plus 3 control rounds, and
  fails on a red isolated job, an uncounted round, or a missing control round.

## 3. Boundaries

- **The script runs the rounds, and a person starts it.** No launchd unit and
  no dispatch. *Why it matters:* a round puts three full CI runs on cihost and
  needs an empty queue. When that is acceptable is the operator's call, and an
  unattended trigger would compete with real work.
- **Do not change the group on `main`, or any workflow file.** *Why it
  matters:* that is plan 0113 D4, gated on this measurement. This plan only
  measures.
- **Never leave a `ci-stress/*` branch behind.** *Why it matters:* the first
  run was killed and left three. `fleet-orphans` pages on them, and they hold
  CI lanes. Deletion is on every exit path.
- **Use the tasks API for intervals and commit statuses for the queue.** *Why
  it matters:* 0113 D3 steps 4 and 5 record why. A task row exists only once a
  job starts, and `updated_at` lags.
- **The author token comes from the helper, into a header file created with
  `umask 077`.** It is never put in argv and never left on disk. *Why it
  matters:* the first run left the token in a world-readable `/tmp` file.
- **Do not lease `docs/ci-evidence/0113/**`.** *Why it matters:* plan 0113
  leases it. This plan ships the tool. The operator's records are committed in
  the PR that lifts 0113's hold.

## 4. Definition of done

1. `tests/test_fleet_ci_stress.py` and the full suite pass.
2. **Prove the alarm:** make the overlap rule one-sided and watch the
   one-sided test fail, then restore it. Remove the `finally` and watch a
   deletion test fail, then restore it. Record both in the PR body.
3. `fleet-ci-stress rebuild` for round 1 (runs 1258, 1260, 1262) and round 2
   (1264, 1266, 1268) prints records whose `counts` field is stated. The PR
   body quotes them. The implementer does **not** run `round`.

## 5. Handoff

Owner or operator steps after the merge:
1. Run `rebuild` for rounds 1 and 2.
2. Run `round --kind iso` once more, and `round --kind ctl` three times, each
   on an empty queue.
3. Commit the six records in a PR that also removes
   `external:0113-d3-evidence-recorded` from plan 0113.
4. Delete or rename the old `feat/0113-…` branch first. The orchestrator
   refuses a branch that already exists on origin (eunomia#769).

## 6. Resources

- plan 0113 D3 (the procedure, verbatim) and its Gate;
- `tests/fakes/forge.py`;
- the tasks API (`/api/v1/repos/operator/eunomia/actions/tasks`), the branches
  API and the commit-status API;
- eunomia#769 (the stale-branch and base-commit findings this answers).
