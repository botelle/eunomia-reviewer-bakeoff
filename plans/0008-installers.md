---
id: 0008-installers
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-prepush", "bin/fleet-install-hooks", "bin/fleet-sim", "bin/fleet-pkill", "docs/enforcement.md", "tests/test_installers.py"]
depends_on: [0003-fleet-claim, 0007-fleet-cr]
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

# Enforcement installers (roadmap row 6)

## 1. Goal
The ledger stops being purely advisory: a push into another session's lane is
refused at the git boundary (postmortem control #1), a 4th simulator never boots
(#7), and a stray `pkill` can no longer reap another session's processes. The
2026-08-17 failure classes get their teeth — without ever making a broken
enforcement layer worse than the failures it guards.

## 2. Deliverables
- **`bin/fleet-prepush`** — the git pre-push hook body. For each pushed ref it
  derives the target repo (owner/name from `remote.origin.url`) and refuses when:
  (a) an ACTIVE `branch` lease on that repo+branch is held by a **different**
  session than `EUNOMIA_SESSION`; (b) pushed commits touch paths covered by an
  ACTIVE `paths` lease held by a different session; (c) pushed commits touch
  globs listed under `integrator:` in the target repo's `OWNERSHIP.yml` while
  the pusher holds no integrator-role lease for the repo (reusing plan 0007's
  role — one ownership model, not two).
- **`bin/fleet-install-hooks <repo-path>`** — writes `.git/hooks/pre-push`
  delegating to `fleet-prepush`. Refuses to clobber a foreign hook; re-running
  on its own hook is idempotent. Run by a human/coordinator per repo — never CI.
- **`bin/fleet-sim`** — `boot` wrapper: refuses a 4th booted simulator on the
  host, requires an ACTIVE `sim` lease for this host held by the caller, and
  binds the booted UDID onto that lease (under its lock — a legal transition,
  like `activated`). `shutdown` releases the binding.
- **`bin/fleet-pkill <pattern>`** — kills only matching processes that are
  provably the caller's: live descendants of its shell, or pids the session
  registered at spawn time (`--register`, descendant-verified then,
  start-time-guarded against pid reuse). A session cleaning up its servers can no longer
  reap a sibling session's; sims belong to `fleet-sim shutdown`.
- **`docs/enforcement.md`** — what each installer enforces, the override, and
  the OWNERSHIP.yml format (a `#`-commentable file of `integrator: <glob>`
  lines — deliberately not full YAML; stdlib-only parsers stay honest).

## 3. Boundaries
- **Block only on POSITIVE evidence; degrade open, loudly.** The hook blocks
  when it can *prove* a conflict (a foreign active lease, an integrator glob
  without the role). Ledger absent, repo underivable, `OWNERSHIP.yml` missing,
  off-opshost with no ControlMaster — each is a stderr WARN and an allowed push.
  An enforcement layer that can fail closed on infrastructure flake is the
  2026-08-27 guard incident at push granularity; Principle 5 says cooperative.
- **The override is explicit and logged.** `FLEET_PUSH_OVERRIDE=1` allows a
  blocked push, printing what it would have blocked. Per-invocation use is the
  convention; the hook cannot distinguish an exported standing override — that
  is on the operator (cooperative model).
- **The hook never mutates the ledger.** It reads leases and OWNERSHIP.yml;
  blocking/allowing is its only output. No lease writes, no events (a hook that
  emits would make every push a log line — awareness lives in the push itself).
- **Off-opshost reads ride an EXISTING ControlMaster only** (`ssh -O check` gate +
  `ProxyCommand=false` + timeouts — the fleet-heartbeat idiom verbatim). No
  master → WARN + allow. Never a fresh dial (the TIME_WAIT boundary).
- **`fleet-sim` refuses, never reaps.** At 3 booted sims the 4th boot is refused
  with the list of who holds what; it never shuts down someone else's sim to
  make room (Principle 4: nothing automated acts on other sessions' resources).
- **`fleet-pkill` kills only what the caller can PROVE is theirs.** Ownership
  wins over matching: live descendants of the invoking shell, or pids the
  session registered at spawn time (descendant-verified then, start-time
  guarded). Anything unproven is reported, not killed; launchd is never an
  ownership root. No `-9` default; TERM first.
- **Installers touch only what they name.** `fleet-install-hooks` writes exactly
  `.git/hooks/pre-push` in the named repo; refuses (never overwrites) a hook it
  didn't write; nothing global, nothing in `~`, nothing in CI config.
- **OWNERSHIP.yml is data from the TARGET repo — validate before use.** Globs
  are matched with `fnmatch` against repo-relative paths only; a glob cannot
  path outside the repo, and an unparseable file is a WARN + that check skipped
  (degrade the check, never the push — same family as degrade-the-row).

## 4. Definition of done
- Hook blocks a push to a branch whose active lease another session holds;
  allows the holder's own push; allows when no lease exists; allows with WARN
  when the fleet tree is absent; `FLEET_PUSH_OVERRIDE=1` allows with the
  override named on stderr.
- Hook blocks a push touching another session's active `paths`-lease globs, and
  a push touching `OWNERSHIP.yml` `integrator:` globs when the pusher lacks the
  role lease; allows when the pusher holds it.
- A deleted-branch push (zero local sha) and a tag push pass through untouched.
- `fleet-install-hooks`: installs, is idempotent on re-run, refuses a foreign
  pre-push hook, and the installed hook actually fires on a real `git push` to
  a local bare remote (integration-tested end to end).
- `fleet-sim boot` refuses the 4th sim (stubbed `simctl` via `FLEET_SIMCTL`),
  refuses with no active sim lease, binds the UDID onto the lease record under
  its lock on success; `fleet-sim shutdown` clears the binding.
- `fleet-pkill`: kills a descendant match; refuses (and names) a non-descendant
  match; pattern that matches nothing exits 1 quietly.
- All CLIs are stdlib-only python3.9, named refusals, never print secret
  material. Full suite green.

## 5. Handoff
Record: why block-on-positive-evidence/fail-open-loud is the only safe polarity
for a push hook (the 8/27 guard incident); the override's shape; why
OWNERSHIP.yml reuses the integrator role instead of a second ownership model;
the `FLEET_SIMCTL` seam that keeps sim tests off real simulators; and that the
deploy-wrapper and budget enforcement points remain rows 14 and post-v0.

## 6. Resources
- lease: branch `feat/installers`, paths as in front matter. No sims booted by
  tests (stubbed), no services.
- Installing the hook into real repos (~/dev/*) is a human/coordinator act
  after merge — documented in docs/enforcement.md, never performed by CI.
