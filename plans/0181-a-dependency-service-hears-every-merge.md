---
id: 0181-a-dependency-service-hears-every-merge
status: ready
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "A SPEC revision: fleet-depsd is a second resident process on opshost. It holds a service lease for itself (<host>:fleet-depsd), keeps every fact in fleet.db, and can be killed at any instant. It owns two more derived tables, dependency_hold and dependency_scan. fleet-watch consumes a wake spool under ~/dev/.fleet/wake/. No event type or lease type changes."
paths:
  - "bin/fleet-depsd"
  - "bin/fleet-watch"
  - "launchd/org.eunomia.fleet-depsd.plist"
  - "config/services.conf"
  - "tests/test_fleet_depsd_serve.py"
  - "tests/test_watch_wake.py"
  - "docs/depsd.md"
  - "docs/fleet-db.md"
  - "docs/declared-behaviour.md"
  - "SPEC.md"
  - "plans/0181-a-dependency-service-hears-every-merge.md"
depends_on:
  - "path:tests/test_dependency_attestation.py"
  - "path:operator/hosttools:bin/fetch-fleet-depsd-webhook-secret.sh"
  - "path:operator/hosttools:bin/fetch-fleet-depsd-attest-token.sh"
---

# A dependency service hears every merge, records every hold, and wakes the watcher

## 1. Goal

`fleet-depsd`, a resident service on opshost, re-checks every held plan when a
watched repository's `main` moves or the owner attests an `external:`. It
keeps the full list of holds in `fleet.db`, serves it and the attestations
over a small LAN API, and wakes `fleet-watch`, so a plan whose last hold
clears dispatches within minutes rather than at the next 15–18-minute cycle.

## 2. Deliverables

### What is true when this starts

- Plan 0180 is built:
  - `external:<slug>` is met by a row in `dependency_attestation`;
  - `plan:<owner/repo>:<id>` exists;
  - `_plan_dependency_blocks` returns every unmet entry;
  - `bin/fleet-depsd` has `SCHEMA` (the attestation tables) and a
    read-only `attestations` listing. **Nothing writes an attestation yet**:
    the owner decided (2026-11-02) that the POST below is the only writer.
- `fleet-watch --resident` runs under `org.eunomia.fleet-watch`. A cycle took
  647–1061 s in the last eight summaries in `~/dev/.fleet/watch.log`
  (2026-11-01). The loop then sleeps the rest of `FLEET_WATCH_INTERVAL` (120)
  in one-second ticks, checking a stop flag. A hold that clears now waits for
  the next pass of the dispatch loop.
- Nothing listens for merges. `fleet-deps` (60 s, `StartInterval`) recomputes
  statuses on open PRs only.

### D1. `fleet-depsd serve`: the trigger and the recompute

**Process and lease**

- A resident process. Before it binds, it takes a `service` lease on
  `<host>:fleet-depsd` through `fleet-claim`, the way `fleet-watch`
  `acquire_service_lease` does, and heartbeats it each loop. It releases the
  lease on SIGTERM.
- It refuses to start while another holder has the lease.
- A flock on `~/dev/.fleet/locks/fleet-depsd.lock` stops a second instance on
  the same host.

**Recompute**

`recompute()` does one full pass. For every repository in the dispatch list of
`conf_repos()`:

- read `plan_files(repo, token)` with the read token `fleet-watch` uses
  (`_token()`);
- for every `ready` plan, call `_plan_dependency_blocks` with **no**
  `plan_id`, so no owner-met cache is written;
- replace that repository's rows in `dependency_hold` in one transaction.

When a repository's `plans/` cannot be read, keep its previous rows. Mark its
`dependency_scan` row `ok = 0` with the reason. Never delete holds on a read
failure.

**Triggers**

A trigger only sets a dirty flag. One worker thread runs `recompute()` while
the flag is set, so a burst of triggers costs one pass. The triggers are:

- a verified push delivery (D2);
- a successful attestation POST (D3);
- the poll backstop, every `FLEET_DEPSD_POLL` seconds (default 600, accepted
  60..3600, anything else exits 2);
- start-up.

**One-shot mode**

`serve --once [--dry-run]` runs a single `recompute()` with no bind and no
lease, then exits. With `--dry-run` it prints the holds and the wakes it would
write, and writes nothing.

**Wake**

After each pass, compare the rows before and after. A `(repo, plan)` that had
at least one hold and now has none, and is still `ready`, gets a wake file
(D4).

