---
id: 0076-the-ledger-carries-what-a-run-and-its-reviews-cost
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves, no event type, no lease shape; fleet.db gains two views and no column, so no schema version moves; the views are classified DERIVED under plan 0063's rule, which this plan completes"
paths:
  - "bin/fleet-collect"
  - "bin/fleet-reviews"
  - "bin/fleet-plan"
  - "bin/fleet-db-snapshot"
  - "docs/plan-ledger.md"
  - "docs/fleet-db.md"
  - "tests/test_plan_ledger.py"
  - "tests/test_fleet_reviews.py"
  - "tests/test_fleet_collect.py"
  - "tests/test_config_durability.py"
  - "plans/0063-the-configuration-has-a-second-copy.md"
  - "plans/0076-the-ledger-carries-what-a-run-and-its-reviews-cost.md"
depends_on: []
---

# The ledger carries what a run and its reviews cost

## 1. Goal

`fleet-plan ledger <id>` shows, beside each dispatch and each review round,
the tokens it processed and produced and the minutes it took — read from
`fleet.db` by a join that is deterministic, never a guess from a time window
— so "what did that cost" is a query and "a plan this big costs this much"
becomes a number the next plan can be sized against.

## 2. Deliverables

**Measured 2026-09-23.** The `review` table's `session_uuid` is NULL on all
153 rows since 2026-09-21 ("filled going forward; NULL for backfill", and
nothing fills it): `dispatch-review.py` runs `claude -p --output-format text`
and never learns its own session id. The reviewer sessions *are* ingested —
159 rows in `session` whose `project` slug contains `dispatch-review`,
averaging 0.65M tokens processed, 21k produced, 5 minutes — but nothing links
a row to a review. Implementer runs are ingested too, under the worktree's
slug: plan 0068's run is the `session` row with 204 turns and 46.7M
processed, and its run log names `cwd=/Users/operator/dev/.fleet/work/…/<lease>`
on the `implementer-start` line, which is that slug. So every join this plan
needs exists in the data; none is made. Answering the owner's question
tonight took a transcript walk.

- **D1. A dispatch knows its implementer sessions — in a view, not a
  column.** A stored column would fill only for logs ingested after the
  change (`fleet-collect` skips a log whose size and mtime it has seen), so
  nothing on disk today would ever link, and adding the column bumps the
  schema version, which rebuilds tables past the transcript floor. So the
  link is a **view, `dispatch_session`**, computed at query time from rows
  that already exist: for each `implementer-start` / `implementer-exit` pair
  in `dispatch_phase` (the initial run and each `-r<n>` fix round is a
  pair), it derives the project slug from the pair's `cwd=` detail the way
  the CLI does — **every character outside `[A-Za-z0-9]` becomes `-`**, so
  `/`, `.` **and `_`** fold (the worktree path carries `operator_s_eunomia`;
  the ingested row for plan 0068 reads
  `-Users-operator-dev--fleet-work-operator-s-eunomia-…`) — and matches the
  **top-level** `session` row (`parent_uuid IS NULL`; a subagent transcript
  in the same project is not a competing session) whose `project` equals it
  and whose `first_ts`, as an ISO-8601 instant, lies within the pair's
  window widened by one second each side. A pair with exactly one match
  yields one row (`lease`, `seq` of the exit line, `session_uuid`); zero or
  many yield none, and `fleet-collect`'s report prints the count of pairs
  the view could not link as `unlinked`. The slug function lives in
  `fleet-collect` as a SQL-callable Python function registered on the
  connection, so the view and the test use one definition. **The rule is
  verified against a slug the CLI produced, not one the test derives**:
  the fixture's `session.project` is the literal string ingested for plan
  0068's run, copied from `fleet.db`, and the fixture `cwd` is that run's
  real path.
- **D2. A review knows its reviewer session.** The `Review-provenance` line
  gains `session=<uuid>` (talos plan 0007 makes `dispatch-review.py` pass
  `--session-id`, print it there, and write it into the row it already
  records). `fleet-reviews` parses it into the existing
  `review.session_uuid`, and adds that column to its `ON CONFLICT DO UPDATE`
  set so a backfill fills a NULL without erasing a value; a provenance line
  without the field leaves the column NULL. No time-window fallback: four
  reviews ran in parallel tonight and a window would have crossed them.
- **D3. A second view, `dispatch_cost`**, joining `dispatch_session` and
  `review` rows to `session` on those uuids and exposing, per implementer
  session (a lease has one per pair: the run and each fix round) and per
  review round: `processed` (`in_tok + cache_read_tok + cache_write_tok`), `output`
  (`out_tok`), `turns`, and `minutes` — computed as
  `(julianday(last_ts) - julianday(first_ts)) * 1440`, rounded to one
  decimal, never text subtraction. Declared `DERIVED` in `docs/fleet-db.md`
  alongside `dispatch`, in the classification test D5 builds.
