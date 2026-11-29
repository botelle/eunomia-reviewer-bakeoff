---
id: 0002-fleet-emit-events
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-emit", "bin/fleet-events", "tests/test_fleet_emit.py", "tests/test_fleet_events.py"]
depends_on: []
---

# fleet-emit + fleet-events (roadmap row 2)

The event log: the durable channel that replaces state carried in chat.

## 1. Goal
Any session or automation can append a fleet event and any other can read the tail,
so cross-session awareness stops depending on someone remembering to say it.

## 2. Deliverables
- `bin/fleet-emit` — append one JSON event per line to `<fleetdir>/events.jsonl`,
  per `SPEC.md` §Event record and §Locking protocol. Flags `--repo --pr --sha
  --lease --detail-json`. Honours `EUNOMIA_FLEET_DIR`.
- `bin/fleet-events` — read with `--type`, `--since`, `--follow`, `--json`; reads
  rotated archives when `--since` reaches past a rotation.
- Rotation at 10 MB → `events-YYYYMMDD-HHMMSS.jsonl`, under the same lock.
- Tests proving the properties in §4.

## 3. Boundaries

- **Do not apply `bin/fleet-collect`'s `_SECRETISH` redaction to fields this CLI
  defines.** In the collector it guards *transcript free text a human typed*, where a
  40-hex run is probably a credential. Here `--sha` is a git SHA, and
  `[A-Fa-f0-9]{40,}` matches every one of them — redacting it silently destroys the
  payload of exactly the `pr-merged` and `deploy-*` events the field exists for. The
  rule: **redact free text a human authored; never a structured field we defined.**
  (A bakeoff arm shipped this bug, untested, on 2026-08-26.)
- **Do not add an env knob to make the 10 MB rotation threshold testable.** Test at
  the real threshold, or patch a module constant in the test. A permanent production
  surface added for a test's convenience is a surface `SPEC.md` never asked for, and
  it means the real rotation path is the one path never exercised.
- **Do not busy-wait while holding the lock.** On an archive-name collision, refuse
  loudly and exit non-zero. Retrying under the lock stalls every other writer, and
  swallowed failures are postmortem class D.
- **Do not open `events.jsonl` before acquiring the lock.** Open it *by path* after,
  or an appender that opened pre-rotation writes into the archive. This is the one
  ordering the whole design rests on (`SPEC.md` §Locking protocol).
- **Enforce the lease-field rule in both directions**: `lease-*` events must carry a
  lease id, non-lease events must not. Accepting either violation makes the field
  meaningless to the reader, and a test that asserts the violation enshrines it.
- **`--since` must fail loudly on garbage.** A lexical-string fallback that silently
  returns zero events for `--since yesterday` is a swallowed failure.

## 4. Definition of done
- Append + read round trip.
- Unknown event type rejected non-zero, nothing written.
- 50 concurrent appends: exactly 50 well-formed lines, none lost or interleaved.
- Rotation at the **real** threshold under concurrent writers: archive holds every
  pre-rotation line verbatim, racing events land in the fresh log, none lost.
- `fleet-events --since` spanning a rotation finds pre-rotation events.
- `--follow` survives a rotation without a gap, and its test *fails* rather than
  hangs on a flush regression (deadline reads, not a bare `readline()`).
- `python3 -m pytest tests/ -q` green.

## 5. Handoff
Record: the lock-ordering decision and why open-by-path-after is required; where the
redaction boundary sits and why (§3); which properties each test actually proves, so
the next session can tell a real assertion from a green-by-construction one.

## 6. Resources
- lease: branch `feat/fleet-emit`, paths as in front matter. No sims, no services.
- Prior art: `bakeoff/long-session` on this repo scored 19/20 from a blind judge and
  is a reasonable starting point; `bakeoff/fresh` carries the §3 bug. Three grafts
  worth taking from the losing arm: fail-loud `--since` parsing, a
  repeated-rotation-under-contention test, and the consolidated follow-survives-
  rotation E2E.
