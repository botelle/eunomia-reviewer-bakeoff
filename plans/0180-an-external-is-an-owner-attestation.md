---
id: 0180-an-external-is-an-owner-attestation
status: ready
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none to events or leases: depends_on gains plan:<owner/repo>:<id> (a plan done on another repository's main), and external:<slug> is met by a row in a new fleet.db table, dependency_attestation (with its history table dependency_attestation_change), written only by the new bin/fleet-depsd. No event type changes; docs/fleet-db.md lists the tables."
paths:
  - "bin/fleet-watch"
  - "bin/fleet-plan"
  - "bin/fleet-depsd"
  - "bin/fleet-db-migrate"
  - "bin/fleet-merge"
  - "bin/fleet-attest"
  - "tests/test_dependency_attestation.py"
  - "tests/test_plan_dependencies_other_plan.py"
  - "tests/test_plan_dependencies.py"
  - "tests/test_fleet_merge.py"
  - "docs/plan-dependencies.md"
  - "docs/feature-plans.md"
  - "docs/fleet-db.md"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour.md"
  - "plans/0180-an-external-is-an-owner-attestation.md"
depends_on: []
---

# An `external:` is an owner attestation, and a plan can wait for another repository's plan

## 1. Goal

A plan held on `external:<slug>` dispatches once the owner attests the slug,
with no pull request, and a plan held on another repository's plan writes
`plan:<owner/repo>:<id>` and dispatches when that plan reads `done` on that
repository's `main`.

## 2. Deliverables

### What is true on `main` today (2026-11-01)

- `fleet-watch` `_plan_dependency_block` (about line 3884) resolves five forms:
  a bare plan id (this repository), `path:`, `path:<owner/repo>:<path>`,
  `pin:<owner/repo>:<path>` and `owner:<script>.sh`. `external:<text>` returns
  unmet every time. The only way to clear it is a reviewed commit that deletes
  the line.
- On 2026-11-02 five merged plans were blocked on externals whose
  prerequisites were already met, and nothing showed it because no pull request
  was open: lynceus 0015 (deskapp 0001 is `done`) and usagebar 0001 (eunomia
  0146 is `done`), plus eunomia 0113, hosttools 0017 and lynceus 0011. The
  owner: "More PRs for a one line change that should be done automatically."
- No form names a plan in another repository. Writers fall back to an
  `external:` such as `deskapp-0001-deploy-report-and-manifests`, which nothing
  can check.
- `fleet-deps` (plan 0107) and `fleet-stalled` (plan 0170) load
  `_plan_dependency_block` read-only. One definition of "satisfied" serves
  dispatch, the `eunomia/deps` status and the `held` report.
- `fleet-plan lint` accepts `external:` followed by any text, including
  sentences (hosttools 0017).
- `bin/fleet-attest` (plan 0120) is about change-record attestation. It is
  unrelated to this plan.

### D1. `external:<slug>` is met by an owner attestation

- A slug matches `EXTERNAL_SLUG_RE = ^[a-z0-9]+(-[a-z0-9]+)*$`, at most 80
  characters. Define it once, in `bin/fleet-watch`. `fleet-plan` and
  `fleet-depsd` load it from there.
- In `_plan_dependency_block`, an `external:` entry whose text is a slug is
  met when `dependency_attestation` holds a row for that slug. Read it
  read-only (`file:<db>?mode=ro`) from `fleet.db`. The reader in
  `fleet-watch` and the writer in `fleet-depsd` resolve the path through one
  rule: `FLEET_DB` if set, else `<fleet_dir>/fleet.db`, the rule
  `fleet-db-migrate` uses. Otherwise attestations could land in a database
  dispatch never reads, and every slug would stay `unattested` with no
  error. Unmet cases, with these reasons:
  - `unattested`: no row. The detail names the command:
    `owner attests: fleet-depsd attest <slug>`.
  - `store unreadable`: the database or table is missing, locked, or the read
    raised.
  - `not a slug`: the entry is free text. The detail says to rewrite it as
    `external:<slug>`, `owner:` or `plan:`.
- Check every cycle, with no met-cache. A revoke before dispatch must hold the
  plan again.
- The form stays `external` in `plan-blocked`. The existing transition rule
  applies, so the event and the page fire as they do today.

### D2. `plan:<owner/repo>:<id>`, a plan in another repository

- In `_plan_dependency_block`, `plan:<owner/repo>:<id>` is met when the plan
  with front-matter `id: <id>` reads `status: done` on `<owner/repo>`'s
  `main`. Read it through `_plans_for` / `plan_files`, which use the same
  blob-sha cache and per-cycle memo.
- The repository must be in `config/repos.conf`. Unmet cases, with these
  reasons:
  - `unmet`: the repository is not listed, or the plan's status is not `done`;
  - `dangling`: no such plan;
  - `abandoned`;
  - `unreadable`: the repository's `plans/` cannot be read.
- Never met on a guess. Report the form as `plan`.
- Handle `plan:` before the bare-id branch, so it is never looked up as a
  local id.

### D3. `_plan_dependency_blocks`: every unmet entry

- Add `_plan_dependency_blocks(repo, depends_on, plans_by_id, token,
  plan_id=None)`. It returns every unmet entry as a list of
  `(spec, form, reason, detail)`, in declared order.
- `_plan_dependency_block` keeps its short-circuit: it stops at the first
  unmet entry and returns it, exactly as today. Share the per-entry check
  between the two functions; do not build the full list and take its head.
  Building the list would run `owner:` checks and forge reads after the first
  blocker, and write owner-met markers, on every cycle.
- Plan 0181's service reports every hold through it. Nothing else changes in
  this plan.

### D4. `bin/fleet-depsd`: the table owner and the attestation command line

This is a new executable for `/usr/bin/python3` 3.9, standard library only. In
this plan it has no server. Plan 0181 adds `serve`.

- `SCHEMA`, with REAL unix timestamps, all `NOT NULL`:
  - `dependency_attestation`: one row per attested slug, holding current state
    only. Columns: `slug` (PK), `note`, `created_at`, `updated_at`.
  - `dependency_attestation_change`: one row per change. Columns: `id` (a
    ULID, as `fleet-config` mints it), `slug`, `action` (`attest` or
    `revoke`), `note`, `actor`, `source`, `created_at`, `updated_at`.
- One stamp helper, `record_attestation(con, slug, note, actor, source,
  action)`. It writes both tables in one transaction and is the only writer.
  Plan 0181's POST calls it too.
- `fleet-depsd attest <slug> [--note TEXT]`:
  - refuses a slug that fails `EXTERNAL_SLUG_RE`;
  - inserts the row, or updates its note and `updated_at`;
  - records the actor as `cli:<user>` and the source as `fleet-depsd`.
- `attest` and `revoke` refuse, with exit 3 and nothing written, when
  `EUNOMIA_SESSION` is set or the process runs under a dispatched lease. A
  dispatched implementer runs on opshost as the same user, and the implementer
  sandbox is off, so without this check any agent session could clear any
  `external:`.
- `fleet-depsd revoke <slug>`: deletes the row and records a `revoke` change.
  Revoking an absent slug exits 1 and writes nothing.
- `fleet-depsd attestations [--json]` lists the current rows, with the latest
  change's actor for each.
- Add `("fleet-depsd", "fleet-depsd")` to `fleet-db-migrate` `OWNERS`.

### D5. Lint and graph (`bin/fleet-plan`)

- At `ready` and `draft`, an `external:` entry that fails
  `EXTERNAL_SLUG_RE` is an error. The message points to `owner:` for a step
  a script can check, and to `plan:` for another repository's plan. A `done`
  or `abandoned` plan is not checked, because its edges never gate again.
- `plan:<owner/repo>:<id>` is an error in each of these cases:
  - it is malformed;
  - it names a repository outside `config/repos.conf`;
  - it names this repository (use the bare id);
  - `plans/<id>.md` is absent on that repository's `main`. Read it the way
    `_owner_script_on_main` reads: a 404 is an error, and an unreadable forge
    does not guess.
- `_plan_id_deps`, `_unreachable_ids` and `graph` treat `plan:` the way they
  treat a cross-repository `path:`. It is not a local node and not a D5
  blocker.

### D6. The enforcing list

- Add `bin/fleet-depsd` and `launchd/org.eunomia.fleet-depsd.plist` to
  `ENFORCING` in `bin/fleet-merge` and `bin/fleet-attest`. The two sets must
  stay equal (`tests/test_fleet_attest.py`).
- In `tests/test_fleet_merge.py`, the expected size goes from 11 to 13.
- Add both names to `docs/fleet-merge.md`. The plist does not exist yet;
  plan 0181 adds it.

### D7. Docs

- `docs/plan-dependencies.md`:
  - the `plan:` form;
  - the new meaning of `external:<slug>`, and the "What `external:` means"
    section rewritten. The attestation is a row with a history row, not a
    deleted line.
  - Slugs are global: one attestation clears every plan in any repository
    that cites that slug. Recommend `<repo>-<plan>-<fact>` names.
- `docs/feature-plans.md`: the `external:` bullet changes to match.
- `docs/fleet-db.md`: the two tables and their owner.
- `docs/declared-behaviour.md`: a `bin/fleet-depsd` entry with exits and
  writes, and `fleet-watch`'s new unmet reasons.

### D8. Tests

`tests/test_dependency_attestation.py`, with a temporary `fleet.db` from
`SCHEMA`:

- an unattested slug is unmet `unattested`, and its detail names the command;
- `attest` makes it met on the next call;
- `revoke` makes it unmet again, and nothing caches the earlier met result;
- a free-text entry is unmet `not a slug`, even when a row with that exact
  text exists;
- a missing database and a missing table are each unmet `store unreadable`,
  never met. There is no "locked" case: `fleet.db` is WAL, so a read-only
  reader still sees committed rows during a write;
- `attest` with `EUNOMIA_SESSION` set exits 3 and writes nothing;
- with `FLEET_DB` set, the reader sees what `attest` wrote;
- `attest` refuses a bad slug and writes nothing;
- `attest` twice gives one `dependency_attestation` row and two change rows,
  with `cli:<user>` as the actor;
- revoking an absent slug exits 1;
- `fleet-db-migrate` on a scratch database creates both tables. Check
  `created_at` and `updated_at` on both by `PRAGMA table_info`, not by
  reading `SCHEMA`;
- lint: a free-text `external:` is an error at `ready` and `draft`, and is
  not checked at `done`.

`tests/test_plan_dependencies_other_plan.py`, with the forge stubbed:

- `plan:` is met at `done`;
- it is unmet when the plan is `ready`, `dangling` when absent, `abandoned`
  when abandoned, and `unreadable` on a 5xx listing;
- it is unmet when the repository is not in `repos.conf`;
- a bare id keeps its meaning;
- `_plan_dependency_blocks` returns every unmet entry in order, and
  `_plan_dependency_block` returns its first;
- lint: this repository is an error, an unknown repository is an error, an
  absent plan is an error, and an unreadable forge is not an error.

In `tests/test_plan_dependencies.py`, rename
`test_external_dependency_never_auto_satisfies` to
`test_external_dependency_unattested_is_unmet`. Point it at a temporary
`fleet.db`, so no test reads the host's.

## 3. Boundaries

- **Keep one definition of "met", in `_plan_dependency_block`.** *Why it
  matters:* `fleet-deps`, `fleet-stalled`, and plan 0181's service all load
  it. A second resolver in `fleet-depsd` would let dispatch and the
  `eunomia/deps` status disagree about the same plan, and neither
  disagreement would page (plan 0107 §3).
- **`fleet-watch` reads the attestation table itself. It never asks a
  process.** *Why it matters:* SPEC Principle 2 says "a reader must never have
  to ask a process for the fleet's state". A dispatch gate that depended on a
  daemon answering would also fail closed every time the daemon restarts.
- **A free-text `external:` is never met, even when a row with that exact text
  exists.** *Why it matters:* a sentence cannot be attested without someone
  copying it exactly. Treating it as unmet with a `not a slug` reason pushes
  the owner to the one-line rewrite. Accepting it would make the lint rule
  optional.
- **Every ambiguous read is unmet**: an unreadable store, an unreadable
  `plans/`, or a repository missing from `repos.conf`. *Why it matters:* a
  false met dispatches onto a missing prerequisite, unattended. This is the
  same direction 0159 and 0167 took.
- **The command line is cooperative, not adversarial, protection.** *Why it
  matters:* `fleet.db` is writable by the user every session on opshost runs
  as. Refusing under `EUNOMIA_SESSION` stops a dispatched agent that runs our
  own tooling honestly (SPEC Principle 5). It does not stop one that writes
  the table directly. The same is already true of the `autonomy` setting in
  the same file.
  - Do not describe the command line as owner-only in docs or messages. The
    honest claim is that agent sessions are refused, and the change table
    records each write.
  - Clearing an `external:` used to need a commit merged by `operator`. After
    this plan it needs a host write. That trade was the owner's decision on
    2026-11-02, made to end one-line pull requests.
- **Do not cache a met attestation.** *Why it matters:* unlike `owner:`, an
  attestation can be revoked, and a revoke before dispatch must hold the plan
  again. The read is one local SELECT.
- **No new event type.** *Why it matters:* the event set is closed in
  `fleet-emit`, `fleet-events`, SPEC and `test_event_type_sync.py`. The change
  table already records who attested what and when. Losing `fleet.db` holds
  plans again (fail-closed), and `fleet-db-snapshot` is the backup.
- **No `created_by` or `updated_by` on `dependency_attestation`.** *Why it
  matters:* the change table carries the actor. A `last_`-style actor column on
  the row is one overwritten cell that looks like an audit trail
  (`design-a-table`).
- **Lint the slug shape at `ready` and `draft` only.** *Why it matters:* a
  `done` or `abandoned` plan's edges never gate again, and failing them would
  demand pull requests on closed history.
- **Do not edit plans in other repositories, and do not migrate today's
  externals here.** *Why it matters:* they are outside this lease. The handoff
  lists what each becomes.
- **Do not add the server, webhook, API or wake here.** *Why it matters:*
  plan 0181 builds those on this table. This plan is useful by itself: one
  `fleet-depsd attest` clears a held plan at the next cycle. Keeping the
  network surface out keeps this diff reviewable in one sitting.
- **Do not name anything `fleet-attest`.** *Why it matters:* that program
  (plan 0120) attests change records. Sharing the word would send a reader to
  the wrong file.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_dependency_attestation.py
   tests/test_plan_dependencies_other_plan.py tests/test_plan_dependencies.py
   tests/test_fleet_merge.py tests/test_fleet_attest.py` passes with
   `pytest-randomly`.
2. `python3 bin/fleet-plan lint plans/*.md` reports no new problems on any plan
   on `main`.
3. `FLEET_DB=$(mktemp -d)/f.db python3 bin/fleet-db-migrate` exits 0, and the
   two tables are present. Paste the `.schema` lines in the PR body.
4. A full `pytest` run shows no new failures.

## 5. Handoff

Record in the PR body what each of today's five externals should become. Do
not edit them here.

| plan | today | becomes |
|---|---|---|
| lynceus 0015 | `external:deskapp-0001-deploy-report-and-manifests` | `plan:operator/deskapp:0001-deploy-to-edgehost` (done today, so it clears at once) |
| usagebar 0001 | `external:eunomia-0146-fleet-credits-built-and-pinned` | `pin:operator/eunomia:bin/fleet-credits` ("built and pinned" means the pin, not `main`). It is at the eunomia pin's HEAD today, so it clears at once. |
| usagebar 0001 | `external:anthropic-admin-key-in-keyvault-and-fetch-anthropic-admin-key-helper-installed` | unchanged: a 78-character slug that the owner attests. `owner:` would need a new hosttools script with a read-only `--check`, because `seed-anthropic-admin-key.sh` has none on `main` today. |
| eunomia 0113 | `external:0113-d3-evidence-recorded` | unchanged: already a slug, and "each round meets step 4's overlap rule" is a judgement. The owner attests it once the six round files are on `main`. |
| hosttools 0017 | `external:the owner ran the hosttools 0016 pilot …` | `external:hosttools-0016-pilot-run-from-deskapp`. It records an observation of a manual run, which no script can re-check. |
| lynceus 0011 | `external:eunomia-mopsus-handled-flag-and-list` | unchanged slug for now: no eunomia plan or file exists for it yet. Once one is filed, `plan:operator/eunomia:<id>`. |

Also record:

- The hosttools pin `~/.local/share/pins/hosttools` was missing on opshost on
  2026-11-01. Every `owner:` edge stays unmet until
  `fleet-pin-advance --create-missing` creates it.
- The owner can attest with `fleet-depsd attest <slug>` on opshost as soon as
  this merges and the eunomia pin advances. The lynceus tap waits for plan
  0181 and the lynceus sibling plan.
- In `docs/plan-dependencies.md`, the slug namespace is global. Record that
  decision there.

## 6. Resources

- `bin/fleet-watch`: `_plan_dependency_block`, `plan_files`, `_plans_for`,
  `conf_repos`, `_resume_request_db_path`, `_report_blocked`.
- `bin/fleet-plan`: `_lint_forge_deps`, `_owner_script_on_main`,
  `_plan_id_deps`, `_unreachable_ids`, `graph`.
- `bin/fleet-config`: `SCHEMA` and the ULID minting, which are the patterns
  for D4.
- `bin/fleet-db-migrate` `OWNERS`; `bin/fleet-merge` and `bin/fleet-attest`
  `ENFORCING`.
- Plans 0039, 0107, 0159, 0167 and 0170; ADR-0019; the `design-a-table`
  conventions.
- Plan 0181 builds the service on this plan's table and on
  `_plan_dependency_blocks`.