- **D4. `fleet-plan ledger` gains a cost block per plan.** Today the ledger
  prints one summary row per plan (runs, latest outcome, PR, rounds,
  implementer minutes). Under each plan row it now prints, when
  `--cost` is given or the plan has any linked session, an indented block:
  one line per dispatch — `lease`, `started`, `outcome`, then `processed`,
  `output`, `turns`, `minutes` **summed over that lease's linked
  implementer sessions**, with the count of sessions and, when any pair of
  the lease is unlinked, the marker `partial` after the numbers (a partial
  sum is printed only when labelled) — then one line per review round of
  that dispatch's PR — `round`, `verdict`, `processed`, `output`, `minutes`
  — then a `total` line summing over runs and rounds, carrying `partial`
  if any line did. Numbers print as `2.2M` / `30k`; a wholly unlinked run
  or round prints `—` in each cost column. `--format json` gains, per plan,
  `dispatches: [{lease, started, outcome, sessions: n, unlinked: m, cost:
  {processed, output, turns, minutes} | null}]`, `rounds: [{pr, round,
  verdict, cost | null}]`, and `total: {processed, output, partial: bool}`,
  with raw integers. `docs/plan-ledger.md` documents the block
  and the one-line reading of it: **processed grows with turns × context, so
  a run past ~60 turns is a plan asking too much of one session** — the
  measurement: 0067 at 32 turns cost 2.2M, 0019 at 64 turns 9.8M, 0068 at
  222 turns (the CLI's `num_turns` on its result line; the `session` table's
  `turns` column counts 204 for the same run and the doc says which is
  which) 46.7M.
- **D5. Plan 0063's remainder, all of it, folded in and closed.** 0063 is
  `ready` on `main` with a merged partial (#470) that carries its `Plan:`
  marker, so the watcher can never redispatch it; its lane is these files.
  Four of its deliverables never landed and land here, with 0063's DoD
  bullets for them moved into §4: (a) `fleet-collect` calls
  `reconstruct_repo_model()` after the event sync; (b) `journal_mode=WAL`
  at every open in `fleet-collect` and `fleet-reviews`; (c) 0063 D4a, the
  **logical dump** — `fleet-db-snapshot` writes one JSON-lines file per
  durable table beside the snapshot, small and diffable, the layer that
  survives a move off SQLite; (d) 0063 D4b, `DURABLE_TABLES` and
  `DERIVED_TABLES` **both named** in `fleet-collect`, disjoint, and a
  completeness test that fails when a table in `sqlite_master` is in
  neither set — the guarantee 0063's re-cut said was missing. Then
  `plans/0063-….md` goes to `status: done` with a note naming #470 and this
  plan as the two pull requests that built it: `done` because every
  deliverable ships and the fleet built both halves (`docs/feature-plans.md`
  reserves `abandoned` for a plan dropped rather than built).

## 3. Boundaries

- **Do not edit `bin/orchestrator` to write the session id.** *Why it
  matters:* it would be the cleaner join, but the collector must also link
  every run already on disk, and those logs will never carry a field the
  orchestrator did not write at the time. The run log already carries the
  worktree path and the CLI derives the project slug from a path
  deterministically, so the collector can make the link for past and future
  runs alike; an `implementer-exit session=` field is a one-line follow-up
  in the orchestrator that makes D1's derivation a cross-check rather than
  the source, once this has proven the derivation on the backlog.
- **A join is unique or it is NULL.** *Why it matters:* the point of the
  column is that a number on the ledger is a measurement. A time-window
  match is a derived number standing in for one; when it is wrong it is
  wrong silently, and tonight's parallel reviews are the case that breaks
  it. `unlinked` in the ingest report is the honest answer.
- **Do not put dollars on the ledger.** *Why it matters:* every session here
  runs on a subscription; the CLI's `total_cost_usd` is an API-equivalent
  the fleet does not pay, and printing it would be read as a bill. Tokens
  processed and produced are the fleet's own unit (the owner's rule: say
  which, and never call output "used").
- **Do not backfill reviews by window either.** *Why it matters:* the same
  rule as D2. The 153 rows without a uuid stay without one; the ledger says
  `—`, and the column fills from the first review talos 0007 posts.
