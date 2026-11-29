---
id: 0209-dedupe-reads-only-what-changed
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "tests/test_pr_ledger.py", "tests/test_fleet_watch_forge_reads.py", "docs/plan-dispatch.md", "docs/declared-behaviour.md", "plans/0209-dedupe-reads-only-what-changed.md"]
depends_on: []
---

# Dedupe reads only the pull requests that changed

## 1. Goal

`fleet-watch` keeps a lasting record of every pull request in each watched
repository in `fleet.db`. Each cycle it reads only what changed since the last
cycle. A full listing of every pull request happens once a day, to check the
record. Dedupe no longer stops at a page cap.

## 2. Deliverables

- **D1. The ledger tables.** `bin/fleet-watch` creates, with
  `CREATE TABLE IF NOT EXISTS` in the same `fleet.db` it already resolves
  (`FLEET_DB`, else `<fleet_dir>/fleet.db`):
  - `pr_ledger`: one row per pull request. Columns: `repo`, `number`
    (primary key `(repo, number)`), `state`, `pr_json` (the forge's pull-request
    object as returned, verbatim), `created_at`, `updated_at`.
  - `pr_ledger_sync`: one row per repository. Columns: `repo` (primary key),
    `high_water` (the highest pull-request number recorded), `last_full_at`
    (when the last full listing completed, or NULL before the first one),
    `created_at`, `updated_at`.

  One helper stamps `created_at` and `updated_at` on every write to either
  table. No other code writes them.
- **D2. The per-cycle refresh.** Before the first dedupe question for a repo in
  a cycle, the refresh brings that repo's ledger up to date with three kinds of
  read and nothing else:
  1. `state=all`, `sort=newest`, page by page, until a page holds a number at
     or below `high_water` or the page is empty. This catches pull requests
     opened since the last cycle, including any opened and closed in between.
     Each page's numbers must be strictly descending, and the first number on
     each page must be below the last number on the page before. Otherwise the
     refresh treats the listing as unreadable (see §3, "Check the order").
  2. `state=open`, every page until an empty page. This refreshes open pull
     requests, whose bodies and heads change.
  3. A single `GET /pulls/{n}` for each ledger row whose `state` is `open` but
     that step 2 did not return. That pull request closed or merged since the
     last cycle.

  All upserts for one repo are committed in one transaction. If any read in the
  refresh is not a 200 with the expected shape, nothing is committed and every
  dedupe question for that repo in this cycle answers `"unreadable"`, exactly
  as a bad page does today.
- **D3. The daily full listing.** When `last_full_at` is NULL or older than 24
  hours, the refresh instead does the full listing `_pull_pages` does today
  (`state=all`, `sort=oldest`, until an empty page), with a safety bound of 200
  pages. It upserts every row and sets `last_full_at`. If the ledger held a
  row whose stored `pr_json` differs from the forge's copy in `state`,
  `merged`, `head.sha`, `user`, or the `Plan:` marker lines of `body`, it pages
  the owner once per repo per day ("pr ledger drifted: <repo> #<n> <field>").
  It does not page for fields dedupe never reads. Until a repo's first full
  listing has completed, every dedupe question for it answers `"unreadable"`.
- **D4. Callers read the ledger and keep their contracts.** `_pull_items`
  yields the ledger's rows for the repo as one page (a list of the stored
  `pr_json` objects in ascending `number` order), then `"end"`, or
  `"unreadable"` when D2 or D3 failed. `marked_pr`, `newest_closed_marked_pr`,
  `_open_marked_plans` and the meeting sweep therefore need no change to their
  own logic, and `bin/mopsus`'s `_marked_pr_check`, which calls `marked_pr`
  outside a cycle, gets the same ledger answer. Outside a cycle the refresh
  runs on every call, as the forge read does today.
