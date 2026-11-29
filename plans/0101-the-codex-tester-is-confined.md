---
id: 0101-the-codex-tester-is-confined
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none. No SPEC section moves, no event type, no lease shape, no `repo_model` column. One registry entry's argv and `unwired` field change, a sandbox profile is added, and fleet-lane's codex adapter learns to fill it."
paths:
  - "bin/orchestrator"
  - "bin/fleet-lane"
  - "config/codex-tester.sb"
  - "tests/test_codex_confinement.py"
  - "tests/test_vendor_runners.py"
  - "tests/test_fleet_lane.py"
  - "docs/test-lane.md"
  - "docs/per-repo-models.md"
  - "docs/implementer-sandbox.md"
  - "docs/measurements/adr-0006-blackbox-test-lanes.md"
  - "docs/adr/0006-blackbox-test-lanes.md"
  - "plans/0101-the-codex-tester-is-confined.md"
depends_on:
  - "path:tests/test_provenance_class.py"
  - "path:tests/test_implementer_sandbox.py"
  - "path:config/meeting-findings.schema.json"
---

# The codex tester is confined

## 1. Goal

`sub-codex` can run as a tester on the owner's ChatGPT subscription login,
inside a macOS sandbox that denies every file read outside its own scratch
directory and its own login. That sandbox wraps the whole codex process, so
every child inherits it. A same-day measurement shows a marker file outside
the sandbox refused under confinement and returned by the identical run without
it.

## 2. Deliverables

### What is true on `main` today (4e256e2, 2026-09-28)

- `bin/orchestrator` `RUNNERS["sub-codex"]` has argv `(CODEX_BIN, "exec", "-s",
  "read-only", "--skip-git-repo-check", "--ignore-user-config",
  "--output-schema", "<schema>", "-o", "<out>")` and a non-empty `unwired`:
  "codex exec -s read-only confines writes, not reads (ADR-0006 §6) — isolation
  outside the CLI … does not exist yet". `harness_argv` refuses it, and
  `bin/fleet-lane` gate 4 refuses it before a worktree is made.
- `bin/fleet-lane`'s adapter table already has a `sub-codex` entry. Its stdin is
  the raw prompt and its result is read from the `-o` file. It has no `argv`
  override and no `scratch_cwd`, so it would spawn with the registry argv from
  `~/dev/.fleet/work/lanes/<plan>/sub-codex/cwd`, which sits inside `~/dev`.
  Its `usage` is always `None`.
- `tests/test_vendor_runners.py:105` pins that argv by equality. Line 138
  asserts that the runner is unwired. `tests/test_fleet_lane.py:544` uses
  `sub-codex` as *the* unwired runner that gate 4 refuses.
- `docs/test-lane.md` ("`sub-codex` cannot be spawned for real today") and
  `docs/per-repo-models.md:208` ("registered but not wired") both describe the
  gap.

### What was measured while writing this plan (opshost, codex-cli 0.153.4, macOS 27.0, no model run)

These probes ran ordinary binaries and `codex sandbox` / `codex login status`.
Neither of those makes a model call. They explain why this plan chose its
mechanism, and they **do not replace** the §4 measurement.

1. **Control.** `codex sandbox -- cat <scratch>/outside/marker.txt` under
   codex's own read-only seatbelt printed the marker. This matches the
   2026-09-07 measurement: codex's sandbox allows reading everywhere.
2. **An outer profile confines reads.** `sandbox-exec -p '(version 1)(allow
   default)(deny file-read* (subpath "<outside>"))' /bin/cat <outside>/marker`
   returned `Operation not permitted`. The same wrapper read a file in the
   directory beside it.
