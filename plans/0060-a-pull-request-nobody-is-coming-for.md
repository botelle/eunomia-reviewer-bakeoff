---
id: 0060-a-pull-request-nobody-is-coming-for
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-stalled"
  - "config/stalled.conf"
  - "docs/stalled.md"
  - "tests/test_stalled.py"
  - "launchd/org.eunomia.fleet-stalled.plist"
  - "plans/0060-a-pull-request-nobody-is-coming-for.md"
depends_on:
  - "path:bin/fleetforge.py"
---

# A pull request waiting on nobody is named once a day

## 1. Goal

`fleet-stalled` names every open pull request that cannot make progress without a
person — no review was ever dispatched, or its checks are red against a base that
has since moved — and pages once. It dispatches nothing and rebases nothing.

## 2. Deliverables

### Two real cases, both found by the owner rather than by the fleet

Measured 2026-09-16 on `operator/eunomia`:

| PR | condition |
|---|---|
| **#414** | round-1 review returned `COMMENT`, all four findings were fixed and pushed, and **no second review was ever dispatched**. Sat with one stale `COMMENT` and no approval. |
| **#415** | one line of `docs/diagrams/README.md`, red on `tests (cihost-linux)` and green on `tests (cihost)` — **28 commits behind a `main` that is green on both**. |

Neither is a dispatch failure. The orchestrator's own pull requests are reviewed
automatically (`bin/orchestrator` calls `dispatch-review.py` after waiting on
CI); **a hand-opened pull request gets nothing**, and nothing notices a branch
gone stale. `docs/plans-need-parsing/0026-reviewer-trigger.md` is the shelved
plan that named the first half; this is its live half, rewritten, because 0026's
own first deliverable — proving Forgejo emits a `status` webhook at all — was
never run and is not needed for a sweep.

**D1 — `bin/fleet-stalled`**, a report. For every open pull request in every
repository `config/repos.conf` lists:

| state | test |
|---|---|
| `unreviewed` | CI green at head, and no review at **that head SHA** |
| `stale-review` | the newest review is older than the head — a round whose fixes were never re-reviewed |
| `stale-base` | CI red at head, and the head's merge-base is behind a `main` whose own CI is green |
| `red` | CI red at head against a current base — genuinely failing |

**D2 — it pages once per (repo, PR, head SHA)**, and the page names the command
that would act. A new push is a new head and therefore a new page; a cycle over
the same head is silent.

**D3 — `config/stalled.conf`**: per repo `off | report`, defaulting to `report`,
and `dispatch` **named and refused with "not built yet"**.

**D4 — a scheduled unit**, daily, in the shape `fleet-orphans` already uses.

**D5 — `docs/stalled.md`** and **D6 — `tests/test_stalled.py`**.

## 3. Boundaries

**It dispatches no review, ever, in this plan.** *Why it matters:* a review is
real money against a quota window that was at 95% on 2026-09-14, and the owner
had to ration reviews by hand that day. An unattended sweep that spends is the
worst possible surprise, and `report` first is the shape plan 0046 used for
exactly this reason — the acting modes are named, default off, and are judged
later against a record of what a human actually chose.

**It never rebases, pushes, or closes a branch.** *Why it matters:* another
session may hold a worktree on that branch, and rebasing under a live session is
the collision worktrees exist to prevent (ADR-0005). `stale-base` is a
**report**; the fix is a person running the rebase where they can see what else
is going on.

**`stale-base` must not be inferred from the commit count alone.** *Why it
matters:* a branch can be fifty commits behind and failing on its own merits, and
calling that "stale" sends someone to rebase a genuinely broken change. The test
is red-at-head **and** a green `main` — both, measured, not one plus an
assumption. Where `main`'s own status is unreadable, the state is `red`, which
is the safe direction.

**A review at an older SHA is not a review.** *Why it matters:* #414 had one, and
it read as reviewed to anything counting reviews rather than comparing heads.
This is the same shape as the ignition gate's rule that an approval belongs to
the tree it was given for.

**One page per head, never per cycle.** *Why it matters:* a daily sweep over a
condition that persists is the "48 rows a day" failure `check_pins` already
learned and `mopsus` §3 carries forward. A channel that repeats is a channel that
gets muted, and this one shares a topic with real failures.

**Read the forge through `fleetforge`.** *Why it matters:* plan 0051 made it the
one door, and the reason is live here — a pull listing on this repository took
27.8s at `limit=50` on 2026-09-16, and the 20s timeout that used to be
hardcoded caused silent `dedupe unreadable` refusals for weeks. `forge_timeout()`
now defaults to 60; a second hand-rolled reader would re-open that hole.

**Do not report a pull request the orchestrator is still stewarding.** *Why it
matters:* a marked pull request under an active lease is mid-flight, and its
review is coming. Reporting it teaches the operator to ignore the report.

## 4. Definition of done

- Against fixtures, each of the four states is produced, and `unreviewed` is
  **not** produced for a PR whose only review is at an older SHA — that is
  `stale-review`.
- **#414 and #415 are reproduced**: a PR with a `COMMENT` older than its head
  reports `stale-review`; a PR red at head, behind a green `main`, reports
  `stale-base` and **not** `red`.
- A PR red at head whose base is current reports `red`, even when far behind.
- Where `main`'s status cannot be read, a red PR reports `red` and never
  `stale-base`.
- Two runs over an unchanged head produce **one** page; a new head produces a
  second. Asserted by page count.
- `config/stalled.conf` set to `dispatch` **refuses by name** with "not built
  yet" and does not fall back to `report`.
- A marked PR under an active lease is absent from the report.
- The unit's plist passes `plutil -lint` **and** `plistlib.load`.
- `python3 -m pytest tests/test_stalled.py -q` passes.

## 5. Handoff

Record how many pull requests the first run names, and how many are
`stale-review` rather than `unreviewed`. The two have different fixes — one is a
forgotten command, the other is a forgotten *second* command — and which
dominates decides whether the `dispatch` mode is worth building at all.

Record whether `stale-base` ever fired on a branch that was genuinely broken. The
two-signal test is the guard against that, and it is the claim most likely to be
wrong in a way the fixtures cannot show.

## 6. Resources

- `bin/fleet-orphans` — the report-once-never-act discipline and the unit shape
- `plans/0046-mopsus-escalates-with-a-handle.md` §3 — the mode ladder, and why
  the acting modes are named and unbuilt
- `docs/plans-need-parsing/0026-reviewer-trigger.md` — the shelved plan whose
  live half this is; its webhook-first design is deliberately not carried over
- `bin/fleetforge.py` and `bin/fleet-watch` `forge_timeout()` — the one door,
  and the measured cost of the listing this sweep depends on
