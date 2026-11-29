---
id: 0063-the-configuration-has-a-second-copy
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-models"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "bin/fleet-collect"
  - "bin/fleet-snapshot"
  - "bin/fleet-reviews"
  - "launchd/org.eunomia.fleet-snapshot.plist"
  - "tests/test_repo_models.py"
  - "docs/fleet-db.md"
  - "SPEC.md"
  - "tests/test_config_durability.py"
  - "plans/0063-the-configuration-has-a-second-copy.md"
depends_on:
  - "path:bin/fleet-models"
---

# The only state with no second copy gets one

> **Done, in two pull requests.** #470 built D1 (`repo-model-changed`), D4's
> snapshot verb, D5's unit, D6 and D7. Plan 0076 built what #470 left — the call
> to `reconstruct_repo_model` from `fleet-collect` (D2), WAL at every open (D3),
> the logical dump (D4a), and the two named table sets with their completeness
> test (D4b) — because its lane is 0063's and 0063 carried a `Plan:` marker the
> watcher could never redispatch. `done` because every deliverable now ships and
> the fleet built both halves; `abandoned` is reserved for a plan dropped.
> One deviation: `DERIVED_TABLES` is a named set in `fleet-collect` beside the
> rebuild's drop tuple, not a hoist of it — the tuple stays a literal because
> `tests/test_repo_models.py` and `tests/test_fleet_config.py`, outside 0076's
> lane, read it as one; a test ties the two together.

## 1. Goal

Per-repo model configuration survives the loss of `fleet.db` — derivable from the
append-only ledger, and present in a daily snapshot the offline tier can collect.

## 2. Deliverables

### Why this one is different from everything else on the machine

The estate's shape, and where each thing's second copy lives:

| kind | home | second copy |
|---|---|---|
| code | git / Forgejo | every clone, and the forge |
| secrets | keyvault | vault snapshot to nashost |
| plans | each repo's `plans/` | git |
| PR state, approvals | the forge — **the authority** | the forge |
| fleet **history** | `fleet.db` | rebuilt from transcripts, the ledger and run logs |
| **per-repo model config** | `fleet.db` | **none** |

Plan 0048 put `repo_model` and `repo_model_change` in `fleet.db` deliberately, and
kept them out of `fleet-collect`'s drop tuple so a schema bump cannot erase them.
That protects against a rebuild. It does not protect against losing the file.

And the file has no backup. `backup/dr-snapshot.sh` in `operator/infra` — the
attended weekly encrypted-drive rotation, built 2026-09-06 — stages ssh keys,
signing keys and the recovery bundle, and **does not mention `fleet.db`**.

The history half of that loss is recoverable; `fleet-collect` rebuilds it from
three on-disk sources. **The configuration half is derivable from nothing**, and
per 0048's own precedence chain a missing `default` row makes a dispatch *stop*
rather than guess — loud, but stopped.

**D1 — `repo-model-changed`, a new event type**, emitted by `bin/fleet-models`
on every write, carrying repo, position, ordinal, old and new runner, **old and
new `disabled`**, and the actor.

*The `disabled` pair is not optional:* removal in plan 0048 is a soft delete —
the row stays and `disabled` flips — so an event carrying only the runner cannot
tell an enable from a disable. D2 would rebuild a table that **looks** right,
with a disabled reviewer switched back on, while reporting success. `events.jsonl` is append-only and is already a `fleet-collect` source, so
this makes the configuration **derivable** rather than merely backed up. Added to
the closed set in `fleet-emit`, `fleet-events` and `SPEC.md` together —
`tests/test_event_type_sync.py` already refuses two out of three.

**D2 — `fleet-collect` reconstructs `repo_model` from those events** when the
table is absent, and says it did. A derived rebuild that silently disagrees with
a surviving table is worse than no rebuild, so it reconstructs **only** into an
absent table and reports any row it would have changed.

**D3 — WAL.** `fleet.db` is `journal_mode: delete` today, so a writer blocks
readers — `collect.log` has already recorded `database is locked` twice, and the
lynceus API reads the same file while `fleet-collect` writes every 120s. One
`PRAGMA journal_mode=WAL`, set at open by every writer, permanent once set.

**D4 — extend and schedule `bin/fleet-snapshot`, which already exists.** It
snapshots with `VACUUM INTO` — a read lock, a defragmented copy, and no
half-committed transaction — runs `PRAGMA integrity_check` and **discards the
snapshot if it fails**, and rotates with `--keep`, default 7. It is already
named in `operator/infra` `runbooks/dr-plan.md` item 2 as a crown-jewels member.

*An earlier revision of this plan specified a new `bin/fleet-db-snapshot` doing
exactly that.* `file-a-plan`'s first check is "does the work already exist", and
I did not run it. **What is missing is not the tool — it is a schedule and a
logical layer.**

**D4a — the logical dump**, which is the new part: one file per **durable**
table. Small, diffable, readable when you want to know what your configuration
used to say, and the layer that survives a move off SQLite.

**D4b — `DERIVED_TABLES` and `DURABLE_TABLES`, both named, and the test is a
completeness check.**

*An earlier revision derived `durable = schema − DERIVED_TABLES`, which makes the
classification test a tautology:* every new table is durable by construction, so
it is silently dumped and CI stays green. The guarantee I claimed did not exist.

Two explicit sets instead, with one test asserting **`tables == DERIVED ∪
DURABLE`, disjoint, nothing left over**. A new table belongs to neither, so the
suite fails until somebody decides. `DERIVED_TABLES` is hoisted out of
`fleet-collect`'s drop tuple so there is one definition rather than a regex over
source.