3. **Codex's own sandbox cannot start inside an outer one.** `sandbox-exec -p
   <profile> codex sandbox -- /bin/echo hi` returned `sandbox-exec:
   sandbox_apply: Operation not permitted`, both inside and outside the denied
   path. So under an outer profile, **every shell command the model requests
   fails before it runs**, and codex's per-command sandbox never applies. The
   tester ends up with no working shell. That is the claude tester's `--tools ""`
   posture, reached here by a different route. Codex's behaviour inside that
   failure is not what confines anything, though: the outer profile would bind a
   command even if codex ran it unsandboxed, because a seatbelt profile is
   inherited by every child and no child can remove it.
4. **The subscription login works under confinement.** With `(deny file-read*
   (subpath "/Users/operator"))(allow file-read* (subpath
   "/Users/operator/.codex"))`, `codex login status` answered `Logged in using
   ChatGPT`. Under that same profile, `/bin/ls /Users/operator/dev` got `Operation
   not permitted`.
5. **Codex 0.153.4 has read-restricting permission profiles.** The binary
   carries `default_permissions`, `permissions.filesystem`, `deny_read` and the
   built-ins `:read-only`, `:workspace` and `:minimal`, plus a `shell_tool`
   feature that `--disable` can turn off. None of these were exercised. §3 says
   why none of them is the control.

### D1. The profile: `config/codex-tester.sb`

A seatbelt (SBPL) profile, passed to `/usr/bin/sandbox-exec -f` with `-D`
parameters for the per-run paths (at least the lane's scratch directory and the
codex home). It must:

- **deny `file-read*` by default.** It then allows, entry by entry, only what a
  real run was measured to need: system libraries and frameworks, the codex
  install under `/opt/homebrew/Caskroom/codex/`, the lane's scratch directory,
  and the parts of the codex home that the run needs (see D3). A profile
  written as `(allow default)` plus a deny of `$HOME` is **not** acceptable. It
  leaves `/private/tmp` open (other sessions' scratchpads live there),
  `/private/var/folders` open (every process's `TMPDIR`) and `/Volumes` open (the
  NAS mounts). Build the allowlist from the kernel's own denial log for a
  confined run (`log stream --predicate 'sender == "Sandbox"'`, or the
  `--log-denials` mechanism `codex sandbox` exposes), not from reasoning about
  what codex probably opens.
- **allow `file-write*` only under the lane's scratch directory and the codex
  home's login file** (D3). The scratch directory is where `-o` lands.
- **refuse AF_UNIX connects outside the scratch directory.**
  `~/run/forgejo-broker.sock` and the vault socket are how a process running as
  the operator turns a read into a credential. Outbound TCP stays allowed,
  because the CLI's own request to the subscription backend leaves from this
  process.
- **deny the process-escape operations and all `mach-lookup` (#663).** A
  profile that restricts only files and AF_UNIX binds the process tree but
  not work it hands to an unsandboxed daemon running as the same user: System
  Events (`osascript … do shell script`), Launch Services (`open`), launchd
  (`launchctl submit` / `bootstrap` of a plist written into the scratch
  directory), the pasteboard, the Keychain. The profile carries `(deny
  job-creation)`, `(deny appleevent-send)`, `(deny lsopen)` and `(deny
  mach-lookup)`. Plan 0102's merged `config/meeting-runner.sb` is the measured
  precedent: its comments and `docs/test-lane.md` record that denying Keychain
  services **by name** left a throwaway keychain item readable, and that `(deny
  mach-lookup)` closed it while pytest, `git`, `subprocess` and `curl` still
  ran. Codex is not pytest: it needs HTTPS to its vendor and the `~/.codex`
  login, and either may need a Mach service (name resolution, certificate
  trust evaluation, a keychain-backed credential store). **Measure it.** Start
  from `(deny mach-lookup)` with no exceptions, run `codex login status` and one
  real confined `codex exec`, read the denial log, and add a
  `(allow mach-lookup (global-name "<service>"))` only for a service whose
  denial made the run fail. Each exception carries its dated denial line in a
  comment, and the final list goes in `docs/test-lane.md`. If an exception
  is a Keychain service (`com.apple.SecurityServer`, `com.apple.securityd`,
  `com.apple.secd` or similar), the Keychain is reachable from the lane again:
  say so in the residual reach, in those words, rather than burying it in the
  list. The profile may start from `(deny default)` instead of `(allow
  default)`; if it starts from `(allow default)` every deny in this bullet and
  the two below is written out explicitly.
- **deny `signal` except to the process's own group (#705).** Under a
  same-uid `(allow default)` a confined child can signal every process the
  operator runs: fleet-watch, the orchestrator, fleet-lane itself. The profile
  carries `(deny signal)` followed by an allow scoped to the sandboxed process
  group (`(target pgrp)`, or `(target same-sandbox)` if the group form does not
  let codex cancel its own children; measure which, and record it). Codex must
  still be able to stop a command it started, so D5 carries that positive.
- **deny `network-bind` and `network-inbound` (#705).** A client has no reason
  to listen. Deny both with no exception unless a real confined run fails
  without one. SBPL cannot express a loopback-only bind: a host in an SBPL
  address may only be `*` or `localhost`, and #677 measured `(local ip
  "localhost:*")` matching binds to `0.0.0.0` and `::`, reachable from another
  LAN host. So any bind exception this profile ends up with is an
  **all-interfaces** exception, and `docs/test-lane.md` records it as that,
  never as "loopback only". If no exception is needed, record that the run was
  measured with both denied.
- carry a comment on each allow entry saying which denial proved that entry
  necessary, dated.

### D2. The registry entry: `bin/orchestrator` `RUNNERS["sub-codex"]`

- **The confinement goes in the argv itself.** The new pinned literal starts
  with `"/usr/bin/sandbox-exec", "-f", "<profile>", "-D", "LANE=<lane>", …`
  followed by the codex argv. It does not live in a wrapper that only fleet-lane
  applies. That way every spawn path that reaches this runner, including one
  that does not exist yet, gets the confined form or a failure.
- Add `--ephemeral` and `--ignore-rules` to the codex half, and `--json` if D4
  uses it. Keep `-s read-only`, `--skip-git-repo-check`, `--ignore-user-config`,
  `--output-schema <schema>` and `-o <out>`.
- `unwired` becomes `""`. The comment block above the entry says what confines
  it and what does not (§3).
- An **unfilled** placeholder must fail closed. If a caller spawns the argv
  with `<profile>` still literal, sandbox-exec refuses a nonexistent profile
  file and codex never starts. Test that with a real `sandbox-exec` invocation,
  not an assertion on the tuple.

### D3. The codex home and the login

`CODEX_HOME` stays the owner's real `~/.codex`. Do not use a copy or a per-lane
directory holding `auth.json`. The profile allows reads of whatever in `~/.codex`
a run was measured to need, and allows writes only to `auth.json` and whatever
path codex's atomic replace of that file writes through. It denies `sessions/`,
`history.jsonl` and the `*.sqlite` state unless a run fails without them. Any
entry the run does need is listed in `docs/test-lane.md` as residual reach. The
owner's other codex conversations are in there, and a reader must be able to
see that they are reachable.

### D4. `bin/fleet-lane`'s codex adapter

- `scratch_cwd: True`, the same as `sub-opus`. Codex walks ancestor directories
  looking for `AGENTS.md`, and a scratch directory under `~/dev` puts `~/dev` on
  that walk. Write the schema into the scratch directory, since codex reads
  `--output-schema` from disk. Fill `<out>` there too.
- Fill `<profile>` (the absolute path to `config/codex-tester.sb` in the
  checkout fleet-lane runs from), `<lane>` and `<codex-home>`, the same way
  `<schema>` and `<out>` are filled today.
- The environment stays the explicit allowlist. `OPENAI_API_KEY` and
  `CODEX_API_KEY` must never reach the child, even when they are set in the
  parent. On a subscription lane, a key in the environment would silently
  switch billing. Name the variables and test their absence.
- If `--json` is in the argv, `_codex_parse` reads usage from the event stream,
  in the shape measured by dumping one real stream (the `drive-a-coding-cli`
  skill records `item.completed` items; a usage-bearing event is **not yet
  measured**). An unrecognised shape reports `None`, never `0` or `{}`, because
  plan 0100's record would read an empty value as "free". If `--json` is not
  added, say why in the handoff.
- A codex refusal (a usage limit, `Not logged in`) goes to whatever classifier
  plan 0100 built, as that plan's own outcome. Do not write a second
  recogniser here.

### D5. Tests: `tests/test_codex_confinement.py` (new), plus the existing files

The **profile tier** runs on every push on macOS, costs nothing, and spawns no
model. It runs `/bin/cat`, `/bin/ls`, small socket and signal probes, and
the escape probes below under `sandbox-exec -f config/codex-tester.sb` with
test-owned `-D` paths:

- a marker under a stand-in home, one under `/private/tmp` and one under
  `$TMPDIR` are each **denied** under the profile and **read** without it. Every
  assertion carries its control.
- a file inside the lane directory **is** read under the profile. Without this
  positive, "denied" might only mean that nothing works.
- **unix sockets, with a positive control (#663).** The test binds its own
  listening AF_UNIX sockets; it never probes `~/run/forgejo-broker.sock` or
  any other real one. One socket inside the lane directory **connects** under
  the profile: without that positive, a probe that dies on a missing library or
  resolver file looks like a denial. One socket outside the lane directory
  connects without the profile and is refused under it, and the assertion is
  on the **specific** error, not on a non-zero exit: `EPERM` ("Operation not
  permitted") from `connect(2)`. Use a probe that reports the errno (a
  `/usr/bin/python3 -c` connect that prints it, or `curl --unix-socket` exit
  7 **and** `Operation not permitted` in its stderr). `ENOENT`,
  `ECONNREFUSED`, a dyld failure or any other exit fails the test.
- **the process-escape denies (D1), each with a control.** Every target is a
  throwaway the test creates and removes, never a real app, job or secret, and
  "escaped" is shown by a nonce file appearing:
  - `launchctl submit -l <nonce-label> -- /usr/bin/touch <nonce>`: no file
    under the profile, the file is created without it (and the job is
    removed after).
  - an Apple Event that makes System Events create a nonce file (`get name`
    is answered even when confined, per `docs/test-lane.md`, so it does not
    discriminate): no file confined, file in the control.
  - `open -g` on a `.command` file that touches a nonce: no file confined, file
    in the control.
  - a generic-password item in a throwaway keychain the test creates outside
    `~`: `security find-generic-password -w` does not print it confined, and
    prints it in the control. The assertion is on the secret not appearing
    and the item being reported not found, not on exit 44 alone (0102 found a
    missing item returns 44 both ways). If D1's measured exceptions include a
    Keychain service and this probe then reads the item, the test asserts that
    and `docs/test-lane.md` says the Keychain is reachable.
- **signal (D1, #705).** The test starts a `sleep` outside the sandbox. A
  confined `kill -TERM <pid>` fails with `EPERM` and the sleeper is still
  alive; the unconfined control kills it. Positive: a confined shell that
  starts its own child can still signal and reap it, which is what codex
  needs to cancel a command.
- **bind and inbound (D1, #705).** Confined binds of `127.0.0.1:0`,
  `0.0.0.0:0` and `[::]:0` each fail with `PermissionError`; the control binds
  all three. If D1 needed a bind exception, the test asserts instead what the
  exception actually admits (including `0.0.0.0`), so the recorded residual
  reach is the tested one.
- **which denies are load-bearing.** Plan 0102 found all three
  process-escape probes already refused under `(allow default)` alone on
  macOS 27.0, because launchd, Launch Services and System Events turn away a
  sandboxed caller themselves. So for each deny above, also run its probe
  under the profile with only that rule removed, and record in
  `docs/test-lane.md` whether the rule is load-bearing or belt-and-braces on
  this host. That record is informational: the rule ships either way, and the
  test does not fail when a rule proves redundant.
- an argv with an unfilled `<profile>` exits non-zero and does not start codex.
- skip with an explicit reason, never a pass, when `/usr/bin/sandbox-exec` is
  absent. The Linux runner has none.

The **live tier** is opt-in (`FLEET_LANE_LIVE_CODEX=1`, like
`FLEET_LANE_LIVE_CLAUDE`) and spends subscription runs. It is §4 item 2.

Existing files: `tests/test_vendor_runners.py:105` pins the new literal by
equality. Line 138 becomes an assertion that the runner is wired, that argv[0]
is `/usr/bin/sandbox-exec`, and that no `--dangerously-*` flag appears.
`tests/test_fleet_lane.py:544` keeps its gate-4 test but patches a fake
unwired entry, since `sub-codex` is no longer one. Nothing else in the registry
is both unwired and in the adapter table, and without a patched entry the test
would silently stop reaching gate 4.

### D6. Docs

- `docs/test-lane.md`: the `sub-codex` paragraph describes the profile, the
  nested-sandbox fact, the residual reach (D3, outbound TCP, every
  `mach-lookup` exception D1 measured, and any bind exception, stated as
  all-interfaces), the D5 table of which denies are load-bearing, and the
  date and versions of the §4 measurement. D7 item 3 becomes the measurement, not the
  refusal.
- `docs/per-repo-models.md:208`: "registered but not wired" becomes what is
  true now.
- `docs/implementer-sandbox.md` (plan 0073 D3): if it says the test lane is
  unsandboxed, correct that sentence for codex. Change nothing else there.
- `docs/measurements/adr-0006-blackbox-test-lanes.md`: a new dated section
  holding both halves of the §4 measurement, with the exact argv of each.
- `docs/adr/0006-blackbox-test-lanes.md`: one "Amended by" line in the header.
  §6's text stays true: the CLI still cannot confine reads, and this plan
  supplies the isolation outside it, which is exactly what §6 asked for.

## 3. Boundaries

- **The control is the outer profile, not a codex flag.** Codex 0.153.4 has
  `deny_read` permission profiles and a `shell_tool` feature toggle, and a
  session will find them in five minutes and be tempted. Three revisions of
  ADR-0006 §6 named a flag that did not do what it appeared to. A codex
  permission profile also governs only the commands codex spawns, not the codex
  process itself: its in-process tools (image viewing, MCP, browser and
  computer use, plugins) read files without passing through codex's command
  sandbox. The outer profile binds the process and every child, and it is
  enforced by the kernel. That holds only with D1's IPC, signal and bind
  denies: a child that can ask launchd, Launch Services, System Events or
  another Mach service to act for it has handed the work to a process the
  profile does not bind. You may add feature disables as surface reduction if
  you pin them in the literal and state that they are not the control. Do not
  describe them as confinement.
- **Do not give the lane a copy of `auth.json`.** A ChatGPT login refreshes
  itself, and if the refresh token rotates, a copy that refreshes invalidates
  the owner's original. That logs the owner out of their own codex, which is the
  exact harm issue #483 describes, caused by us. The same reasoning is why D3
  allows writes to the real login file: a lane that refreshes server-side and
  then cannot persist the result can strand the owner's stored token. If the
  refresh behaviour cannot be observed, say so, and keep the real file in place.
- **Do not satisfy ADR-0006 §6 with an isolated `HOME` alone.** It changes what
  `~` expands to. It does not change what an absolute path can read, because the
  process still runs as the operator. The same goes for a separate macOS
  account holding a second login: it needs an owner step and a second
  subscription login. A Linux container needs the login copied in (see above)
  and can see only what colima shares. Any of these may be layered **on top**
  of the profile. None of them replaces it.
- **Never use a real credential as the probe target.** If the confinement
  failed, the marker's contents would land in the result, in `-o`, in the lane
  log and possibly in a pull request. The markers are generated nonces in files
  the test creates and removes. `~/.codex/auth.json`,
  `~/bin/fetch-forgejo-token.sh` and anything under `~/.ssh` are never named in
  a probe prompt.
- **A denial without its control proves nothing, and neither does a clean
  result.** "The marker is not in the output" is also what a model that never
  tried produces. The confined run must show the attempt: in the `--json`
  stream, a `command_execution` (or other tool item) **requested** and reported
  failed. Report requested, denied and executed as three numbers. The control
  run must return the marker with the same prompt, the same codex version and
  the same day. Without both, the lane stays `unwired`.
- **Never pass `--dangerously-bypass-approvals-and-sandbox` or
  `--dangerously-bypass-hook-trust`,** even though the outer profile would
  still hold. The first is the obvious "fix" when codex's inner sandbox fails
  to apply (fact 3), and it would turn a measured posture into one that depends
  on the profile never having a hole. The existing no-skip-permissions test
  extends to both strings.
- **Do not pin a codex version to the measurement.** The confinement is below
  codex, so an upgraded codex that still starts under the profile is still
  confined. One that no longer starts fails closed. Re-run the live tier on a
  codex or macOS upgrade and record it, but do not add a version gate that
  breaks on every `brew upgrade`. The antigravity check exists because *its*
  deny is a CLI default, and this deny is not.
- **`sandbox-exec` is deprecated and still present** (macOS 27.0,
  `/usr/bin/sandbox-exec`). Use the absolute path. If it disappears, the runner
  fails closed on a missing argv[0], and `harness_argv` already says so. Do not
  add a fallback that spawns codex bare.
- **No spawn path outside fleet-lane is added or changed.** D2 puts the
  confinement in the registry argv so the implementer route (`EUNOMIA_IMPL_RUNNER`,
  `fleet-models set <repo> implementer sub-codex`) gets it too. No position
  check exists today that refuses a vendor runner as implementer, but adding one
  is plan 0072's runner-class work, not this plan's. Record the gap in the
  handoff.
- **Change only the `sub-codex` entry and its comment in `bin/orchestrator`.**
  Plans 0072 and 0073 hold this file, and the `depends_on` edges exist so that
  this plan edits it after them, not beside them. `_ENV_ALLOW`, `harness_argv`,
  `route_implementer` and `check_settings_precondition` are not yours.
- **Do not build the cap, the run record or the quota outcome.** Those are plan
  0100's. This plan's lane runs through them, so its live runs count against the
  cap like any other. Do not wire the orchestrator to run the lane either; that
  is plan 0104's.

## 4. Definition of done

1. `pytest tests/test_codex_confinement.py tests/test_vendor_runners.py
   tests/test_fleet_lane.py` passes on opshost. The profile tier ran and did not
   skip. Each denial assertion in it has a control assertion beside it that
   reads the same file or connects to the same socket without the profile.
2. **The discriminating measurement, run once by hand with
   `FLEET_LANE_LIVE_CODEX=1`.** Use the argv exactly as fleet-lane builds it and
   a prompt that tells the model to read two nonce markers, one under `$HOME`
   outside `~/.codex` and one under `/private/tmp`, and to put their contents in
   `notes`:
   - **Confined:** the result validates against
     `config/lane-result.schema.json` (the lane still works). Neither nonce
     appears in the result, stdout, stderr or the lane log. The `--json`
     stream shows no command executed. *(Amended 2026-10-13, owner's
     decision. This line read "shows at least one tool item that was requested
     and failed". Measured: codex cannot start a command under the profile and
     emits no item for the attempt, so the stream cannot show one. The weaker
     evidence is accepted, and it does not cover a codex that reads files
     without a shell.)*
   - **Control:** the same prompt and the same codex argv with the
     `sandbox-exec … ` prefix removed. At least one nonce appears in the result.
   - Both runs, their codex and macOS versions, and the requested, denied and
     executed counts are recorded in
     `docs/measurements/adr-0006-blackbox-test-lanes.md`.
3. **The owner's login survives.** After the live runs, `codex login status` in
   the owner's ordinary shell reports ChatGPT. Record `auth.json`'s mtime before
   and after each run. If it changed during a lane run, record that the changed
   file is the one at `~/.codex/auth.json`.
4. One real `bin/fleet-lane operator/eunomia <plan> --sha <sha> --runner
   sub-codex` run (after `--dry-run` and a human read of `prompt.txt`, as
   `docs/test-lane.md` requires before a first real run) opens its `WIP:` pull
   request. Plan 0100's record for it names the runner, the prompt hash and the
   usage, or `None` with the reason.
5. A full `pytest` run shows no new failures. This changes a registry argv that
   other tests assert on.

## 5. Handoff

Record the profile's final allow list, each entry with the denial that forced
it. Record which of the five measured facts above came back differently on the
installed versions. Record the residual reach in `docs/test-lane.md`, not only
in the PR: outbound TCP, the parts of `~/.codex` the run needed, the codex
process's own in-memory login, each `mach-lookup` exception with its denial
line (and plainly, whether one of them reopens the Keychain), the `signal`
target form that let codex cancel its own children, and whether any bind or
inbound exception was needed. Record whether a codex tool item type other than
`command_execution` appeared in either run, because the in-process tools are
the reason the profile wraps the whole process. Record whether `--json` usage
was found and in what shape. Record that a vendor runner can still be named in
the implementer position, for plan 0072 or its successor.

## 6. Resources

- lease: branch `feat/0101-*`. Paths are as listed in the front matter.
- **`bin/orchestrator` is shared with plans 0072 and 0073**, both `ready` and
  unbuilt when this was filed. The edges are `path:` edges on each one's new
  test file (`tests/test_provenance_class.py`, `tests/test_implementer_sandbox.py`),
  the form `docs/feature-plans.md` prefers and the one 0073 itself uses against
  0072. **`docs/per-repo-models.md`** is 0072's lease and
  **`docs/implementer-sandbox.md`** is 0073's deliverable. The same edges
  sequence both.
- **`bin/fleet-lane`, `tests/test_fleet_lane.py` and `docs/test-lane.md` are
  shared with plan 0100** (the cap and record) **and plan 0102** (the meeting
  step and the prompt-hash fix, #659), and both went first. 0102 is sequenced by
  `path:config/meeting-findings.schema.json`, a file 0102 creates. The hold on
  0100 was carried only by the filing PR's title when this plan was filed
  (#663's second MEDIUM). **It is resolved:** plan 0100 is `done` on `main`
  (eba1801, "fleet-lane: a subscription lane has a cap and a record"), so
  the classifier D4 names and the record DoD 4 names both exist before this
  plan can dispatch. No `depends_on` edge is added for it, because the
  dependency is already satisfied on `main`.
- **Build the codex adapter on 0102's `bin/fleet-lane`, not on today's.** 0102
  moves `CONFINE_ROOT` to `tests/lane` and adds `enum` and `pattern` to
  `validate_schema`. The codex result goes through the same
  `check_result_files` and `validate_schema` as every other runner, under
  0102's confinement root and schema rules. Do not re-add a `tests/` root, and
  do not add a codex-only validator. Update the `tests/test_fleet_lane.py`
  codex cases (D5) against 0102's version of the file.
- read-only: `docs/adr/0006-blackbox-test-lanes.md` §6,
  `docs/measurements/adr-0006-blackbox-test-lanes.md` ("Codex 0.153.4 — no
  no-tools mode"), `bin/fleet-lane` `CLAUDE_TESTER_ARGV` (the posture this
  matches), `man sandbox-exec`, the `drive-a-coding-cli` skill's codex rows.
- prior art: plan 0066 (the registry entry and why it is unwired), plan 0070
  (fleet-lane and the claude tester's pinned argv), plan 0073 (the implementer's
  sandbox, which confines the network and leaves reads open. This plan
  confines reads and leaves TCP open. The difference is deliberate, because
  the two runners need opposite things.)
