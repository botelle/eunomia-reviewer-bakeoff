---
id: 0194-a-failed-plan-is-named-until-it-is-settled
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-stalled", "tests/test_stalled.py", "docs/stalled.md", "docs/declared-behaviour.md", "plans/0194-a-failed-plan-is-named-until-it-is-settled.md"]
depends_on: []
---

# A failed plan is named until it is settled

## 1. Goal

An approved plan whose last dispatch failed is named to the owner every day
until it is merged, abandoned, respawned or requeued, and a page that did not
reach the owner is retried instead of being counted as sent.

## 2. Deliverables

### What is true on `main` today (measured on opshost, 2026-11-03)

- `bin/fleet-stalled` scans open pull requests only. A plan at `status: ready`
  on `main` whose dispatch failed before opening a pull request is in none of
  its states. On 2026-11-03 seven such plans existed: eunomia 0169 (failed
  10-29), 0179, 0184; hosttools 0014 (its PR #102 closed, plan still
  `ready`), 0018; lynceus 0046; talos 0040. The owner found them by asking.
- A plan whose pull request is open but whose orchestrator stopped (the
  steward exited on `review-stopped`) shows only as `unreviewed` or
  `stale-review`. That holds only while no review exists at the head. Six PRs
  had a standing HIGH at head and no running steward: intakebot#94, intakebot#79,
  evalrig#163, infra#228, pr-proxy#148, scanhost#8. None was named.
- `_page_finding()` appends to `state["pages"]` whether or not
  `orch.notify()` delivered. Dedupe is keyed on (repo, pr, head_sha) with no
  expiry, so an undelivered page is never retried. On 2026-11-03 the state
  file held 13 entries with `delivered: false`, the oldest from 2026-09-28.
- The bin/orchestrator `_stop()` page ("Orchestrator stopped") is sent once.
  Before 2026-11-03 the installed units had no angelia keys (eunomia#1253), so
  all 63 such pages since 10-27 reached ntfy only. That page is not repeated,
  and nothing else names the plan afterwards.

### D1. A failed plan is a `fleet-stalled` state

Add a state, `failed-plan`, found per plan rather than per pull request. It
covers every plan file on the enrolled repository's `main` at `status: ready`
where all of these hold:

- the newest row for (repo, plan id) in the `dispatch` view has
  `terminal = 1` and an outcome other than `merged`. A `closed` outcome is
  included: the plan still reads `ready`, so closing its PR settled nothing
  (hosttools 0014 is this case);
- no lease for that plan is alive (an `active` lease whose orchestrator is
  dead counts as not alive; use fleetlib's existing liveness verdict, the one
  lynceus `api/lynceus/dispatches.py` reads);
- and either no marked pull request is open, or one is open and no
  orchestrator is stewarding it.

The finding carries the repo, the plan id, the failure reason, the phase, the
run log path, the marked PR number if one exists, and how many days ago it
failed.

### D2. Each state names its own next action

`action_for()` gains:

- `failed-plan` with an open marked PR: comment `respawn` on that PR (give the
  PR URL);
- `failed-plan` with no PR: `fleet-requeue <repo> <plan id>`;
- `failed-plan` whose marked PR is closed: decide the plan's status in a
  reviewed PR (`abandoned`, or a re-file). `fleet-requeue` refuses this case
  by design.

### D3. A failed plan is named every day until it is settled

A `failed-plan` finding re-pages at most once per calendar day (UTC), keyed
on (repo, plan id, newest dispatch lease). It does not re-page forever on a
fixed head the way a PR state does. It stops on its own when the plan leaves
the state: merged, `abandoned`, a new dispatch lease, or a live steward.

### D4. An undelivered page is not a sent page

A page entry with `delivered: false`, for any state, does not satisfy dedupe.
The next run retries it. After a successful retry the entry records
`delivered: true` and the time. Entries already in the state file with
`delivered: false` are retried once on the first run after this ships.

### D5. Specs

Update `docs/stalled.md` and the `bin/fleet-stalled` section of
`docs/declared-behaviour.md`: the new state, its daily cadence, the retry
rule, and the next actions. The exit-code contract is unchanged:
`failed-plan` is a finding, so exit 1.

No HTTP route or screen changes in this plan. Lynceus's Plans screen will
read the same facts in its own plan.

## 3. Boundaries

- **Do not dispatch, requeue, respawn or comment.** The fleet's rule is that
  `fleet-stalled` only detects and pages (declared-behaviour), and a human
  `respawn` or `fleet-requeue` is the retry gate. An automatic retry of a
  failed plan would spend money on a cause nobody has read.
- **Do not release or touch leases.** Plan 0179 owns lease settlement under
  ADR-0029. Reading liveness is fine; changing it here would be two writers of
  one record.
- **Do not count a lease as alive because its record says `active`.** The
  0179 deadlock on 2026-11-03 was exactly that: a dead run's `active` lease
  read as a running dispatch for 14 hours. Liveness is the heartbeat verdict,
  never the state field.
- **Do not let a `failed-plan` page repeat more than daily.** Fifty failed
  plans paging every hour is how a channel gets muted. That would put the
  owner back where this started, with nothing reaching him.
- **Do not drop the per-head dedupe for PR states.** It is what keeps an
  unchanged PR quiet. D4 changes only what counts as sent.
- **Read the plan's status from `main` through the broker**, the way the
  watcher does, not from a local checkout. A shared checkout's branch is
  whatever the last session left, so a `ready` read there can be wrong in
  either direction.

## 4. Definition of done

- `tests/test_stalled.py` covers, with a fake forge and a temporary
  `fleet.db`:
  - a failed no-PR plan is named with `fleet-requeue` as its action;
  - a failed plan with an open PR and a dead steward is named with
    `respawn`;
  - a `ready` plan whose marked PR is closed is named with the status
    decision, with fixtures for both `outcome = closed` and
    `outcome = failed` on the newest dispatch;
  - a plan with a live lease, a plan at `done` or `abandoned`, and a plan
    whose newest dispatch merged are not named;
  - a second run on the same UTC day is silent and the next day re-pages;
  - a new dispatch lease stops the page;
  - an undelivered page is retried on the next run, then stays silent once
    delivered.
- Break each check once (drop the liveness test, drop the delivered test) and
  show a test fails. The `prove-the-alarm` rule applies to a detector.
- Run `bin/fleet-stalled --dry-run` on opshost against the live forge. Its
  output names the failed plans that are still unsettled at the time, with
  their actions, and sends nothing.

## 5. Handoff

Record the dry-run output, the number of `failed-plan` findings, and the
oldest. Say which of the 2026-11-03 orphans were already settled by then.

## 6. Resources

- `bin/fleet-stalled`: `run()`, `_page_finding()`, `action_for()`,
  `compose_page()`.
- The `dispatch` view in `fleet.db` (`terminal`, `outcome`, `failure_reason`,
  `failure_log`, `pr`).
- fleetlib liveness verdicts, as read by lynceus `api/lynceus/dispatches.py`
  `_fleetlib_verdicts()`. That is a cross-repo read, so add a call-site
  comment naming the lynceus path and commit.
- `bin/fleet-requeue` for the action text and its refusal cases.
- eunomia#1253 (the angelia install gap) is why the one-shot page was not
  enough.
