---
id: 0225-ledger-stages-carry-times-and-ci-is-a-stage
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-plan", "tests/test_plan_ledger_stage_times.py", "tests/test_plan_ledger_stages.py", "tests/test_plan_ledger.py", "tests/lane/test_0196_plan_ledger_stages.py", "docs/plan-ledger.md", "docs/declared-behaviour.md", "docs/declared-behaviour/fleet-plan.md", "plans/0225-ledger-stages-carry-times-and-ci-is-a-stage.md"]
depends_on: ["path:tests/test_plan_ledger_filings.py"]
---

# Every ledger stage says how long the plan spent in it, and CI is a stage

## 1. Goal

In `fleet-plan ledger --format json`, each stage's `seconds` is the time the
plan spent in that stage, CI is a stage of its own, the test lane sits where
it runs, and each stage carries its failure count, its pull request and one
sentence about what happened.

## 2. Deliverables

This is step 3 of four. Plan 0224 filled `submitted` and `approved` for
every repository. Plan 0226 adds what a plan is waiting on. Lynceus plan
0054 draws both.

### What is true on `main` today (measured on opshost, 2026-11-15)

- `STAGE_NAMES` is `submitted, approved, implementation, review, test,
  merged`. The test lane starts when the plan is dispatched: eunomia 0220's
  lane began 8 s after the dispatch and ended 22 minutes before the
  implementer's first session did. There is no CI stage, although the
  phase log holds 759 `ci-resolved` entries (617 success, 142 failure) and
  14 `ci-timeout`.
- `review.seconds` is `null` on all 567 plans, 493 of which have review
  attempts: `_review_attempts` never sets it.
- `approved.seconds` and `merged.seconds` are `null` on all 567: both are
  point stages.
- `implementation.completed_at` is the dispatch's last phase, not the end
  of the implementer's work. On all 398 plans where implementation and
  merged are both `completed`, the two times are equal.
- `implementation.attempts` counts dispatches. eunomia 0220 had one
  dispatch and five implementer sessions.
- A CI failure uses a review round: 141 `review-round` entries carry the
  verdict `ci-failure` and have no `review-dispatch` before them.
