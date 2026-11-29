---
id: 0040-the-watcher-loads-what-was-merged
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "bin/fleet-pin-advance", "launchd/org.eunomia.fleet-watch.plist", "tests/test_watch_self_restart.py", "tests/test_pin_advance.py", "SPEC.md", "plans/0040-the-watcher-loads-what-was-merged.md"]
depends_on: [0034-a-merge-reaches-every-session]
---

# The resident watcher loads what was merged, without a human restarting it

## 1. Goal

When its own pin advances, the resident `fleet-watch` restarts itself between
cycles, so a merged change to the scheduler takes effect without anyone typing a
restart command. It never cuts off an orchestrator it launched in doing so.

**Keep it small.** This is one check at the end of a loop, plus a template fix.
The owner's direction, 2026-09-11: no mechanism whose complexity outruns its
benefit while the platform is still maturing. If the change grows well past
that, stop and say why in the handoff rather than building it.

## 2. Deliverables

**Why.** Plan 0034's `org.eunomia.fleet-pin-advance` moves the eunomia and techne
pins every 30 minutes; it was installed on opshost on 2026-09-11. But the resident
watcher keeps the code it imported at start. After the pin advanced to #327
(`depends_on` enforcement), the watcher kept dispatching without enforcement
until the owner restarted it by hand.

`fleet-pin-advance` tells the reader to run `fleet-svc restart`. That cannot
work here: `fleet-watch` holds its own service lease, and `fleet-svc` refuses
every caller except the holder (plan 0029). The watcher is the only process
entitled to restart itself.

The repo's unit template has also drifted from what runs on opshost (measured
2026-09-11):

| key | repo `launchd/org.eunomia.fleet-watch.plist` | installed on opshost |
|---|---|---|
| `ProgramArguments` | `fleet-watch` | `fleet-watch --resident` |
| `StartInterval` | `120` | absent |
| `KeepAlive` | absent | `true` |

The self-restart depends on `KeepAlive` to relaunch the watcher, so a reinstall
from the repo would silently remove it.

- **`bin/fleet-watch`** — in `resident()`, remember the commit of the worktree
  the code was loaded from (the repository containing `BIN`). After each cycle,
  end the loop through the existing `stopping` path when:
  - that worktree's HEAD has moved from the loaded commit, and
  - the pin is clean and on a reviewed trunk commit: `pin_status` reads
    `current`, or `stale` with HEAD behind `origin/main`, and
  - nothing this watcher launched is still running.

  The existing `finally` releases the service lease, and `KeepAlive` relaunches
  the watcher on the new code. Log one line when it restarts. **When HEAD has
  moved but the watcher declines to restart, `warn` with the reason** (`dirty`,
  `unfetchable`, not on trunk, or a launched process still running), so a
  watcher stuck on old code shows up in `watch.log` instead of looking like
  "nothing to do".
- **`launchd/org.eunomia.fleet-watch.plist`** — make the template the resident
  unit that runs: `--resident`, `KeepAlive` `true`, no `StartInterval`. Also
  correct its header comment, which still says the unit will not dispatch
  anything.
- **`bin/fleet-pin-advance`** — notification text only. Say the watcher
  restarts itself when it sees its pin move, instead of naming
  `fleet-svc restart`. It must still say `fleet-pin-advance` itself restarts
  nothing.
- **`tests/test_pin_advance.py`** — adjust only for the new wording. Keep the
  assertions that "restart" and "does not restart" appear, and that nothing
  calls launchctl or fleet-svc.
- **`tests/test_watch_self_restart.py`** — new file, so it stays out of the
  lease on `tests/test_fleet_watch.py` that draft plans hold. Cases in §4.
- **`SPEC.md`** — a `## Revisions` entry. Quote verbatim the sentence that a
  resident process is restarted "under a `service` lease via `bin/fleet-svc`
  … never a bare `launchctl kickstart`" (SPEC.md:352–353). Then add that the
  lease holder may end its own loop to be relaunched on a newer pin.

## 3. Boundaries

