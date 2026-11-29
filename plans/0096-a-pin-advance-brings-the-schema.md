---
id: 0096-a-pin-advance-brings-the-schema
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: one new CLI and a post-advance step; no event types, no Principle change"
paths:
  - "bin/fleet-db-migrate"
  - "bin/fleet-pin-advance"
  - "docs/fleet-db.md"
  - "tests/test_fleet_db_migrate.py"
  - "tests/test_fleet_pin_advance.py"
  - "plans/0096-a-pin-advance-brings-the-schema.md"
depends_on: []
---

# A pin advance brings the database schema with it

## 1. Goal

When the eunomia pin moves to new code, every table that code reads exists in
`fleet.db` before anything reads it. No reader is left refusing a store only
because nothing has written to it yet.

## 2. Deliverables

Measured on opshost, 2026-09-28:

- **Plan 0085 merged a new table and a strict reader, and no host had the
  table.** `fleet-config`'s `resolve_repo_setting` opens `fleet.db` read-only
  and raises `ReadFailed` when `repo_setting` is missing (`bin/fleet-config`
  ~line 462). That is correct: answering `builtin` for an unreadable store
  would loosen the review bar silently. But only `connect()`, a write path,
  creates the table (~line 320). Nothing had written a repo setting on opshost,
  so every review failed with `no such table: repo_setting` once talos began
  asking. The schema was created by hand to unblock it.
- **The collector does not cover it either.** `fleet-collect` calls
  `reconstruct_repo_setting`, and that returns before `executescript` on a
  host with no repo-scoped ledger events (`bin/fleet-config` ~line 679).
- **Schema ownership today** (all `CREATE TABLE IF NOT EXISTS`):
  - `fleet-config` owns `fleet_setting`, `repo_setting` and their `*_change`
    tables;
  - `fleet-models` owns `repo_model` and `repo_model_change`, and its reader
    raises `NotConfigured` on an absent table (~line 473);
  - `fleet-reviews` owns `review` and `model_price`, plus `_migrate()`;
  - `fleet-collect` owns its derived tables under `PRAGMA user_version`, and
    rebuilds them itself on every sweep;
  - mopsus creates `review_probe` and `resume_request` inline, at write time.
- **There is no migrate, init or install step anywhere.** After a verified
  checkout, `fleet-pin-advance`'s `_do_advance` (~line 197) emits and pages,
  and does nothing else.

