---
id: 0094-a-usage-limit-holds-the-fleet
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "two new event types, quota-closed and quota-opened, join the event list; Principle 4 is unchanged (the requeue in D5 is ADR-0012's existing exception)"
paths:
  - "bin/fleet-quota"
  - "bin/fleet-watch"
  - "bin/mopsus"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "docs/declared-behaviour.md"
  - "docs/mopsus.md"
  - "docs/quota-gate.md"
  - "tests/test_fleet_quota.py"
  - "plans/0094-a-usage-limit-holds-the-fleet.md"
depends_on: []
---

# A usage limit holds the fleet, and a reset lets it go

## 1. Goal

The fleet records one piece of state for the subscription's usage limits: a
**gate** per scope (`session`, `weekly`, and a single model such as Fable).
While the session or weekly gate is closed, `fleet-watch` dispatches nothing
new. Once evidence shows the limit has reset, the gate opens, and work that a
limit stopped before it began is requeued.

## 2. Deliverables

Measured on opshost, 2026-09-28:

- **The session limit was hit twice in one day**, at 05:29Z and 13:32Z. Both
  times a sweep of reviews started from one session was running (four at a
  time, outside `dispatch_cap`). The two limits were the same account's, so
  interactive sessions and fleet work shared them.
- **Nothing held the work that followed.** After 05:29Z, 44 review runs each
  failed within seconds because `xargs` kept starting them. Their retries were
  run by hand.
- **Two plans died with nothing to recover them.** eunomia 0085 was dispatched
  at 05:42Z and lynceus 0017 at 06:22Z. Both implementers died after 2–5 s on
  `API 429 … You've hit your session limit · resets 3:10am`, with no work
  done. mopsus classed both as `quota`. `quota` is not in
  `RETRYABLE_CLASSES` (`bin/mopsus` ~line 384), because a limit fails
  identically until it resets. Neither left a PR, so `respawn` had nothing to
  comment on. Both waited thirteen hours for a manual `fleet-release --force`.
- **Plan 0090 probes on a timer.** It retries a review stopped at the limit
  after a probe answers, and it probes once per `review_probe_minutes`
  (`_probe_due`, ~line 1062), whether or not the reset could have happened
  yet.
- **The reset time is already known, from two sources:**
  - the CLI's own message names it: `resets 11:20am (America/New_York)`;
  - UsageBar's `~/Library/Application Support/UsageBar/latest.json` on opshost
    gives, per scope, `percent` and `resetsAt` under
    `accounts.<label>.quotas.{session,weekly,fable}`. Its `dataAsOf` is the
    time of observation.
- **`resetsAt` is not reliable on its own.** On 2026-09-27 at about 21:30Z,
  the weekly and Fable meters dropped from 83% and 100% to near 0. `resetsAt`
  said 2026-09-29 16:00Z both before and after the drop. A gate that waited
  for that timestamp would have held the fleet two days too long.

**D1. `bin/fleet-quota`, the gate's only writer.**
- State lives in a `quota_gate` table in `fleet.db`, one row per scope:
  `scope`, `state` (`closed`/`open`), `closed_at`, `resets_at` (nullable),
  `closed_by` (`meter`, `stop`), `evidence` (what closed it: a lease id, a
  `review_attempt` row id, or `meter`), `opened_at`, and `opened_by` (`meter`,
  `probe`, `owner`).
- **Scopes.** They are `session`, `weekly`, and `model:<bucket>`:
  - `<bucket>` is UsageBar's quota key for a model, today only `fable`;
  - a model id maps to a bucket when the id's family token (the second
    hyphen-separated segment of `claude-<family>-…`, e.g. `fable` in
    `claude-fable-5-1`) equals the key;
  - a model id whose family has no UsageBar key maps to no model scope.
- **Subcommands:**
  - `fleet-quota observe` reads `latest.json`.
  - `fleet-quota close <scope> --resets-at <iso|-> --by stop --evidence <id>`
    closes one scope.
  - `fleet-quota open <scope> --by owner` is the owner's override. It is
    recorded like any other transition.
  - `fleet-quota check [--scope S]` exits 0 when open, 75 when closed and 1
    when unknown. On a closed scope it prints `closed <scope> until <resets_at
    or unknown>`.
  - `fleet-quota status --json`.