**Write the wake files before committing the transaction that deletes the
holds.** If the process dies between the two:

- the holds are still in the table;
- the next recompute sees the same transition and rewrites the same wake
  file name;
- the duplicate is harmless, because a wake is only a hint.

The other order loses the wake for good. Once the deletion has committed, no
later pass sees "held, then clear" again.

### D2. `POST /webhook/forgejo`: push deliveries, verified

- **Verify first.** Read at most 1 MiB of body; over that, return `413`.
  Verify `X-Forgejo-Signature`, an HMAC-SHA256 hex digest of the raw body,
  with `hmac.compare_digest`. A missing or bad signature returns `401`, with
  nothing parsed.
- **No secret loaded**: return `503`.
- **Ignore what is not a push to a watched main**: `204` for an event that is
  not `push`, a `ref` that is not `refs/heads/main`, or a
  `repository.full_name` outside `repos.conf`.
- **Otherwise** set the dirty flag and return `202`.
- **The payload is a trigger, never a fact.** The recompute re-reads `main`
  from the forge (SPEC Principle 3).
- **Logging.** Log only the delivery id, the repository and the outcome code.
  Never log a header value or the body.

**The secret**

- Read it from `FLEET_DEPSD_WEBHOOK_SECRET_CMD`, default
  `~/bin/fetch-fleet-depsd-webhook-secret.sh`, run like `_run_token_helper`.
  The value arrives on stdout and is held in memory only.
- Fetch it at start with backoff. If it is unavailable, page once and keep
  serving everything else. The poll backstop still clears holds. Retry the
  fetch each poll.
- The helper is a host tool from `operator/hosttools`. Its call site carries a
  comment naming that repository, the script and the commit that added it
  (`file-a-plan` check 5).

### D3. The read and attest API (the contract the sibling plans consume)

Every response is JSON. Read endpoints are unauthenticated on the LAN bind.
They expose plan ids and dependency names, which are already readable in
every plan file. Write endpoints authenticate the caller.

- `GET /api/v1/holds` returns `{"computed_at": <unix>, "unreadable":
  [<repo>...], "holds": [...]}`.
  - Each hold is `{"repo", "plan", "dep", "form", "reason", "detail",
    "since"}`.
  - `form` is one of `plan`, `path`, `pin`, `owner`, `external`.
  - `since` is the row's `created_at`.
  - `computed_at` is the oldest `dependency_scan.scanned_at`, so a stale view
    shows as stale.
- `GET /api/v1/attestations` returns `{"attestations": [{"slug", "note",
  "attested_at", "attested_by"}]}`. `attested_by` is the latest `attest`
  change's actor.
- `POST /api/v1/attestations` takes `{"slug": ..., "note": ...}`.
  - **The request must come from this host.** Check the connection's peer
    address before reading the `Authorization` header or the body. It must be
    one of this host's addresses: `127.0.0.1`, `::1`, or the configured bind
    address (`192.0.2.5`).
    - When lynceus on opshost connects to `http://192.0.2.5:8797`, the kernel
      delivers it over loopback. The request and its token never reach the
      wire.
    - Any other peer gets `403`, and the handler never compares the token.
      The refusal is logged with the peer address and nothing from the
      request: no header, no body, no token.
  - **Owner only.** The caller sends `Authorization: Bearer <token>`, checked
    with `hmac.compare_digest` against the token from
    `FLEET_DEPSD_ATTEST_TOKEN_CMD` (default
    `~/bin/fetch-fleet-depsd-attest-token.sh`, from hosttools, with a
    call-site comment).
  - Lynceus holds the same token and calls server-side after its own owner
    authentication. The phone never holds it.
  - A missing or wrong token returns `401`. No token loaded returns `503`.
  - The slug must pass plan 0180's `EXTERNAL_SLUG_RE`, or `422`.
  - The slug must be cited by at least one row in `dependency_hold`, or `422`
    with "no held plan cites external:<slug>". This catches a typo from a
    tap. There is no way to attest ahead of a plan; file the plan first.
  - `note` is optional, a string of at most 500 characters.
  - Write through `record_attestation(con, slug, note, actor, source,
    action)`, added to `bin/fleet-depsd` by this plan. It writes
    `dependency_attestation` and `dependency_attestation_change` in one
    transaction, inserting the row or updating its note and `updated_at`.
    The actor is `lynceus`, the source `api`.
  - Return `201` with the row, and set the dirty flag.
