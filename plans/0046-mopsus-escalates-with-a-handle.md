---
id: 0046-mopsus-escalates-with-a-handle
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/mopsus"
  - "config/mopsus.conf"
  - "launchd/org.eunomia.mopsus.plist"
  - "docs/mopsus.md"
  - "tests/test_mopsus.py"
  - "plans/0046-mopsus-escalates-with-a-handle.md"
depends_on:
  - "path:docs/fleet-db.md"
---

# A failed dispatch arrives with everything needed to act on it

## 1. Goal

When a dispatch fails, the page carries a **handle**: an identifier that opens a
session already holding the plan, the failure and the run log — so deciding what
to do costs a command instead of an investigation.

**Named for the Argo's seer**, who read the signs and told the crew what they
meant — and, the owner's version, because it mops up after the processes that
leaked. Keep both: the pun is what anyone will actually remember six months from
now, and a name people remember is a name they use correctly.

Deliberately not `ancaeus`, the helmsman who succeeded Tiphys: that name sits
beside `operator/tiphys` and a runbook would eventually confuse the two, which is
the collision `lynceus` was named to avoid.

## 2. Deliverables

### What already exists, and what does not

A failed dispatch already records everything a brief needs. Measured
2026-09-13 from the `dispatch` view:

```
repo  plan_id  failure_reason  failure_log  failure_transcript  rc  timed_out
```

Both real failures carry it — `operator/ares 0001-ranged-standoff-core`
("implementer timed out after 90 min; process group killed") and
`operator/eunomia 0045-ci-logs-ingested-and-served` ("plan text carries credential
shapes"). So this is an **assembly** problem, not a collection one.

What does not exist is anything that *decides*. A failure emits `plan-failed`,
pages, deliberately does not release its lease, orphans, and stops — the
surface-once-never-respawn path. The owner is the decider, and the page gives
them a sentence.

**D1 — `bin/mopsus`, a separate process.** Never part of `fleet-watch`. The
watcher is the fleet's dispatch thread — the Swing EDT, the Node event loop —
and the one rule is that it checks and moves on. Anything requiring effort runs
elsewhere. Its own launchd unit, on its own cadence.

**D2 — a brief per failed dispatch**, composed from the row above: repo, plan id,
lease, branch, failure reason, `rc`, `timed_out`, seconds, the PR number if one
exists, the tail of the run log, and **paths** to the full log and transcript.

**D3 — the page carries a handle.** Short enough for a phone notification: what
failed, why in one line, and the handle. Not the brief.

**D4 — `mopsus <handle>` opens a session holding the brief.** That is the whole
capability: it makes the owner's decision cheap. It decides nothing itself.

**D5 — `config/mopsus.conf`, per repo, with three modes named and one built.**

| mode | behaviour | this plan |
|---|---|---|
| `escalate` | compose a brief, page with a handle, act never | **built** |
| `mechanical` | classify by failure reason, requeue known-transient classes, escalate the rest | named, not built |
| `triage` | a model reads the failure and chooses | named, not built |
| `off` | nothing | built (trivially) |

**`escalate` is the default**, and that is safe *because mode 3 takes no
autonomous action*. It enriches a page that already fires. The two modes that
**act** — `mechanical` and `triage` — default off and are out of scope here; the
conf must parse them and refuse them with "not built yet" rather than silently
treating them as `escalate`.

**D6 — `docs/mopsus.md`** and **D7 — tests**, below.

## 3. Boundaries

**Mopsus never acts, in this plan.** No `respawn` comment, no push, no close, no
lease release, no retry. *Why it matters:* the owner's stated risk for the later
modes is that triage burns tokens, and the general risk is an automated retry
loop on a failure that will fail again. Shipping the harmless mode first means
the acting modes are added against a record of what a human actually chose —
which is the evidence for whether a table or a model is warranted at all. A mode
that acts, shipped now, would have no such record to be judged against.

**Never inside `fleet-watch`.** *Why it matters:* the watcher is the dispatch
thread, and the property that makes the fleet debuggable is that it checks and
moves on. Composing a brief means reading a log file and a database; that is
effort, and effort in that loop is time between a merged plan and a spawned
orchestrator. This is also why "nothing automated acts on staleness" is a
consequence rather than a preference — a dispatch thread cannot be the thing
that decides a lease is dead.

**Reference the transcript; never inline it.** *Why it matters:* the
orchestrator writes transcripts 0600 and **deliberately outside the fleet tree**
(SPEC Principle 6). Copying one into a brief that lands in `~/dev/.fleet/` moves
it inside that boundary and changes its permissions, undoing a decision made on
purpose. The run log is already redacted and may be excerpted; the transcript is
a path.

**The page must survive being a phone notification.** *Why it matters:* it
arrives over ntfy today and through angelia's APNs payload tomorrow, and both
truncate. A page that needs scrolling to reach the handle has lost the handle.
One line of cause, then the handle.

**One brief per failure, not one per cycle.** *Why it matters:* mopsus runs on a
timer over a `dispatch` view where a failed row stays failed forever. Without an
idempotence key it re-pages every cycle, which is the "48 rows a day" lesson
`check_pins` already learned and the fastest way to make a channel ignored.

**Do not re-derive failure classification here.** *Why it matters:* `dispatch`
already carries `failure_reason`, `rc` and `timed_out` because plan 0036 put them
there. A second interpretation in mopsus would drift from the orchestrator's, and
two components disagreeing about why a run died is worse than either being wrong
alone.

## 4. Definition of done

- A brief for `operator/ares 0001-ranged-standoff-core` names the timeout, the
  90-minute bound, `timed_out`, and the paths to its log and transcript.
- A brief for `operator/eunomia 0045-ci-logs-ingested-and-served` names the
  credential-shape refusal — a failure that never reached an implementer, so the
  brief must be correct when there is no transcript at all.
- `mopsus <handle>` opens a session whose context contains the brief.
- Running mopsus twice produces **no second page** for the same failure.
- `config/mopsus.conf` set to `mechanical` or `triage` **refuses by name** with
  "not built yet", and does not fall back to `escalate`.
- A repo absent from the conf gets the default, and the default is `escalate`.
- The page is under the length a phone notification shows, asserted rather than
  eyeballed, with the handle in the visible portion.
- No transcript content appears in any brief — asserted, since the tempting
  implementation is to include it.
- `python3 -m pytest tests/test_mopsus.py -q` passes.

## 5. Handoff

Record what the owner actually chose for each escalated failure — retry, ignore,
or fix by hand. That record is the input to deciding whether `mechanical` needs a
model at all, and without it the later modes are guesses.

Record whether the run-log tail was the right excerpt. The error is usually at
the end, but the credential-shape refusal happens before anything runs, so a
fixed tail may be the wrong window for the class of failure that never started.

## 6. Resources

- `docs/fleet-db.md` and the `dispatch` view — every field D2 assembles
- `bin/orchestrator` `record_page` / `notify` — the page path this extends,
  and `~/dev/.fleet/pages.jsonl`, which already spools every page durably
- `bin/fleet-orphans` — the surface-once-never-act tool whose discipline this
  follows
- [ADR-0009](../docs/adr/0009-a-lane-may-have-a-supervisor.md) — optional roles
  whose default is none, which is the shape `mechanical` and `triage` take later
