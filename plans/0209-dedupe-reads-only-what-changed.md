---
id: 0209-dedupe-reads-only-what-changed
status: draft
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-prhook", "launchd/org.eunomia.fleet-prhook.plist", "bin/fleet-watch", "bin/fleet-collect", "tests/test_fleet_prhook.py", "tests/test_pr_ledger_dedupe.py", "tests/test_fleet_watch_forge_reads.py", "tests/test_config_durability.py", "tests/test_launchd_units.py", "docs/plan-dispatch.md", "docs/declared-behaviour/fleet-prhook.md", "docs/declared-behaviour/fleet-watch.md", "docs/declared-behaviour/mopsus.md", "docs/fleet-db.md", "docs/diagrams/gen-pr-ledger.py", "docs/diagrams/pr-ledger-architecture.svg", "docs/diagrams/pr-ledger-sample-fleet.svg", "plans/0209-dedupe-reads-only-what-changed.md"]
depends_on: ["path:docs/declared-behaviour/README.md"]
---

# Dedupe reads our own PR ledger, fed by webhooks

*(Paused by the owner, 2026-11-08: set to `draft` until plan 0218 lands.
Plan 0218 reads pull requests through the issues index, measured at 3 s for
all 832 eunomia PRs against about 9 minutes for the listing this plan
replaces, which may make the ledger unnecessary. D7's `q=<plan id>` search
still works as measured on 2026-11-05; only the `q=Plan: <id>` form returns
unfiltered results. Revisit after 0218 merges: abandon or rescope.)*

*(Amended by the owner, 2026-11-12.)* This plan's declared-behaviour lease is
now `docs/declared-behaviour/fleet-prhook.md`, `docs/declared-behaviour/fleet-watch.md` and `docs/declared-behaviour/mopsus.md`, not
`docs/declared-behaviour.md`. Plan 0221 splits that document into one file per
program, so that plans which declare different programs stop sharing a leased
file. Where this plan says `docs/declared-behaviour.md`, read: the new `bin/fleet-prhook` entry, a new file that starts with the line `### bin/fleet-prhook`, and the `bin/fleet-watch` and `bin/mopsus` entries,
in `docs/declared-behaviour/`. The new `depends_on` edge,
`path:docs/declared-behaviour/README.md`, is met once plan 0221 has landed.
It is a real dependency: this plan writes into the layout 0221 creates.

## 1. Goal

A new resident service, `fleet-prhook`, keeps a record of every pull request
in every watched repository in `fleet.db`, fed by Forgejo webhooks and by
cheap catch-up reads. `fleet-watch` answers dedupe from that record instead of
listing every pull request each cycle. Just before it spawns an orchestrator,
one Forgejo search must agree that the plan has no marked pull request.

## 2. Deliverables

- **D1. The ledger tables.** `bin/fleet-prhook` owns a `SCHEMA` constant and
  creates these with `CREATE TABLE IF NOT EXISTS` in `fleet.db` (`FLEET_DB`,
  else `<fleet_dir>/fleet.db`). Every open sets `PRAGMA journal_mode=WAL` and
  a busy timeout of at least 5 s (`docs/fleet-db.md`, "WAL").
  - `pr_ledger`: `repo`, `number` (primary key `(repo, number)`), `state`
    (`open`, `closed`, or `gone` for a row the daily listing no longer
    returns), `forge_updated_at`, `pr_json` (the forge's pull-request object,
    verbatim), `created_at`, `updated_at`.
  - `pr_ledger_sync`: `repo` (primary key), `watermark` (the newest
    `updated_at` the last catch-up walk saw), `last_full_at`,
    `last_full_try_at`, `created_at`, `updated_at`.

  One helper stamps `created_at`/`updated_at`; nothing else writes them. An
  upsert replaces a row only when the incoming `forge_updated_at` is at or
  after the stored one. Both tables go in `bin/fleet-collect`'s
  `DERIVED_TABLES` **and** its `main()` drop tuple
  (`tests/test_config_durability.py` requires both): a schema bump drops them
  and `fleet-prhook` rebuilds them.