- `DELETE /api/v1/attestations/<slug>` revokes. The rules are the same as the
  POST: the peer check comes first and returns `403`, then the token (`401`
  or `503`), then a slug that fails the regex (`422`).
  - It deletes the row and records a `revoke` change through
    `record_attestation`. An absent slug returns `404` and writes nothing.
  - Revoke moved here from 0180: it writes the same table, so it gets the
    same protection. Lynceus 0044 does not call this route; the contract
    with the siblings is unchanged.
- `GET /healthz` returns `{"lease": <id>, "webhook_secret": bool,
  "attest_token": bool, "last_scan": <unix>}`. Booleans only, never a value.
- Anything else returns `404`, and a wrong method returns `405`.

### D4. The wake: a spool directory `fleet-watch` already polls

**The producer** (`fleet-depsd`) writes
`~/dev/.fleet/wake/<sha1(repo|plan)>.json` containing `{"repo", "plan",
"reason", "at"}`.

- It first writes a temporary file named `.tmp-<random>` in the same
  directory, then `os.replace`s it into place, so a reader never sees half a
  file.
- The same plan always gets the same name, so wakes for it coalesce.

**The consumer** is in `bin/fleet-watch`.

- `_take_wakes()` lists the directory but considers only names matching
  `^[0-9a-f]{40}\.json$`. It never touches `.tmp-*` files, so it cannot
  consume or delete a file the producer has not yet published.
- It unlinks each matching file **before** acting (consume-once) and returns
  the valid `(repo, plan)` pairs. A malformed matching file is unlinked with
  a warning.
- `_service_wakes(...)` runs, for each pair, the same per-plan path the
  dispatch loop runs. Extract that body into one function, `_dispatch_one`,
  with no change in behaviour, and call it from both places.
  - The repository must be in `repos()`.
  - Hold, cap and gate checks are applied exactly as in the loop: the quota
    hold, the cap, `verdict`, main health for that repository, dependencies,
    overlap, dedupe, the review path and the human-merge gate.
  - Run the whole wake dispatch with `_plans_memo` bypassed: the woken
    repository's `plans/`, and every other repository a `plan:` edge
    reaches, are read fresh through `plan_files`.
    - The memo may predate the change that cleared the hold. The dispatch
      loop and `orphan_sweep` fill it earlier in the same cycle.
    - Through a stale memo, a just-cleared `plan:` edge would read unmet, the
      wake would be spent, and the plan would wait a full cycle.
    - Restore the memo afterwards for the rest of the cycle.
  - A wake for a plan that is still blocked, or is not `ready`, is consumed
    and does nothing more. The normal cycle covers it.
  - After any spawn, refresh `inflight` and `live`, so the loop does not
    dispatch the same plan twice.

**Checkpoints.** The consumer runs:

- in the resident sleep loop, on the one-second tick, when the directory is
  non-empty. The cycle's preconditions are factored into one
  `_cycle_preflight()`: repos.conf, the orchestrator being ready, the broker,
  the token and the quota hold.
  - A failed preflight leaves the wake files in place, and is not retried
    for 60 s, so a downed broker is not probed every second.
  - A wake serviced from the sleep loop opens and closes the same per-cycle
    state `cycle()` does (memos, `_rp_state`, `_review_path_finish`).
  - This checkpoint runs only when a cycle returns early, because cycles
    longer than the interval leave no sleep. The in-cycle checkpoints below
    carry the normal case.
- inside `_cycle`, after each top-level phase that follows the token read:
  the question, orphan, lane, meeting and main-health sweeps.
- before each repository in the dispatch loop.

**Phase timings.** The cycle summary line gains each phase's seconds, so the
worst-case wake latency is the longest phase and can be read off the log.

### D5. The tables (derived tier)

The tables are added to `fleet-depsd`'s `SCHEMA`, so `fleet-db-migrate`
creates them. Timestamps are REAL unix, `NOT NULL`. Both tables are written
only by `fleet-depsd`. They hold no actor and no history, because they are
derived state that a recompute rebuilds.

- `dependency_hold`: `repo`, `plan`, `dep`, `form`, `reason`, `detail`,
  `created_at`, `updated_at`, with PK `(repo, plan, dep)`. `created_at` is
  kept across recomputes while the hold persists, so `since` is true.
