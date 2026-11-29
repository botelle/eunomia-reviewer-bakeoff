---
id: 0068-the-dispatch-cap-is-configuration
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "adds one event type, `fleet-setting-changed`, to SPEC.md's closed set; no lease shape or ledger section moves"
paths:
  - "bin/fleet-config"
  - "bin/fleet-watch"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "bin/fleet-collect"
  - "SPEC.md"
  - "docs/fleet-db.md"
  - "docs/plan-dispatch.md"
  - "tests/test_fleet_config.py"
  - "tests/test_fleet_watch.py"
  - "plans/0068-the-dispatch-cap-is-configuration.md"
depends_on:
  - 0067-a-steward-does-not-hold-a-dispatch-slot
---

# The dispatch cap is configuration, with a record

## 1. Goal

How many orchestrators the fleet may run at once is a value in `fleet.db` that
one command changes and one event records, read by the watcher on every cycle —
so raising it is an operator act from a phone (lynceus), not a plist edit and a
`launchctl bootout` on opshost.

## 2. Deliverables

Today `CAP = _int_env("FLEET_WATCH_CAP", 1)` at `bin/fleet-watch:199` is read
once, at import. Changing it means editing `launchd/org.eunomia.fleet-watch.plist`
on opshost and restarting the resident. There is no record of who changed it or when,
and the control app (lynceus) has nothing to write to. `bin/fleet-models` (plan
0048, durability by 0063) is the precedent for the whole shape: one writer, one
change-log table, one event, reconstruction from the ledger.

- **D1. `bin/fleet-config`** — `get <key> [--json]`, `set <key> <value>`, `list`;
  `--json` prints `{key, value, source, changed_at}` for a caller that is a
  program (lynceus plan 0012), where `source` is `fleet_setting`, `env` or
  `default` — the same resolution the watcher performs, in one place. The key
  set is closed and held in code: this plan adds exactly one key,
  `dispatch_cap`, an integer ≥ 0. `0` means *dispatch nothing* and is the
  operator's pause switch; it is not an error. Every `set` writes one row to
  `fleet_setting` (key, value, changed_at) and one to `fleet_setting_change`
  (key, old, new, changed_at, actor), and appends one `fleet-setting-changed`
  event **before** commit, rolling back when the append fails — the
  `fleet-models` rule, for the same reason (the event is the durable copy).
- **D2. `fleet-setting-changed`** in the three declarations of `EVENT_TYPES`
  (`bin/fleet-emit`, `bin/fleet-events`, `SPEC.md`); `detail` carries `key`,
  `old`, `new` and nothing else, pinned by a test as `repo-model-changed`'s are.
- **D3. The watcher reads it every cycle.** `cycle()` resolves the cap in this
  order and logs the source whenever the resolved value differs from the last
  cycle: `fleet_setting.dispatch_cap` → `FLEET_WATCH_CAP` → `1`. The env var
  stays as the fallback so an unconfigured fleet behaves exactly as today. A
  `fleet.db` that is absent, locked, or lacks the table is the second source,
  not a refusal: the cap is a throttle and a throttle's failure mode is *the old
  value*, logged once.
- **D4. Durability.** `fleet_setting` and `fleet_setting_change` are named in
  0063's `DURABLE` set, `fleet-collect` reconstructs `fleet_setting` from
  `fleet-setting-changed` events when the table is absent or empty and reports
  disagreement when it is present, and `docs/fleet-db.md` lists both tables.
- **D5. `docs/plan-dispatch.md`** replaces the `FLEET_WATCH_CAP=1` example with
  `fleet-config set dispatch_cap N`, keeps the env var documented as the
  fallback, and states the pause semantics of `0`.

## 3. Boundaries

- **Do not make the cap per repo.** A per-repo cap is a different feature with a
  different question (fairness between repos); this one is the fleet's total
  spend. `fleet-models` deliberately has no watcher row because "a per-repo row
  for it would imply the fleet can have more than one dispatcher"
  (`bin/fleet-models` docstring). One key, fleet-scoped.