- **D2. `fleet-prhook`, the service.** A resident process under a new
  LaunchAgent `org.eunomia.fleet-prhook`, bound to `192.0.2.5:8798`.
  - It takes a `service` lease on `<host>:fleet-prhook` through
    `fleet-claim`, heartbeats it, refuses to start while another holder has
    it, and releases it on SIGTERM, the way `fleet-watch`
    `acquire_service_lease` does. A flock on
    `~/dev/.fleet/locks/fleet-prhook.lock` stops a second copy on one host.
  - Repositories are `conf_repos()`'s dispatch list, read each loop.
  - It reads the forge with the token `fleet-watch` uses, and never writes
    to the forge.
- **D3. `POST /webhook/forgejo`, a trigger only.**
  - Read at most 1 MiB, else `413`. Verify `X-Forgejo-Signature` (HMAC-SHA256
    hex of the raw body) with `hmac.compare_digest`; missing or bad → `401`,
    nothing parsed. No secret loaded → `503`.
  - The secret comes from `FLEET_PRHOOK_SECRET_CMD` (default
    `~/bin/fetch-fleet-prhook-webhook-secret.sh`), run like
    `_run_token_helper`, held in memory only. That helper does not exist yet;
    it is a host tool to be added in `operator/hosttools`. The call site
    carries a comment naming that repository and script (`file-a-plan`
    check 5). Without it the service still runs its walks (D4) and answers
    `503` here.
  - A delivery whose `repository.full_name` is in the dispatch list and that
    carries `pull_request.number` (or `number` with `is_pull: true`) queues
    that pull request and returns `202`. Anything else → `204`.
  - **The payload is never a fact.** A worker re-reads each queued PR with
    `GET /pulls/{n}` and upserts it. A burst of deliveries for one PR costs
    one read.
  - Log only the delivery id, repository, PR number and outcome code. Never a
    header value or the body.
- **D4. Catch-up walks keep the ledger current without webhooks.** At start
  and every 10 minutes, for each repository: read `state=all`,
  `sort=recentupdate`, page by page, until a page's last `updated_at` is more
  than 120 s older than `watermark`, then upsert and move `watermark` to the
  newest `updated_at` on the first page. A repository with no watermark gets
  the daily listing (D5) instead. Webhooks make the ledger current within
  seconds; walks bound a missed delivery to 10 minutes. Neither is relied on
  for dispatch safety (D7).
- **D5. The daily listing.** When `last_full_at` is NULL or older than 24 h,
  and `last_full_try_at` is NULL or older than an hour, read the full listing
  (`state=all`, `sort=oldest`, until an empty page, at most 200 pages),
  bracketed by a `recentupdate` walk before and after. Upsert every row, mark
  as `gone` every row it did not return, and set `last_full_at`. A row whose
  dedupe fields (`state`, `merged`, `head.sha`, `user`, the `Plan:` lines of
  `body`) differ, and whose forge `updated_at` is older than the walk
  watermark, is a **missed event**: log it and count it on the cycle line.
  Missed events do not page. A failed listing sets only `last_full_try_at`.
- **D6. `fleet-watch` reads the ledger.** `_pull_items` yields the repo's
  non-`gone` ledger rows as one page, in ascending `number` order, then
  `"end"`. `marked_pr`, `newest_closed_marked_pr`, `_open_marked_plans`,
  the meeting sweep and `bin/mopsus`'s `_marked_pr_check` keep their logic.
  **Until a repository's first daily listing has completed** (`last_full_at`
  NULL), or when the ledger cannot be read (any `sqlite3` error),
  `_pull_items` falls back to today's forge scan for that repo. So dispatch
  keeps working before `fleet-prhook` is installed, and the old path is
  removed only by a later plan.