- `dependency_scan`: `repo` (PK), `scanned_at`, `ok`, `detail`,
  `created_at`, `updated_at`.

### D6. The unit, the bind, enrolment

- `launchd/org.eunomia.fleet-depsd.plist`:
  - runs `/usr/bin/python3 ~/.local/share/pins/eunomia/bin/fleet-depsd serve`
    from the pin;
  - `KeepAlive` `{SuccessfulExit: false}` and `ThrottleInterval` 60;
  - logs to `~/dev/.fleet/depsd.log`;
  - no secret in the plist, only the two `*_CMD` paths;
  - a pin-provenance comment, as `org.eunomia.fleet-deps.plist` has.
- The bind comes from `FLEET_DEPSD_BIND`, default `192.0.2.5:8797`. A
  wildcard address (`0.0.0.0`, `::`) is refused with exit 2.
- `config/services.conf` gains `service: opshost:fleet-depsd supervisor=launchd
  domain=gui primary=org.eunomia.fleet-depsd also=- config=-`.

### D7. Docs and SPEC

- `docs/depsd.md` covers:
  - what triggers a recompute, and the poll backstop;
  - the API contract, with status codes;
  - how the caller authenticates;
  - the wake spool and its checkpoints;
  - the install order (handoff);
  - what each page means.
- `docs/fleet-db.md`: the two derived tables.
- `docs/declared-behaviour.md`: `fleet-depsd serve` exits and writes, and
  `fleet-watch`'s wake consumption.
- `SPEC.md`: a dated revision saying `fleet-depsd` is permitted to be resident
  under Principle 2's conditions: a service lease, every fact in `fleet.db`,
  and a kill loses nothing. The revision also says the API is a view over
  tables that any reader may read directly.

### D8. Tests

`tests/test_fleet_depsd_serve.py`, with a stubbed forge, a temporary
`fleet.db` and a server on `127.0.0.1:0`:

**Webhook**

- a correctly signed push to `main` of a listed repo returns `202` and marks
  the service dirty;
- a bad signature, a missing signature, and a signature over a different body
  each return `401`, with nothing parsed;
- no secret loaded returns `503`;
- over 1 MiB returns `413`;
- a non-push event, a non-main ref and an unlisted repo each return `204`;
- the log line for a delivery contains neither the signature nor the body.

**Recompute**

- an `external:` hold appears in `/api/v1/holds`;
- after `POST` with the right token, the hold is gone and a wake file names
  that plan;
- a plan with two holds where one clears writes no wake;
- an unreadable `plans/` keeps the old rows and lists the repo in
  `unreadable`;
- `since` survives a recompute.

**Attestation POST**

- a POST from a peer that is not this host, sent with the correct token, gets
  `403`. Prove with a spy on the comparison that the handler never compares
  the token, and that nothing is written. The log line holds the peer address
  and neither the token nor the body.
- a POST from `127.0.0.1`, and a POST from the host's own bind address
  (stubbed as the peer), both take the normal auth path: the right token gets
  `201`, the wrong token `401`;
- no token or the wrong token returns `401`, and nothing is written;
- an uncited slug returns `422`, and a malformed slug returns `422`;
- a change row is written with actor `lynceus`;
- DELETE: a non-local peer gets `403` with no token comparison, the wrong
  token gets `401`, and a held slug is revoked with a `revoke` change row.
  An absent slug gets `404`, and the plan holds again at the next recompute;
- **only the handlers write.** A test scans `bin/` and fails if any file
  other than `bin/fleet-depsd` contains an `INSERT`, `UPDATE`, `DELETE` or
  `REPLACE` against `dependency_attestation` (with or without `_change`).
  Inside `bin/fleet-depsd`, it fails if `record_attestation` is called from
  anywhere but the POST and DELETE handlers (an AST walk of call sites).
  Also confirm `fleet-depsd` rejects `attest` and `revoke` as subcommands.

**Startup refusals**

- a wildcard bind exits 2;
- `FLEET_DEPSD_POLL=30` exits 2;
- a held lease makes the process refuse to start.

`tests/test_watch_wake.py`:

- a wake file is consumed once, and a malformed file is removed;
- a woken plan whose hold has cleared is dispatched through `_dispatch_one`
  with the same gates: it is not dispatched under a quota hold, at cap, on a
  refused verdict or on a red main;
