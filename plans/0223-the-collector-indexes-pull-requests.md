---
id: 0223-the-collector-indexes-pull-requests
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-pulls", "bin/fleet-collect", "tests/test_fleet_pulls.py", "tests/fixtures/fleet-pulls/**", "tests/test_fleet_collect.py", "tests/test_config_durability.py", "docs/fleet-db.md", "docs/declared-behaviour.md", "docs/declared-behaviour/fleet-pulls.md", "docs/declared-behaviour/fleet-collect.md", "plans/0223-the-collector-indexes-pull-requests.md"]
depends_on: []
---

# The collector keeps an index of pull requests

## 1. Goal

`fleet.db` holds one row per pull request of every repository in
`config/repos.conf`: its state, when it was opened, closed and merged, who
opened it, which plan it is marked for, and whether hecate filed it and for
whom. The collector keeps it current with one small forge request on a
normal sweep, so a reader can answer "which pull request landed this plan,
and what state is this plan's work pull request in" without asking the
forge.

## 2. Deliverables

This is step 1 of four. Plan 0224 makes the ledger read the index for a
plan's filing pull request. Plan 0226 reads it for the state of a plan's
marked pull request. Nothing reads it in this plan; the Definition of done
checks it with SQL.

### What is true on `main` today (measured on opshost, 2026-11-15)

- The ledger fills `submitted` and `submitted_by` only under `--verdict` or
  `--with-filings`, by walking a repository's whole pull-request history
  (`_filing_pr_lookup`, `bin/fleet-plan`). That took 120 s for one repository
  on 2026-11-12, so Lynceus runs the ledger without the flag. In a sweep of
  all 567 plans, `submitted` read `unknown` ("forge not read") on 567 and
  `submitted_by` was `null` on 567.
- The forge cannot answer "which pull request added this plan file" one plan
  at a time:
  - `GET .../commits/<sha>/pull` answered 404 for the commit that added the
    plan on its branch, on 68 of 68 plans probed. It answers only for the
    merge commit, and a successful answer took a median 808 ms.
  - `GET .../commits?path=plans/<file>` took a median 621 ms and returns the
    branch commits, never the merge commit.
- The forge's issues index answers for every repository at once.
  `GET /repos/issues/search?type=pulls&state=all&owner=operator` returned all
  2,914 pull requests in 59 pages and 26.8 s: 2,573 merged, 319 closed
  without merge, 22 open. With `since=` set to six hours earlier it returned
  10 items in 132 ms. Each item carries `number`, `state`, `created_at`,
  `closed_at`, `updated_at`, `body`, `user.login`, `repository.full_name` and
  `pull_request.merged` / `merged_at`.
- 546 pull requests carry a `Plan: <id>` line, all opened by `implbot`, and
  none carries two different ones. 518 plans have a marked pull request and
  23 have more than one. 14 ledger rows have `pr: null` although a marked
  pull request exists on the forge, because no dispatch record names it.
- No pull request body starts with intakebot's marker yet: no plan has been
  filed through hecate.
- `fleet.db` on opshost has no table whose name starts with `pull`.
- The collector runs every 120 s (`StartInterval`), and the CI source may
  use 90 s of that (`FLEET_CI_BUDGET`).

### D1. Two tables, created by `bin/fleet-collect`'s `SCHEMA`

```sql
CREATE TABLE IF NOT EXISTS pull_request (
  repo             TEXT NOT NULL,     -- owner/name, lower-case
  number           INTEGER NOT NULL,
  state            TEXT NOT NULL CHECK (state IN ('open', 'closed', 'merged')),
  opened_at        TEXT NOT NULL,     -- the forge's created_at
  closed_at        TEXT,              -- NULL exactly while state = 'open'
  merged_at        TEXT,              -- set exactly when state = 'merged'
  author           TEXT NOT NULL,     -- the forge login that opened it, lower-case
  plan_marker      TEXT,              -- NULL: the body has no `Plan: <id>` line
  intakebot_marker     INTEGER NOT NULL CHECK (intakebot_marker IN (0, 1)),
  filed_by_user    TEXT,              -- NULL: no trusted intakebot-filed-by comment
  filed_by_name    TEXT,              -- NULL: that comment carries no acceptable name
  forge_updated_at TEXT NOT NULL,     -- the forge's updated_at when last read
  created_at       REAL NOT NULL,     -- when this row was first written
  updated_at       REAL NOT NULL,     -- when a fact in this row last changed
  PRIMARY KEY (repo, number)
);
CREATE INDEX IF NOT EXISTS idx_pull_request_plan ON pull_request(repo, plan_marker);

CREATE TABLE IF NOT EXISTS pull_request_sync (
  id               INTEGER PRIMARY KEY CHECK (id = 1),
  attempted_at     TEXT,
  succeeded_at     TEXT,       -- NULL: no sweep has succeeded yet
  error            TEXT,       -- NULL: the last sweep succeeded
  complete_through TEXT,       -- NULL: no full walk has finished yet
  backfill_page    INTEGER,    -- the next page of a full walk; NULL when none is running
  walk_started_at  TEXT,       -- when the running full walk began; NULL when none is running
  repos_digest     TEXT,       -- the repository list the last finished full walk covered; NULL before one
  window_since     TEXT,       -- the `since` of an incremental sweep cut short; NULL otherwise
  window_page      INTEGER,    -- that sweep's next page; NULL otherwise
  created_at       REAL NOT NULL,
  updated_at       REAL NOT NULL
);
```

- Both tables go in `DERIVED_TABLES`, and both are kept when a
  `SCHEMA_VERSION` bump drops the transcript-derived tables, as the three
  `ci_*` tables are. `SCHEMA_VERSION` does not change.
- One helper writes a `pull_request` row. It sets `created_at` on insert,
  and moves `updated_at` only when a stored fact differs from the one just
  read. A second helper does the same for the sync row. No other code
  writes either table.
- Every nullable column has the one meaning written beside it. "The
  collector has not read this pull request" is never a `NULL`: it is a
  missing row, and `pull_request_sync` says how far the collector has read.
- A row holds the pull request's current state. There is no history column
  and no history table: the forge keeps the history.

### D2. `bin/fleet-pulls`, a source inside the collector

A new file in the shape of `bin/fleet-ci`: the collector loads it by path
and calls `sync(con)`; it creates no table and has no ingest command.

- **The read.** `GET /repos/issues/search` with `type=pulls`, `state=all`,
  `owner=$FLEET_FORGE_OWNER` (default `operator`), `limit=50`, `page=N`, and
  `since=` once the first walk has finished. The verb is added in a subclass
  of `fleetforge.Forge`, the way `_CiForge` adds `list_actions_tasks`.
- **The token** comes from `bin/fleet-ci`'s own `_token()` (load that file
  by path), so both forge sources share one rule and one refusal of an admin
  helper. Add a call-site comment naming operator/hosttools
  `bin/fetch-forgejo-token.sh` and the commit read.
- **Which repositories.** Only those listed in `config/repos.conf`, read
  through `bin/fleet-models`' `_conf_repos()` (the collector already loads
  that file). Names are compared lower-case on both sides. An item from any
  other repository is skipped.
- **A repository enrolled later.** `repos_digest` is the SHA-256 of the
  sorted lower-case list a finished full walk covered. When the list in
  `repos.conf` no longer matches it, the next sweep starts a full walk again
  from page 1. Rows are written by key, so nothing is lost or doubled.
  While that walk runs, `backfill_page` is not `NULL`, so a reader sees an
  index that is being read and not a complete one with a gap in it.
- **A full walk** starts at `backfill_page` (1 when it begins, with
  `walk_started_at` set to that instant), commits after every page, and
  stops at the first page that holds fewer than `limit` items, or when the
  budget is spent. On that last page it sets `backfill_page` and
  `walk_started_at` to `NULL`, `complete_through` to the instant the walk
  began, and `repos_digest` to the list it covered. A walk cut short
  resumes at the stored page on the next sweep. The first run is a full
  walk.
- **Every later sweep** asks with `since = complete_through - 300 s` and
  stops at the first page that holds fewer than `limit` items. On a normal
  sweep that is page 1, so it sends one request. It then sets
  `complete_through` to the instant this sweep began. If the budget ends
  first, it stores the window's `since` and its next page (`window_since`,
  `window_page`), `complete_through` stays where it was, the report says
  the index is behind, and the next sweep finishes that window before it
  starts a new one. So a window larger than one budget still ends.
- **A row's facts**: `state` is `merged` when `pull_request.merged` is true,
  else the item's own `open` or `closed`. `opened_at` is `created_at`.
  `author` is `user.login`. The rest come from `parse_body`.
- **`parse_body(body, author)`** returns `plan_marker`, `intakebot_marker`,
  `filed_by_user` and `filed_by_name`. It is a public function: plan 0224
  calls it for the forge path. Lines are split on LF, a trailing CR is
  dropped, and trailing empty lines are ignored.
  - `plan_marker`: the id on the first line matching `^Plan: (\S+)\s*$`
    (fleet-watch's `MARKER`), else `NULL`.
  - `intakebot_marker`: 1 when the body starts with
    `Filed by intakebot from an accepted business plan`. Define the text once
    here, with the call-site comment `bin/fleet-plan` already carries
    (operator/intakebot `lab/file.py`), and add a test that it equals
    `bin/fleet-plan`'s `INTAKEBOT_MARKER`.
  - `filed_by_user` and `filed_by_name` are read only when `author` is
    `intakebot` and `intakebot_marker` is 1, and only from the second-to-last line
    when the last line is intakebot's own
    `<!-- intakebot-filing: job=… ref=… bp=… v=… -->` comment. That line must
    match, in full:

    ```
    <!-- intakebot-filed-by: user=(usr_[0-9A-HJKMNP-TV-Z]{26}) name=(\S*) -->
    ```

    A line that matches stores the user. The name field is used only when
    it holds nothing but `A-Z a-z 0-9 _ . ~ %`, the only characters hecate
    writes there (it writes `-` as `%2D`). It is then percent-decoded as
    strict UTF-8 and kept only if it is at most 40 characters, holds at
    least one letter, and every character is a Unicode letter, a combining
    mark, a space, or one of `. ' -`. Any other name field, a name that
    fails that rule, and an empty `name=` each store the user and no name.
- **The contract with hecate** is one example body, defined by operator/intakebot
  plan 0030 as `tests/fixtures/lab/filing-body.named.txt`. Copy it to
  `tests/fixtures/fleet-pulls/filing-body.named.txt`: LF line ends, no
  trailing newline, 463 bytes, SHA-256
  `eca9a7f66a2de3165ea0b276f8d454f6d797bf84691bacabaf7b3b7db575e9a0`.

  ```
  Filed by intakebot from an accepted business plan, at `status: ready`. It goes through the same two-reviewer gate as any plan pull request; review findings are worked as follow-ups, not pushed onto this branch.

  Submitted by Zoë O'Neil-Smith.

  <!-- intakebot-filed-by: user=usr_01KA2B3C4D5E6F7G8H9JKMNPQR name=Zo%C3%AB%20O%27Neil%2DSmith -->
  <!-- intakebot-filing: job=job_01KA2B3C4D5E6F7G8H9JKMNPQS ref=pr_01KA2B3C4D5E6F7G8H9JKMNPQV bp=bp_01KA2B3C4D5E6F7G8H9JKMNPQT v=2 -->
  ```

  From that body and author `intakebot`, `parse_body` returns user
  `usr_01KA2B3C4D5E6F7G8H9JKMNPQR` and name `Zoë O'Neil-Smith`. The test that
  reads the fixture asserts its size and hash, and carries a comment naming
  the intakebot path and, if that file is on intakebot `main` when this is built,
  the commit read.
- **Configuration.** `FLEET_PULLS_SOURCE`: on for `~/dev/.fleet`, off for
  any other tree, `0` and `1` override, as `FLEET_CI_SOURCE` works.
  `FLEET_PULLS_BUDGET`: seconds one sweep may spend, default 15. Each
  request times out after 10 s.
- **`sync` never raises** for a missing token, an unreachable forge or a
  page that is not a list. It records the error in `pull_request_sync` and
  returns `{"summary", "failures"}` like the CI source.
- **Two read-only commands.** `fleet-pulls status [--json]` prints the sync
  row, the row count by state and the count of rows with a plan marker.
  `fleet-pulls show REPO NUMBER` prints one row as JSON. Both open the
  database read-only. Exit 0 on an answer, 1 when `show` finds no row, 2
  when the database or the two tables are absent.

### D3. `bin/fleet-collect` runs it

- `SCHEMA` gains the two tables and the index. `DERIVED_TABLES` gains both
  names.
- `_sync_pulls(con)` follows `_sync_ci(con)`'s shape and is called after it,
  so the order of the four existing sources does not change. Its failures
  add to the sweep's exit code the way the CI source's do.

### D4. Specs

- `docs/fleet-db.md`: a "Pull requests (plan 0223)" section with both
  tables, the meaning of every `NULL`, the two settings, the rule that
  nothing may gate on the index, where a person's name ends up (the
  database, its snapshots and the offline copy of them), and what the
  `intakebot` author check does not cover. Add both tables to the derived tier's list
  and to the list of derived tables that outlive a schema bump.
- The declared-behaviour document: a new `bin/fleet-pulls` entry, and the
  fifth source in the `bin/fleet-collect` entry, in that document's own
  style. `tests/test_declared_behaviour.py` must pass, including its egress
  gate.

This plan adds no HTTP route and no screen.

## 3. Boundaries

- **Never store a pull request's body or title**, because a body is free
  text that can hold a credential or a partner's own words, and `fleet.db`
  is read by Lynceus, which is published. Store the derived facts only.
- **Trust the `intakebot-filed-by` comment only from the `intakebot` account, in a
  body that starts with intakebot's marker**, because a pull request opened by
  a session could otherwise carry the same comment and put any name in
  Lynceus's User column. Say in `docs/fleet-db.md` what this does not
  cover: an account with write access can edit the description of a pull
  request intakebot opened, the forge records no editor on the item this
  source reads, and the index cannot tell. The name is a label on the
  owner's console. It is never evidence of who did something.
- **Never read the visible `Submitted by …` sentence**, because it is prose
  for people and hecate may reword it. The hidden comment is the contract.
- **Do not widen the name rule or repair a name that fails it**, because the
  name is typed by a partner and shown in an app. A reader stricter than the
  writer loses a name; a looser one is how markup reaches a screen.
- **Nothing that dispatches, merges, blocks or pages may read these
  tables**, because the ledger is awareness and not authority (SPEC
  Principle 3). fleet-watch keeps its own forge reads, and a collector that
  is behind must never become a silent input to a decision.
- **Do not look a plan's pull request up by commit or by path**, because the
  forge answers 404 for the commit that added a plan on its branch (68 of
  68), and one successful lookup costs more than the whole incremental
  sweep.
- **Do not add an ingest command or a second writer**, because the collector
  refuses a database it did not stamp, and two writers on one schema is the
  failure `bin/fleet-ci`'s docstring describes.
- **Do not bump `SCHEMA_VERSION`**, because the change is additive and a
  bump drops six tables that then rebuild from every transcript on the host.
- **Do not put either table in `DURABLE_TABLES`**, because both can be read
  again from the forge, and the durable tier is for rows nothing else can
  rebuild.
- **Say where a name ends up, and never claim it stays out of backups**,
  because it does not. `bin/fleet-db-snapshot` copies the whole database
  every day with SQLite's backup API (`fleetdb-*.db`, the newest seven
  kept, the path the offline tier collects), and `bin/fleet-snapshot`
  copies the whole file too. Only the logical `.dump/` is limited to the
  durable tables. So `filed_by_name` is in `fleet.db`, in those copies and
  in whatever the offline tier keeps of them. An earlier draft of this
  plan said the opposite (review of #1525). The owner was told the true
  position and accepted it on 2026-11-14: "Keep it in". Do not change
  either snapshot program here.
- **Move `updated_at` only when a fact changed**, because a row stamped on
  every sweep answers "when did this change" with the time of the last
  look, 720 times a day.
- **Skip repositories that are not in `config/repos.conf`**, because the
  token can see repositories the fleet does not manage, and their pull
  requests have no reader here.
- **Do not edit `bin/fleetforge.py`**, because a verb added there owes the
  GitHub backend an implementation that nothing in this plan would use. The
  subclass is the precedent `bin/fleet-ci` set for the same reason.
- **Keep every walk resumable and inside its budget**, because the
  collector runs every 120 s and the CI source may already use 90 s of it.
  The budget bounds the requests this source starts, not the sweep: a
  request in flight and the token helper can run past it. An overrun
  delays the next sweep and nothing else, since launchd runs one collector
  at a time.
- **Do not take the token from `FLEET_TOKEN_CMD` or an admin helper**,
  because the admin token is retired from fleet processes (infra ADR-0003).
- **If plan 0221 has already split the declared-behaviour document, write
  `docs/declared-behaviour/fleet-pulls.md` and edit `fleet-collect.md`
  there**, because 0221's reader reports a gap when both layouts exist. If
  it has not, edit `docs/declared-behaviour.md`. Never create the layout
  that is not on `main`.
- **No test may call the real token helper or the real forge**, because the
  suite runs on opshost, where both exist and answer. Tests pass a fake forge
  and leave `FLEET_PULLS_SOURCE` off.

## 4. Definition of done

**Tests** (`tests/test_fleet_pulls.py`, a fake forge serving fixture pages,
a temporary database built from the collector's `SCHEMA`) prove:

- a first walk cut by the budget after page 2 of 5 resumes at page 3 on the
  next call, loses no row, and ends with `backfill_page` `NULL` and
  `complete_through` at the walk's start;
- a later sweep sends `since` 300 s before `complete_through` and, when
  page 1 holds fewer than `limit` items, sends that one request and no
  second;
- a later sweep cut short by the budget leaves `complete_through`
  unchanged and stores its window, and the next sweep finishes that window
  at the stored page before it asks for a new one;
- a repository added to `repos.conf` after a finished walk starts a full
  walk on the next sweep, its older pull requests are in the index when
  that walk ends, and `backfill_page` is not `NULL` in between;
- `Operator/Example` in `repos.conf` and `operator/example` from the forge
  are the same repository;
- an open pull request that later merges updates `state`, `closed_at`,
  `merged_at` and `updated_at`; reading it again unchanged leaves
  `updated_at` alone;
- an item from a repository outside `repos.conf` writes nothing;
- `parse_body`, one case each: the fixture body with author `intakebot` gives
  the user and the name; the same body with author `implbot` gives
  neither; a body without the marker gives neither; today's body, which
  ends with the `intakebot-filing` comment and has no `intakebot-filed-by` line,
  gives neither; a user id of the wrong shape gives neither; a name of 41 characters, a name with a digit, a name
  with `<`, and bytes that are not UTF-8 each give the user and no name; an
  empty `name=` gives the user and no name; a name field holding a raw `-`
  gives the user and no name; the comment anywhere but the
  second-to-last line gives neither; CRLF line ends parse the same; a
  `Plan:` line is read, and of two the first wins;
- the fixture is 463 bytes with the SHA-256 in D2;
- a sentinel string planted in a body and in a title appears in no column
  of either table;
- a forge that is down, a missing token and a page that is not a list each
  leave the other sources' rows committed, set `error`, and raise nothing;
- an admin token helper is refused;
- the source does not run on a relocated tree unless `FLEET_PULLS_SOURCE=1`;
- `status` and `show` exit 2 on a database without the tables.

Remove, one at a time, the author check, the marker check, the name rule
and the changed-fact check on `updated_at`, and show a test fails for each.

**Shared suites.** `tests/test_config_durability.py` passes with both tables
classified as derived and kept across a schema bump. `tests/test_fleet_ci.py`,
`tests/test_fleet_collect.py` and `tests/test_declared_behaviour.py` pass.

**The schema, by introspection.** On a database the collector just created,
`PRAGMA table_info` shows `created_at` and `updated_at` as `REAL NOT NULL`
on both tables.

**Against the real forge, into a scratch database** (never
`~/dev/.fleet/fleet.db`): create an empty SQLite file, apply the collector's
`SCHEMA`, and call `sync(con)` with `FLEET_PULLS_SOURCE=1` until
`backfill_page` is `NULL`. Then:

- the row count equals the forge's `X-Total-Count` for the same query,
  minus the items of repositories outside `repos.conf`;
- the whole first walk took under 60 s in total (26.8 s measured);
- for every plan file in the Lynceus mirror
  (`~/.local/share/lynceus/plans-mirror/<repo>`), the first-parent commit
  that added it on `origin/main` has a subject of the form
  `Merge pull request '…' (#N) from … into …`, and row `(repo, N)` is
  `merged` with `merged_at` within 60 s of that commit's time. On 2026-11-15
  that held for 567 of 567 plans, with a largest difference of 10 s;
- one more `sync(con)` sends a single request and changes no row.

## 5. Handoff

- The row counts by state, the time the first walk took, and the result of
  the 567-plan check.
- Whether any body carried two `Plan:` lines or a `intakebot-filed-by` comment.
- What to check once the eunomia pin on opshost has this:
  `fleet-pulls status` shows a `succeeded_at` within the last few minutes
  and a `NULL` `backfill_page`. Plan 0224 checks exactly that before its
  own live check.
- That a person's name, when hecate starts sending one, is stored in
  `fleet.db` on opshost, and so in its daily snapshots and the offline backup
  of them. The owner accepted that. Say what the index held at build time
  (no name, unless the rabbits dry run has filed by then).

## 6. Resources

- `bin/fleet-ci`: the pattern for a forge source (`sync`, `_CiForge`,
  `_token`, the per-sweep budget, the read-only commands).
- `bin/fleet-collect`: `SCHEMA`, `DERIVED_TABLES`, `_sync_ci`, `_load_models`.
- `bin/fleet-watch`: `MARKER`, `marked_pr`, `newest_closed_marked_pr`. Read
  only; plan 0193 (PR #1480, open) leases that file.
- `bin/fleet-plan`: `INTAKEBOT_MARKER`. Read only here.
- operator/intakebot `lab/file.py` (`PR_BODY`, `filing_marker`, `AUTHOR`) and
  intakebot plan 0030, which adds the `intakebot-filed-by` comment. A cross-repo
  read: name the path and commit in a call-site comment.
- Shared with in-flight plans: `bin/fleet-collect`, `docs/fleet-db.md`,
  `tests/test_config_durability.py` and `docs/declared-behaviour.md` are
  leased by plan 0220 (PR #1502, open), and plan 0221 will split the
  declared-behaviour document. fleet-watch's overlap check orders these; no
  edge is declared for them.
