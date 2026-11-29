---
id: 0024-container-evaluation
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves, no event type, no lease shape; this changes where two workloads run and records what was measured"
paths: [".forgejo/workflows/ci.yml", "docs/fleet-history.md", "docs/adr/0007-container-runtime.md", "plans/0024-container-evaluation.md"]
depends_on: [external:cihost-runner-config, external:speakhush-deploy, external:cihost-caddy]
---

# Two workloads leave the host: CI jobs and one service

## 1. Goal

Two questions get measured answers instead of opinions: whether CI jobs on
cihost should run in containers rather than as the operator's user on the
host, and whether Apple's `container` runtime or the colima/Docker VM already
running there is the fleet's container runtime for services. The answers land
as an ADR with the numbers beside them, and two workloads have moved by then.

## 2. Deliverables

### Track A — CI jobs off the host

- **A second runner label on cihost**, beside the existing `cihost` (host
  executor): `cihost-linux`, executor `docker://` an image that carries
  `git`, `node` and `python3` — the act-convention runner image
  `ghcr.io/catthehacker/ubuntu:act-22.04`, pinned by digest in the handoff.
  Not `python:*-slim`: `actions/checkout@v4` is a JavaScript action and needs
  `node` in the job container on this act-based runner, and four tests in
  this suite spawn `git` (`test_installers`, `test_fleetlib_workspace`,
  `test_fleet_candidate`, `test_orchestrator`). The image is not assumed to
  run the suite because it has those three binaries: the installers tests
  also depend on orphans reparenting to PID 1 and on `ps -o lstart` fields,
  so the first `cihost-linux` run is the demonstration, and a test that the
  image cannot satisfy is recorded in the handoff with its reason rather
  than skipped quietly. The daemon is colima's (`~/.colima/default/docker.sock`,
  Docker 29 in an Ubuntu 24.04 VM with 4 CPU and 7.7 GiB — already running,
  already `brew services`-persistent).
- **The runner settings are the isolation boundary, so they are named here,
  not left to the operator's judgement:** `container.docker_host: "-"`, the
  one value that does **not** mount a socket into the job — in forgejo-runner
  and act_runner alike, `automount` and any URL value bind-mount that socket
  into every job container at `/var/run/docker.sock`, and colima mounts the
  operator's `$HOME` writable into its VM by default, so a job that can reach
  the daemon can `docker run -v` the home directory back. The daemon the
  runner itself talks to is chosen by `DOCKER_HOST` in the runner's
  LaunchDaemon environment, pointing at colima's socket; the root daemon's
  own home has no colima socket, so without that line the runner finds no
  daemon and the label never comes up, which is the loud failure, not the
  quiet one. Then `container.privileged: false`; `container.valid_volumes: []`
  so a workflow cannot declare its own mounts; and colima's `mounts:` as
  found, recorded in the handoff. The config change and the re-register are
  `external:cihost-runner-config` — the file lives at `~/agent/runner/config.yaml`
  on cihost, outside any repo, and the operator applies it; this plan carries
  the exact lines in §5 for the runbook.
- **eunomia's own `ci.yml` moves to `runs-on: cihost-linux`** as the first
  migration: no Xcode, no simulator, a test suite that already runs in a
  throwaway venv, and the repo whose tests the operator most often waits on.
  Its `git` and `node` needs are exactly why the image above is the image.
- **A reach probe job**, `probe-reach`, in the same workflow, on both labels,
  that tests **absolute host paths** — `/Users/operator/agent`, the operator's
  settings file under `/Users/operator/.claude`, and
  `/opt/homebrew/var/forgejo/data` — and reports each as reachable or not.
  Never `~`: inside the image `$HOME` is `/root`, so a tilde probe reports
  *not reachable* because `/root/agent` does not exist, not because the host
  is out of reach. The probe also asserts the two routes back to the host are
  closed: no Docker socket (`/var/run/docker.sock` absent and `DOCKER_HOST`
  unset) and no bind mount from the host at all — read as: every `/proc/mounts`
  entry whose source device is a virtiofs or 9p share, or whose mount point
  is anything other than the image's own layers, `/proc`, `/sys`, `/dev` and
  the workspace the runner creates. A check for the literal string `/Users`
  is not enough: a bind mount shows its in-container target, so
  `-v /Users/operator:/h` appears as `/h`. On `cihost` all three paths
  are reachable today — talos #12's CI failure showed it, four tests reading
  the operator's real settings file from a job — and that is restated as a
  test. On `cihost-linux` the job must show three *not reachable* and both
  routes closed. The probe prints reachability only, never content, and never
  a path outside the ones it names.
- **Timing**, recorded per run in the workflow summary: checkout, dependency
  install, tests, total. Both labels pip-install every run today (`ci.yml`
  creates a venv and installs pytest each time); the difference is that the
  host keeps a warm pip cache and the container starts from the image. Both
  numbers go into `docs/fleet-history.md` so the cost of isolation is a number,
  and whether a persistent cache volume is worth its own plan is answered by
  that number.