- a woken plan that is still blocked is consumed without a dispatch;
- a wake placed during a stubbed long phase is serviced at the next phase
  boundary, before the dispatch loop;
- a plan dispatched by a wake is not dispatched again by the loop in the same
  cycle;
- a wake for a repository not in `repos()` does nothing;
- a woken plan held on `plan:<other>:<id>`, where `<other>` was memoised at
  `ready` earlier in the same cycle and is now `done` on the stub, is
  dispatched, because the memo is bypassed;
- `_take_wakes()` run while a `.tmp-*` file exists leaves it in place, and
  the producer's `os.replace` then succeeds;
- killing `fleet-depsd` (stubbed) after the wake write and before the hold
  commit leaves the holds in place. The next recompute rewrites the same
  wake;
- a failed preflight in the sleep loop leaves the file in place.

## 3. Boundaries

- **Resolve dependencies only through `_plan_dependency_blocks`.** *Why it
  matters:* one definition of "met" (plan 0107 §3). A service that
  re-implemented the forms would report a hold clear while dispatch still
  refused, and the wake would fire for nothing.
- **The service never dispatches, and never spawns `fleet-watch`.** *Why it
  matters:* only the resident watcher can parent an orchestrator. A detached
  spawn from another process loses local-network access (SPEC, 2026-09-10:
  six of six dispatches died). The wake is a request, and the watcher still
  applies every gate.
- **Use a spool file, not a signal, a socket or a restart.** *Why it
  matters:* the watcher already ticks every second in its sleep loop, so the
  file costs it one `listdir`. A file survives a watcher restart, whereas a
  SIGUSR1 sent while the watcher relaunches is lost. A signal also needs a pid
  that may be stale. `launchctl kickstart -k` would orphan every in-flight
  orchestrator, which is the fault being resident exists to remove.
- **Treat a wake file as a hint, never an instruction.** *Why it matters:* it
  names only `(repo, plan)`. Anything that can write `~/dev/.fleet` could
  write one, so the watcher must re-check everything before it acts. The worst
  a forged wake can do is cost one read.
- **Verify the signature before parsing, and never trust the payload's
  content.** *Why it matters:* the bind is reachable from the whole LAN, and
  Forgejo is ground truth only through its API (Principle 3). A forged
  delivery may at most cause a recompute, and an unsigned one causes nothing.
- **Never put the webhook secret or the attest token in argv, the plist, a
  log, `fleet.db` or a response.** *Why it matters:* Principle 6 and
  `fleet-secret`. `~/Library/LaunchAgents` is world-readable, and atlas
  renders `~/dev/.fleet`. `/healthz` reports booleans for this reason.
- **Do not bind a wildcard address.** *Why it matters:* the service is for the
  LAN, where Forgejo on vaulthost and lynceus can reach it. A wildcard bind also
  listens on every interface opshost gains later.
- **The attestation POST is protected by the same-host peer check, not by
  the token alone.** *Why it matters:* the service speaks plain HTTP. A bearer
  token sent from another host crosses the LAN in cleartext, where anyone on
  that segment can capture it and replay it. The release they could trigger
  is fleet-wide, because one slug clears every plan citing it.
  - Lynceus runs on opshost, the same host as `fleet-depsd`, and calls the bind
    address. That connection goes through the kernel's loopback, so the token
    never leaves the host.
  - A remote peer cannot complete a TCP handshake while claiming one of this
    host's own source addresses, because the SYN-ACK is routed back to this
    host.
  - Refusing every other peer before the token is read means a leaked token is
    useless from off-host, and a probe from the LAN learns nothing.
  - Do not "fix" this by adding TLS here or by moving lynceus off opshost without
    a new plan. Either one changes this contract.
- **The webhook route stays reachable from the LAN.** *Why it matters:* a
  delivery carries an HMAC signature over its body, not a secret. Seeing one
  reveals nothing reusable, and a replayed delivery only causes a recompute
  that re-reads the forge.
- **`GET /api/v1/holds` and `GET /api/v1/attestations` stay readable from
  the LAN.** *Why it matters:* they return plan ids, dependency names and
  notes, which are already readable in every plan file. They return no secret.
