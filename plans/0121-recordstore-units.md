---
id: 0121-recordstore-units
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: two launchd units for existing programs; no code, event or lease changes"
paths:
  - "launchd/org.eunomia.fleet-record.plist"
  - "launchd/org.eunomia.fleet-attest.plist"
  - "launchd/org.eunomia.fleet-attest-report.plist"
  - "plans/0121-recordstore-units.md"
depends_on:
  - "path:bin/fleet-record"
  - "path:bin/fleet-attest"
---

# The recorder runs every five minutes, the reconciler weekly, and the attestation monthly, on opshost

## 1. Goal

`fleet-record once`, `fleet-attest check` and `fleet-attest report` run on
opshost as LaunchAgents and survive a reboot. A merge is then recorded within
plan 0119's `observed` window without anyone starting anything.

## 2. Deliverables

- **D1. `launchd/org.eunomia.fleet-record.plist`**: runs `bin/fleet-record
  once` every 300 s (`StartInterval`), with `FLEET_WATCH_REPOS`,
  `FLEET_RECORDER_ACCOUNT` and `FLEET_RECORD_TOKEN_CMD` set as the other
  fleet units set their equivalents.
- **D2. `launchd/org.eunomia.fleet-attest.plist`**: runs `bin/fleet-attest
  check` weekly, at 07:00 on Monday (`StartCalendarInterval`).
- **D3. `launchd/org.eunomia.fleet-attest-report.plist`**: runs
  `bin/fleet-attest report --month <previous month>` at 07:30 on day 1 of
  each month, passing `--month previous` (plan 0120 D3). Do not do date
  arithmetic in the plist.

## 3. Boundaries

- **Copy the program path, the pin and the log layout from the existing
  fleet units in `launchd/`. Do not invent a new layout.** *Why it
  matters:* the `run-a-service` pin rule says a unit must run pinned code.
  A unit pointing at the shared checkout runs whatever branch the last
  session left there.
- **Do not set `ProcessType` to `Background`, even though
  `fleet-followups.plist` does.** That unit has no deadline. *Why it
  matters:* on these hosts `Background` throttles the job about 4x. The recorder's 15-minute `observed`
  window can be missed under that throttle, and every record turns `late`.
- **Do not put a token or key in the plist.** Use the `*_TOKEN_CMD`
  wrapper. *Why it matters:* plists are committed to this repository, and
  secret-guard refuses a literal credential anyway.
- **Do not change the programs to fit the units.** *Why it matters:* this
  is a `deploy` kind PR (ADR-0014 §1). If a program lacks something a unit
  needs, file a follow-up against that program. Do not edit it here.

## 4. Definition of done

- `plutil -lint` is clean on all three plists.
- Each plist's `ProgramArguments` names a path that exists on `main`.
- Each plist carries the same pin and log keys (not `ProcessType`) as
  `launchd/org.eunomia.fleet-followups.plist`.

## 5. Handoff

The owner loads the three units on opshost after merge. The first
`fleet-record` run should log zero or more records, and no page. Record
the first run's output.

## 6. Resources

- lease: branch `deploy/0121-…`; the paths above
- `launchd/` (existing units); the `run-a-service` skill