- **Do not read the setting at import.** `CAP` today is an import-time constant
  and that is the defect: the resident holds the value it loaded. Resolve inside
  `cycle()`. The existing tests set `mod.CAP` directly (`tests/test_fleet_watch.py`
  lines 32, 397, 417, 468, 973, 1748); keep a module attribute as the *fallback*
  those tests set, and let the resolver prefer the table only when a database
  path is configured in the test — otherwise every existing cap test silently
  reads a developer's real `fleet.db`, which is the uid-global `JOB_DIR` failure
  `tests/test_fleet_watch.py:76` already guards against.
- **Do not let lynceus write `fleet.db` directly.** Its API package states that
  no route writes `fleet.db` (`api/lynceus/main.py:9`) and `docs/lan-writes.md`
  is built on that. lynceus's plan calls `bin/fleet-config` the way it would call
  `fleet-models` — the CLI is the one writer, so every change has exactly one
  change row and one event.
- **Do not delete or overwrite the change log.** `fleet_setting_change` is
  append-only for the same reason `repo_model_change` is: it is the audit trail
  a configuration change is traded for when it replaces a reviewed merge
  (ADR-0006 §1 as amended).
- **Do not add a second key "while you are there."** The key set is closed on
  purpose; each key is a spend or safety decision with its own validation and its
  own reader. A plan per key.
- **Do not start before 0063's remainder is on `main`.** 0063 is `ready` with a
  merged partial (#470) that carries its `Plan:` marker, so the watcher will
  never re-dispatch it — its remaining wiring lands by hand, and its lane
  (`bin/fleet-emit`, `bin/fleet-events`, `bin/fleet-collect`, `SPEC.md`,
  `docs/fleet-db.md`) overlaps this one. That is why this plan is held by the
  owner's merge rather than by a `depends_on` edge that could never clear.
- **Do not count stewards.** 0067 decides what a live orchestrator is; this
  plan decides how many. The resolver returns a number; the count is 0067's.

## 4. Definition of done

- `fleet-config set dispatch_cap 3` writes one `fleet_setting` row, one
  `fleet_setting_change` row and one `fleet-setting-changed` event; `set` with
  `-1`, `two`, or an unknown key is refused before any write and names the
  accepted keys.
- With the event append forced to fail, no row is written (assert both tables
  unchanged and the ledger unchanged).
- `cycle()` with `fleet_setting.dispatch_cap = 2`, two live leases and one
  `ready` plan defers; with the row set to `3` in between cycles — no restart —
  the next cycle dispatches. A second test with no row and
  `FLEET_WATCH_CAP=2` behaves identically, and a third with neither resolves
  to 1.
- `dispatch_cap = 0` dispatches nothing and logs `cap 0 (paused)` once, not once
  per plan.
- `fleet.db` absent → the env fallback is used and the source is logged once;
  the test asserts the second cycle does not log it again.
- Dropping `fleet_setting` and running `fleet-collect` reconstructs it from
  the events, including a change back to the default; with the table present and
  disagreeing, the collector reports and changes nothing.
- 0063's table-classification test passes with the two new tables named in
  `DURABLE`; `tests/test_event_type_sync.py` passes.
- `python3 -m pytest tests/test_fleet_config.py tests/test_fleet_watch.py -q`
  passes under `pytest-randomly`.

## 5. Handoff

Record the resolution order and where the fallback attribute lives, so the
lynceus plan that writes this key can state what the app reads back. Record
whether the pause switch (`0`) was proven live on opshost or only under test.

## 6. Resources

- lease: branch `feat/0068-…`; paths above
- `bin/fleet-models` — the shape being copied (writer, change log, event, reconstruction)
- `bin/fleet-watch:199`, `:2349`, `:2593`
- `docs/fleet-db.md` — `DURABLE` / `DERIVED` sets (plan 0063)
- lynceus: `docs/lan-writes.md`, `api/lynceus/main.py:9`