**D5 — a launchd unit** running `fleet-snapshot` daily, in the shape
`fleet-orphans` already uses. **The tool has never been scheduled** — there is no
`org.eunomia.*snapshot*` in `~/Library/LaunchAgents`, so every snapshot this
fleet has taken was taken by hand.

**D6 — `docs/fleet-db.md` names the snapshot path** so the offline tier can
collect it. Staging it in `infra`'s `dr-snapshot.sh` is a **separate change in
that repository** and is named here rather than reached for.

**D7 — `tests/test_config_durability.py`.**

## 3. Boundaries

**The snapshot uses the online backup API, never a file copy.** *Why it matters:*
`fleet-collect` writes every 120 seconds, so a `cp` has a real chance of catching
a write mid-flight and producing a file that opens fine and is missing rows. A
torn backup that restores is worse than a backup that fails, because nothing
reports it.

**D2 reconstructs into an absent table only.** *Why it matters:* the tempting
version replays the ledger over whatever is there and "heals" it. If the table
survived and the ledger is incomplete — a write that predates D1, an events file
rotated away — that replay would silently revert configuration to an older state.
Absent-only means a reconstruction is always a restore, never an edit.

**This plan does not change `infra`.** *Why it matters:* `dr-snapshot.sh` is
attended, runs against an encrypted drive, and is in a repository with its own
review. A change to the DR chain made from here would land unreviewed by the
people who own that chain. D6 publishes a path; infra decides to collect it.

**The logical dump is not the restore path, and the docs must not imply it is.**
*Why it matters:* it holds the durable tier only. A restore from it alone yields
a database with configuration and no history, which looks healthy and is missing
everything `fleet-collect` would have rebuilt — and `fleet-collect` only rebuilds
from transcripts and logs that a lost machine no longer has. The physical layer
restores; the logical layer is for reading, diffing and porting.

**`tests/test_repo_models.py` moves with the hoist.** *Why it matters:* it
asserts the drop tuple by regex over `fleet-collect`'s source, so hoisting the
tuple to a constant breaks it — and it is **plan 0048's** test, not plan 0050's,
a misattribution an earlier revision of this plan carried. It is in the lane
because this change is what invalidates it.

**Do not back up `fleet.db` from inside `fleet-collect`.** *Why it matters:* the
collector is the writer. A backup verb in the writer runs while it holds the
database, and the first failure mode is the collector blocking on itself. A
separate unit on its own schedule has no such relationship.

**`repo-model-changed` records what changed, never a secret.** *Why it matters:*
this event names runners and positions, which are fine — but the same file
carries every other event and is read by `fleet-events`, which is not a redacting
reader. A future config key holding a credential must not ride this path, and the
event's schema says so rather than leaving it to the next author.

**WAL is set by writers at open, not by a one-off `PRAGMA` on the live file.**
*Why it matters:* journal mode is persistent, so a hand-run pragma appears to fix
it and then a restored-from-snapshot database arrives in `delete` mode with
nothing to set it again. Setting it at open makes it true of every copy.

## 4. Definition of done

- `fleet-models set` writes a `repo_model_change` row **and** a
  `repo-model-changed` event; the three declarations of `EVENT_TYPES` agree, by
  the existing `tests/test_event_type_sync.py`.
- **Dropping `repo_model` and running `fleet-collect` reconstructs it** to the
  same rows **including `disabled`**, asserted over a history containing a set,
  a disable and a re-enable.
- With `repo_model` **present** and the ledger disagreeing, `fleet-collect`
  changes nothing and **reports** the disagreement.
- `fleet.db` opens in WAL: `PRAGMA journal_mode` returns `wal` after any writer
  has run, and a reader can read while a writer holds a transaction — asserted
  with two connections, not assumed.
- `fleet-db-snapshot` produces a file that opens and carries the same
  `repo_model` rows **while a writer is mid-transaction**, asserted by holding
  one open during the backup.
- **Adding a table to the schema fails the suite until it is classified.**
  Asserted by creating a table in a fixture and confirming the completeness test
  fails, then passes once it is named in either set. The test reads
  `sqlite_master` filtered to `type='table'` with `sqlite_%` excluded, so the
  `dispatch` view and SQLite's internal tables never read as unclassified.
- `DERIVED` and `DURABLE` are **disjoint**; a table named in both fails.
- `DERIVED_TABLES` has **one definition in code**: no module other than
  `fleet-collect` names those six as a group, asserted by grepping `bin/` and
  `tests/`. `docs/fleet-db.md` lists them for a reader and is deliberately out
  of that grep's scope, which the assertion states rather than discovers.
- Snapshots rotate: the count stays bounded and the newest is the newest.
- The unit's plist passes `plutil -lint` **and** `plistlib.load`.
- `docs/fleet-db.md` names the snapshot path and states which tables are durable
  versus derived.
- `python3 -m pytest tests/test_config_durability.py -q` passes.

## 5. Handoff

Record whether the ledger reconstruction was ever used, and whether it matched.
It is the cheaper half of this plan and the one most likely to rot unexercised —
a restore path nobody has run is the failure this fleet keeps re-learning.

Record what else ends up in the durable tier. The answer to "where does
site-specific configuration live" is now "a table in `fleet.db`", and the second
and third such table will arrive without a plan like this one unless the pattern
is written down where the next author looks.

## 6. Resources

- `plans/0048-a-repo-chooses-its-models.md` — the tables, and the drop-tuple
  boundary this extends
- `bin/fleet-collect` — the three sources, the drop tuple, and `SCHEMA_VERSION`
- `operator/infra` `backup/dr-snapshot.sh` and `runbooks/dr-plan.md` row 8 — the
  offline tier that D6 hands a path to
- `tests/test_event_type_sync.py` — why D1 touches three files at once
