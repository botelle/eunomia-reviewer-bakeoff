---
id: 0036-dispatch-state-is-queryable
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-collect"
  - "tests/test_fleet_collect.py"
  - "docs/fleet-db.md"
  - "plans/0036-dispatch-state-is-queryable.md"
depends_on: []
---

## 1. Goal

A reader can ask `fleet.db` which plan dispatches exist, what phase each reached,
and which have stopped progressing — without opening a flat file. Today that
state exists only as per-lease logs and a ledger nothing ingests, so no dashboard
can show a stuck job.

## 2. Deliverables

**D1 — the event ledger is ingested.** `bin/fleet-collect` line 11 currently
declares `~/dev/.fleet/events.jsonl` as a source and says *"not built yet"*.
Build it: an `event` table carrying the v0.2 record, idempotent across the
10 MB rotation and its timestamped archives.

**D2 — the orchestrator run logs are ingested.** `<work root>/logs/<lease>.log`
carries the phase stream the ledger does not: `start`, `routed`, `resumed`,
`verified`/`unverified`, `ci-waiting`, `ci-resolved`, `review-round`,
`review-approved`, `steward-start`, `steward-end`, `workspace-failed`,
`session-refused`, `branch-cleared`. A `dispatch_phase` table holds them.

**D3 — a `dispatch` view per lease** giving repo, plan id, current phase, the
timestamp of that phase, the PR number once known, and the terminal outcome if
any. This is the row a dashboard renders.

**D4 — implementer cost and memory land as columns.** `implementer-exit` already
carries `seconds`, `peak_rss_mb`, `orch_rss_mb`, `rss_samples`. Parse them.

**D5 — `docs/fleet-db.md`**: the schema, what each source can and cannot answer,
and which questions need the forge rather than the DB.

**D6 — tests** covering: rotation and archive replay produce no duplicates; a
partially-written final line is skipped and picked up next run; an unreadable log
is reported, not silently absent; every phase name above round-trips.

**D7 — "why did this run die, and where is its log" is one query.** The failed
`dispatch` row carries the terminal reason, the run-log path and the transcript
path from the `plan-failed` detail, plus `rc`, `timed_out` and `seconds` from
`implementer-exit`. Added 2026-09-12 (owner: "every time you have to manually
check a log, add a plan to create an API to do the same work"), from the ares
0001 failure that day: every one of those fields was already written — the event
carried `reason: "implementer timed out after 90 min; process group killed"` with
both paths, and the run log was six lines — and a session still spent twenty
minutes reading a 3.4 MB transcript, a launchd job plist and a lease file to
re-derive them. The data was never missing; there was no way to ask for it.

## 3. Boundaries

**The ledger is awareness, not authority — ingesting it must not change that.**
Nothing automated may read these tables to decide anything; they exist to be
looked at. *Why it matters:* Principle 3 says the log is awareness, not
authority, and a queryable log is far more tempting to gate on than a flat file.
The moment a dispatcher consults `fleet.db`, a collector that is behind — or a
host where it was never installed — becomes a silent input to control flow.

**Do not add event types.** `EVENT_TYPES` is a closed v0.2 set and additions
require a SPEC PR. The phase stream must be read from the run logs that already
exist, not by teaching the orchestrator to emit twenty new events. *Why it
matters:* the closed set is what makes an event record mean the same thing to
every reader; growing it to serve one dashboard trades that for convenience, and
the data is already being written.

**Absent must not look like zero.** Every source reports whether it could be read
and why not; an unreadable log yields a row saying so, never an empty phase list.
*Why it matters:* `operator/lynceus` already wrote this rule down for exactly this
data — an empty list renders as a calm idle fleet, which is a different claim
from "I could not tell", and collapsing them is how a dashboard is trusted while
blind. Two consumers reading the same tables must not disagree about it.

**Re-redact; do not trust the writer.** Run-log lines pass `redact_transcript`
before `RunLog` writes them. The collector must redact again on read. *Why it
matters:* "structured facts only" is a discipline held by another program, and a
collector that assumes it inherits every future bug in that program — into a
database that is queried, joined and rendered, which a flat file is not.

**The collector writes its own DB and nothing else.** No file under
`~/dev/.fleet/` is created, moved, truncated or rotated by this code. *Why it
matters:* the fleet tree is live state that running orchestrators and the watcher
depend on; a reader that also writes there can corrupt a run it is only meant to
observe, and rotation in particular is `fleet-emit`'s under its own lock.

**Ingestion is resumable and never destructive.** A run that dies mid-file leaves
the DB consistent and the next run continues; re-ingesting a whole archive is a
no-op. *Why it matters:* the `ingest` table already exists for this and already
carries an `error` column — the pattern is established, and a collector that
needs a clean DB to be correct will be run against a dirty one.

## 4. Definition of done

- `python3 -m pytest tests/ -q` passes, including D6.
- A single query answers: dispatches whose latest phase is older than N minutes
  and is not a terminal phase. Run it against the live DB and show the output.
- speakhush `0002-voice-tile-actually-listens` and `0003-contact-and-message-intents`
  — both stranded on 2026-09-09 and rescued 2026-09-10 — appear with their real
  phase history, including the `--001` runs that died and the `--002` resumes.
- Ingesting the same events file twice changes no row count.
- `~/dev/.fleet` is byte-identical before and after a collection run, except for
  files the collector owns.
- **D7:** one query returns, for `operator/ares` `0001-ranged-standoff-core`
  (2026-09-12), the reason `implementer timed out after 90 min; process group
  killed`, `timed_out` true, `seconds` 5400, and both the run-log and transcript
  paths — without opening either file. Show the output.

## 5. Handoff

Record whether `dispatch` is a table or a view, and why. Record the exact rule
used for "terminal phase", and note that `steward-end` is terminal while
`review-approved` is not — the gap between them is where a PR waits for a human,
which must not read as stuck.

## 6. Resources

- `bin/fleet-collect` — the `active` source, declared and unbuilt
- `bin/fleet-emit` — `EVENT_TYPES`, `ROTATE_BYTES`, the archive naming
- `bin/orchestrator` — `RunLog`, `run_log_path`, every `log.note` call site
- `operator/atlas` `fleet.py` — the existing reader, and the tables it expects
- `operator/lynceus` `README.md` — "Absent must not look like zero"