- **Close 0063 only if all four of its unshipped bullets ship here.**
  *Why it matters:* #470 delivered 0063's D1, D4, D5, D6 and D7 and said so;
  its re-cut #469 added D4a and D4b, which nothing has built. A `done` on a
  plan with a deliverable missing is the claim `docs/plan-triage.md` exists
  to catch. If any of the four cannot land in this plan, 0063 stays `ready`
  and the handoff says which.

## 4. Definition of done

- On a fixture `dispatch_phase` pair carrying plan 0068's real `cwd`, and a
  `session` row whose `project` is the literal slug copied from `fleet.db`
  for that run, `dispatch_session` yields that uuid for the pair; with zero
  rows, or two top-level rows in the window, it yields no row and the
  report counts one `unlinked`; a subagent row (`parent_uuid` set) in the
  same project does not count as a second match. The slug function is
  asserted on `_`, `.` and `/` separately, against the literal, never
  against its own output. **Backfill**: rows ingested before this plan
  (a fixture ingested with the old collector) link without re-ingest.
- A lease with a run pair and one fix-round pair, both linked, prints one
  dispatch line with the sum and `sessions: 2`; with the fix round
  unlinked it prints the run's numbers and `partial`; `total` carries
  `partial` too.
- A `Review-provenance: model=…; session=<uuid>; same-session-as-author=…`
  line fills `review.session_uuid`; a line without `session=` leaves it
  NULL; `model` and `provenance` parse exactly as before on both shapes
  (asserted for the two-field and three-field lines); a backfill over a row
  whose column is NULL fills it, and over a row that has a value keeps it.
- `dispatch_cost` returns processed, output, turns and minutes for a linked
  run and a linked round, and no row for an unlinked one; it is named in
  `DERIVED` and the classification test passes.
- `fleet-plan ledger` on a fixture with one linked run (two rounds, one
  linked) prints the plan's summary row unchanged, then the cost block:
  the dispatch line with `2.2M`/`30k`, the linked round's numbers, `—` on
  the unlinked round, and a `total` line; `--format json` carries the
  `dispatches`, `rounds` and `total` keys with integers; a plan with no
  linked session and no `--cost` prints today's output byte for byte.
- (0063) Dropping `repo_model` and running `fleet-collect` reconstructs it
  to the same rows including `disabled`, over a history with a set, a
  disable and a re-enable; with the table present and disagreeing, the
  collector reports and changes nothing.
- (0063) `PRAGMA journal_mode` returns `wal` after `fleet-collect` and
  after `fleet-reviews` have each opened the database, asserted with two
  connections.
- (0063 D4a) `fleet-db-snapshot` writes one JSON-lines file per
  `DURABLE_TABLES` entry beside the snapshot, and a durable row changed
  between two runs shows as a one-line diff between the two dumps.
- (0063 D4b) `DURABLE_TABLES` and `DERIVED_TABLES` are named in
  `fleet-collect`, disjoint (a name in both fails), and a table created in a
  fixture that is in neither set fails the completeness test until it is
  classified; `dispatch`, `dispatch_session` and `dispatch_cost` are views
  and never read as unclassified.
- `plans/0063-….md` is `done` with the note; `fleet-plan lint plans/*.md`
  passes.
- `python3 -m pytest tests/test_plan_ledger.py tests/test_fleet_reviews.py
  tests/test_fleet_collect.py tests/test_config_durability.py -q` passes
  under `pytest-randomly`, and `tests/test_fleet_ci.py`, outside the lane,
  passes unchanged because no schema version moves.

## 5. Handoff

Record how many dispatches since 2026-09-21 linked and how many did not, and
why the unlinked ones did not (a missing `cwd=`, a session the collector
never saw, two sessions in one window). Record the first ledger line with
all four numbers filled, and the per-plan totals for 0067, 0019 and 0068 —
the three points the sizing rule in D4 rests on.

## 6. Resources

- lease: branch `feat/0076-…`; paths above — includes 0063's lane on purpose
  (see D5); disjoint from every plan that is `ready` on `main` or on an
  open PR on 2026-09-23 (0070; 0074 on #536; 0075 on #541)
- `bin/fleet-collect` (`SCHEMA`, `scan_run_log`, the ingest report), `bin/fleet-reviews` (`_PROV`, the `review` table), `bin/fleet-plan ledger`, `docs/plan-ledger.md`, `docs/fleet-db.md`
- the `session` table: `session_uuid project first_ts last_ts turns in_tok out_tok cache_read_tok cache_write_tok`
- talos plan 0007 — `dispatch-review.py --session-id` and `session=` in the provenance line
- tonight's measurement: 159 reviewer sessions, 0.65M / 21k / 5 min average; runs 0067 2.2M, 0019 9.8M, 0068 46.7M