- What the phase log gives for two finished histories:

  | | eunomia 0220 (PR #1502) | devicerepo 0019 (PR #84, merged) |
  |---|---|---|
  | landing to first dispatch | 197 s | 28,767 s |
  | test lane | 369 s, PR #1501 | none |
  | implementer sessions | 5, 3,298 s | 1, 281 s |
  | CI waits | 5, 3 failed, 9,660 s | 1, 180 s |
  | reviewer rounds, dispatch to verdict | 653 s + 734 s | 238 s |
  | last approval to merge | not merged | 10,393 s |
  | landing to merge | not merged | 39,911 s |

- Coverage over the 524 plans finished by 2026-11-14: 499 have a phase
  log; implementer time can be read for 496, CI time for 412, reviewer
  time for 420, the wait for a merge for 397 and a test lane for 77.
- Only Lynceus reads `stages`. hecate's `lab/report.py`, `lab/build.py`
  and `lab/billing.py` read `id`, `status`, `pr`, `pr_state`, `rounds`,
  `review_rounds[]`, `dispatches[]` and `repaired_by`.
- What Lynceus at `f7a258d` does with a changed `stages` object:
  - `api/lynceus/plans.py` `_stage_list` sends its own six names in its own
    order and appends any other stage after them, so `ci` arrives last;
  - `_annotate` reads the state of every stage it is sent: any `failed`
    marks the plan failed, any `running` marks it running;
  - the app looks stages up by six fixed names (`planStageNames`), so it
    ignores `ci`, and its decoder ignores keys it does not know;
  - its Completed table reads `seconds` of `submitted`, `implementation`,
    `review` and `test`.
- Pull request #1470 (`Tests-for: 0196`, open, not mergeable) adds
  `tests/lane/test_0196_plan_ledger_stages.py`, written by the test lane
  against the six-stage shape.

### D1. The order and the seventh stage

`STAGE_NAMES` becomes `submitted, approved, test, implementation, ci,
review, merged`, and `stages` is keyed in that order. Every key a stage has
today stays, with the same meaning except where D3 says otherwise.

### D2. `ci`

Built from the phase log of the plan's dispatches, oldest first, through
`_combine_stage`:

- each `ci-resolved` entry is a finished attempt: `ok` when its `state` is
  `success`, `seconds` its `waited`, ended at the entry's time and started
  `waited` seconds earlier;
- each `ci-timeout` entry is a failed attempt with its `waited`, reason
  `CI did not finish within its bound`;
- `ci-none` is not an attempt;
- a live attempt, when the newest dispatch's lease is live by the
  heartbeat verdict (`_lease_is_live`) and either
  - its newest CI entry is `ci-waiting`: the wait is running, started at
    that entry, with `budget_seconds` from the newest `ci-bound` entry's
    `bound`; or
  - its newest finished attempt failed: the stage is unresolved and still
    being worked, started at that attempt's end, with `over_budget` `null`.
- `tokens` is the "not recorded" object.
- A plan that has a dispatch with no phase entries at all reads `unknown`,
  reason `no phase log for this plan's dispatches`. A plan with phases and
  no CI entry reads `empty`.

### D3. What `seconds` means, stage by stage

`seconds` is the time spent in the stage. A time that was never logged is
`null`. Nothing is estimated.

- **`submitted`**: as plan 0224 left it, pull request opened to merged.
- **`approved`**: the landing on `main` to the start of the plan's first
  dispatch. `null` when the plan was never dispatched. `started_at`,
  `completed_at` and `state` stay as they are.
- **`test`**: unchanged.
- **`implementation`**: attempts become implementer sessions. In each
  dispatch, every `implementer-start` entry opens a session and the next
  `implementer-exit` closes it, with that entry's `seconds`, `ok` when its
  `rc` is 0 and it did not time out.
  - A session with no exit is live while the lease is live. Otherwise it
    is a failed attempt, reason `the session ended without an exit record`,
    and the stage's `seconds` is `null`.
  - A dispatch whose outcome is `failed` and that never logged `verified`
    fails its last session with the dispatch's `failure_reason`. This is
    how "no verified marked PR" reads as a failed implementation.
  - A dispatch with no `implementer-start` entry is one attempt, derived
    exactly as today.
  - `completed_at` is the newest session's exit. `tokens` is computed per
    dispatch exactly as today.
- **`ci`**: the sum of the finished attempts' `waited`.
- **`review`**: state, reason, attempts and tokens exactly as today.
  `seconds` is the sum, over the plan's dispatches, of each
  `review-dispatch` entry to the next `review-round` entry on the same
  lease. A dispatch still waiting for its verdict adds nothing. `null`
  when no such pair was logged.
- **`merged`**: the newest `review-approved` entry at or before the merge,
  to the merge. `null` when either is missing. `started_at`,
  `completed_at` and `state` stay as they are.

### D4. `failures`, `pr` and `note` on every stage

Every stage object gains three keys, present on every row and in
`_in_review_row`:

| stage | `failures` | `pr` | `note` |
|---|---|---|---|
| submitted | failed filing attempts (forge path only) | the filing pull request | `null` |
| approved | 0 | `null` | `null` |
| test | failed lane runs | the lane's pull request (`lane_run.pr`) | `test lane, PR #N`, or `null` |
| implementation | failed attempts | the marked pull request | `PR #N opened`, or `PR #N opened, then K fix passes`; `null` without one |
| ci | failed attempts | the marked pull request | `failed K times`, or `null` |
| review | reviewer rounds that did not approve | the marked pull request | see below |
| merged | 0 | the marked pull request | `null` |

A reviewer round is a `review-round` entry whose verdict is not
`ci-failure`. The review note lists the rounds that did not approve, in
order, as `round R: B blocking`, joined by `; `, at most the last four,
and ends with `; approved in round R` when the newest reviewer round
approved. With nothing to list it is `null`. A note never holds a clock
time.

### D5. Two row totals

- `total_seconds`: `merged.completed_at` minus `approved.completed_at`,
  `null` when either is missing.
- `tokens_total`: input plus output of the implementation and review
  stages' tokens, leaving out a stage whose `source` is `not recorded`;
  `null` when both are. Cache reads are left out, as Lynceus leaves them
  out.

### D6. Specs

- `docs/plan-ledger.md`: the stage timeline section is rewritten for seven
  stages, D3's meanings, D4's keys and D5's totals, with the eunomia 0220
  values above as its worked example.
- The `bin/fleet-plan` entry of the declared-behaviour document: the stage
  list and the new keys.

No HTTP route or screen changes. Lynceus plan 0054 draws these.

## 3. Boundaries

- **A stage reads `failed` only when nothing live is still working the
  plan**, because Lynceus at its current pin marks a plan failed on any
  failed stage. Without the unresolved rule in D2, every plan would turn
  red for the length of each fix pass after a red build. `review` already
  works this way.
- **Add keys and one stage; rename and remove none**, because Lynceus
  serves this JSON to a shipped app (plan 0196's boundary). The six
  existing names keep their keys.
- **Do not turn `approved` or `merged` into running stages**, because a
  `merged` stage that reads `running` would move approved plans in the
  current app. Their waits go in `seconds` here and in plan 0226's
  `waits_on`.
- **Never estimate a time**, because 25 of 524 finished plans have no
  phase log and the Completed table totals these numbers. `null` is drawn
  as a dash; an estimate is drawn as a fact (plan 0196: absent is not
  zero).
- **Count a `ci-failure` round under `ci`, not under `review`**, because
  no reviewer ran: the round has no `review-dispatch`. Counting it as a
  review failure would blame the reviewers for a red build. `rounds` and
  `review_rounds` at row level stay as they are.
- **Do not derive implementer time from the dispatch's first and last
  phase**, because that span holds CI waits, reviews and the wait for the
  owner's merge. It is why `implementation.completed_at` equals the merge
  time today.
- **Keep the fallback for a dispatch without `implementer-start`
  entries**, because dispatches before 2026-09-09 have no phase log, and
  the existing tests build such dispatches.
- **`over_budget` on `ci` only while a CI wait is running**, because the
  bound is for one wait, and a fix pass that outlasts it is not a slow
  build.
- **The ledger span keeps one read-only connection and no `subprocess`**,
  because `tests/test_plan_ledger.py` pins both. `lane_run.pr` is read by
  widening the existing query.
- **Do not write `waits_on` or decide what a plan is waiting on**, because
  plan 0226 owns that and its kinds need the pull-request index.
- **Notes are plain sentences with no clock time**, because the app shows
  them as written and a time printed here is UTC on a phone that is not.
- **If `tests/lane/test_0196_plan_ledger_stages.py` is on `main` when this
  is built, update its expectations for the new order and keys in this
  pull request. If it is not, leave pull request #1470 alone**, because
  that pull request belongs to the test lane.
- **If plan 0221 has split the declared-behaviour document, edit
  `docs/declared-behaviour/fleet-plan.md`**, because 0221's reader reports
  a gap when both layouts exist. Never create the layout that is not on
  `main`.

## 4. Definition of done

**Tests** (`tests/test_plan_ledger_stage_times.py`, a temporary `fleet.db`
with phase entries) prove:

- the key order of `stages`, and that every stage has `failures`, `pr` and
  `note`;
- a dispatch shaped like eunomia 0220's: five sessions sum to 3,298 with
  `attempts` 5 and the note `PR #1502 opened, then 4 fix passes`; `ci` is
  9,660 with `failures` 3 and `failed 3 times`; `review` is 1,387 with
  `failures` 2 and `round 4: 10 blocking; round 5: 14 blocking`; `test`
  carries `pr` 1501; `approved.seconds` is 197;
- a merged dispatch shaped like devicerepo 0019's: `merged.seconds` 10,393
  and `total_seconds` 39,911;
- rounds 1 and 2 not approving and round 3 approving give
  `round 1: 6 blocking; round 2: 2 blocking; approved in round 3`;
- `ci`: a running wait reads `running` with the bound as its budget; a
  failed build with a live lease reads `running` with `over_budget`
  `null`; the same with a dead lease reads `failed`; a timeout reads
  `failed`; only `ci-none` reads `empty`; a dispatch with no phase entries
  reads `unknown`;
- implementation: a session without an exit and a live lease is
  `running`; without an exit and a dead lease is `failed` with `seconds`
  `null`; "no verified marked PR" is `failed` with that reason; a dispatch
  with no `implementer-start` entry reads as it does today;
- `review.seconds` is `null` with rounds and no `review-dispatch`, and a
  `ci-failure` round adds nothing to it;
- `tokens_total` with both sources, with one, and `null` with neither;
- every stage of a never-dispatched plan has `seconds` `null`, not 0.

Remove, one at a time, the unresolved rule in D2, the `ci-failure`
exclusion and the `null`-not-zero rule, and show a test fails for each.

**Shared suites.** `tests/test_plan_ledger.py`,
`tests/test_plan_ledger_stages.py` (updated for the order and keys only),
`tests/test_plan_ledger_filings.py` and `tests/test_declared_behaviour.py`
pass.

**On opshost, against the live `fleet.db` (read-only) and the Lynceus mirror**,
run this worktree's ledger for `operator/eunomia` and `operator/devicerepo` as
Lynceus does, and check:

- eunomia 0220 and devicerepo 0019 carry the values in the table in section
  2, to the second;
- every row whose stages include a `failed` state has no live lease;
- any stage whose `seconds` is 0 is named in the handoff with the phase
  entry that logged a zero.

Then run Lynceus's own annotation over the output: load
`api/lynceus/plans.py` from the Lynceus pin
(`~/.local/share/pins/lynceus`), pass each row through `_annotate`, and
compare with the same rows from `origin/main`'s ledger. List every plan
whose `bucket` or `health` changed, with the reason, in the handoff. A
plan that turns `failed` only because of a `ci` state is a defect in this
plan.

## 5. Handoff

- The two live rows, and the list of plans whose Lynceus bucket or health
  changed, with why.
- How many plans have each stage's `seconds` today, against the coverage
  figures in section 2.
- For Lynceus plan 0054: `implementation.attempts` now counts sessions,
  and the cell that counts live is plan 0226's `waits_on.stage`.
- Whether `tests/lane/test_0196_plan_ledger_stages.py` was on `main`, and
  what was done with it.

## 6. Resources

- `bin/fleet-plan`: `STAGE_NAMES`, `_plan_stages`, `_combine_stage`,
  `_point_stage`, `_implementation_attempts`, `_review_attempts`,
  `_test_stage`, `_stage_sources_from_con`, `_lease_is_live`,
  `_in_review_row`.
- `bin/orchestrator`: where the phases are logged (`implementer-start`,
  `implementer-exit`, `verified`, `ci-bound`, `ci-waiting`, `ci-resolved`,
  `ci-timeout`, `ci-none`, `review-dispatch`, `review-round`,
  `review-approved`, `review-stopped`, `steward-end`). Read only: plan 0193
  (PR #1480, open) leases that file.
- `docs/fleet-db.md` for `dispatch_phase` and `lane_run`.
- Lynceus `api/lynceus/plans.py` and `ios/Lynceus/Plan.swift` at the
  Lynceus pin. A cross-repo read for the check in section 4: name the
  Lynceus commit in the handoff. No call into Lynceus is added to eunomia.
- Shared with in-flight plans: `docs/declared-behaviour.md` is leased by
  plan 0220 (PR #1502, open), and plan 0221 will split it. Plan 0224
  leases `bin/fleet-plan` and the two ledger test files and is built
  first: the edge on its test file is the order.