- **Never cut off something the watcher launched.** In the default
  `FLEET_SPAWN=launchd` mode, which is what opshost runs, each orchestrator is its
  own launchd job and a watcher restart does not touch it. In `popen` mode,
  orchestrators are this process's children, and exiting would orphan them.
  That failure is recorded in `resident()`'s docstring: six of six dispatches
  died at their first `git fetch`. So in `popen` mode, check with the operating
  system rather than an in-memory list. The module holds no fleet state in
  memory, and this plan must not add any. Do not count the checking process
  itself or zombies as running.

- **Try not to fetch every cycle.** `pin_status` runs `git fetch`, and this unit
  was deliberately rid of a per-cycle fetch; it lives in `fleet-pin-watch` at
  1800 s. Only call `pin_status` once HEAD is seen to have moved. If the restart
  keeps being declined, a simple backoff is enough. Precise cadence is not
  required.

- **Only between cycles, and never onto a pin someone is tampering with.**
  `dirty`, `attached`, `not-a-repo`, `missing` and `unfetchable` mean the pin is
  not a reviewed trunk commit, so do not restart onto them. Reuse `pin_status`;
  do not re-derive its states.

- **The watcher never moves its own pin.** Moving pins is `fleet-pin-advance`'s
  job, and the broker gates it.

- **A failed lease release needs no special handling.** The existing `finally`
  already warns. The relaunched watcher claims the lease again as the same
  holder (`fleet-watch`), and `fleet-claim --assign` is idempotent for the same
  holder, so it picks up the leftover lease and starts normally. Do not build a
  recovery path for this.

- **Do not commit opshost's site values into the template.** The installed copy
  carries `FLEET_WATCH_REPOS`, `FLEET_OPERATOR_UID`, `FLEET_IMPLEMENTER_UIDS`,
  `FLEET_GIT_SSH_BASE`, `FLEET_SPAWN` (`launchd`) and a `PATH`. The template's
  blanks mean "fill in at install".

- **No throttle keys on the dispatch unit, and orchestrator job files stay
  non-`KeepAlive`.** `tests/test_launchd_units.py::test_the_dispatch_unit_carries_no_throttle_keys`
  and `tests/test_fleet_watch.py::test_the_plist_is_a_one_shot_and_not_keepalive`
  record why, and both must still pass.

- **No new event type, no rollback, no retry loop.** A log line is enough to
  see a restart. After relaunch, the loaded commit equals HEAD, so the watcher
  does not restart again until the next advance.

- **`--dry-run` never restarts, because the person running it is debugging.** A
  watcher that restarts itself mid-session changes the thing being observed. It
  reports "would restart" and keeps cycling.

## 4. Definition of done

`python3 -m pytest tests/test_watch_self_restart.py tests/test_pin_advance.py tests/test_launchd_units.py`
passes, and so does the full suite. The watcher tests use a real temporary git
repository with an `origin`:

| case | expected |
|---|---|
| HEAD unchanged | loop continues; `pin_status` not called |
| HEAD advanced, `current` | loop ends; lease released |
| HEAD advanced, `dirty` | loop continues; a warning names `dirty` |
| HEAD advanced, `popen` mode, a child still running | loop continues; a warning names the running child |
| same, after the child exits | loop ends on a following cycle |
| HEAD advanced, `--dry-run` | loop continues; "would restart" reported |
| the unit template, loaded with `plistlib` | `--resident` present, `KeepAlive` true, no `StartInterval` |

## 5. Handoff

Record:
- **One last manual restart.** The watcher running on opshost is older than this
  change, so after the merge and the next pin advance the owner restarts it
  once: `launchctl kill TERM gui/501/org.eunomia.fleet-watch`.
- How "still running" was checked in `popen` mode.
- The log lines an owner will see for a restart and for a declined restart.

Deferred, not in this plan: #333 (descendant-of-loaded-commit check,
`fleet-pin-advance` docstring, a test docstring's lease belief) and the
MEDIUMs tracked in #332.

## 6. Resources

- `bin/fleet-watch`: `resident()`, `spawn_mode()`, `pin_status()`.
- `bin/fleet-pin-advance` (notification at ~224–230) and its test.
- `bin/fleet-claim` `_refuse_conflicting_holder` (same-holder assign is
  idempotent); `bin/fleet-svc`; `config/services.conf` (`opshost:fleet-watch`).
- `SPEC.md` resident-process paragraph and `## Revisions`.
- Plans 0029 and 0034.
