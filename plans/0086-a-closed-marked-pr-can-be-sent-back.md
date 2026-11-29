---
id: 0086-a-closed-marked-pr-can-be-sent-back
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none. No SPEC section pins dedupe, no event type is added, no lease shape changes. It adds one owner gesture to the watcher, beside `respawn`, and documents it."
paths:
  - "bin/fleet-watch"
  - "tests/test_fleet_watch.py"
  - "docs/redispatch.md"
  - "docs/plan-dispatch.md"
  - "plans/0086-a-closed-marked-pr-can-be-sent-back.md"
depends_on: []
---

# A plan whose marked PR is closed can be sent back for another dispatch

## 1. Goal

The owner can hand a `ready` plan back to the watcher when its marked PR is
already closed or merged. The gesture is one comment, `redispatch`, which Minos
can post today. The watcher then dispatches the plan again and retires the dead
lease, under the same gates as `respawn`.

## 2. Deliverables

### D0. The gap, measured 2026-09-25. Re-measure before relying on it.

Recovery from a failed dispatch has exactly two routes today:

| state | route |
|---|---|
| orphaned lease, **open** marked PR | owner posts `respawn` on it (`orphan_sweep`) |
| failed before any work, **no** marked PR | mopsus may release it (ADR-0012) |
| **closed or merged** marked PR, plan still `ready` | **none.** Dedupe reads "a marked PR in ANY state" as done (`cycle()`, `marked_pr`), and `orphan_sweep` pages `no open marked PR` once, then stops |

The third row is not hypothetical. `operator/infra` 0014 was dispatched at
2026-09-24T03:50Z, and the session opened infra#174 marked `Plan: 0014-…`,
title "(plan 0014, partial)". It left the status at `ready` on purpose, because
the rest needed owner `sudo`. #174 merged. The dispatch recorded
`no verified marked PR: #174: … still says status: ready (session exit 0)`, and
its lease sits `active` with an `.orphaned` marker. Nothing can dispatch that
plan again, and nothing releases the lease. The documented human routes are
"re-file under a new id" (`docs/plan-dispatch.md` §Dedupe) or `fleet-release
--force` in a terminal on opshost. Neither can be done from the phone where the
failure page lands.

### D1. The `redispatch` instruction

This is a top-level comment on the plan's **newest** marked PR, in any state
other than open. Its whole line reads `redispatch` (optionally in backticks),
matched the way `_RESPAWN_RE` matches, so `please redispatch` refuses. It must
be authored by the numeric uid in `FLEET_OPERATOR_UID`. With that unset, the
gesture is disabled, and the page says so rather than instructing it.

**"Newest" has one definition, used everywhere.** It is the non-open marked PR
with the highest `number`, which is creation order, the same order dedupe
already scans in. It does not mean latest `closed_at`. The page (D2.3) and the
comment check read this same PR, through one helper, so they can never name
different PRs.

**It is time-bound, and any dispatch attempt consumes it.** The comment counts
only if its `created_at` is later than both of these:

- that PR's close time: `merged_at` for a merged PR, `closed_at` otherwise, and
  either one if the other is null;
- the `created` of **every** lease this plan has ever had, in any state,
  including one that `spawn` assigned and released because the start failed.

So one comment buys at most one attempt **that got a lease**. If `fleet-claim
--assign` itself fails, no lease exists and the comment is not consumed. That
case is already covered by `spawn`'s existing one-shot `fail-assign` page, and
the next cycle tries again exactly as a first dispatch does today. The
`fail-redispatch` page below is only for a start that failed after a lease was
assigned. That is deliberate: it is the rule
that makes an automatic loop impossible. Two narrower rules were considered
and rejected:

- *Count only leases that reached `active`.* A successor whose orchestrator
  launched but died before activating would then never consume the comment. The
  sweep would find it orphaned after the activate timeout and spawn again, every
  timeout, forever: an unbounded retry-and-page loop `respawn` does not have
  (review of #578, HIGH).
- *Count every lease, but tell the owner the comment still works after a failed
  start.* That is the wording defect #573's review found.

**Missing or unparsable timestamps fail closed.** No parsable close time on the
PR (neither `merged_at` nor `closed_at`), or no parsable `created_at` on the
comment, means no redispatch this cycle and a warn naming which field it was.
This matches `orphan_sweep`'s refusal on an unparsable lease `created`: without
a bound, "no bound" would silently mean "standing grant".

**A failed start pages once, and says the comment is used up.** It uses
`_notify_once` under its own `fail-redispatch` marker key, with text along the
lines of: `could not start a successor; the redispatch was used; fix the cause
and post redispatch again`. The human is the one who retries, which is what
the r9 M2 fix established for `respawn`. The page clears on a successful
dispatch.

### D2. Where the watcher honours it

1. **The dispatch loop (`cycle()`).** A `ready` plan whose dedupe finds only
   non-open marked PRs is still done, *unless* a fresh `redispatch` sits on the
   newest of them. Then it proceeds to `spawn` under every gate the loop already
   applies: cap, dependency block, protection verdict, lane collision.
2. **`orphan_sweep`.** An orphaned lease whose plan's newest marked PR is closed
   or merged, with a fresh `redispatch` on it, gets a successor. The ordering
   and gates are the ones the `respawn` branch uses: successor assigned first,
   then `_retire` of the dead lease; status re-read from main and required to be
   `ready`; dependencies re-checked; protection verdict re-read; cap respected;
   and the same one-shot handling of a failing spawn (r9 M2).
3. **The page changes.** `no open marked PR` becomes an actionable line
   whenever a closed marked PR exists: `PR #N is closed — post `redispatch` as
   a top-level comment to dispatch again, or change the plan's status`. With no
   marked PR at all, the page is unchanged. The actionable page uses **its own
   marker key** (`redispatch-hint`, per lease). The existing lease-id marker has
   already been used by the old text for every lease orphaned before this
   ships, including infra 0014's. Reusing it would mean those leases never get
   the new page. The new marker is cleared wherever the lease-id marker is
   cleared today (`_retire` success, recovery in `orphan_sweep`), and it is
   swept by `_sweep_markers` like the other per-lease markers. The gesture itself works without the page: the watcher reads
   comments whether or not it paged.

`marked_pr` currently returns the **oldest** match when none is open. The
comment belongs on the **newest**, because that is the one the owner is looking
at. Add what is needed to find it without changing what dedupe returns to its
existing callers.

### D2b. A redispatch gets a fresh branch

`spawn` names the branch `feat/<slug>` and the orchestrator's `create_branch`
**refuses** when that name already exists on origin (`bin/orchestrator`,
"already exists ON ORIGIN — refusing to reset it"). After a merged or closed
PR, that branch usually still exists, so a redispatch onto the same name stops
at branch creation, every time.

So a redispatch's lease names `feat/<slug>-r<N>`: the first `N` from 2 upward
with no ref on origin and no `assigned`/`active` lease naming it. This needs no
orchestrator change, because `lease_branch()` learns the name from the lease and
never recomputes it. The dispatch loop's ordinary first dispatch keeps
`feat/<slug>` exactly. Only the redispatch path takes a suffix, and the lane
collision check in `spawn` runs on the name actually used.

If origin cannot be read to pick `N`, there is no redispatch this cycle, and a
warn is written, not a guess.

### D3. The record

The successor dispatch is already recorded by the lease events the spawn path
emits. The watcher's log line for a redispatch names the repo, plan, PR number
and comment id. The `.watch-notified` marker for the dead lease is cleared when
it is retired, as the respawn path does. Add no new event type (see §3).

### D4. `docs/redispatch.md`

This page covers when to use `redispatch` versus `respawn` versus editing the
plan's status, with the time-bound rule and the infra 0014 example.

### D4b. `docs/plan-dispatch.md`, two places only

- the failure table's row `a marked PR exists in ANY state | plan is done — a
  closed PR does not re-arm it` gains "unless the owner posts `redispatch`";
- `## Dedupe, and why the marker is reserved`: the sentence naming the human
  routes (`status: abandoned`, or re-file under a new id) gains `redispatch` as
  the third route, linking `docs/redispatch.md`.

Nothing else in the file changes.

### D5. Tests in `tests/test_fleet_watch.py`

Each of these must be shown **failing** against the current `fleet-watch`
before the change, then passing:

- A merged marked PR plus a fresh owner `redispatch` leads to exactly one spawn;
  the next cycle does not spawn again.
- The same fixture where the comment predates the newest lease: no spawn.
- The comment authored by another uid, by implbot, or phrased
  `please redispatch`: no spawn.
- The comment on an **older** marked PR while a newer closed one exists: no
  spawn.
- An **open** marked PR with `redispatch`: no spawn (that is `respawn`'s case).
- A plan at `status: abandoned` or `done` on main with a fresh `redispatch`: no
  spawn.
- An orphaned lease plus a merged PR plus `redispatch`: the successor is assigned
  **before** the dead lease is released, asserted on call order.
- The spawn fails: one page, which says the comment is used up, and **no
  further spawn** on later cycles until a newer `redispatch` is posted. A second
  comment then spawns once.
- A successor that launches but never activates (its lease goes orphaned on the
  activate timeout): the sweep does **not** spawn again from the same comment.
  This is the loop test.
- A merged PR whose `closed_at` is null but `merged_at` is set: the bound uses
  `merged_at`, and a fresh comment spawns.
- `feat/<slug>` exists on origin, and so does `feat/<slug>-r2`: the successor's
  lease names `feat/<slug>-r3`.
- A closed marked PR with no `closed_at`, or a comment with an unparsable
  `created_at`: no spawn, and a warn naming the field.
- Two closed marked PRs, with the comment on the one with the higher `number`:
  the page names that PR, and the check reads that PR.
- Unreadable comments or dedupe: no spawn, and no page consumed on a guess.

## 3. Boundaries

**The authorisation lives in the forge, on the owner's numeric uid, and nowhere
else.** *Why:* `respawn` is authorised this way, deliberately. A second
authorisation store (a file, a lynceus flag, a mopsus state key) would be a
second place to forge the one decision that spends money. Lynceus plan 0011 will
post this comment as the owner rather than write any lease or state of its own.
It must not become a lease-tree writer.

**Never automatic.** *Why:* dedupe treats a closed PR as done because "rejection
is a human decision" (`docs/plan-dispatch.md` §Dedupe), and that stays true. The
change is that the human decision can now be *yes, again* as well as *abandon*
or *re-file*. Nothing in this plan infers a redispatch from a failure class, an
exit code or a partial-looking title. That is ADR-0012's domain, and ADR-0012
excludes anything that produced work, which every case here did.

**In `docs/plan-dispatch.md`, touch only the two places D4b names.** *Why:*
plan 0075 (`ready`, blocked on 0071, never dispatched) also lists this file,
and it edits only `### Workspaces`. Keeping to the Dedupe section and the
failure-table row means the two plans cannot collide on the same lines even if
both run at once. Leaving the file alone is not the safe choice: its dedupe row
would then contradict the new page, and that row is what an operator reads.

**No new event type.** *Why:* the event vocabulary is listed in `bin/fleet-emit`
and `bin/fleet-events`, outside this lease, and a successor dispatch is already
fully recorded by the lease events it emits. If a redispatch turns out to need
its own event, that is a separate plan with those files in its lease.

**Do not release a lease that is not orphaned.** *Why:* a live lease means a
session is working. `redispatch` has no effect while a
dispatch is live: neither path reads comments for a live lease, and this plan
adds no such read. Once that lease orphans, its comment is judged by D1's time
bound like any other. Takeover of live
work is not permitted under any record.

**Do not make `redispatch` act on an open PR.** *Why:* an open marked PR is
`respawn`'s case, which continues on that branch. Two gestures with overlapping
meaning on one PR would let a stale comment of one kind fire the other.

**Do not change what dedupe returns to its existing callers.** *Why:* the r12
fix made `marked_pr` prefer an open PR, and orphan_sweep's paging depends on it.
Finding the newest closed PR is an addition beside that, not a change to it.

## 4. Definition of done

- The **positive** D5 tests (a spawn happens, the successor gets
  `feat/<slug>-r2`, `merged_at` is used, the page names the right PR) were run
  against unchanged `bin/fleet-watch` first and failed. Paste that run's summary
  line, then the passing one.
- The **negative** tests (no spawn) already pass against today's code, which
  never redispatches, so a pre-change failure proves nothing. Instead, each is
  shown failing once against the new code with its own guard removed (the uid
  check, the time bound, the newest-PR rule, the status gate, the open-PR
  exclusion), then passing with the guard restored. Paste one line per guard.
- `python3 -m pytest tests/ -q` passes in full, not only the new tests.
- A `--dry-run` cycle on opshost, with a real closed marked PR and no comment,
  prints no spawn for that plan. That shows the default is unchanged against the
  live forge, not only a fixture.
- `docs/redispatch.md` exists and names the time-bound rule and the three gates
  shared with `respawn`. `git diff origin/main -- docs/plan-dispatch.md`
  touches only the two places D4b names.
- `fleet-plan lint` passes on this plan.

## 5. Handoff

- Which marked-PR lookup was added for "newest", and why it cannot change what
  `marked_pr` returns to `cycle()` and `orphan_sweep` today.
- The first real use: which plan, which PR, and whether the successor's work was
  what the owner wanted. It is the first evidence on whether partials should
  re-dispatch or be re-filed.
- For `operator/lynceus` plan 0011: the exact comment text and uid rule, so its
  failure screen can offer **Send back** for a closed-PR failure (the case 0011
  §3 currently says it cannot serve) by posting this comment.

## 6. Resources

- `bin/fleet-watch`: `marked_pr`, `cycle()`'s dedupe, `orphan_sweep`'s respawn
  branch, `_RESPAWN_RE`, `_retire`, `_notify_once`
- `docs/plan-dispatch.md` §Dedupe, and the failure table's "marked PR exists in
  ANY state" row (both edited by D4b)
- `docs/adr/0012-a-transient-failure-may-release-its-own-lease.md`, the automatic
  neighbour this plan deliberately is not
- `operator/lynceus` `plans/0011-a-page-you-can-act-on.md`, the phone surface
- `operator/infra` #174 and plan 0014, the case in D0