- **The POST and DELETE handlers are the only code that writes an
  attestation row.** Add no command-line subcommand, script or library path
  that inserts or deletes one. *Why it matters:*
  - A dispatched agent on opshost runs as the owner's uid, and `bin/orchestrator`
    `_ENV_ALLOW` strips `EUNOMIA_SESSION`. A CLI cannot tell the owner from
    an agent (#1265, round 3).
  - What separates them is the bearer token. Only `fleet-depsd` and lynceus
    can fetch it, each through its own keyvault AppRole, and only from this
    host (the peer check).
  - That separation is exactly as strong as the confinement of those
    AppRoles' credentials. Where they live is the hosttools sibling's
    decision; this plan does not claim more.
  - A shell user can still write `fleet.db` directly. That is SPEC
    Principle 5's cooperative limit, the same as every other table there.
- **Keep every fact in `fleet.db`.** *Why it matters:* SPEC Principle 2 says
  "not a queue that exists only in a running process". The dirty flag is the
  one piece of in-memory state, and losing it costs one poll interval, since
  start-up and the poll both recompute in full.
- **Never delete a hold because a read failed.** *Why it matters:* a
  disappearing hold reads as cleared, and the lynceus list would show a plan
  as free that dispatch still refuses.
- **Wake only a plan whose last hold cleared.** *Why it matters:* a plan that
  is merely newly merged dispatches on the cycle as it does today. Widening
  the wake to every merge changes dispatch timing for every plan in the fleet,
  which is a separate decision.
- **This plan's own going-live does not wait on
  `owner:forgejo-ensure-push-webhook.sh`.** *Why it matters:* the Definition
  of done uses signed synthetic deliveries, and the poll backstop clears holds
  without any webhook. Holding on the webhook script would stop the service
  from shipping its backstop for no gain.
- **Build after plan 0180, and expect to serialize with 0179 on
  `bin/fleet-watch`.** *Why it matters:* this plan builds on 0180's table and
  `_plan_dependency_blocks`. The `depends_on` edge on 0180's test file orders
  them, and plan 0171's overlap hold orders the rest.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_depsd_serve.py
   tests/test_watch_wake.py` passes with `pytest-randomly`.
2. A full `pytest` run shows no new failures.
3. `plutil -lint launchd/org.eunomia.fleet-depsd.plist` is clean.
4. `python3 bin/fleet-depsd serve --once --dry-run` against the live forge
   prints the holds it would record and writes nothing. Paste the output in
   the PR body.

## 5. Handoff

**Install order, for the owner**

1. Advance the eunomia pin.
2. Run `fleet-db-migrate`.
3. Install `org.eunomia.fleet-depsd`.
4. Check `/healthz`, and check that `/api/v1/holds` lists today's holds.
5. Once the hosttools sibling plan that files
   `forgejo-ensure-push-webhook.sh` is `done`, run it as that plan documents.
   Cite its plan id and commit in `docs/depsd.md`. This plan does not assume
   the script's flags.

Without step 5 the service runs on the poll backstop alone.

**Hand to the sibling plans**

- To the lynceus sibling: the exact JSON shapes and status codes in D3, and
  the attest-token helper name.
- To the hosttools sibling: the webhook URL
  `http://192.0.2.5:8797/webhook/forgejo`, content type
  `application/json`, the `push` event, and the secret helper name.

**The five existing externals.** Once this plan and lynceus 0044 are
deployed, the owner attests the ones that stay `external:<slug>` with the
lynceus tap: eunomia 0113, usagebar 0001's admin-key slug, hosttools
0017's rewritten slug, and lynceus 0011's. The rewrites to `plan:`/`pin:` in
0180's handoff clear without an attestation. Until then every one of them
stays held exactly as today.

**Record in the PR body**

- The phase timings from the first live summary line after install.
- The wake latency they imply.

## 6. Resources

- `bin/fleet-watch`: `resident`, `_cycle`, `acquire_service_lease`,
  `_run_token_helper`, `notify`, `plan_files`, `conf_repos`, `repos`, and the
  dispatch-loop body.
- `bin/fleet-depsd` and its `SCHEMA` (plan 0180); `bin/fleet-config` ULID
  minting, the pattern for `record_attestation`; `bin/orchestrator`
  `_ENV_ALLOW`.
- `launchd/org.eunomia.fleet-deps.plist` and
  `launchd/org.eunomia.fleet-watch.plist` as unit precedents.
- `docs/service-lease.md` (plan 0029).
- SPEC Principles 2, 3 and 6, and the 2026-09-10 revisions.
- The `run-a-service` and `fleet-secret` skills.
- Plans 0107, 0159, 0170, 0171 and 0180.
