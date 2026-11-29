---
id: 0093-a-cycle-reads-the-forge-once
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "tests/test_fleet_watch_forge_reads.py"
  - "docs/plan-dispatch.md"
  - "plans/0093-a-cycle-reads-the-forge-once.md"
depends_on: []
---

# A watcher cycle reads each repo's pull requests once, and skips the dead leases of finished plans

## 1. Goal

One `fleet-watch` cycle lists each repo's pull requests at most once, whatever
number of plans and orphaned leases it asks about. The orphan sweep makes no
forge read for a lease whose plan is already `done` or `abandoned`. The cycle's
summary line says how long it took.

## 2. Deliverables

Measured on opshost, 2026-09-28:

- **A cycle ran for at least 26 minutes.** `watch.log`'s last write was at
  18:44Z, and it had still not changed at 19:10Z. The cycle interval is 120 s. The process was alive
  and 100% in socket `poll`, and its forge connection's port changed between
  samples, so it was making many sequential requests rather than hanging.
- **One page of the listing takes 12–29 s.**
  `GET /repos/operator/eunomia/pulls?state=all&limit=50` took 29.3 s for page 1
  and 12.5 s for page 8. eunomia is at PR #630, so a full scan is 13 pages,
  about 4 minutes.
- **`marked_pr()` (`bin/fleet-watch` ~line 1119) scans every page on every
  call.** It keeps reading after a closed match, looking for an open one (its
  r12 comment). So for any plan without an open marked PR, one call is a full
  scan.
- **Two callers ask per plan, not per repo:**
  - `orphan_sweep()` (~line 2549, ~line 2602): once per orphaned dispatch
    lease;
  - `cycle()`'s scan (~line 3009): once per `ready` plan that reaches the
    dedupe step.
- **Most orphans were finished work.** There were 23 orphaned dispatch leases,
  10 of them in eunomia, and 12 of the 23 belonged to plans already `done` on
  main. Their orchestrators had exited without releasing. The owner released
  those 12 by hand on 2026-09-28. Each one had cost a full scan per cycle, and
  each had already sent its one "Orchestrator dead" page.
- **Nothing dispatched while the cycle ran.** Two plans released at 18:48Z
  (0085, lynceus 0017) were still undispatched at 19:10Z, and were dispatched
  once the cycle ended. The silence in
  `watch.log` read as a hang until the process was sampled.

**D1. A per-cycle listing memo.**
- `cycle()` starts a memo. For each repo, `marked_pr()` then reads the listing
  once, at the first call in that cycle:
  - the same `list_pulls(state="all", sort="oldest", limit=50)` pages, up to
    `PAGE_CAP`;
  - with every rule it applies today.
- Later calls in the same cycle answer from the memo. That covers the sweep's
  and the scan's calls, for any plan id in that repo.
- The answer for a plan id is exactly today's answer: line-anchored
  `Plan: <id>`, implementer-authored only, an open match preferred over the
  first closed one, `unreadable` on a bad page, and `unreadable` at the page
  bound.
- `cycle()` ends the memo on every exit path, including an exception.
- **A call outside a cycle behaves exactly as today** and reads the forge. That
  covers `bin/mopsus`'s `_marked_pr_check()`, which imports `marked_pr`, and
  tests.

**D2. The orphan sweep skips a finished plan's lease.**
- Before any forge read for an orphaned lease, `orphan_sweep()` looks up that
  plan's `status` on main. It uses the same `plan_files()` read the scan uses,
  memoised per repo per cycle as in D1.
- If the status is `done` or `abandoned`:
  - it makes no forge read, sends no page, and spawns nothing for that lease;
  - it counts the lease;
  - it does not release it (§3).
- If the status can't be read, the lease is swept exactly as today.

**D3. The summary line says what the cycle cost.**
- The line `cycle()`'s callers print (~lines 3218 and 3318) gains:
  - the cycle's duration in seconds;
  - the number of forge list pages read;
  - when D2 skipped any, `, N orphaned lease(s) of finished plans skipped —
    release with fleet-release`.
- The existing text and `cap_note` stay as they are, with the additions
  appended.