- **D5. The page cap leaves the dispatch path.** `FLEET_PR_PAGE_CAP` and the
  `pagecap-*` "Dispatch stalled" page are removed from dedupe. The D3 bound
  (200 pages) has its own page: "full listing for <repo> hit 200 pages", sent
  once per repo per day. Hitting it does not stop dispatch while the
  incremental refresh still works. Hitting it on a repo's first full listing
  does, through D3's "unreadable until the first full listing" rule.
- **D6. The cost line says what was read.** The cycle summary keeps
  `N forge list page(s)` and adds `M single PR read(s)` for D2's step 3 reads.
- **D7. Docs.** `docs/plan-dispatch.md` "Dedupe, and why the marker is
  reserved": replace the `FLEET_PR_PAGE_CAP` paragraph with the ledger, its
  refresh, the daily check, and the unreadable rules. `docs/declared-behaviour.md`,
  fleet-watch's Database entry: state that it now writes `pr_ledger` and
  `pr_ledger_sync`, and that they are a cache of the forge, rebuilt by the
  daily listing if deleted.

## 3. Boundaries

- **Never answer `None` where the old full scan would answer `unreadable`.**
  *Why:* a missed marked PR dispatches a duplicate orchestrator for work that
  already exists (r1 M2, r2 M2, r12 in `marked_pr`'s comments; plan 0093's
  first boundary). A refresh that fails part-way, a missing first full
  listing, or a malformed row all answer `"unreadable"`, never a partial list.
- **Closed pull requests stay in the ledger forever.** *Why:* a closed
  implementer PR with a `Plan:` marker is a human rejection. `marked_pr`
  counts it so the plan is not retried automatically. Pruning closed rows to
  save space would silently re-arm every rejected plan.
- **Do not use `sort=recentupdate` for the incremental read.** *Why:* r2 M2.
  A listing sorted by update moves pull requests across pages while it is
  being read, so a page boundary can skip one. `newest` sorts by creation,
  which only grows at the front: a new arrival during the read pushes rows to
  later pages, so the walk can see a row twice but never skips one. Step 3's
  single reads cover what changed among older rows.
- **Check the order. Do not trust the `sort` value.** *Why:* measured on
  2026-11-05 against forge.example, `sort=newest` returned eunomia's pull
  requests in strictly descending number order, but so did `sort=bogusvalue`.
  Forgejo may be ignoring the value and using its default, and a later
  Forgejo could change that default. The walk in D2 step 1 is correct only
  for creation order, so it checks the order it actually got and answers
  `unreadable` if it is wrong, rather than silently stopping early.
- **Store the forge's object verbatim, not chosen columns.** *Why:* callers
  read `number`, `state`, `merged`, `merged_at`, `head.sha`, `user` and `body`
  today, and the next caller will read something else. A column set chosen
  now turns every new caller into a migration. `state` is a column only
  because step 3 queries it.
- **Filter for implementers at read time, not write time.** *Why:*
  `_is_implementer` reads a configured set of logins and uids
  (docs/plan-dispatch.md, "the union is deliberate"). Record every pull
  request. A login added later must see that login's history at once, without
  a rebuild.
- **No history table and no actor columns.** *Why:* the owner's table rule
  puts history in a link table and actors on tables a user edits. This table
  is a machine-written cache of the forge, which is the record of history.
  `created_at`/`updated_at` are still required, as on every table.
- **The daily listing pages the owner and fixes the row. It does not stop
  dispatch.** *Why:* drift means the incremental rule missed an event, most
  likely an edit to a closed PR's body. The full listing has just corrected
  it. Stopping dispatch fleet-wide for a corrected row would repeat the
  page-cap failure this plan removes. The page is how the missed case gets
  found and fixed.
- **Do not delete the per-cycle memo (plan 0093).** *Why:* the ledger answers
  "what does the forge hold", and the memo makes sure the refresh runs once
  per repo per cycle rather than once per question. Both are needed.
