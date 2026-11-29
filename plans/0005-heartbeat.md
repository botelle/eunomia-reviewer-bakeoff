---
id: 0005-heartbeat
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-heartbeat", "bin/fleet-status", "bin/fleet-claim", "bin/fleetlib.py", "docs/takeover.md", "tests/test_fleet_heartbeat.py", "tests/test_fleet_claim.py"]
depends_on: [0003-fleet-claim]
---

> **Abandoned 2026-09-09 — the work is done, but not by the fleet.**
> Every path this plan declares already exists on `main`; it was built by hand
> before the orchestrator could dispatch anything, and no marked PR ever closed
> the plan. `done` would be the wrong word: it reads as "the fleet produced
> this", and the fleet did not. `abandoned` says the honest thing — do not
> dispatch this — without claiming credit.
>
> This matters because `status: ready` is what the watcher acts on. Left as it
> was, arming merge-ignition would have sent an implementer to rebuild working
> code. The text is kept for its reasoning, which is still the record of why
> the thing was built.

# Heartbeats + the takeover runbook (roadmap row 4)

## 1. Goal
Session liveness becomes a measured fact (an mtime the Stop hook maintains) instead
of an inference from `activated`, and a human picking up a dead session's work has a
written procedure instead of an improvisation.

## 2. Deliverables
- **`bin/fleet-heartbeat`** — invoked by the Claude Code **Stop hook** after every
  turn. Reads the hook's JSON on stdin for `session_id` (hooks don't inherit a
  session's shell exports), falls back to `EUNOMIA_SESSION`, and touches
  `sessions/<sid>/hb`. Installation is documented, not performed by CI: one entry in
  `~/.claude/settings.json` beside the workspace-autosync hook.
- **Off-opshost path**: on hosts that don't hold the ledger, the touch rides
  `ssh opshost` — through the ControlMaster channel, mandatorily.
- **`docs/takeover.md`** — the successor's procedure: observe (`fleet-status`),
  claim (`fleet-claim --takeover`), reconstruct (the lease's `status.md`, the PR
  thread), continue or abandon. Written for the person arriving mid-incident.
- **Row-3 review findings** (revbot 1493, deferred here by its own
  suggestion): the status-marker TOCTOU; `--assign` losing its stdout id on emit
  failure; the dead `_ID_RE`; a hand-edited non-int `ttl_minutes` crashing the whole
  status sweep; the misleading `--next` mismatch message.

## 3. Boundaries
- **The hook must never break a session or add felt latency.** It always exits 0 —
  a heartbeat failure is telemetry lost, never a turn lost — and does all its work
  in single-digit milliseconds locally. Failures are appended to a log file, not
  stderr (Stop-hook stderr can surface into the user's terminal).
- **The hook only touches; it never writes lease files, never emits events.** A
  per-turn hook that emits would flood the log and make the busiest session the
  loudest; liveness is the mtime, full stop (SPEC §Heartbeat: heartbeats never
  rewrite the ledger).
- **Off-opshost invocations must reuse a ControlMaster channel** (`ssh -o
  ControlMaster=auto -o ControlPersist=...`): a per-turn fresh TCP connection is the
  2026-08 TIME_WAIT incident again — 90k connections killed TCP on opshost. If no
  master is available the hook gives up silently (exit 0) rather than dialing.
- **The TOCTOU fix re-derives under the lease lock before marking.** `fleet-status`
  derives orphanhood lock-free for *display*, but the marker+event write happens
  only after re-deriving under that lease's lock — otherwise a takeover racing the
  sweep gets a spurious `lease-orphaned` and a stale marker that suppresses the next
  genuine one (demonstrated in review 1493).
- **A malformed lease field degrades that ROW, never the sweep.** One hand-edited
  `ttl_minutes: "lots"` must not blind fleet-status to every other lease.
- **`--assign` prints the lease id before attempting the emit** — the ledger write
  is the authority and has already happened; losing the id from stdout because the
  *log* append failed turned a working grant into an unusable one.
- **The takeover runbook never instructs automation.** It is a procedure for a
  human (or a human-spawned successor); nothing in it may be cron-able as written —
  Principle 4 stays load-bearing.

## 4. Definition of done
- Hook fed hook-style JSON on stdin: touches `sessions/<sid>/hb`, exits 0.
- Hook with no stdin and no env: exits 0, touches nothing, logs nothing to stderr.
- Hook with an unwritable fleet dir: exits 0, nothing on stderr — the log lives in
  that same dir, so its append also fails, silently by contract.
- A second invocation advances the mtime (observed via `fleet-status` liveness).
- TOCTOU: with a takeover racing the status sweep (real subprocesses), no spurious
  `lease-orphaned` is emitted for the taken-over lease and no stale marker remains.
- `--assign` with an unwritable events log still prints the lease id, exits
  non-zero, and the lease file exists.
- A lease with `ttl_minutes: "junk"` shows as a warned row; every other row still
  reports; exit 0.
- `--next` mismatch message no longer claims "outside fleet-claim" unconditionally.
- `_ID_RE` either used (validate lease-id args before pathing) or gone.
- `docs/takeover.md` exists and its commands are copy-paste runnable against a
  scratch fleet dir (verified in a test that executes each fenced command).
- `python3 -m pytest tests/ -q` green on system 3.9.

## 5. Handoff
Record: why the hook is touch-only and always-exit-0; the ControlMaster mandate and
the incident behind it; why display-derivation is lock-free but marking is not; the
install step (settings.json) and how to verify the hook is actually firing
(`fleet-status` liveness advancing while a session works).

## 6. Resources
- lease: branch `feat/heartbeat`, paths as in front matter. No sims, no services.
- Install touches `~/.claude/settings.json` on opshost — documented, human-applied.
