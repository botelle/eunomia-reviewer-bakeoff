---
id: 0114-the-steward-waits-as-long-as-ci-takes
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No event type, ledger shape or schema changes. The run log gains one phase line, `ci-bound`, which fleet-collect already ingests generically."
paths:
  - "bin/orchestrator"
  - "bin/fleetforge.py"
  - "tests/test_orchestrator_ci_bound.py"
  - "tests/test_forge_backends.py"
  - "docs/forge.md"
  - "docs/fleet-db.md"
  - "docs/dispatch-dataflow.md"
  - "plans/0114-the-steward-waits-as-long-as-ci-takes.md"
depends_on: []
---

# The steward waits as long as CI takes

Owner, 2026-09-29, verbatim: *"be more flexible with the timeout, so 30 min for
first run after that 30% over past runtimes is timeout (or 30m whichever
greater)"*.

## 1. Goal

The orchestrator's wait for CI before each review round is bounded by
`max(30 min, 1.3 × p90 of the repo's recent end-to-end CI times)`, where
"end-to-end" includes queue time. The bound is read from the forge through
`bin/fleetforge.py`, written to the run log with its source, and falls back to
30 minutes on any failure, never to unbounded.

**Why now.** `bin/orchestrator` has `CI_WAIT_SECS = 1800`, used by `await_ci`
and quoted in `review_loop`'s stop reason (`CI on <sha> did not resolve within
30 minutes`). On 2026-09-29 eunomia's CI queue was about an hour deep.
`ci-timeout` fired on the #686 run log three times: `2e8911ef` at
15:35:06Z, `6213b918` at 16:47:28Z, and `3dd6be92` at 17:30:48Z. The last one
ended the review with zero rounds. Forgejo's run record for `3dd6be92` reads
created 13:00:13, started 13:51:13, stopped 13:59:35 EDT. That is 51 minutes
in the queue and 8 minutes of running. The run succeeded 29 minutes after the
orchestrator gave up. Recovery needed an owner `respawn` comment, because
mopsus does not resume a CI timeout (ADR-0016, ADR-0018).

## 2. Deliverables

**D1: a forge verb for workflow runs (`bin/fleetforge.py`).**
`Forge.list_action_runs(repo, page=1, limit=50)` →
`GET /repos/{owner}/{repo}/actions/runs?page=&limit=` on the Forgejo backend.
It returns the body unchanged, `{total_count, workflow_runs: [...]}`, as
`search_repos` returns Forgejo's `data` wrapper unchanged. The module does not
normalise shapes. Because the body is a dict, `paged()` cannot iterate it and
the caller pages by hand. The `github` backend returns `None`, so the verb
answers `(0, None)` without a request, following the
`get_branch_protections` precedent. The docstring says why: GitHub's run
object has no `stopped` field, and its `updated_at` is not a completion time,
so translating it would invent a value (plan 0052's boundary). A malformed
repo returns `(0, None)`, as every other verb does.

**D2: the bound (`bin/orchestrator`).** Add a new function,
`ci_wait_bound(repo, forge=None, mod=None, log=None) -> (seconds, source)`:

- Read `list_action_runs` for the repo, newest first. Page until 20 distinct
  **completed commits** are collected, or for at most 4 pages (200 runs).
- A run counts only when `status` is `success` or `failure`, and `created` and
  `stopped` both parse, with `stopped` after `created`. Forgejo writes a
  zero-time `stopped` on an unfinished run.
- Group runs by `commit_sha`. A commit's end-to-end time is
  `max(stopped) − min(created)` over its runs, because `await_ci` waits for
  every status on a sha to settle, not for one workflow.
- `p90` uses nearest rank over the collected commits:
  `sorted[ceil(0.9·n) − 1]`.
- `bound = max(CI_WAIT_SECS, ceil(1.3 × p90))`.
- `source` is `history` when n ≥ 1. It is `default` when the repo has no
  completed commit (the owner's "first run").
- **Any** failure returns `(CI_WAIT_SECS, "fallback")`. That covers a non-200
  on any page, a body without a `workflow_runs` list, `(0, None)` from an
  unsupported backend, and any exception, including a stub forge that lacks
  the verb. A partial read is a failure, not a smaller sample.

`CI_WAIT_SECS = 1800` stays as the floor and the fallback, and keeps its
comment.

**D3: `review_loop` uses it.** In each round, before `await_ci`, call
`ci_wait_bound` and pass the result as `bound=`. The round-failure reason names
the bound actually used, as
`did not resolve within {bound // 60} minutes ({source})`, not the constant.
`await_ci`'s own default for `bound=None` stays `CI_WAIT_SECS`, so a direct
caller and the existing tests behave exactly as before.

**D4: the run log records it.** Each round writes one line before waiting:
`ci-bound sha=<8> bound=<secs> source=history|default|fallback samples=<n>
p90=<secs>`. On `fallback`, write `reason=<short cause>` instead of `p90`: an
HTTP status, `unsupported`, `malformed`, or an exception class name, never a
body. `ci-timeout` also carries `bound=`, so a timeout line alone says what
limit it hit.

**D5: tests (`tests/test_orchestrator_ci_bound.py`, new).** Use stub forges
built from recorded Forgejo 15.0.2 run shapes, with no network. They must
prove:

1. **The #686 replay.** Twenty completed commits whose end-to-end time is
   `3dd6be92`'s real 3,562 s give a bound of 4,631 s, which is above that
   commit's real 59.4 minutes. With 1800 the same history would have timed
   out.
2. **Queue counts.** A run with `created` 50 minutes before `started` is
   measured from `created`. A test that computed `stopped − started` (the
   API's own `duration` field) fails this case.
3. **The floor.** Fast history, such as ten 2-minute commits, gives exactly
   1800.
4. **No history.** An empty `workflow_runs` gives `(1800, "default")`.
5. **Every fallback path** returns `(1800, "fallback")` and never raises: a
   page-2 non-200 after a good page 1, a dict with no `workflow_runs`, the
   `github` backend, and a forge object with no such verb. Include the
   page-2 case, since a sample silently cut short is the failure this
   boundary exists for.
6. **Exclusions.** `cancelled`, `running`, `waiting` and zero-`stopped` runs
   do not count. Two workflows on one sha are one sample, measured
   `min(created)` to `max(stopped)`.
7. **The cap.** A forge serving unlimited pages is read at most 4 times.
8. **p90 is not max.** In 20 samples with one 6-hour hung run, the bound
   follows the 18th value, not the outlier.
9. `review_loop`'s stop reason and the `ci-bound`/`ci-timeout` lines carry
   the computed bound and source.

Add `list_action_runs` to `tests/test_forge_backends.py`'s divergence tests,
next to `get_branch_protections`: the Forgejo request shape, and the
`github` `(0, None)` without a request. Do not put it in `VERB_CALLS`.

**D6: docs.**
- `docs/forge.md` verb table: the new verb, and why GitHub is unsupported.
- `docs/fleet-db.md` §`ci_task_dispatch`: add `ci-bound` to the list of phases
  whose facts carry the 8-character sha.
- `docs/dispatch-dataflow.md` row ⑨: the actions-runs read and the `ci-bound`
  line.

## 3. Boundaries

- **Never unbounded, and no ceiling is invented.** The owner's rule is
  `max(30 min, 1.3 × past)`. Every path out of `ci_wait_bound` returns a
  finite number of at least 1800. There is no "wait until it resolves" mode:
  an unbounded wait turns a hung runner into a steward that never releases
  its lease. Do not add a hard ceiling above the formula either. The owner did
  not ask for one. p90 already stops a single hung run from setting the
  bound, and Forgejo's own job timeout already limits how long any one run
  can take.
- **Queue time counts. Measure from the run's `created`, never from
  `started`, `run_started_at` or `duration`.** The owner's word was
  "runtimes", but the incident was queue time: 51 of `3dd6be92`'s 59 minutes.
  The orchestrator's wait starts at the push, so the history has to be
  measured from the push too.
- **Do not read `/actions/tasks` or `fleet.db`'s `ci_task` for this.**
  Measured 2026-09-29: every `ci_task` row for #686 has
  `created_at == run_started_at`. A Forgejo task is created when a runner
  picks the job up, so the queue wait is invisible there. `3dd6be92`'s tasks
  begin at 13:51:13, 51 minutes after the push. Only the run record's
  `created` (13:00:13) sees it. Replayed at 13:00 on the incident day, a
  bound built from `ci_task` has a p90 of 8.5 minutes. That puts it at the
  30-minute floor, and it times out exactly as the constant did. The plan 0069 rule that the orchestrator never dials Forgejo
  applies to the CI-fix log excerpt, where the collector already holds the
  data. It does not apply here, where no collector holds it.
- **One forge door.** The read goes through `fleetforge.Forge`, which the
  orchestrator already gets from `_forge()`. Do not build a URL, call
  `urllib`, or add a verb through a local subclass. `bin/fleet-ci`'s
  `_CiForge` subclass is that workaround, and its own docstring says the verb
  belongs in `fleetforge.py`. Do not move `list_actions_tasks` into the
  module in this plan either. That is a different consumer, and `bin/fleet-ci`
  is outside this lease.
- **A failed read falls back to 30 minutes, and a partial read is a failed
  read.** Computing p90 over the first page when page 2 failed would give a
  number that looks measured but comes from a truncated sample. That is the
  same rule `docs/plan-dispatch.md` sets for a truncated dedupe scan. The owner
  named 30 minutes as the floor, so falling back to it can only undershoot,
  which is the status quo, never overshoot.
- **Per repo, all branches, no age window.** Every completed commit is
  evidence, because every push on the repo competes for the same runner queue. An old
  sample in a quiet repo only makes the bound longer, and a longer bound costs
  nothing unless CI is actually hung. Too short a bound is what cost a
  zero-round review and an owner respawn. Do not add an age filter or a
  branch filter. They trade the cheap failure for the expensive one.
- **Do not change mopsus, its classes, or its resume rules.** A CI timeout is
  still not resumed (ADR-0016, ADR-0018). Leave it that way, because changing
  it is an ADR-level decision. This plan makes timeouts rare, not recoverable. Keep the stop
  reason free of the phrase `timed out after N min`: mopsus's `timeout` class
  matches `timed out after \d+ min` (`bin/mopsus` `CLASSES`). A CI wait
  reworded to match it would be shortlisted as a session timeout with
  `retry-longer-bound`, which is the wrong class.
- **Do not change `await_ci`'s poll logic, its settle rule, or its `waited`
  accounting.** `waited` counts poll sleeps, not wall time, so the real wait
  is slightly longer than the bound. That errs in the safe direction, and
  the settle and empty-status rules each carry a review finding (2441, and
  the 2026-09-10 late-red). The change is which number is passed as `bound`,
  and nothing else.
- **Compute the bound per round, not once per run.** A queue fills and
  drains within an hour: on 2026-09-29 the replayed bound was 50 minutes at
  11:04, 83 minutes at 13:00, and 36 minutes at 21:55. A bound cached at the
  start of a multi-round review is stale by round two. One to four page
  reads per round costs little next to a review.
- **Do not touch `.forgejo/workflows/`.** Sibling plan 0113 de-serialises CI
  there. Leave the two separate: this plan adapts to whatever the queue
  does, and 0113 changes what the queue does.

## 4. Definition of done

- `python3 -m pytest tests/test_orchestrator_ci_bound.py tests/test_forge_backends.py tests/test_orchestrator_review.py tests/test_orchestrator_ci.py tests/test_forge_call_sites.py -q`
  passes. `test_orchestrator_review.py`'s `await_ci` and `review_loop` tests
  pass **unmodified**. That proves the `bound=None` default and the
  stub-forge fallback both hold.
- Prove the #686 replay test is live: temporarily change D2 to measure from
  `started`. Test 1 or test 2 must fail. Revert, and say so in the handoff.
- A live read-only smoke against `operator/eunomia` through `fleetforge`
  prints a `(seconds, "history")` pair with seconds ≥ 1800 and samples = 20.
  Record the number in the handoff. It takes no token beyond the one
  `_forge()` already resolves.
- `grep -n 'CI_WAIT_SECS // 60' bin/orchestrator` returns nothing. The stop
  reason quotes the computed bound.
- `python3 bin/fleet-plan lint plans/0114-the-steward-waits-as-long-as-ci-takes.md`
  is clean with `status: done`.

## 5. Handoff

Record:

- The live smoke's bound, samples and p90 for eunomia.
- Whether the "measure from `started`" mutation was caught, and by which test.
- **What this does not fix.** A history bound lags a queue that is still
  growing. Replayed on 2026-09-29, the 11:04 wait (`2e8911ef`) would have
  had a 50-minute bound against a real wait of about 63 minutes, and would
  still have timed out. The 13:00 wait (`3dd6be92`, the zero-round #686
  review) would have had 83 minutes against 59, and would have passed. The
  first commits caught in a new wave can still time out. If that proves
  frequent, the next step is a separate decision: for example, ending the
  wait only once the sha's runs have started. It is not a tuning of the
  1.3 factor.

## 6. Resources

- Branch lease: `feat/0114-the-steward-waits-as-long-as-ci-takes`.
- Paths: as in front matter.
- **Overlap with other ready plans, checked 2026-09-29 across main and every
  open plan branch:**
  - `bin/orchestrator` is also leased by 0072, 0073, 0101 and 0104. They form
    a `depends_on` chain behind 0072, which is blocked on
    `path:launchd/org.eunomia.fleet-snapshot.plist` (unmet; the watcher's
    blocked-state file names it). No `depends_on` is added here: waiting on
    that chain would park an incident fix behind an indefinite block. The
    regions do not intersect. This plan edits `await_ci`'s caller in
    `review_loop`, one stop-reason string, and adds one function. Those plans
    edit routing, sandboxing and lane dispatch. `fleet-claim` leases branches,
    not paths, so nothing refuses a concurrent run. The cost of a collision is
    a rebase by whichever PR lands second.
  - `bin/fleetforge.py` is also leased by 0106 (blocked on 0075), 0107
    (behind 0106), and 0111 (open plan PR #715, behind 0106, 0107 and 0110).
    This plan's change is additive: one verb on each backend class and one on
    `Forge`. 0111 type-checks the module and will cover the new verb if this
    lands first. No `depends_on`.
- **Sibling plan 0113** (CI de-serialisation) is being filed in parallel and
  touches only `.forgejo/workflows/`, so it is disjoint from this lease. The
  two plans are independent and either can land first. Once 0113 shortens
  the queue, this plan's bound follows the history back down toward the
  30-minute floor. There is no constant to retune.