- **Xcode workflows do not move.** The 28 `runs-on: cihost` workflows that
  say *has Xcode* or *Swift toolchain* in their comment keep the host label;
  a Linux container has no Xcode. The label split is the whole design: the
  job says which world it needs.

### Track B — one service into a container, twice

- **speakhush's API** (FastAPI on cihost `:8001`, deployed today by
  `git archive | tar` into a venv and a `pkill` under a root LaunchDaemon) is
  built as an image from the repo's own `Containerfile` (added under
  `external:speakhush-deploy`, in that repo) and run **both** ways, one after
  the other, on a spare port:
  1. under colima/Docker, the runtime already on the host;
  2. under Apple `container` 1.3.1, installed on cihost on 2026-09-06 and
     currently stopped (its apiserver is not registered with launchd; 1.4 GiB
     of image and kernel content remain under its support directory).
- **Measured for each**, and written to `docs/fleet-history.md`: cold start
  to first 200; warm restart; resident memory of the VM or container; whether
  the published port is reachable from opshost and from edgehost (the Cloudflare
  tunnel host that actually fronts it); whether it survives a cihost reboot
  unattended (Apple `container system start` is not login-persistent — it
  needs `brew services start container`, and the apiserver was found
  unregistered this morning); readiness lag after `running` (measured at 1–3 s
  on 2026-09-06 and known to vary); and the rollback time to the venv.
- **The firewall question is answered on a host that is not cihost.** The
  2026-09-06 session stopped short of enabling cihost's application firewall
  because Forgejo, the runner and caddy are unsigned Homebrew binaries that
  the firewall would gate, and cihost is the fleet's git server. The
  Local Network Privacy behaviour of a published container port is measured
  on opshost or vaulthost with the firewall on, and the result is recorded as
  *measured elsewhere*, not assumed for cihost.

### The record

- **`docs/adr/0007-container-runtime.md`**: which runtime the fleet uses for
  services on macOS hosts, and which executor CI uses, with the measurement
  table. Status *Proposed* until the operator merges it; the plan is done when the
  ADR is filed, not when a runtime "wins".
- A ROADMAP row is not added by this plan; the ADR names the follow-ups (the
  remaining Python workflows across repos, the speakhush cutover, the runner
  capacity number) and each becomes its own plan.

## 3. Boundaries

- **Do not containerise anything that reads a SQLite file the host writes.**
  The CI-log sidecar (pr-proxy plan 0002) reads Forgejo's database; the
  leak watcher reads `~/.claude/projects`; fleet tools read `~/dev/.fleet`.
  A container sees those through a virtiofs mount into a Linux VM, and SQLite
  lock coherence across that boundary is not something to discover in
  production. Host processes stay host processes. Candidates are services
  with no host-file coupling: speakhush's API, evalrig, the Minos proxy shape.
- **Do not move Xcode or simulator jobs, and do not remove the `cihost`
  label.** Twenty-eight workflows depend on it and nothing in a Linux image
  can replace it. The split is additive: a new label, chosen per job.
- **Do not put the runner itself in a container.** It is a root LaunchDaemon
  today precisely because a user agent was silently blocked by Local Network
  Privacy (the SPIRE agent lesson). The runner stays where it is; only the
  jobs it spawns change executor.
- **Do not enable cihost's application firewall as part of this plan.** The
  2026-09-06 analysis stands: it gates unsigned Homebrew binaries per app, and
  the git server, the CI runner and caddy are three of them. Measure LNP on
  another host; a firewall change on cihost is its own decision with its own
  runbook and its own window.
- **Do not publish a container port on every interface.** Apple
  `container -p 8099:80` binds every host interface, so a test service is
  LAN-reachable the moment it starts; publish on `127.0.0.1` for tests and on
  the one address a service is meant to serve. **On the colima leg the rule
  is loopback plus a named host proxy**, not a LAN bind: Docker's `-p` binds
  inside the VM, which has no cihost LAN address, so the only binds that work
  there are loopback and all-interfaces. The opshost and edgehost reachability
  measurement therefore goes through caddy on cihost — already running for
  the Ollama proxy on `192.0.2.4:11435` — with one site block forwarding the
  LAN address to the container's loopback port (`external:cihost-caddy`). The
  two legs are then measured through the same door, which is also what
  production would look like.
- **Do not treat `running` as ready.** Both runtimes report `running` before
  the port forwarder answers (1–3 s measured). Every probe in this plan polls
  the port; a start script that checks state and returns is the flake the
  2026-09-06 note warns about.
- **Do not build the image from the working tree.** `git archive` of the
  commit under test, the same way the current deploy already ships files, so
  the image is the commit and nothing else — the same rule as *never build
  over prod dir*.
- **Do not raise runner capacity above 1 in this plan.** Two jobs sharing a
  host checkout corrupt each other's venv today (the note at the top of
  `ci.yml`); containers remove that collision, but the number is a separate
  measurement with a separate blast radius (the merge-train wait). Record the
  queue depth observed; do not change the number.
