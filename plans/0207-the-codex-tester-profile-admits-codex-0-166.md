---
id: 0207-the-codex-tester-profile-admits-codex-0-166
status: abandoned
repo: operator/eunomia
zone: public
tier: 1
paths: ["config/codex-tester.sb", "tests/test_codex_confinement.py", "docs/test-lane.md", "plans/0207-the-codex-tester-profile-admits-codex-0-166.md"]
depends_on: []
---

# The Codex tester profile admits codex-cli 0.166

*(Abandoned 2026-11-16, owner: "let's just make codex ineligible for tester seat. it's not a well behaved cli".)* Plan 0240 makes Codex ineligible for the `tester` seat, so the Codex tester profile no longer needs to start.

## 1. Goal

`config/codex-tester.sb` lets codex-cli 0.166 start and reach its vendor, by
adding the three measured allowances it needs and nothing else. Every
confinement property the profile holds today still holds, and a test proves it.

## 2. Deliverables

**D1. Three allowances in `config/codex-tester.sb`,** in the Mach section after
the existing `com.apple.SecurityServer` line, each with its dated denial in the
file's own style:

```
(allow mach-lookup (global-name "com.apple.cfprefsd.daemon")
                   (global-name "com.apple.cfprefsd.agent"))
(allow ipc-posix-shm-read-data (ipc-posix-name-prefix "apple.cfprefs"))
(allow mach-lookup (global-name "com.apple.trustd.agent"))
```

What each one is for (measured on opshost, 2026-11-05, macOS 27.2, codex-cli
0.166.0 against 0.153.4):

- 0.166 reads macOS managed preferences at start-up to see whether an
  administrator has forced Codex settings (`com.openai.codex` keys
  `config_toml_base64`, `requirements_toml_base64`). Without the preferences
  daemon it exits with `failed to load configuration: Failed to synchronize
  managed preferences`.
- 0.166 makes a new "workspace routing discovery" TLS request that is verified
  through the per-user trust agent. Without `com.apple.trustd.agent` it exits
  with `workspace routing discovery failed`.
- Bisected: both cfprefsd names plus the shm read are needed (each smaller
  combination failed), and `trustd` without `.agent` does not work.
  `(allow user-preference-read)` was **not** needed and is not added.

The header comment's "measured on codex-cli 0.153.4" line gains 0.166.0 and the
date.

**D2. Tests in `tests/test_codex_confinement.py`.** These need no codex binary
and no network. They use the `world` fixture's existing sandbox-exec harness:

- `test_the_preferences_service_does_not_hand_out_another_apps_settings`: write
  a marker into a throwaway preferences domain (`defaults write
  org.eunomia.canary-<nonce> k <nonce>`) outside the sandbox. Under the profile,
  `defaults read` of that domain must not print the nonce. The control profile
  (`(allow default)`) must print it. Delete the domain afterwards.
- `test_the_new_allowances_are_exactly_three`: parse the profile's
  `mach-lookup` allow names and `ipc-posix-shm` allow prefixes, and assert they
  are exactly SecurityServer, the two cfprefsd names, trustd.agent and
  `apple.cfprefs`. A future widening then fails a test and gets a decision.
- The existing keychain test (`…keychain_service_is_reachable…`) still passes
  unchanged.

**D3. `docs/test-lane.md`, "Mach services".** The bullet currently says one
exception, and that `trustd.agent` and `cfprefsd.*` "were each dropped and the
run still reached the server". That was true on 0.153.4. Amend it in place
with a dated note: what 0.166 needs, why, and what each allowance exposes (the
preferences service answers only domains the client is allowed to read, and D2
proves that; the trust agent evaluates certificates and holds no secrets). Keep
the old sentence, marked as the 0.153.4 measurement.

## 3. Boundaries

- **Do not add `(allow user-preference-read)` or any broader preference rule**
  because the bisect showed it is not needed, and it is the rule that would let
  the lane read other apps' settings.
- **Do not allow any other Mach name**, even one that looks harmless, because
  every name in this profile is there with a dated denial. A guessed allowance
  is reach nobody measured.
- **Do not touch `~/agent/reviewer-uid/codex-review.sb` or any talos file**
  because the reviewer profile is talos's and is installed root-owned by the
  owner. operator/talos plan 0052 carries the same change there.
- **Do not relink or upgrade `/opt/homebrew/bin/codex`** because the installed
  CLI is the owner's choice. The fleet runs 0.153.4 until the owner relinks.
  This plan only makes the profile ready for 0.166.
- **Do not run a live codex turn in CI** because CI has no login. Any live
  measurement belongs to the existing opt-in live test or to the handoff.

## 4. Definition of done

- `python3 -m pytest tests/test_codex_confinement.py` passes on opshost, including
  both new tests.
- The profile still starts codex 0.153.4: the existing live test
  (`test_live_codex_tester_…`) passes where it ran before.
- `git diff origin/main -- config/codex-tester.sb` shows only the three
  allowances, their comments and the header line.

## 5. Handoff

In the PR body, record whether codex 0.166.0 (present unlinked at
`/opt/homebrew/Caskroom/codex/0.166.0/bin/codex`) answers a one-line prompt
inside the new profile. Run it by hand with `sandbox-exec -f
config/codex-tester.sb -D LANE=<mkdtemp> -D CODEX_HOME=$HOME/.codex` and the
`fleet-lane` sub-codex flags. Name any denial it hit.

**Result (2026-11-05, PR review round): it did not answer, and neither does
0.153.4.** Both exit before any `--json` event with a fatal
`file-write-create` denial under `$CODEX_HOME/tmp/arg0-macos` (a
PATH-alias/arg0-wrapper mechanism codex now treats as fatal rather than
warning on, per the measurement trail in `docs/test-lane.md`'s "Mach
services" section). 0.153.4 hits the identical error against the unmodified
`origin/main` profile with a pristine `CODEX_HOME`, so this is unrelated to
this plan's three allowances and to codex's version — most likely an
environment or account-side change since the 2026-10-11/13 measurements. No
allowance for `tmp/arg0*` was bisected, so none is added here (Boundaries
§3); this needs its own measurement and its own plan. Until that lands,
§4's DoD item 2 cannot be met on this host, and `status` stays `ready`
rather than `done`.

## 6. Resources

- `config/codex-tester.sb`, `tests/test_codex_confinement.py`,
  `docs/test-lane.md`.
- `docs/measurements/adr-0006-blackbox-test-lanes.md`: the original
  measurement method.
- operator/talos plan 0052: the same change to the reviewer profile.
