---
id: 0003-fleet-claim
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-claim", "bin/fleet-release", "bin/fleet-status", "bin/fleetlib.py", "tests/test_fleet_claim.py"]
depends_on: [0002-fleet-emit-events]
---

# fleet-claim / release / status / takeover — the lease ledger (roadmap row 3)

## 1. Goal
Shared resources (branches, path globs, sim slots, services, budget slices) can be
claimed, observed, released, and taken over through one flock-serialized ledger, so
"who holds what" stops living in chat.

## 2. Deliverables
`bin/fleet-claim` (`--assign` / `--activate` / `--next` / `--takeover`),
`bin/fleet-release`, `bin/fleet-status` (`--json`, `--budget`), a non-CLI
`bin/fleetlib.py` for the shared locking/read/write protocol, and tests. Every
transition emits through row 2's `fleet-emit` (the closed v0.2 event set already
names all five `lease-*` types). Advisory until row 6's hooks enforce.

## 3. Boundaries
- **Stored states are exactly `assigned | active | released`. Orphaned is DERIVED,
  never stored** — a lease is orphaned iff `holder` is set AND (assigned with
  `created` older than `EUNOMIA_ACTIVATE_TIMEOUT`, default 10 min, or active with
  liveness older than `ttl_minutes`). An earlier SPEC draft made `orphaned` a stored
  state while forbidding anyone to write it — takeover was unsatisfiable. Nobody
  writes orphanhood; readers derive it.
- **Liveness = `sessions/<holder>/hb` mtime, falling back to the lease's `activated`
  when no hb file exists** (the heartbeat hook is row 4) — so pre-row-4 an active
  lease is claimable only `ttl_minutes` after activation, never instantly. Takeover
  must rewrite `activated`, so a racing loser's under-lock re-derivation sees fresh
  liveness even with no hb file.
- **Pool rows (`holder: null`) never orphan and are never `--takeover`-able** — they
  are queued work, claimed only through `--next` under `locks/pool-<type>.lock`
  (oldest-`created`-first, preserving fairness). Without the holder qualifier every
  10-minute-old pool row would spuriously orphan (SPEC review 1314's blocker).
- **The locking protocol is the SPEC's, exactly**: writers flock the PERMANENT
  per-lease lockfile in `locks/` (never the data file — rename would invalidate a
  held lock), re-read, validate expected state, write temp in the same dir, rename.
  Readers never lock; rename atomicity is what they rely on. `fleet-status` is a
  pure reader except for the orphan marker.
- **The orphan marker (`leases/<id>.orphaned`) is created `O_CREAT|O_EXCL`** — the
  excl create IS the once-only guard on the `lease-orphaned` event — and is removed
  by takeover and release so a re-orphaned lease emits again.
- **`fleet-status` never reaps, never releases, never reassigns.** Nothing automated
  acts on staleness (SPEC Principle 4); it derives, marks, emits, and reports.
  Takeover is always an explicit `--takeover` by a successor.
- **`--activate` verifies `holder == EUNOMIA_SESSION` and refuses otherwise** — the
  push-model grant names its intended holder; activation is verification, not
  acquisition. `--takeover` is the only path that changes a set holder, and only
  after re-deriving orphanhood UNDER the lease's lock (the racing-claimants
  serialization).
- **Budget is advisory and says so**: `--budget` compares budget-lease slices
  against the fleet DB's per-session usage (`~/dev/.fleet/fleet.db`, the only meter
  that exists), reports, and emits `budget-checkpoint`. It refuses nothing — the
  meter's authority is advisory, the reporting still fires.
- **Nothing under `~/dev/.fleet/` may contain secret material** (SPEC Principle 6):
  lease `note` fields and status output pass through fleet-emit's discipline — ids,
  paths, and counts only.
- **Event emission failures are loud**: a transition that cannot emit still
  completes (the ledger file is the authority, the log is awareness — Principle 3)
  but prints the failure to stderr and exits non-zero, so a broken log is never
  silent.

## 4. Definition of done
- Assign→activate round trip: row written `assigned` with holder; `--activate` by
  that session sets `activated`, touches `sessions/<id>/hb`, emits
  `lease-activated`; `--activate` by any other session refuses non-zero.
- Pool: two rows assigned holderless; `--next` claims the OLDER one; two concurrent
  `--next` processes claim two DIFFERENT rows (real subprocesses, real flock).
- Derived orphan: an `assigned` row with holder older than the timeout shows
  orphaned in `--json`; a pool row of any age never does; an `active` row with no
  hb file is orphaned only after `activated`+ttl; a fresh hb mtime un-orphans it.
- Marker: first `fleet-status` observing an orphan creates `.orphaned` and emits
  `lease-orphaned` exactly once across repeated runs; takeover removes the marker;
  a re-orphaned lease emits again.
- Takeover: on a derived-orphan lease, rewrites holder+`activated`, emits
  `lease-takeover`; two concurrent takeovers — exactly one wins, the loser exits
  non-zero having re-derived fresh liveness under the lock; takeover of a live
  lease refuses; takeover of a pool row refuses.
- Release: `state=released`, marker removed, `lease-released` emitted; releasing a
  lease you don't hold refuses (unless `--force`, which logs the identity mismatch
  into the event detail — the human override path).
- Readers see whole records: a reader looping during 200 rapid writes never
  observes torn JSON.
- `--budget`: with a budget lease and a seeded scratch fleet.db, reports the slice
  vs usage and emits `budget-checkpoint`; absent DB degrades to "no meter" without
  error.
- All events verified in the actual `events.jsonl` via row 2's `fleet-events`.
- `python3 -m pytest tests/ -q` green on system python 3.9.

## 5. Handoff
Record: why orphaned is derived (the unsatisfiable-takeover history); why the
lockfile is permanent and separate from the data file; the activated-rewrite trick
that serializes racing takeovers; why fleet-status marks but never reaps; the
budget meter's advisory authority.

## 6. Resources
- lease: branch `feat/fleet-claim`, paths as in front matter. No sims, no services.
- Reads `~/dev/.fleet/fleet.db` (row 6a's collector) for `--budget`; scratch DBs in
  tests.