- **The ledger is a cache. It must be safe to delete.** *Why:* a cache that
  holds the only copy of something cannot be repaired by the operator.
  Deleting `pr_ledger` rows or the whole table must only make the next cycle
  answer `unreadable` until the full listing rebuilds it. Make sure of this
  with a test, not a comment.
- **Tests never touch the real `fleet.db`.** *Why:* the ledger resolves
  through `FLEET_DB` / `EUNOMIA_FLEET_DIR`, which tests set. A test that
  writes a ledger row into `~/dev/.fleet/fleet.db` would feed fake pull
  requests to the live watcher's dedupe.
- **Do not change the orchestrator's own full listing** (`bin/orchestrator`,
  `mod.paged(forge.list_pulls, repo, state="all", cap=20)`). *Why:* it is a
  separate reader with its own cap, outside this lease. A later plan can point
  it at the ledger once this one is on `main`.
- **Do not change `bin/mopsus`.** *Why:* D4 keeps `marked_pr`'s contract,
  so mopsus gets the ledger without an edit (the same reasoning as plan 0093).

## 4. Definition of done

- `tests/test_pr_ledger.py`, against a fake forge that counts calls, proves:
  - steady state: with a full listing done and nothing changed, a cycle on a
    repo of 800 pull requests makes at most 3 list calls and 0 single reads;
  - a pull request opened and closed between two cycles is in the ledger after
    the second cycle;
  - a pull request open in cycle 1 and merged before cycle 2 is `closed` and
    `merged` in the ledger after cycle 2, through one single read;
  - a non-200 on any step of the refresh makes `marked_pr` return
    `"unreadable"` and commits nothing;
  - an empty ledger answers `"unreadable"` until the full listing completes;
  - a fake forge that returns the newest-first listing out of order makes the
    refresh answer `"unreadable"`;
  - the daily listing corrects a changed closed-PR body and sends exactly one
    drift page;
  - dropping `pr_ledger` mid-run leads to `"unreadable"`, then a rebuilt
    ledger, never a `None`;
  - every row in both tables has non-NULL `created_at` and `updated_at`,
    checked by reading the schema and the rows, not a checklist.
- With D2's step 3 disabled, the "merged between cycles" test fails. With D3's
  drift check disabled, the drift test fails. The session shows both failing
  runs.
- `tests/test_fleet_watch_forge_reads.py` and every other existing dedupe test
  pass unchanged except for fixtures that need a ledger database. List any
  changed fixture in the PR body with the reason.
- The full suite has no failures beyond those already failing on `main` when
  the work starts (list them in the PR body).

## 5. Handoff

The PR body records:
- the measured reason (2026-11-05): eunomia had 806 pull requests and about
  95 new per week. The full listing took 17–18 pages per cycle at 13–56 s per
  page under load. The fleet-watch cycle went from about 600 s to about
  1,230 s. At that growth the 20-page cap (1,000 PRs) would have stopped all
  eunomia dispatch in about two weeks;
- that the orchestrator's full listing (§3) is the next reader to move onto
  the ledger;
- the first live cycle's summary line after the pin advances, showing the
  page count.

## 6. Resources

- `bin/fleet-watch`: `_pull_pages`, `_pull_items`, `marked_pr`,
  `newest_closed_marked_pr`, `_open_marked_plans`, `meeting_sweep`, the
  `_pulls_memo` cycle memo (plan 0093), `PAGE_CAP`, the `fleet.db` path rule
  near `FLEET_DB`, `cost_note`
- `bin/fleetforge.py` `list_pulls` and `get_pull` (read only; not leased)
- `bin/mopsus` `_marked_pr_check` (read only; not leased)
- `docs/plan-dispatch.md`, `docs/declared-behaviour.md`
- Lease overlap: plan 0187 also leases `bin/fleet-watch` and
  `tests/test_fleet_watch_forge_reads.py`. fleet-watch runs overlapping plans
  one after the other, so whichever dispatches second waits for the first to
  merge.
