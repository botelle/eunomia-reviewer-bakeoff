---
id: 0067-a-steward-does-not-hold-a-dispatch-slot
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves, no event type, no lease shape; this changes what the watcher counts against its cap"
paths:
  - "bin/fleet-watch"
  - "tests/test_fleet_watch.py"
  - "docs/plan-dispatch.md"
  - "plans/0067-a-steward-does-not-hold-a-dispatch-slot.md"
depends_on: []
---

# A steward does not hold a dispatch slot

## 1. Goal

An orchestrator that has finished spending — its pull request is approved and it
is polling for a human merge — no longer counts against `FLEET_WATCH_CAP`, so a
merge that waits on a person cannot stop every other plan in the fleet from
dispatching.

## 2. Deliverables

**Measured 2026-09-21 on opshost, `main` @ `7d91402`.** The infra plan 0009
orchestrator wrote `steward-start` at 14:53:07Z after a one-round APPROVE on
infra#149 and `steward-end` at 23:04:53Z when the owner merged. For those eight
hours it was the fleet's only live lease, `CAP` is 1 (`bin/fleet-watch:199`,
the plist sets nothing), and `watch.log` carried
`respawn for 0065-… deferred — at cap 1` on every cycle, and the same line for
0063 before it. Two eunomia plans sat behind one process whose only activity
was a 60-second poll of the forge.

- **D1. The count excludes waiting stewards.** `cycle()` computes
  `live = sum(1 for r in inflight.values() if not lib.is_orphaned(r))`
  (`bin/fleet-watch:2593`) and the respawn path checks `live + spawned >= CAP`
  (`:2349`). Both read a new `lib`-free helper in `bin/fleet-watch`,
  `is_waiting_on_a_human(rec)`, and a lease for which it returns true is not
  counted. The helper reads the orchestrator's own run log —
  `work/logs/<lease-id>.log`, the file `run_log_path()` names and the same
  stream `fleet-collect` ingests into `dispatch_phase` — and returns true only
  when the **last** phase line is one of the steward's own waiting lines —
  today `steward-start`, `steward-foreign`, `steward-unfreeze`,
  `steward-followup`, `steward-instruction`, `steward-refused`
  (`bin/orchestrator:2701-2940`; `steward-end` is the exit line and never
  qualifies). Pin the set in a test rather than a regex on `steward-*`, so a
  future steward line cannot silently qualify.
- **D2. Unknown is live.** A lease with no log, an unreadable log, or a last
  line the helper does not recognise counts as live. The cap is a spend
  throttle; a lease whose state cannot be read must be assumed to be spending.
- **D3. The deferral line says what was excluded.** The `deferred — at cap N`
  warning and the `N dispatched (cap M)` cycle summary carry the excluded count:
  `… deferred — at cap 1 (live 1, waiting-on-human 1 excluded)`. When the excluded
  count is zero the suffix is omitted, so existing log readers and the tests
  that pin those strings see no change.
- **D4. A steward that resumes spending counts again.** After `unfreeze` grants a
  fix round the orchestrator writes `implementer-start` again; from that line
  on, the last-line rule counts the lease. No new state is kept in the watcher.
- **D5. `docs/plan-dispatch.md` §"One watcher, one cap"** states the rule and its
  one consequence: the cap bounds *spending* orchestrators, and the number of
  processes can exceed it by the number of stewards waiting on merges, which is
  bounded by the number of approved-and-unmerged fleet PRs.

## 3. Boundaries

- **Do not read `dispatch_phase` in `fleet.db` for this.** It is the obvious
  source and it is derived: `fleet-collect` writes it from the run log on its own
  launchd cadence, so between ingests the table says what the log said minutes
  ago. A cap decision made on a lagging copy dispatches against a steward that
  already unfroze, or holds a slot for a steward that already ended. The log is
  the primary record and the watcher already holds the lease id that names it.
- **Do not touch `bin/orchestrator` to write a phase into the lease record.**
  That is the cleaner design and it is out of reach: plans 0065 (PR #487) and
  0066 (PR #481) both lease `bin/orchestrator`, and `docs/feature-plans.md`
  makes `paths` the path lease. A plan that needs the orchestrator files a
  follow-up once those merge; this plan is what can be done now, and it is
  enough because the log line is written synchronously by the same process.
- **Do not match `steward-*` with a glob.** The set of steward lines is the
  orchestrator's to grow. A glob would let a future `steward-implementer-start`
  (or any line whose author did not know this rule existed) read as "waiting on
  a human" and un-count a spending session. The test pins the literal set; a
  new steward line is a one-line change here with its test.
- **Do not raise the default cap in this plan.** Raising `CAP` is a spend
  decision the owner makes, and plan 0068 makes it configuration. This plan only
  stops counting what is not spending. Keep `_int_env("FLEET_WATCH_CAP", 1)`
  exactly as it is.
- **Do not treat an orphaned lease as waiting.** `lib.is_orphaned(rec)` already
  removes dead orchestrators from the count and drives the respawn path; a dead
  steward is an orphan first. The helper is consulted only for leases that are
  not orphaned, in that order, so the two rules cannot disagree about one lease.
- **Do not write the run log's path a second time.** `run_log_path()` in the
  orchestrator is the one definition and `bin/fleet-watch` already loads
  the orchestrator module lazily (`:1606-1618`); reuse that load rather than
  restating `work/logs/<id>.log` — a restated path drifts when the real one
  moves (0041's whole subject was where that file lives).

## 4. Definition of done

- A lease whose log ends in `steward-start` is not counted; the same lease
  whose log then gains `implementer-start` is counted; a lease with no log
  file, an empty log, or an unknown last line is counted. Three tests on one
  fixture, asserting the cap check's outcome (a dispatch happens / is
  deferred), not the helper's return value alone.
- With `CAP=1`, one non-orphaned lease in `steward-start` and one `ready` plan
  reachable on `main`, `cycle()` dispatches the plan. The pre-plan behaviour
  (deferred) is asserted to have been the case by the same test against the
  old count, so the test cannot pass vacuously.
- The set of excluded phase names is asserted equal to the literal set the
  orchestrator emits: the test greps `bin/orchestrator` for `steward-` log
  emitters and compares; a new emitter fails the test until it is classified.
- The deferral warning contains `waiting-on-human N excluded` only when N > 0;
  the existing assertions on the deferral string in `tests/test_fleet_watch.py`
  still pass unchanged.
- `python3 -m pytest tests/test_fleet_watch.py -q` passes under
  `pytest-randomly`.

## 5. Handoff

Record which steward line set was pinned and where the emitter grep lives, so
the next steward phase added to the orchestrator knows which test it will fail.
Record the measured overshoot rule (processes may exceed the cap by the number
of waiting stewards) in `docs/plan-dispatch.md` rather than in the code.

## 6. Resources

- lease: branch `feat/0067-…`; paths above
- `bin/fleet-watch:199` (CAP), `:2349` (respawn check), `:2593` (cycle count)
- `bin/orchestrator` `steward-start` / `steward-end` emitters and
  `run_log_path()`
- `~/dev/.fleet/work/logs/branch--feat-0009-proofpage-is-retired-everywhere-i--001.log`
  — the eight-hour steward, as measured
