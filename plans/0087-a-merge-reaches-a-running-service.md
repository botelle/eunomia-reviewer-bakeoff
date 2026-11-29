---
id: 0087-a-merge-reaches-a-running-service
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-deploy"
  - "bin/fleet-pin-advance"
  - "tests/test_fleet_deploy.py"
  - "tests/test_fleet_pin_advance.py"
  - "docs/deploy.md"
  - "plans/0087-a-merge-reaches-a-running-service.md"
depends_on:
  - "path:docs/adr/0015-an-environment-is-a-manifest-bound-to-a-provider.md"
---

# A merge reaches a running service, and a bad one rolls itself back

## 1. Goal

`bin/fleet-deploy` implements ADR-0015's `homefleet` provider for `dev`. For
each bound service, it notices a new commit on `main`, moves the pin, restarts
the unit under a `service` lease, verifies the health body, and rolls back to
the last verified SHA if the check fails. Every step is on the ledger.

## 2. Deliverables

- **D1. The manifest (`deploy/manifest.json` in the service's repo), version 1.**
  `docs/deploy.md` defines it, and `fleet-deploy validate <path>` checks it:

  ```json
  {"v": 1, "name": "lynceus",
   "health": {"path": "/healthz", "expect": "\"service\":\"lynceus\"", "timeout_s": 60},
   "deps": ["api/requirements.txt"],
   "secrets": ["kv/lynceus/token"]}
  ```

  - `health.expect` is **required** and non-empty.
  - `deps` lists files whose change needs host preparation.
  - `secrets` lists keyvault references and is informational only. The
    service's own start wrapper still fetches them.
  - `artifact` and `start`, which ADR-0015 §1 lists, are **optional in v1**.
    For `homefleet`, the artifact is the repository at the deployed SHA, and
    the start is the unit's own `ProgramArguments`. A manifest may state
    them, and `homefleet` then checks they agree. This is the contract lynceus
    plan 0022's manifest is written to.
  - Unknown keys and any `v` other than 1 are refused.
  - No field may name a host, address, unit label or provider (ADR-0015 §1).
- **D2. The binding: `config/environments.conf`**, read by `fleet-deploy`. One
  line per binding, in `services.conf`'s `key=value` style:

  `bind: dev:lynceus provider=homefleet repo=operator/lynceus service=opshost:lynceus pin=/Users/operator/.local/share/pins/lynceus base_url=http://192.0.2.5:8795`

  `service=` must name an enrolled `config/services.conf` row. This plan
  ships the parser and a test fixture. **The real file and its first line are
  plan 0088.**
- **D3. `fleet-deploy run [--binding dev:<name>] [--dry-run]`.** `--dry-run`
  prints what each step would do and changes nothing, emits nothing. The run
  holds a single-instance `flock` for its whole duration: overlapping runs
  would read each other's lease as a refusal.

  For each `homefleet` binding whose host is this machine:
  1. `git fetch` the pin, then read the target, `origin/main`.
  2. **Skip an already-attempted target.** If the ledger has a
     `deploy-started` for this binding at the target SHA and no
     `deploy-verified` for it, that commit was tried and failed. Do nothing
     until `main` moves to a different SHA (ADR-0015 §5, "does not retry").
  3. If the pin is not at the target, check that:
     - the target descends from the pin's HEAD;
     - the pin's tree is clean;
     - the broker vouches for `main`;
     - the manifest at the target validates;
     - no file in `deps` differs between HEAD and the target.

     On a failure, refuse and page **once per (binding, target SHA, reason)**,
     not every cycle. A `deps` change pages "host preparation needed" and
     does not move the pin.
  4. **Claim the `service` lease first.** If the claim is refused, change
     nothing (the pin does not move), and try again next cycle. Only with the
     lease held: emit `deploy-started`, move the pin (`checkout --detach
     <target>`), and restart through `fleet-svc`'s gate. If the restart
     itself is refused or fails, treat it as a failed health check (step 6),
     so the pin never sits at a SHA that is not running.
  5. Check health: the unit's pid changed since before the restart, **and**
     the body at `base_url + health.path` contains `health.expect` within
     `timeout_s`. If both pass, emit `deploy-verified` and release the lease.
  6. Otherwise roll back. Emit `deploy-started` for the last verified SHA,
     `checkout --detach` it, restart, and re-check. Page either way. If the
     rollback's check also fails, page, release, and **stop**. Step 2 keeps
     the next cycle from retrying the bad commit.
- **D3a. Identities.** The lease is held under the session id
  `fleet-deploy`, which `fleetlib._SID_RE` accepts. The ledger actor is
  `svc:fleet-deploy`, the `svc:` actor grammar from plan 0021. They are two
  identifiers for one component, and `docs/deploy.md` names both.
- **D3b. The owner's way out of a stopped binding.** `fleet-deploy retry
  --binding dev:<name> [--sha <sha>]` runs one cycle, ignoring step 2's skip
  for that SHA. It is for the owner at a terminal. It still requires every
  check in step 3 and the lease.
- **D4. The last verified SHA comes from the ledger**: the newest
  `deploy-verified` event for that environment and service, not a state file.
  - With no such event (the first run), `fleet-deploy` checks the pin's
    current HEAD. If it is healthy, it records a `deploy-verified` for it as
    the baseline. Otherwise it refuses and pages.
- **D5. `fleet-pin-advance` refuses a deploy-owned pin.** A pin named by any
  `environments.conf` binding is skipped with a named reason, even if it is
  listed in `FLEET_PINS`, which `fleet-pin-watch` also reads (ADR-0015 §4:
  one mover per pin). Watching a deploy-owned pin for drift stays allowed.
- **D6. Tests** (`tests/test_fleet_deploy.py`), each against a temporary git
  repo acting as origin, a stub health server, and a stub restart:
  - every D1 refusal;
  - a forward deploy that verifies, with events in order;
  - a deploy whose health body lacks `expect`, which rolls back to the
    verified SHA, re-verifies and pages;
  - a failed rollback, which stops with no retry on the next cycle;
  - a failed commit is not redeployed on the next cycle, but a newer commit
    is;
  - a refused lease claim leaves the pin unmoved;
  - a standing refusal pages once, not per cycle;
  - a health body that passes while the pid is unchanged is not verified;
  - a `deps` change, which pages and leaves the pin unmoved;
  - a non-descendant target and a dirty tree, each refused;
  - the first-run baseline.

  `tests/test_fleet_pin_advance.py` gains D5's case.
- **D7. `docs/deploy.md`**: the manifest, the binding, the cycle, rollback,
  and how to read a deploy off the ledger.

## 3. Boundaries

- **Never restart an enrolled unit with bare `launchctl`/`systemctl`.** *Why
  it matters:* `fleet-svc`'s gate is what stopped two runners being killed as
  each other's strays (plan 0029). A deployer that bypasses it re-opens the
  failure the lease exists for.
- **Never pass the health check on a status code alone.** *Why it matters:* a
  Cloudflare Access page and a login page both return 2xx. `lib/deploy.sh`
  made `expect` mandatory after exactly that false green kept a monitor green
  through an outage.
- **Roll back only to the last verified SHA, and never twice.** *Why it
  matters:* ADR-0015 §5 permits an automatic rollback because it leaves no
  choice to make. Any other target, or a retry loop, is a decision the ADR
  did not grant.
- **Do not install dependencies.** *Why it matters:* opshost runs services on the
  system `python3`, and venvs are not relocatable. Installing into a live
  interpreter from a scheduled job is how a deploy breaks every other service
  on the host. ADR-0015 leaves preparation to the provider, decided later.
- **Only this host's bindings.** *Why it matters:* other hosts need the ssh
  ControlMaster path and their own enrolment. ADR-0015 adds them one at a time,
  and this plan adds none.
- **Every `git fetch` rides one reused ssh connection.** *Why it matters:* the
  pin's remote is ssh on `:3022`. A connection per call per cycle is the
  pattern that exhausted TCP on opshost in August. Use the host's existing
  ControlMaster config and do not open a new one per binding.
- **Do not touch any service's repository, and do not write the real
  `environments.conf`.** *Why it matters:* the manifest is a `deploy` change in
  that repo (lynceus plan 0022), and the binding is plan 0088. ADR-0014 keeps
  each as its own pull request.

## 4. Definition of done

- `python3 -m pytest tests/test_fleet_deploy.py tests/test_fleet_pin_advance.py -q`
  passes, and the full suite stays green.
- `fleet-deploy validate` accepts D1's example and refuses a copy with
  `health.expect` removed.

## 5. Handoff

State the ledger query that answers "what is running in dev for X, and since
when", so lynceus can later show it. Name the session id the deployer uses for
its `service` lease.

## 6. Resources

- `docs/adr/0015-an-environment-is-a-manifest-bound-to-a-provider.md`
- `bin/fleet-pin-advance`: the descendant, clean and broker checks to reuse
- `bin/fleet-svc` `_gate`, `config/services.conf`, `docs/service-lease.md`
- `bin/fleetlib.py` `emit`; SPEC's `deploy-started`/`deploy-verified`
- `operator/infra` `lib/deploy.sh` `ensure_service_up`/`rollback_to`: the
  verify-and-roll-back shape, including the mandatory `expect`
