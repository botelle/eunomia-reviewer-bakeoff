---
id: 0144-a-red-main-is-seen-and-does-not-spread
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-watch reads main's test state from the latest main commit that ran the tests, pages its changes through angelia (fleet-watch's own pages move to the angelia-first notify), and holds new dispatches while it is red; an orchestrator whose CI fails only on contexts that also fail on red main waits, bounded, and resumes instead of stopping. No event type, lease shape or table changes."
paths:
  - "bin/fleet-watch"
  - "bin/fleet-config"
  - "bin/orchestrator"
  - "launchd/org.eunomia.fleet-watch.plist"
  - "tests/test_main_health.py"
  - "docs/plan-dispatch.md"
  - "plans/0144-a-red-main-is-seen-and-does-not-spread.md"
depends_on:
  - "0139-a-lane-pr-is-reviewed-when-it-opens"
  - "0140-a-merged-implementation-s-lanes-are-still-met"
---

# A red main is seen, and does not spread

## 1. Goal

When `main`'s tests fail, the owner is paged once through angelia, no new
plan is dispatched onto the broken base, and every review loop whose only
red is the inherited one waits and carries on by itself once `main` is green
again, instead of stopping.

## 2. Deliverables

### What is true on `main` today (2026-10-24)

- `ci.yml`'s `tests` job skips a push that only changes `plans/**`
  (`paths-ignore`), so a plan merge carries only `Plans / lint`. On
  2026-10-16, and again on 2026-10-22, `main`'s tests failed while the plan
  merges after them showed `main` green on every check they carried.
- Every pull request branched from a red `main` inherits its failures. Each
  orchestrator runs a CI-fix round, the fix session correctly changes nothing,
  and the loop ends `review-stopped … fix session left the head at <sha> —
  nothing was pushed`: #936, #937 and #947 on 10-16; #976, #1043 and #1048 on
  10-22. Each needed `main` merged in by hand and an owner `respawn`, and #976,
  approved and therefore frozen, needed a manual CI re-run.
- `bin/fleet-watch` `notify()` posts only to `FLEET_NTFY_URL` (ntfy), and the
  installed unit points it at a public ntfy.sh topic, which carries repository
  and plan names off the fleet. `bin/orchestrator` `notify()` tries angelia
  first (`send_angelia`, needing `FLEET_ANGELIA_URL`, `FLEET_ANGELIA_APP` and
  `FLEET_ANGELIA_TOKEN_CMD`), then `FLEET_NTFY_URL`.
- Branch protection is readable only with an admin token, and fleet-watch
  holds none; the broker's verdict carries no context names.

### D1. main's test state, from the contexts that run the tests

A **tests context** is one whose name starts with the fleet-config key
`main_tests_context_prefix`, default `CI / tests`. Each cycle, for each watched
repository, `fleet-watch` reads `main`'s tip sha. If it is the tip it read
last cycle **and** the state recorded for it is settled (`green`, `red` or
`none`), nothing is re-read. A tip recorded `running` or `unknown` is read
again every cycle until it settles: a CI run takes about 15 minutes and a cycle
is 2, so the first read of a new tip is almost always `running`, and a state
that stopped there would never see the red. Otherwise it walks `main`'s first-parent
history from the tip, at most 50 commits, to the newest commit whose combined
status carries at least one tests context, and records:

- `green`: every tests context there is `success`;
- `red`: any is `failure` or `error`;
- `running`: none failed and any is `pending`;
- `none`: no commit in the walk carries a tests context. A repository whose CI
  has no tests context is `none` permanently, which pages nothing and holds
  nothing.
- `unknown`: a read failed.

Plan-only commits carry no tests context and are skipped, never read as
green. The state, its commit, the failing contexts, and **the oldest commit of
the current red run** (the first red tests commit after the last green one)
are written to a state file under the fleet directory, with the time written.

### D2. Paged through angelia, on a change of completed state

The **completed state** is `green` or `red`; `running`, `none` and `unknown`
leave it unchanged. A change of completed state to `red` pages once
(`main is red: <repo> <sha8>: <contexts>`), and the change back to `green`
pages once, so red → running → red pages nothing new. `unknown` for more than
six hours pages once.

All of fleet-watch's pages, these and every existing one (dangling leases,
review path, pins, quota, plan-blocked), go through one `notify` that tries
angelia first and then `FLEET_NTFY_URL`, as `bin/orchestrator`'s does; the
existing ntfy-only `notify()` is replaced, not kept beside it. The unit's plist
carries `FLEET_ANGELIA_URL`, `FLEET_ANGELIA_APP` and `FLEET_ANGELIA_TOKEN_CMD`
(the token is fetched per page by the helper, never in the plist).
`FLEET_NTFY_URL` stays in the shipped plist as the fallback; the owner step
empties it once angelia is shown to deliver.

### D3. No dispatch onto a red main

While a repository's completed state is `red`, `fleet-watch` dispatches no new
plan there and logs `deferred — main red at <sha8>` once per state change.
`running` after `red` keeps the hold, since the base is still red until a run
completes green. `none` and `unknown` do not hold dispatch. Plans already in
flight are not touched by this rule (D4 is theirs).

### D4. A review loop waits out an inherited red, bounded

Before starting a CI-fix round, the orchestrator reads D1's state file for its
repository. The red is **inherited** when all of these hold:

- the file is no older than ten minutes and its state is `red`;
- every failing context of the pull request is one of `main`'s failing
  contexts;