- **D7. The dispatch gate.** Right before `fleet-watch` spawns an
  orchestrator for a plan, after every other gate has passed:
  1. Search `GET /repos/{repo}/issues?type=pulls&state=all&q=<plan id>`,
     page by page until an empty page.
  2. If any result is an implementer PR (`_is_implementer`) whose body has a
     line matching the existing `Plan: <id>` needle, **do not spawn**. Upsert
     that PR into the ledger, and log "ledger missed #n for <plan id>".
  3. Any non-200 or malformed page → do not spawn this cycle ("unreadable").
  4. **The canary.** Once per cycle, before the first gate search, search for
     the plan id of the newest merged, marked implementer PR in the ledger
     for that repo. If the search does not return that PR, the search index
     is not trustworthy this cycle, and every spawn in that repo is refused
     ("search canary failed"). A repo with no merged marked PR yet skips the
     canary, and its gate relies on the D6 fallback scan.
- **D8. Cost line.** The cycle summary replaces `N forge list page(s)` with
  `ledger: <repos read from ledger>/<repos>, fallback scans: K, gate
  searches: M, missed events: E`.
- **D9. Docs and diagrams.**
  - `docs/plan-dispatch.md`, "Dedupe, and why the marker is reserved": the
    ledger, `fleet-prhook`, the walks, the daily listing, the gate and its
    canary, and the fallback.
  - `docs/declared-behaviour.md`: a new `fleet-prhook` entry (routes, reads,
    writes, never writes the forge), and fleet-watch's and mopsus's Database
    entries (they now read `pr_ledger`).
  - `docs/fleet-db.md`: the Schema owner list and "Two tiers" table.
  - `docs/diagrams/gen-pr-ledger.py` and its two SVGs, updated to name
    `fleet-prhook :8798` and the canary, passing `check-svg-layout.py`.

## 3. Boundaries

- **Dispatch safety rests on the gate, never on the ledger alone.** *Why:*
  three review rounds on this plan (reviews 7582, 7587, 7609) found a race in
  every incremental scheme that would let a stale ledger answer "no marked
  PR". Webhooks can be lost (Forgejo does not retry a failed delivery), and
  walks race with updates. The ledger is allowed to be briefly wrong. A spawn
  is allowed only when the search, read at that moment, also finds nothing.
- **The search was measured, not assumed.** *Why:* on 2026-11-05, for all 154
  plan ids carrying a marker across all 808 eunomia pull requests, the
  `issues?type=pulls&q=<plan id>` search returned every marked PR the full
  scan found, at about 50 ms per call. That is why one search can stand in
  for a 17-page scan at the one moment it matters.
- **The canary exists because a search index can go silently empty.** *Why:*
  an index that is rebuilding or disabled returns no results, and "no
  results" is exactly the answer that dispatches. Searching for a PR we know
  exists proves the index is answering before its "none" is believed.
- **Keep the fallback scan until a later plan removes it.** *Why:*
  `fleet-prhook` needs owner steps (D3's secret helper, a webhook per repo,
  loading the LaunchAgent) before it is fully live. Dispatch must not stop in
  the meantime.
- **Closed and `gone` rows are never deleted.** *Why:* a closed implementer
  PR with a `Plan:` marker is a human rejection, and `marked_pr` counts it so
  the plan is not retried. Deleting it would re-arm every rejected plan.
- **`sort=recentupdate` for walks, `sort=oldest` for the full listing.**
  *Why:* r2 M2: a listing sorted by update moves rows across pages while it
  is read, so it is never used as a complete scan. Walks only keep the
  ledger fresh; completeness at dispatch comes from the gate.
- **Missed events are logged and counted, not paged.** *Why:* the owner wants
  pushes for things that need them (2026-11-05). A missed event has already
  been repaired, and the gate made it harmless. A rising count on the cycle
  line is the signal that the hooks need attention.
- **A second resident service is accepted.** *Why:* the owner chose
  (2026-11-05) a separate listener rather than waiting for plan 0181's
  `fleet-depsd`. Measured: a bare Python HTTP listener with SQLite and HMAC
  is about 25 MB resident, and opshost has 64 GB. Do not merge this service into
  `fleet-watch`: a cycle there takes minutes, and a webhook must be answered
  in milliseconds.
- **Port 8798, not 8797.** *Why:* plan 0181 reserves 8797 for `fleet-depsd`.
- **Store the forge's object verbatim.** *Why:* callers read `number`,
  `state`, `merged`, `merged_at`, `head.sha`, `user` and `body`, and the next
  caller will read something else.