**D1. `bin/fleet-db-migrate`.**
- It loads each schema owner by path (`fleet-config`, `fleet-models`,
  `fleet-reviews`) and applies that owner's own `SCHEMA` constant, plus
  `fleet-reviews`'s `_migrate()`, in one connection to `lib.fleet_dir() /
  "fleet.db"`. It respects `FLEET_DB` as those tools do.
- It never restates a `CREATE TABLE` of its own. Each owner's constant is the
  source, so a table added to an owner is migrated with no change here.
- It prints one line per owner: `ok <owner> (<n> tables)`, or `FAILED
  <owner>: <error>`. It exits 0 only if every owner succeeded.
- A missing `fleet.db` is created. The tools above already create it on a
  write, so this adds no new behaviour, only earlier timing.
- `--dry-run` lists the tables that would be created and changes nothing.

**D2. `fleet-pin-advance` runs it after a verified advance of the eunomia pin.**
- After `_do_advance`'s HEAD check succeeds, and only for a pin whose origin
  is `operator/eunomia`, it runs `<pin>/bin/fleet-db-migrate` as a program from
  the pin just checked out. Never from `BIN`: the advancer may be older code
  than the pin it just moved.
- **Success:** nothing more is paged; the existing "Pin advanced" page stands.
- **Failure:** it sends one page, `Pin advanced but schema migrate failed:
  <first FAILED line>`, and keeps the advance, which is verified and
  reviewed. The page says that readers of the new tables will refuse until
  it is fixed.
- The other pins (`techne`, talos's `~/agent`) run nothing: they do not carry
  this tool, and talos owns its own tables.

**D3. Docs.** `docs/fleet-db.md` gains a "Schema" section:
- the owner list above;
- that `fleet-db-migrate` is the install step on a new host;
- that a pin advance runs it;
- that an owner adding a table needs nothing else.

## 3. Boundaries

- **Only `CREATE ... IF NOT EXISTS`, and each owner's existing `_migrate`.
  Never `DROP`, `ALTER` a column away, or `DELETE`.** *Why it matters:*
  `fleet.db` holds the settings ledger and the review record, and a
  migrate that could lose rows would be run automatically on every advance.
  Additive DDL is the only kind that is safe to run unattended.
- **Do not touch `fleet-collect`'s schema or `PRAGMA user_version`.** *Why it
  matters:* the collector owns its derived tables under a version scheme that
  refuses a newer database and rebuilds an older one (`bin/fleet-collect`
  ~line 1046). A second writer to that version would break the rule the scheme
  exists to hold, and the collector already migrates itself.
- **Do not create talos's tables (`review_attempt`, talos's `review` writes).**
  *Why it matters:* talos owns them and creates them itself. A copy of its
  DDL here would drift from its code, which is the cross-repo gap that failed
  every review on 2026-09-28.
- **Do not change mopsus's inline tables in this plan.** *Why it matters:*
  moving `review_probe` and `resume_request` into a `SCHEMA` constant means
  editing `bin/mopsus`, which plans 0094 and 0095 lease. Their readers
  tolerate absence today. Name them in the handoff as the next owner to
  convert.
- **Never loosen a strict reader to make a fresh host work.** *Why it
  matters:* `resolve_repo_setting` refuses an unreadable store so that a
  missing table cannot silently mean the default bar (plan 0085 §3). The fix
  for a fresh host is that the table exists, which is this plan.
- **Run the pin's copy, not the advancer's.** *Why it matters:* the advancer
  runs from the pin it may be advancing, as code loaded before the checkout.
  The schema that matters is the new commit's.
- **A migrate failure never un-advances the pin.** *Why it matters:*
  `fleet-pin-advance` never moves a pin backwards. The commit was reviewed and
  merged. The failure is paged and fixed forward.

## 4. Definition of done

- **A fresh database.** `fleet-db-migrate` on an empty `FLEET_DB` exits 0 and
  creates every table in the three owners' `SCHEMA` constants.
  `fleet-config get review_bar --repo operator/x --json`, run as a program,
  then returns `builtin` `high`. Without the migrate it refuses with `no such
  table: repo_setting`. That is the discriminating pair.
- **Idempotent.** Running it twice changes nothing, and the second run's
  `sqlite_master` is identical to the first's.
- **Data survives.** A database with a `repo_setting` row and a `review` row
  keeps both, byte for byte, across a migrate.
- **No restated DDL.** The test adds a table to a copy of one owner's `SCHEMA`
  and checks that the migrate creates it with no change to
  `bin/fleet-db-migrate`.
- **`--dry-run`** lists the missing tables and leaves `sqlite_master`
  unchanged.
- **Failure.** An owner whose `SCHEMA` fails to execute makes the run exit
  non-zero, with its `FAILED` line. The other owners are still applied.
- **Pin advance:**
  - advancing a stub eunomia pin runs the pin's `bin/fleet-db-migrate`, not
    `BIN`'s;
  - advancing a stub non-eunomia pin runs nothing;
  - a failing migrate pages once, with `schema migrate failed`, and the pin
    stays advanced.
- **`fleet-collect` untouched.** `PRAGMA user_version` is the same before and
  after a migrate.
- `python3 -m pytest tests/` passes.

## 5. Handoff

Record the first advance that created a table on a live host: which tables,
and on which host. Name mopsus's `review_probe` and `resume_request` as the
next inline tables to move into a `SCHEMA` constant. Also name any other tool
found creating tables outside `SCHEMA`.

## 6. Resources

- `bin/fleet-config`: `SCHEMA` ~line 213, `connect()` ~line 320,
  `resolve_repo_setting` ~line 462, `reconstruct_repo_setting` ~line 671.
- `bin/fleet-models`: `SCHEMA` ~lines 136–149, `connect()` ~line 282, the
  read-only reader ~line 473.
- `bin/fleet-reviews`: `SCHEMA` ~lines 98–121, `_migrate` ~line 341.
- `bin/fleet-collect`: `SCHEMA_VERSION` ~line 64, the version check
  ~lines 1046–1058.
- `bin/fleet-pin-advance`: `_do_advance` ~line 197.
- The 2026-09-28 incident: eunomia#637, talos#114, plan 0095.