- the pull request's merge base with `main` contains the oldest commit of the
  current red run, so a branch cut before `main` went red is never treated as
  inheriting it.

Otherwise the fix round runs as today, including when the file is missing,
stale, `unknown`, `none` or `running`: the wait fails open to today's
behaviour, never closed.

When the red is inherited, the orchestrator starts no fix round. It logs
`ci-inherited` once and polls the state file at the steward's poll interval,
writing nothing per poll. `ci-inherited` joins `fleet-watch`'s
`STEWARD_WAITING_PHASES`, since nothing is spent while it waits. When the state
turns `green`, it starts the existing fix-round session with the single
instruction to merge `origin/main` into the branch and push, through the
session's existing push path, and continues the loop from waiting for CI. A
merge that conflicts stops the loop with a reason naming the conflict, as
today. If the wait passes the fleet-config key `inherited_red_wait_hours`
(default 12), or the state file goes stale while waiting, the loop stops with
reason `inherited red outlasted the wait` and pages once.

A pull request with any approval is frozen: the orchestrator does not merge
`main` into it, and instead stops with reason `inherited red on a frozen pull
request: re-run its CI` and pages once.

### D5. fleet-config keys

`main_tests_context_prefix` (string, default `CI / tests`) and
`inherited_red_wait_hours` (integer, 1 to 72, default 12) are validated by
`fleet-config set` like the existing keys.

### D6. Tests

`tests/test_main_health.py`, with the forge stubbed:

- plan-only commits on top of a red tests commit read `red`, not `green`;
- a repository with no tests context in 50 commits reads `none`, pages
  nothing and holds nothing;
- an unchanged tip whose state is `green`, `red` or `none` re-reads nothing;
- an unchanged tip recorded `running` (or `unknown`) is re-read next cycle, and
  the same tip turning from `pending` to `failure` reads `red` and pages, with
  no further push to `main`;
- a fix that lands and reads `running` after `red` reads `green` once its run
  passes, which releases the D3 hold and pages once, with no further push;
- red pages once, red → running → red pages nothing, back to green pages once;
- dispatch is deferred on `red` and on `running` after `red`, not on `none` or
  `unknown`;
- an orchestrator whose failing contexts are a subset of red `main`'s, branched
  after the red run began, writes `ci-inherited`, starts no fix round, and
  after `main` turns green runs the merge-main session and continues;
- the same branched before the red run began, one with an extra failing
  context, and one with a stale or missing state file: each runs its fix round
  as today;
- the wait passing `inherited_red_wait_hours` stops and pages once;
- an approved pull request with an inherited red stops with the re-run reason
  and pages once;
- every existing fleet-watch page reaches a stubbed angelia, and falls back to
  ntfy when angelia is not configured;
- the shipped plist names `FLEET_ANGELIA_URL`, `FLEET_ANGELIA_APP` and
  `FLEET_ANGELIA_TOKEN_CMD`.

### D7. Docs

`docs/plan-dispatch.md`: main's test state, the pages, the dispatch hold, the
inherited-red wait and its bounds, and the two keys.

## 3. Boundaries

- **Do not read `main`'s tip status as `main`'s health**, because a plan-only
  merge carries no test result; that is how a red `main` looked green.
- **Do not read branch protection for the context list**, because fleet-watch
  holds no admin token and the broker's verdict carries no contexts; the
  prefix key names the tests contexts instead.
- **Do not make the test job run on every push to `main`** in this plan,
  because CI runs on one serial runner and each run is about 15 minutes.
- **Do not let a review loop fix an inherited failure**, because the fix
  belongs on `main`, and a fix round that edits another plan's code or a lane
  test to get green is the wrong change in the wrong place.
- **Do not wait without a bound or on a stale file**, because a dead
  fleet-watch would then hold every orchestrator silently; fail open instead.
- **Do not push to an approved pull request**, because a push dismisses its
  approvals (ADR-0019 §4, `forgejo-safe-push.sh`).
- **Do not remove `FLEET_NTFY_URL` from the shipped plist here**, because until
  a device is registered with angelia it is the only path that delivers; the
  owner empties it after angelia delivers.
- **Do not put a token in the plist**, since launchd plists are readable on
  the host and committed here.
- **Do not hold in-flight plans with D3**, because D4 is how they wait.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_main_health.py` passes with
   `pytest-randomly`.
2. After deploy, a page is delivered through angelia: `notify`'s record in
   `pages.jsonl` says `angelia`, and the angelia send returned `sent` ≥ 1.
3. A full `pytest` run shows no new failures.

**Owner steps,** in order:

1. Register a device with angelia for the app id the unit names, so a send
   returns `sent` ≥ 1 and not `404 no registered devices`.
2. Reinstall the fleet-watch unit from the merged plist (bootout and
   bootstrap), so the angelia keys reach the running watcher.
3. Once DoD 2 is recorded, empty `FLEET_NTFY_URL` in the installed unit and
   reinstall it, which takes the public ntfy.sh topic out of use.

## 5. Handoff

- The app id chosen, and the first page's delivery result.
- The first time D3 deferred a dispatch and D4 waited out a red `main`.
- Which repositories read `none`, so their CI can gain a tests context.

## 6. Resources

- 2026-10-16: `f43543a`, #922, #936, #937, #947. 2026-10-22: #976, #1043,
  #1048, #1049.
- Reviews 5112 and 5113 on #950 (this revision answers them).
- plan 0114 (CI waits), plan 0104 (steward phases), `bin/orchestrator`
  `notify` and `send_angelia`, the `fleet-push` notes on angelia.