- **`observe`** treats a snapshot as **fresh** when its `dataAsOf` is under 30
  minutes old, taken from `dataAsOf`, never from `generatedAt` or the file's
  mtime. For each scope in a fresh snapshot:
  - `percent >= 100` closes the gate, `by meter`, with `resets_at` taken from
    `resetsAt`;
  - `percent < 100` opens it, `by meter`, **only if the snapshot's `dataAsOf`
    is later than the gate's `closed_at`**. A meter reading taken before a
    stop says nothing about that stop.

  A stale, missing or unparseable snapshot changes nothing.
- **One stop closes once.** `close` with evidence that has already closed this
  scope, or evidence dated before the scope's last `opened_at`, changes
  nothing. A stop that happened before a reset cannot undo it.
- **Transitions and pages.** Each transition emits `quota-closed` or
  `quota-opened`: scope, by, evidence, `resets_at`, and `percent` when there is
  one. For `session` and `weekly` it also sends one page, through
  `bin/orchestrator`'s `notify()`/`record_page()` as mopsus does:
  - on close: `fleet held: <scope> limit, until <time|unknown>`;
  - on open: `fleet released: <scope> reset (<by>)`.

  A write that does not change the state emits nothing and pages nothing. The
  page is tied to the transition row, so no second record of what was paged
  is needed.

**D2. Where the gate is closed and observed.**
- `fleet-watch`'s `cycle()` runs `observe` first. That is a local file read
  and one database write, before any forge read.
- **An implementer stop.** When mopsus classifies a failure as `quota`, it runs
  `close` before composing the brief, with `--evidence <lease id>`:
  - the scope is `weekly` when the reason names a weekly limit, and `session`
    otherwise;
  - `--resets-at` is parsed from the reason's `resets <time> (<zone>)`: the
    time of day in that zone, resolved to its **first occurrence after the
    failure's own timestamp** (the terminal phase's `dispatch.current_phase_ts`).
    An unparseable time gives `-`.
