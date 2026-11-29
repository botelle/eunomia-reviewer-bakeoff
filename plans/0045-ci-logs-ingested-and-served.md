---
id: 0045-ci-logs-ingested-and-served
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-ci"
  - "bin/fleet-collect"
  - "docs/fleet-db.md"
  - "tests/test_fleet_ci.py"
  - "plans/0045-ci-logs-ingested-and-served.md"
depends_on:
  - "path:docs/fleet-db.md"
---

# CI results are ingested and served, like every other fleet source

## 1. Goal

`fleet.db` carries what the fleet's CI did — every task, and the output of the
ones that failed — so "why is this build red" is a query, the same way "what is
this dispatch doing" became one in plan 0036.

*Re-cut of the closed #365, which spent three review rounds arguing about
redaction regexes and never asked how much data this is or where it should live.*

## 2. Deliverables

### The shape of the problem, measured first

| | |
|---|---|
| task logs on cihost | **2,679** |
| total, compressed | **27 MB** |
| largest single log | 155 KB compressed |
| `fleet.db` today | **54 MB** |

Storing every body roughly **doubles the database**, to carry output for runs
that succeeded and that nobody will ever read. That fact decides the design
below, and no amount of care about *what* is in those logs substitutes for
asking whether they belong in there at all.

Source of the data, on cihost, where Forgejo runs:

```
/opt/homebrew/var/forgejo/data/actions_log/<owner>/<repo>/<shard>/<task-id>.log.zst
```

### D1 — `ci_task`: metadata for every task, from the API

`/api/v1/repos/{owner}/{repo}/actions/tasks` returns: `id`, `name`,
`run_number`, `head_branch`, `head_sha`, `event`, `display_title`, `status`,
`workflow_id`, `url`, `created_at`, `updated_at`, `run_started_at`.

Store those **plus `repo`**, which is not in the response — it is in the request
path, so a row built strictly from returned fields cannot say which repository it
belongs to.

`name` is load-bearing too: this repo's own CI is a two-label matrix,
`tests (cihost)` and `tests (cihost-linux)`, so without it two tasks per push are
indistinguishable.

There is **no `conclusion`** and no completion timestamp; `status` carries the
result.

### D2 — `ci_log`: bodies for failures only

A body is stored only when `status` is not a success. Metadata answers *what ran
and what happened*; the body only answers *why did it fail*, and that question is
never asked of a green run.

Stored compressed, with a per-log cap recorded in the row so a truncated capture
is visible as truncated rather than looking complete. **Never store a log the
collector could not fully read** — record the failure and its reason instead.

### D3 — a query surface, because ingesting without serving is half the job

`fleet-ci` answers, without SQL:

- the failing tasks for a repo, newest first
- one task's stored body
- which tasks have no body and why (not failed, unreadable, over cap)

This is the deliverable #365 never had. A table nobody can query from a terminal
gets queried by nobody.

### D4 — the join to `dispatch`, on the key that exists

The `dispatch` view has no sha column, and `event.sha` is only ever populated by
hand. The orchestrator writes **8-character prefixes** in run-log facts —
`ci-waiting`, `ci-resolved`, `ci-none`, `ci-timeout`, `ci-unreadable`,
`review-dispatch`, `review-round`. So:

```sql
substr(ci_task.head_sha, 1, 8) = json_extract(dispatch_phase.detail_json, '$.sha')
```

then lease → `dispatch`, qualified by repo. A task with no matching dispatch is
still a row.

### D5 — `docs/fleet-db.md` gains a fourth source

Same honesty as the other three: what it can answer, what it cannot.

### D6 — tests

Re-running produces no duplicates; a missing log file yields a row saying so; a
green task gets metadata and no body; the shape table in §4 is covered.

## 3. Boundaries

**`fleet-ci` is a source inside `fleet-collect`, not a second writer.** *Why it
matters:* `fleet-collect` refuses to run when `PRAGMA user_version` exceeds its
`SCHEMA_VERSION` and drops a fixed table list on rebuild. A standalone writer
stamping its own version stops every existing source from ingesting on every
120-second tick, with one line in `collect.log` to show for it. One schema owner.

**Redact what is stored, against the §4 shape table.** *Why it matters:* a build
log is the fleet artifact most likely to contain a credential, and `fleet.db` is
read by atlas and by lynceus, which is published. The shape table is the
contract; whichever patterns satisfy it are an implementation detail. **None of
the fleet's three existing definitions is a superset of the others** — the conf
omits 40-hex deliberately, `_SECRETISH` omits `AKIA`, the PEM header and `hvs.`,
and `_SECRETISH`'s keyword branch fires only when a variable name *ends in* one
of its keywords, so `AWS_SECRET_ACCESS_KEY=` passes all of them. Storing only
failures shrinks this surface; it does not remove it.

