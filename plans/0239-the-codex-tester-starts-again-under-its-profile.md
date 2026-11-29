---
id: 0239-the-codex-tester-starts-again-under-its-profile
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "config/codex-tester.sb"
  - "tests/test_codex_confinement.py"
  - "docs/test-lane.md"
  - "docs/measurements/adr-0006-blackbox-test-lanes.md"
  - "plans/0207-the-codex-tester-profile-admits-codex-0-166.md"
  - "plans/0239-the-codex-tester-starts-again-under-its-profile.md"
depends_on: []
---

# The `sub-codex` tester starts again under `config/codex-tester.sb`

*(Abandoned 2026-11-16, owner: "let's just make codex ineligible for tester seat. it's not a well behaved cli".)* Plan 0240 makes Codex ineligible for the `tester` seat, so the Codex tester profile no longer needs to start.

## 1. Goal

codex-cli, both 0.153.4 and 0.166.0 as installed on opshost, starts and answers
under the `sub-codex` test lane's confinement profile again. The profile gains
only the one allowance a measured denial proves it needs, and plan 0207 can
then be marked `done`.

## 2. Deliverables

### Why (measured 2026-11-05; owner asked for this plan 2026-11-16)

Plan 0207's review round found that codex cannot start under
`config/codex-tester.sb` at all, on either version. That includes the
profile as it was before 0207. Run by hand with a pristine `$CODEX_HOME`,
both versions exit before any `--json` event:
- first `WARNING: proceeding, even though we could not create PATH aliases:
  Operation not permitted (os error 1)`;
- then a fatal `Error: Operation not permitted (os error 1)`.

`log stream --predicate 'sender == "Sandbox"'` names the denial:
`file-write-create` under `$CODEX_HOME/tmp/arg0-macos` / `tmp/arg0`. Codex now
treats a failure to write its PATH-alias (arg0-wrapper) directory as fatal,
where it used to warn. That is recorded in `docs/test-lane.md`, the "Mach
services" bullet.

0207 left `status: ready` because its own live-start item cannot be met.
`test_live_codex_tester_…` (opt-in, `FLEET_LANE_LIVE_CODEX=1`) fails on opshost.

No repository has a `sub-codex` tester seat enabled today (`repo_model`,
2026-11-16). So this restores a tester the owner can choose, not a lane that
is failing now.

### D1. Measure, then choose the narrowest fix

Measure on opshost, by the method the profile's header and
`docs/measurements/adr-0006-blackbox-test-lanes.md` already use:
`sandbox-exec -f config/codex-tester.sb` with `-D LANE=<mkdtemp>` and
`-D CODEX_HOME=…`, the `fleet-lane` sub-codex flags, and a `log stream`
of `Sandbox` denials. Prefer these, in order:

1. **Move the alias directory into the lane.** If codex reads a setting or
   environment variable for where it writes its PATH aliases (its own
   `--help`, its config keys, or a documented environment variable, read from
   the installed version and cited), point it at a directory under `LANE`,
   which the profile already lets codex write. Do this through
   `RUNNERS["sub-codex"]`'s argv or environment in `bin/orchestrator` only
   if no profile change is needed. That file is outside this plan's lease,
   so if this route needs it, stop and say so in the PR.
2. **Otherwise, one allowance.** Add `(allow file-write* (subpath
   (string-append (param "CODEX_HOME") "/tmp/arg0")))`, or the exact
   subpath the denial names, bisected to the smallest form that lets both
   versions start. Add a dated comment naming the denial, in the file's
   existing style. Not `CODEX_HOME/tmp` as a whole, and not `CODEX_HOME`.

Record in `docs/measurements/adr-0006-blackbox-test-lanes.md`:
- what was tried, in that order;
- the denial before the change and the clean run after;
- both versions' first `--json` event.

### D2. Tests

`tests/test_codex_confinement.py`:
- Assert the new allowance is exactly the measured subpath. A wider form
  (`CODEX_HOME/tmp`, `CODEX_HOME`) fails the test.
- Every existing confinement test still passes. In particular, a write
  outside `LANE`, the login files and the new subpath is still denied.
- The opt-in live test (`FLEET_LANE_LIVE_CODEX=1`) passes on opshost for both
  installed versions. The PR body shows the run.

### D3. Docs, and plan 0207

- `docs/test-lane.md`: replace the "cannot start under this profile at all"
  paragraph with what was measured and changed.
- `plans/0207-the-codex-tester-profile-admits-codex-0-166.md`: set `status:
  done` once D2's live test passes. Its Definition-of-done item 2 is then met,
  and its other items were met when it merged (#1378). Say so in a line under
  its title.

## 3. Boundaries

- **Never run a confined codex against the owner's real login with the
  network allowed and `auth.json` read-only**, because codex refreshes the
  ChatGPT token server-side, cannot persist it, and the owner's stored refresh
  token is then rejected (`refresh_token_reused`). This happened on
  2026-10-11 while the profile was being built, and the profile's header says
  so. Measure with the same arrangement the profile's measurements used, and
  if unsure, stop and ask in a plan question.
- **Measure, never guess an allowance**, because the profile starts from
  `(deny default)` and every allow in it names the denial that proved it.
  A guessed allowance is the thing plan 0207's Boundaries forbade, and why
  this plan exists.
- **Do not widen the profile beyond the one measured subpath**, because this
  profile confines a vendor model running untrusted test-writing work. Write
  access to `CODEX_HOME` reaches the login itself.
- **Do not change any other profile** (`config/meeting-runner.sb`, the writer
  or reviewer sandboxes), because each confines something different and was
  measured separately.
- **Do not enable a `sub-codex` tester seat**, because choosing a tester is
  the owner's decision.

## 4. Definition of done

- The live test passes on opshost for codex-cli 0.153.4 and 0.166.0 (both
  installed under `/opt/homebrew/Caskroom/codex/`), and the PR body shows it.
- `python3 -m pytest tests/test_codex_confinement.py -q` passes, including the
  exact-subpath test. The full suite the repo's CI runs also passes.
- `git diff origin/main -- config/codex-tester.sb` shows only the allowance
  and its dated comment, or no change if D1's first route worked.
- `python3 bin/fleet-plan lint plans/0239-the-codex-tester-starts-again-under-its-profile.md plans/0207-the-codex-tester-profile-admits-codex-0-166.md`
  reports 0 problems.

## 5. Handoff

Record which route D1 took and why, the exact denial line before, and
whether codex-cli has a newer version installed by then, which should also
be tried.

## 6. Resources

- `config/codex-tester.sb` and its header; `docs/test-lane.md`, the "Mach
  services" bullet; `docs/measurements/adr-0006-blackbox-test-lanes.md`
- `bin/orchestrator` `RUNNERS["sub-codex"]` (read only)
- Plan 0207 and its PR, #1378