- **A review stop.** When mopsus reads a `review_attempt` row with outcome
  `quota`, it closes `model:<bucket>` for that row's model, with `--evidence
  review_attempt:<rowid>`, and never `session` or `weekly`. A model with no
  bucket closes nothing. A review stopped by the account-wide limit is also
  seen by the meter or by an implementer stop. Guessing `session` from a
  review stop would hold all dispatch on what may be one model's limit.

**D3. A closed session or weekly gate holds dispatch.**
- While either is closed, `cycle()` dispatches nothing new. That covers both
  the primary scan and `orphan_sweep`'s respawn and resume spawns.
- Housekeeping, pages and pin checks still run.
- The summary line says `held: <scope> closed until <resets_at|unknown>`.
- A closed `model:*` gate does not hold dispatch (§3).

**D4. mopsus probes when a reset is due, for every closed gate.**
- mopsus's sweep probes each closed gate that is due, through the existing
  `run_probe` (`dispatch-review.py --probe-limit --model <id>`):
  - **The probe model.** `model:<bucket>` uses the stopped attempt's model.
    `session` and `weekly` use `claude-sonnet-5`, a named constant in
    `bin/mopsus`: a pinned id (ADR-0013 §3) whose family has no bucket of its
    own, so its answer reflects only the account-wide limits.
  - **When.** A gate with a known `resets_at` is due at `resets_at` plus 2
    minutes and not before, and after that every `review_probe_minutes`. A
    gate with no `resets_at` is due every `review_probe_minutes`.

  This covers a `session` gate closed by an implementer stop when no review is
  queued, and a stale meter: neither leaves a gate with no opener.
- A probe that answers opens the gate it was run for, `by probe`.
- A probe that errors in any other way opens nothing (ADR-0016 §3).
- The owner can always open a gate with `fleet-quota open` (D1).

**D5. A `quota` failure with no work is requeued once the gate opens.**
- **Held, not paged-and-forgotten.** Today `sweep()` skips every lease already
  in `state["leases"]` (`bin/mopsus` ~line 811). A `quota` failure is recorded
  there as `{"held": <scope>}`. It is escalated once, with its brief carrying
  `held:      <scope> closed until <time>`, and is then re-read on **every**
  sweep while it stays held.
- **The requeue.** On the first sweep that finds its gate open, mopsus
  requeues it exactly as ADR-0012 §1 does for its retryable classes:
  - it emits `plan-requeued` first, then runs `fleet-release --force`;
  - it counts against `retry_limit`;
  - and, as ADR-0012 §1 requires, no marked PR exists.

  It then replaces the `held` entry with `{"requeued": true}`.
- **At `retry_limit`**, or when any ADR-0012 condition fails, the entry becomes
  an ordinary paged entry, with the reason on the brief.
- `quota` joins `RETRYABLE_CLASSES` only through this gate condition, never
  unconditionally.

**D6. Events, docs and spec, together.**
- `quota-closed` and `quota-opened` join `EVENT_TYPES` in `bin/fleet-emit` and
  `bin/fleet-events`, SPEC.md's event list and `docs/declared-behaviour.md`.
  They change together, as `tests/test_event_type_sync.py` requires.
- `docs/quota-gate.md` states D1–D5 and the exit codes of `fleet-quota check`,
  for one-off scripts: stop on 75, and do not start another run.
- `docs/mopsus.md` gains the D4/D5 changes.

## 3. Boundaries

- **Never open a gate on text or on the clock.** *Why it matters:* the reset
  time in a CLI message is the backend's wording, and `resetsAt` was wrong by
  two days on 2026-09-27. Only a fresh meter below 100, or a probe the model
  answers, opens a gate. Text and `resetsAt` may close a gate, or schedule the
  first probe, because both are the safe direction: they hold work, they do
  not spend.
- **Every closed gate has an opener that does not need the meter.** *Why it
  matters:* a gate closed by a stop, with UsageBar stale or gone, would
  otherwise hold all dispatch indefinitely. D4's probe runs for every closed
  gate, and `fleet-quota open` is the owner's way out.
- **A stale or missing meter never closes or opens anything.** *Why it
  matters:* UsageBar has run for three days on a dead grant while reporting
  fresh (fixed 2026-08-17). Freshness comes from `dataAsOf`, and a gate that
  cannot be judged stays as it is. With no meter at all, the fleet behaves
  exactly as it does today.
- **Hold all dispatch on a closed session or weekly gate, not just some
  routes.** *Why it matters:* the runner and credential are chosen inside the
  orchestrator, after the watcher spawns it (`routed runner=… credential=…` in
  the run log). The watcher cannot know which routes use the subscription, so
  it holds them all. A non-subscription route waiting a few hours is cheap. A
  subscription route burning a lease on a 429 is what this plan exists to
  stop.
- **A model gate does not hold dispatch, and never switches models.** *Why it
  matters:* implementers do not use the Fable quota. A review stopped by it is
  plan 0090's retry case. ADR-0016 §5 forbids moving a review to another model
  because one is exhausted, and ADR-0013 makes the reviewer configuration, so
  a Fable-exhausted week is the owner's choice: wait, buy credits, or switch
  in lynceus.
- **Do not read UsageBar's credential or call Anthropic's API.** *Why it
  matters:* UsageBar holds its own OAuth grant (single-use refresh tokens), and
  a second reader could strand it. `latest.json` is the published output, and
  it is the only thing read.
- **D5 is ADR-0012's existing exception, not a new one.** *Why it matters:*
  ADR-0012 §1 admits a class whose evidence shows that no session produced
  work. The `before any work` 429 is that evidence. `quota` was left off the
  list only because a retry fails identically until the reset. The open gate
  is what removes that reason. A `quota` failure *after* work began is never
  requeued.
- **Do not change how a limit stop is recorded.** *Why it matters:* talos's
  `review_attempt` rows and the orchestrator's `failure_reason` are the
  sources. This plan only reads them.

## 4. Definition of done

- **`observe`:**
  - A fresh snapshot with `session` at 100 closes `session`, with `resets_at`
    set, and emits one `quota-closed`.
  - The same snapshot again emits nothing.
  - A fresh snapshot at 6 opens it and emits one `quota-opened`.
  - A snapshot whose `dataAsOf` is 31 minutes old, a missing file and a
    malformed file each change nothing.
- **`resetsAt` is not a reset.** A closed gate whose `resets_at` has passed,
  with a fresh meter still at 100, stays closed.
- **A holding cycle:** with `session` closed, `cycle()`:
  - spawns nothing, from the scan or the sweep;
  - prints `held: session closed until …`.

  Across two cycles and three `observe` calls, exactly one "fleet held" page is
  sent.

  Opening the gate lets the next cycle dispatch.
- **Closing from a failure reason:** the reason `session ended on a backend
  error before any work: API 429 after 2s — You've hit your session limit ·
  resets 3:10am (America/New_York)` closes `session`, with `resets_at` at
  07:10Z on that date. A reason naming a weekly limit closes `weekly`.
- **A meter reading from before the stop does not open the gate.** A `session`
  gate closed by a stop at T stays closed on a fresh snapshot at 90% whose
  `dataAsOf` is before T. A snapshot at 90% dated after T opens it.
- **One stop closes once.**
  - The same `review_attempt` row, read on ten sweeps, closes its scope once.
  - After a meter open, that row does not close the scope again.
  - A stop dated before the last open changes nothing.
- **A review stop closes only its model's scope.** A `review_attempt` quota row
  for `claude-fable-5-1` closes `model:fable`, and never `session`, with the
  meter stale or absent. A row for a model with no bucket closes nothing.
- **Bucket mapping:** `claude-fable-5-1` maps to `model:fable`, and
  `claude-sonnet-5` to no scope. A fresh meter with `fable` below 100, dated
  after the close, opens `model:fable`.
- **Resolving the reset time:** a `resets 3:10am (America/New_York)` reason on
  a failure at 2026-09-28T23:30Z resolves to 2026-09-29T07:10Z, never to
  2026-09-28T07:10Z.
- **D4:**
  - With `resets_at` 10 minutes ahead, no probe runs. At `resets_at` + 2
    minutes, one does, and an answered probe opens the gate `by probe`.
  - A `session` gate closed by an implementer stop, with no review queued and
    no `latest.json`, is still probed, using `claude-sonnet-5`, and opens when
    that probe answers.
  - `fleet-quota open session --by owner` opens it, and records `owner`.
- **D5:** a `quota` `before any work` failure:
  - is escalated once, with a `held:` line, while the gate is closed;
  - is re-read on the sweeps that follow, although it is already in
    `state["leases"]`;
  - is requeued (`plan-requeued`, then released) on the first sweep after the
    gate opens;
  - is bounded by `retry_limit`;
  - is not requeued when a marked PR exists.

  A `quota` failure after work began is never requeued.
- **`fleet-quota check`** exits 0, 75 and 1 in the three states.
- `python3 -m pytest tests/` passes, including `test_event_type_sync.py` and
  `test_declared_behaviour.py`.

## 5. Handoff

Record the first time the gate holds the fleet: the scope, how long it was
closed, what opened it (meter or probe), and how many dispatches it held.
Against it, record 2026-09-28's cost without a gate: 44 review runs that failed
in seconds, and two plans stranded for thirteen hours.

Name any one-off script that still runs past a closed gate. `fleet-quota check`
is opt-in for scripts, and whether a harness should enforce it is the next
decision.

## 6. Resources

- The `paths` lease above:
  - `bin/fleet-watch` is also leased by plan 0086 (`ready`), and by plan 0093
    if eunomia#631 merges;
  - `bin/fleet-emit` and `SPEC.md` are also leased by plan 0085, which is
    running now.

  The path lease serialises them.
- `bin/mopsus`:
  - `RETRYABLE_CLASSES` ~line 384;
  - `classify()` ~line 387, and the `quota` rule ~line 270;
  - `_probe_due` ~line 1062, `run_probe` ~line 1096.
- `bin/fleet-watch` `cycle()` and `orphan_sweep()`.
- ADR-0012 (requeue), ADR-0016 (review retry and the probe), ADR-0013
  (reviewer configuration).
- talos `dispatch-review.py` `review_attempt` and `--probe-limit` (talos plan
  0012).
- UsageBar (`operator/usagebar`): `latest.json`'s shape and its `dataAsOf`
  freshness rule.