**D4. `docs/plan-dispatch.md`.** Add a short paragraph under "Leases, death,
and respawn" covering:
- that a finished plan's orphaned lease is skipped, and why;
- that the dedupe listing is read once per repo per cycle.

## 3. Boundaries

- **Never release a lease automatically.** *Why it matters:* SPEC Principle 4
  forbids acting on staleness for leases, and each exception so far has its
  own ADR (0012, 0016). Skipping a finished plan's lease is a read-side
  choice. Releasing it would be a new exception, so it needs its own ADR.
  D3's line tells the owner to release it by hand.
- **Never answer `None` where today's scan would answer `unreadable`.** *Why it
  matters:* a missed marked PR dispatches a duplicate orchestrator for work
  that already exists. That is the failure `marked_pr()`'s comments were
  written against (r1 M2, r2 M2, r12). The memo stores `unreadable` as an
  answer. It never retries a bad page within the cycle, and never treats a
  truncated listing as complete.
- **The memo lives for one cycle and never across cycles.** *Why it matters:*
  a PR opened between cycles has to be seen by the next one. Caching across
  cycles would need a freshness rule this plan does not decide. At a
  120-second interval, one read per repo per cycle is already a large cut.
- **Keep `sort="oldest"` and the per-page loop.** *Why it matters:* r2 M2
  explains that a listing sorted by update moves PRs across pages mid-scan.
  Reading once per repo cannot relax that.
- **A `done` plan is skipped in the sweep only, not in the scan.** *Why it
  matters:* the scan already ignores anything that is not `ready`. The sweep
  is where finished work was being re-read, and that is the only change D2
  makes.
- **Do not change `bin/mopsus`.** *Why it matters:* it reuses `marked_pr` so
  that the two can never disagree about what counts. D1 keeps the
  outside-a-cycle behaviour identical, so mopsus needs nothing.

## 4. Definition of done

Each case uses a stub forge that counts `list_pulls` calls per repo.

- **One read per repo per cycle.** A cycle with 3 orphaned leases and 4 `ready`
  plans, all in one repo, reads that repo's listing once: one pass over its
  pages. Today's code reads it 7 times.
- **Same answers as today.** For each case below, the memoised and unmemoised
  paths return the same result for every plan id:
  - an open PR ahead of a closed one;
  - a closed PR ahead of an open one;
  - a line-anchor near-miss (`0009-auth` against `0009-auth-v2`);
  - a non-implementer author;
  - a page that returns 500, which must be `unreadable`;
  - `PAGE_CAP` reached, which must be `unreadable`.
- **Finished plans are skipped.** An orphaned lease whose plan is `done`, and
  one whose plan is `abandoned`, cause no forge read and no page. The lease
  state is unchanged. The summary line names both.
- **An unreadable status sweeps as today.** An orphaned lease whose plan
  status can't be read is swept exactly as it is today.
- **Outside a cycle, `marked_pr()` reads the forge on every call.** Two calls
  make two reads.
- **The summary line** carries the duration and the page count.
- `python3 -m pytest tests/` passes.

## 5. Handoff

Record the first live cycle's duration and page count after deploy, against
the 26+ minutes measured on 2026-09-28.

Note for whoever plans next: `PAGE_CAP` is 20 pages of 50, which is 1,000 pull
requests. eunomia is at #630. Past 1,000, `marked_pr()` returns `unreadable`
for every eunomia plan, and nothing in eunomia dispatches. This plan does not
change that. It needs a decision: raise the cap, or query the forge more
narrowly.

## 6. Resources

- The `paths` lease above. `bin/fleet-watch` is also leased by plan 0075
  (`ready`) and plan 0086 (`ready`, its orchestrator orphaned on 2026-09-28).
  The path lease serialises them. Neither changes `marked_pr()` or
  `orphan_sweep()`'s skip logic.
- `bin/fleet-watch`:
  - `marked_pr()` ~line 1119;
  - `orphan_sweep()` ~line 2549;
  - `cycle()` ~line 2817, its dedupe call ~line 3009;
  - the summary prints ~lines 3218 and 3318.
- `bin/mopsus` `_marked_pr_check()` ~line 642: the outside-a-cycle caller.
- SPEC Principle 4; ADR-0012 and ADR-0016, the two recorded exceptions.