- **No history table, no actor columns.** *Why:* the owner's table rule puts
  history and actors on user-edited tables. This is a machine-written cache
  of the forge, which keeps its own history.
- **Short transactions.** *Why:* `fleet-collect` and others write `fleet.db`
  every couple of minutes. Do every forge read first, then one short write.
- **Tests never touch the real `fleet.db` or bind a real port on the LAN
  address.** *Why:* a test row in the live ledger feeds fake PRs to the live
  watcher's dedupe.
- **Do not change the orchestrator's own full listing or `bin/mopsus`.**
  *Why:* both are outside this lease. mopsus gets the ledger through
  `marked_pr`'s unchanged contract.

## 4. Definition of done

- `tests/test_fleet_prhook.py` proves: a bad or missing signature → `401`
  with nothing parsed; no secret → `503` and the walks still run; a delivery
  for a watched repo → `202` and exactly one `GET /pulls/{n}` even for a
  burst of five; a repo outside the list → `204`; a body over 1 MiB → `413`;
  a walk stops at the watermark; the daily listing marks `gone`, logs a
  missed event only for a row older than the watermark, and retries at most
  hourly; an older read never overwrites a newer row; two copies cannot both
  hold the lease; nothing in the logs contains a header value or body text.
- `tests/test_pr_ledger_dedupe.py` proves, with fake forge and ledger:
  - a ledger saying "none" and a search finding a marked PR → no spawn, row
    repaired, missed event logged;
  - a ledger and search both saying "none" → spawn;
  - a search page that is not 200 → no spawn;
  - **a canary search that does not return the known merged PR → no spawn in
    that repo this cycle, even when the plan truly has no PR**;
  - `last_full_at` NULL, or a `sqlite3.OperationalError` → the old forge scan
    is used and its answer stands;
  - a cycle with a primed ledger makes no PR list calls.
- With the gate removed, the "ledger says none, search finds one" test
  dispatches; with the canary removed, the empty-index test dispatches. The
  session shows both failing runs.
- `tests/test_fleet_watch_forge_reads.py`: tests that assert the old
  per-cycle listing directly are rewritten to the D6 fallback, and the PR
  body names each and why. Every other dedupe test passes unchanged.
- `tests/test_config_durability.py` and `tests/test_launchd_units.py` pass
  with the new tables and LaunchAgent.
- `check-svg-layout.py` passes on both diagrams.
- The full suite has no failures beyond those already failing on `main` when
  the work starts (list them in the PR body).

## 5. Handoff

The PR body lists the owner steps, none of which block the merge:
1. Add the webhook secret to keyvault and
   `bin/fetch-fleet-prhook-webhook-secret.sh` to `operator/hosttools`.
2. Add a Forgejo webhook to each dispatch repository: URL
   `http://192.0.2.5:8798/webhook/forgejo`, events `pull_request` and
   `pull_request_sync` plus the review events, the same secret.
3. Load `org.eunomia.fleet-prhook`.

It also records the measured reason (2026-11-05: 806 eunomia PRs, 17–18
pages per cycle at 13–56 s a page under load, cycles doubled to ~1,230 s, the
20-page cap about two weeks away) and the first cycle line after the pin
advances.

## 6. Resources

- `bin/fleet-watch`: `_pull_pages`, `_pull_items`, `marked_pr`,
  `newest_closed_marked_pr`, `_open_marked_plans`, `meeting_sweep`, the
  spawn path, `_is_implementer`, `acquire_service_lease`, `_token`,
  `_run_token_helper`, `conf_repos`, `cost_note`
- plan 0181 (`fleet-depsd serve`): the listener pattern D2–D3 follow
- `bin/fleet-collect`: `DERIVED_TABLES`, the drop tuple, the WAL helper
- `bin/fleetforge.py` (read only; not leased)
- the diagrams in `docs/diagrams/` drawn for this plan on 2026-11-05
- Lease overlap: plans 0187 and 0195 also lease `bin/fleet-watch` and some
  of these docs; fleet-watch runs overlapping plans one after the other.