**Runs on opshost. One ssh per collector cycle, no master.** *Why it matters:* the
ledger is on opshost and the logs are on cihost, and nothing opens an opshost→cihost
master. macOS `net.inet.tcp.msl` is 15000 ms so TIME_WAIT is 30 s, against a
120-second cycle: 0.25 sockets in TIME_WAIT on average, 720 dials a day. The
2026-08 incident was ~90,000. A master is not warranted, and needing more than
one connection per cycle is a different change rather than a stretch of this one.

**Decompress with `/opt/homebrew/bin/zstd` by absolute path.** *Why it matters:*
launchd and ssh both give a PATH with no brew, so `command -v zstd` reports
missing for an installed tool; and the pinned interpreter is `/usr/bin/python3`
(3.9.6) with no `zstandard` module, which does not reach the stdlib until 3.14.
Both plausible routes fail for different reasons.

**Absent must not look like zero.** *Why it matters:* a table whose purpose is
"why did it fail" must never answer "no rows" when it means "I could not read
it". An older `fleet.db` without these tables is normal on a host whose pin has
not advanced.

**Nothing automated may gate on these tables.** *Why it matters:* SPEC Principle
3 — the ledger is awareness, not authority. A collector that is behind must not
become a silent input to control flow.

**Do not read Forgejo's database, and do not use the admin token.** *Why it
matters:* the task list is available from the normal API and the logs are files.
Reading Forgejo's sqlite couples this to an internal schema that upgrades without
warning, and the admin PAT is retired from fleet processes (infra ADR-0003).

## 4. Definition of done

- `fleet-ci` ingests `operator/lynceus` and a query returns its two tasks — run 1
  `failure`, run 2 `success` — with a body for the first and none for the second.
- That body contains the two errors that actually failed it: the missing 120x120
  icon and the missing `CFBundleIconName`.
- **`operator/ares` task 467** (155 KB compressed, the largest on the host) either
  ingests or is recorded as over-cap with its size. Not silently skipped.
- Re-running immediately adds no rows.
- A task whose log file is absent yields a row naming the path, and no `ci_log`.
- D3's three queries answer from a terminal, without SQL.
- **Every shape below is proven redacted by its own test:**

  | shape | example |
  |---|---|
  | 40-hex PAT | `Authorization: token <40 hex>` |
  | keyword assignment | `TOKEN=…` |
  | non-keyword-suffix assignment | `AWS_SECRET_ACCESS_KEY=…` |
  | AWS key id | `AKIA…` / `ASIA…` |
  | PEM private-key header **and a body line** | the standard `BEGIN`/`END` armour, spelled out in the test fixture rather than here |
  | OpenBao token | `hvs.…` |
  | basic auth | `Authorization: Basic …` |
  | vendor tokens | `ghp_…`, `xox…`, `sk-…`, JWT |

- One test asserts the stored text carries the **rule name and not the matched
  span**.

**The examples above are deliberately described rather than spelled.** The first
cut of this plan wrote the PEM armour literally, and `bin/orchestrator` refused
to dispatch it: *"plan text carries credential shapes ['private-key'] — refusing
to build a prompt from it"*. That guard is correct and should not be worked
around — a plan is prompt input, and prompt input holding credential-shaped text
is exactly what it exists to stop. Put the literals in the test fixture, which is
code, and keep them out of the plan, which is a prompt.
- `docs/fleet-db.md` describes four sources.

## 5. Handoff

**Record the failure ratio and the resulting size.** 2,679 tasks exist; the
design assumes failures are a small fraction. If they are not, the cap and the
retention need revisiting before this grows into the thing §2 argued against.

Record how far back `actions_log` retains files. If Forgejo prunes them, this
table has the same floor problem the transcript data has, and `fleet-db.md`
should say so rather than implying full history.

## 6. Resources

- #365 — the closed first cut, and its review threads
- `docs/fleet-db.md` — the three-source table this extends
- `bin/fleet-collect` `_SECRETISH`, `config/secret-patterns.conf`,
  `bin/fleet-leak-watch` `FINDINGS` — the three partial definitions §3 refers to
- `launchd/org.eunomia.fleet-collect.plist` — `StartInterval` 120 and the
  `/usr/bin/python3` pin