- **Do not decide the runtime by feature list.** Apple's runtime has no
  compose and no Docker socket without thinly adopted shims; colima has both
  and is already running. That is a fact, not a verdict — the verdict is the
  measurement table plus one sentence about which failure mode the fleet can
  live with. If the numbers are close, the runtime already running wins by
  default, because a second VM on cihost is memory the models need.
- **Do not leave the Apple runtime's 1.4 GiB behind without a decision.** If
  the ADR picks colima, `container system stop` and the support directory
  removal are named in the handoff as the operator's act; if it picks Apple,
  `brew services start container` is named the same way. Silence leaves a
  half-installed runtime for the next session to trip on.

## 4. Definition of done

- The `cihost-linux` label exists with the settings in §2 (`docker_host: "-"`,
  `DOCKER_HOST` in the daemon's environment, `privileged: false`,
  `valid_volumes: []`); eunomia's `ci.yml` runs green on it three consecutive
  pushes; the `probe-reach` job shows three *reachable* on `cihost` and, on
  `cihost-linux` for the same commit, three *not reachable* by absolute path
  plus *no Docker socket* and *no host bind mount* by the §2 definition. A
  probe that reports the paths unreachable but either route open fails the
  DoD.
- speakhush's API under colima is reached from opshost and edgehost through the
  caddy site block, and its own bind is loopback (`docker port` shows
  `127.0.0.1`, never `0.0.0.0`).
- `docs/fleet-history.md` carries a table with both labels' checkout, install,
  test and total times for the same three runs, and the observed queue depth.
- speakhush's API answers 200 under colima, then under Apple `container`,
  reached from opshost and from edgehost through the caddy site block on both legs
  (the container itself on loopback, per §3), with the measurements listed in
  §2 filled in for both; the reboot-survival row has an answer for each.
- The LNP row says *measured on <host> with firewall on: <result>*, or says
  *not measured* — never blank, never assumed.
- `docs/adr/0007-container-runtime.md` exists, `Status: Proposed`, with the
  table, the decision, and the named follow-ups; `fleet-plan lint` passes on
  this file; `python3 -m pytest tests/` passes on both labels.

## 5. Handoff

Record: the exact runner `labels:`, `docker_host:`, `privileged:` and
`valid_volumes:` lines applied on cihost, the `DOCKER_HOST` line in the
runner's LaunchDaemon plist, colima's `mounts:` as found, the
image digest the label was pinned to, and the re-register step (the runner
re-registers as a new runner if `.runner` is removed — say what was done
instead); the caddy site block as written; the `probe-reach` output verbatim
for both labels; which runtime the ADR chose and the one sentence why; the
readiness lag observed per runtime; whether the Apple apiserver was
registered with launchd or removed, and which; the memory the colima VM holds
at idle versus under the speakhush image; and every workflow that should
move to `cihost-linux` next, by repo, with the one that cannot and why.

## 6. Resources

- lease: branch `feat/container-evaluation`; paths per front matter. cihost
  port `8011` for the speakhush trial (nothing listens there today); no
  simulators; no production port touched.
- external: the runner config on cihost, the caddy site block on cihost, and
  the speakhush `Containerfile` are applied by the operator, by the operator,
  and by a speakhush PR respectively; this plan records them and waits on
  them.
- prior measurements: the 2026-09-06 "Docker vs Apple Container" session
  (port publishing, vmnet reachability, readiness lag, firewall caveat) — do
  not re-run those; cite them and extend.

## Outcome (2026-09-11)

**Built by hand before this plan dispatched, and superseded in part.** Marked
`abandoned`, not `done`: the work did not come through this plan's pipeline, and
one of its two tracks was overtaken by a decision.

**Done, and on `main`:**

- eunomia's CI runs on `cihost-linux` — `.forgejo/workflows/ci.yml` and
  `plans.yml` — including the `probe-reach` job.
- The runner configuration listed here as `external:cihost-runner-config` is
  applied on cihost: the `cihost-linux` label, `valid_volumes: []`,
  `privileged: false`, and `DOCKER_HOST` in the runner's LaunchDaemon.
- The cihost versus `cihost-linux` timings are in `docs/fleet-history.md`, which
  records the label as `docker://ghcr.io/catthehacker/ubuntu:act-22.04` on the
  colima VM.
- The runtime decision is ADR-0007, amended on 2026-09-08 (brianpoints is in
  colima) and 2026-09-09 (Decision 2 suspended: Apple `container` 1.3.1 stopped
  forwarding published ports).

**Not done, and not to be revived from this text:**

- **Track B** — speakhush's API measured in a container under both runtimes. Its
  Apple `container` leg is superseded by ADR-0007's 2026-09-09 suspension. Its
  colima leg needs a speakhush API `Containerfile` (only
  `api/watchers/gmail/Containerfile` exists) and a caddy site block for `:8011`
  on cihost (absent). If a containerised speakhush is still wanted, that is a new
  plan sequenced with `plan-a-feature`, not this one.

**Why this was urgent:** the plan was `ready`, and would have dispatched the
moment eunomia#322 released its lease — re-migrating finished CI, re-measuring
settled numbers, and rewriting an ADR that carries two reviewed amendments.
