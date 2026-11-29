---
id: 0029-service-lease
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-svc", "config/services.conf", "docs/service-lease.md", "tests/test_fleet_svc.py", "plans/0029-service-lease.md"]
depends_on: [0003-fleet-claim, 0005-heartbeat, 0008-installers]
---

# The `service` lease — a supervised process has one owner at a time

## 1. Goal
A supervised process on the fleet (a `launchd` label or systemd unit) cannot be
started, stopped, killed or reconfigured except by the session holding an ACTIVE
`service` lease for it, and `fleet-status` answers "who owns the runner right
now" without an ssh.

## 2. Deliverables

### The incident this closes

2026-09-07, cihost. Two Claude sessions each ran a supervised `forgejo-runner
daemon` against the same `~/agent/runner/config.yaml` and the same runner
labels: one as the root LaunchDaemon `org.eunomia.forgejo-runner` (plist carries
`PATH` + `DOCKER_HOST`), the other as the user LaunchAgent
`org.eunomia.forgejo.runner` (login `PATH`, no `DOCKER_HOST`). Both had
`KeepAlive`. Each session read the other's daemon as a hand-started stray and
killed it; launchd respawned it inside ~3 s; seven eunomia CI runs failed in 1–3 s
with `Cannot find: node in PATH` on the daemon without `DOCKER_HOST`. A third
session escalated the wrong kill to the owner, because there was nowhere to look
up who owned what. Two sessions also edited the runner config an hour apart and
cost a run. Nobody held a lease.

This is the 2026-08-17 lane-collision class on a **service** instead of a file.
`SPEC.md` Principle 1 already names the answer, and `SPEC.md` §Lease record
already lists `service` in `resource.type` with `host` + `service` fields.
Nothing grants, requires or enforces it. This plan is the granting and the gate;
the type already exists.

### 2.1 Resource identity — the canonical unit name, never the label

A `service` resource is exactly, and only:

```json
{"type": "service", "host": "cihost", "service": "cihost:forgejo-runner"}
```

`service` is `<host>:<canonical-unit>`, where the canonical unit is a
**fleet-chosen name for the supervised process** — not a launchd label and not a
systemd unit name. `host` is set and duplicates the prefix (SPEC's shape).

**Two supervisors of one config are ONE resource, and the second claimant is
refused.** The thing there is one of is the *running program plus the config and
labels it registers with* — not the plist that happens to start it. In the
incident there were two labels, one runner config, and one set of runner labels
registered with Forgejo; a second daemon on that config is not a second resource,
it is the fault.

**Why the identity may not be the label — measured, not reasoned.**
`bin/fleet-claim`'s `_refuse_conflicting_holder` compares resources with
`json.dumps(resource, sort_keys=True)` **exact equality**, while
`fleetlib.resource_lock_path` keys its lock on the `service` value alone. The lock
and the refusal therefore agree only when the identity is a single canonical
string. Run against a scratch ledger on this commit:

```
$ fleet-claim --assign '{"type":"service","host":"cihost",
    "service":"cihost:org.eunomia.forgejo-runner"}' --holder session-aaa
service--cihost-org.eunomia.forgejo-runner--001
$ fleet-claim --assign '{"type":"service","host":"cihost",
    "service":"cihost:org.eunomia.forgejo.runner"}' --holder session-bbb
service--cihost-org.eunomia.forgejo.runner--001      # exit 0 — BOTH GRANTED
```

Label-as-identity reproduces the incident *inside the fix*: two sessions, two
leases, one runner, and the ledger recording the collision instead of preventing
it. Canonical-unit-as-identity refuses the second claim, because both sessions
name the same string.

**`SPEC.md`'s own example is the shape this section forbids, and that is stated
here because the plan does not touch `SPEC.md`.** §Lease record shows
`"service": "edgehost:minos.service"` — a systemd unit name — while this plan's row
for that same service is `edgehost:minos`. A session that claims by SPEC's example
gets a lease `fleet-svc` will never match; the refusal is loud (an unenrolled or
unmatched name is refused by name, §2.4 step 1), so nothing is silent, but the
divergence is permanent under §3 and a reader trusting SPEC would hit it. **The
implementer of this plan opens a one-token `SPEC.md` PR changing that example to
`edgehost:minos`, sequenced after the plans that hold that file (§3), and until it
lands `docs/service-lease.md` states the discrepancy in as many words.** The
example is illustrative and carries no `EVENT_TYPES`-style duplicate, so it is
the cheapest possible SPEC change — but it is still a SPEC change, and this plan
does not smuggle it in.

### 2.2 The config file is an attribute of the service, not a second lease

The runner config gets **no `paths` lease and no glob of its own.** It is a field
on the service's enrolment row, and editing it is gated by the same service lease.

Two reasons, both specific:

- A `paths` lease is matched by `bin/fleet-prepush` with `fnmatch` against
  **repo-relative paths of pushed commits**. `~/agent/runner/config.yaml` is in no
  repo and is never pushed, so a `paths` lease naming it would be checked by
  nothing — a row that looks like protection and enforces nothing is worse than an
  absent row, because it stops people looking for real protection.
- Editing the config and restarting the daemon are one act with one blast radius:
  the incident's config edits *and* its kills both cost CI runs. Splitting them
  across two leases lets a session hold one and not the other, which is the
  coordination gap re-opened one level down.

### 2.3 Which operations require the lease

**Require an ACTIVE lease** (mutating the supervised process or its inputs):
`launchctl bootstrap | bootout | enable | disable | kickstart | start | stop`
(and the systemd equivalents), any signal or `kill` to the service's pid, and any
write to the service's config file.

**Never require it** (read-only): `launchctl print`, `launchctl list`, `ps`,
reading logs, and `fleet-svc status` itself.

Reasoning, which is the whole point of the split: **a gate on reads makes
diagnosis need a lease, and that is exactly how people learn to skip the gate.**
The incident's third party was *diagnosing* when they escalated the wrong kill. If
looking had required a claim, they would have looked with `ps` instead, and the
gate would have bought nothing while costing everyone a claim per glance. Free
reads are what keep the gate credible on the write path.

### 2.4 `bin/fleet-svc` — the gate, in the `fleet-sim` shape

```
fleet-svc status [<host:unit>]                 # read-only, no lease
fleet-svc start|stop|restart|kickstart <host:unit>
fleet-svc bootstrap|bootout|enable|disable <host:unit>
fleet-svc kill [--signal TERM] <host:unit>
fleet-svc edit-config <host:unit> [--sync-sha]
```

Every mutating verb, in order:

1. **Refuse a `<host:unit>` whose host is not this machine.** `fleet-sim` selects
   leases by `_host()`; `fleet-svc` uses the same comparison and refuses
   otherwise, naming both hosts. Without it, `fleet-svc start opshost:fleet-watch`
   typed on cihost runs `launchctl` against cihost's supervisor and acts on the
   wrong machine whenever a same-named label exists there. The gate is per-host
   because the *operation* is per-host; the ledger is shared, the launchd domain
   is not.
2. Resolve `<host:unit>` in `config/services.conf`. An unenrolled name is
   **refused by name** — never silently allowed, never silently gated. Resolution
   yields the row's `supervisor`, its `domain`, its `primary` label and any
   secondary labels, and its `config` path (§2.7).
3. Require an ACTIVE `service` lease whose resource is exactly
   `{type, host, service}` for that unit and whose `holder == EUNOMIA_SESSION`.
4. **Refuse if any OTHER lease is `state == "active"` on that same
   `{type, host, service}` with a different holder — regardless of orphanhood.**
   This step is not redundant with step 3 and it is the reason this plan is safe;
   §2.8 explains what it catches and why the grant path cannot catch it. Print
   both lease ids and both holders and stop. It is
   `bin/fleet-sim:77` `_foreign_binding` verbatim in structure — that function
   tests `state == "active"` and a differing holder and **never consults
   `lib.is_orphaned`** — so the idiom already exists in this repo and needs no
   change to `fleet-claim`.
5. On refusal at step 3 or step 4, print **who holds it, since when, and its
   ttl** — holder, `activated`, `ttl_minutes` and the lease id, and at step 4
   both rows — plus the two legal next moves (coordinate, or `fleet-claim
   --takeover` if the holder is dead, per `docs/takeover.md`). It **refuses,
   never reaps and never takes over.**
6. Perform the launchctl / signal / config-write operation, against the row's
   `primary` label in the row's `domain` (§2.7). A verb never fans out across a
   row's secondary labels: acting on all of them is the two-daemon fault
   performed under a lease.
7. **Never signal `binding.pid` as read from the ledger.** `kill` re-resolves the
   pid from the supervisor at kill time (`launchctl print`, or the systemd
   equivalent) and refuses if the supervisor's pid or its start instant differs
   from what the lease binds. Both incident daemons carried `KeepAlive` and this
   plan's own narrative is "respawned it inside ~3 s", so a bound pid is stale
   seconds after any `stop` and will be reused by an unrelated process.
   `docs/enforcement.md`'s `fleet-pkill` already records a start instant for
   exactly this reason; `binding` carries `started_at` alongside `pid` so the
   comparison is possible at all.
8. Bind `{pid, started_at, label, config_sha, bound_at}` onto the lease **under
   the lease's lock**, re-verifying the holder under that lock (`fleet-sim._bind`'s
   discipline). A bind that fails after a successful operation is a loud stderr
   WARN, never a silent success — the process is then up and unattributed, which
   is the incident's precondition.

`FLEET_LAUNCHCTL` overrides the supervisor CLI, the `FLEET_SIMCTL` seam verbatim,
so the suite never touches a real daemon. Rows whose `supervisor` is `systemd`
use `FLEET_SYSTEMCTL`, the same seam by another name — one variable per
supervisor, because a single override cannot stand in for two CLIs with different
verbs (§2.7).

**The lease is the mutual exclusion for a live holder; step 4 is the mutual
exclusion for everything else.** The lock is held only for the duration of a
ledger write, and the lease is held for the working session, so the check→act
window between step 3 and step 6 is not a hole *while the holder's liveness is
current*. It is not the whole story, and the earlier draft of this paragraph
claimed it was: past the ttl the **grant** path stops refusing (§2.8), so a
second `--assign` succeeds and a second session reaches step 3 legitimately.
Step 4 is what turns that into a visible fault instead of two owners.

### 2.5 The binding lives at the lease's TOP LEVEL, not inside `resource`

```json
{ "id": "service--cihost-forgejo-runner--001",
  "resource": {"type":"service","host":"cihost","service":"cihost:forgejo-runner"},
  "holder": "session-aaa", "state": "active",
  "binding": {"pid":4242,"label":"org.eunomia.forgejo-runner",
              "config_sha":"ab12cd34","bound_at":"2026-09-07T22:00:00Z"} }
```

**Do not copy `fleet-sim`'s `resource["udid"]` placement.** Measured on this
commit: writing the binding into `resource` makes the resource dict unequal to the
bare identity JSON, and `_refuse_conflicting_holder`'s exact-equality comparison
then stops matching:

```
# lease --001 ACTIVE, held by session-aaa, with pid bound INSIDE resource
$ fleet-claim --assign '{"type":"service","host":"cihost",
    "service":"cihost:forgejo-runner"}' --holder session-ccc
service--cihost-forgejo-runner--002        # exit 0 — SECOND LEASE GRANTED
```

The first `fleet-svc start` would disarm the one-owner rule it exists to enforce.
With the binding at top level the same second claim is refused, holder named. For
`sim` the in-`resource` placement is correct — SPEC says `udid` is "filled at
activation", and sim rows are *capacity*, where several leases on one host are the
intent. For `service` there is exactly one owner, so identity must stay immutable
for the life of the lease. Same repo, same idiom, opposite requirement.

This is also why the plan needs **no change to `bin/fleet-claim` or
`bin/fleetlib.py`**: `write_lease` validates only the record's `id` and passes
extra top-level keys through untouched (verified on this commit), so the gate is
purely additive.

### 2.6 Off-opshost: fail closed

The ledger is on opshost. On cihost / edgehost / vaulthost, `fleet-svc` reaches it with
`fleet-prepush._remote_leases`'s idiom **verbatim**: `ssh -O check` gate first,
then `-o ControlMaster=no -o ProxyCommand=false -o ConnectTimeout=2`, so the
check→use window can never dial. One reused connection per invocation; never a
fresh master. (A 60-s polling loop once left 90k `TIME_WAIT` sockets and killed
TCP on opshost — the reuse is not a preference.)

**Reads and the bind are two different problems, and only the read is quoted
from `fleet-prepush`.** `_remote_leases` is a read (`tr -d "\n" < "$f"` over
ssh). Step 8 is a **write under the lease's `flock` with the holder re-verified
under that lock**, and `fleetlib.held_lock` is a local lock on the ledger host —
SPEC §Session identity is explicit that other hosts do not mount the ledger. So
off-opshost the bind cannot be a file write over ssh; it is **one remote command that
executes `fleetlib` on the ledger host** (`ssh <ledger-host> python3
~/.local/share/pins/eunomia/bin/fleet-svc --bind …`, through the same reuse-only
channel), so lock, holder re-check and write all happen where the lock means
something. Binding blind, or dropping the lock, or letting every off-opshost start
WARN, are the three ways an implementer reconciles this wrongly, and the third
one leaves every cihost operation unattributed — which is the incident's
precondition, on the host the incident happened on.

**Two connecting invocations per mutating verb, not one** — the step 3/4 read and
the step 8 bind — plus `-O check` gates, which connect nothing. The budget is
stated as a number because the DoD counts it (§4), and an implementer who reads
"one" either drops the bind or folds it into the read before the local
`launchctl` has run.

**Ledger unreachable ⇒ refuse the operation and say so.** This inverts
`docs/enforcement.md`'s stated polarity rule, deliberately — see §3.

### 2.7 `config/services.conf` — enrolment is a reviewed change

The `config/repos.conf` reader idiom from plan 0013 — `#` comments, one record
per line, no nesting, no YAML dependency in a control-plane binary that has to
run when things are broken. `repos.conf`'s own fields are positional flags
(`repo: <name> dispatch extlane`); this file needs `key=value` because a row
carries five attributes and three are optional, so the *reader* is borrowed and
the grammar is not. That difference is stated because "the repos.conf idiom" is
otherwise read as "copy its parser".

```
# host:unit   supervisor=launchd|systemd  domain=<launchctl domain target, or - >
#             primary=<the ONE label a verb acts on>
#             also=<other labels this unit registers, comma-sep, or - >
#             config=<ABSOLUTE path on that host, or - if none>
service: cihost:forgejo-runner supervisor=launchd domain=system primary=org.eunomia.forgejo-runner also=org.eunomia.forgejo.runner config=/Users/operator/agent/runner/config.yaml
service: edgehost:minos            supervisor=systemd domain=system primary=minos.service          also=- config=-
service: edgehost:intakebot            supervisor=systemd domain=system primary=intakebot.service          also=- config=-
service: opshost:fleet-watch      supervisor=launchd domain=gui    primary=org.eunomia.fleet-watch also=- config=-
service: vaulthost:keyvault         supervisor=launchd domain=gui    primary=org.eunomia.keyvault   also=- config=-
```

**`supervisor` and `domain` are fields, not inferences.** The day-one rows span
two supervisors — `edgehost` runs systemd units (`minos.service`, `intakebot.service`),
the other three hosts run launchd — and §2.3's verb list is launchd-shaped with
"(and the systemd equivalents)" in parentheses. There is no rule mapping host to
supervisor that survives the next host, and guessing one puts `launchctl` verbs
on a systemd box. `domain` is equally load-bearing within launchd: the incident's
two labels were a **root LaunchDaemon** (`system/`) and a **user LaunchAgent**
(`gui/<uid>/`), which need different `launchctl` target strings and different
privilege. `domain=gui` resolves to `gui/$(id -u)` on that host; `domain=system`
needs elevation, and a verb that would need it says so rather than failing
opaquely.

**`primary` is the label a verb acts on; `also` is what the unit additionally
registers.** The CLI grammar is `fleet-svc <verb> <host:unit>` and never takes a
label, so without a `primary` the implementer must choose between acting on every
label (the two-daemon fault, performed under a lease) and acting on the first one
the parser happened to see (a `KeepAlive` agent left unmanaged). `also` exists so
`fleet-svc status` can *report* the second label and so a human can see the split
without ssh — it is data, never a target. Naming `primary` for the cihost runner
is a decision for its two owning sessions, not this plan (§3); the row above
records the LaunchDaemon as a placeholder that their decision overwrites, and the
DoD asserts only that a row with `also=` never starts more than one supervisor.

**`config` is an absolute path on the row's host, never `~`.** An earlier draft
wrote `~/agent/runner/config.yaml`. Nothing in a control-plane conf expands a
tilde, and if the reader expands it, it expands against **opshost's** home while the
file lives on cihost — a path that resolves cleanly to the wrong machine's
filesystem is the worst of the three outcomes, because it reads as `ok`.

Day-one rows are exactly those five. The cihost runner's row carries **both**
labels — one as `primary`, one under `also` — against **one** unit name; that
single line is the incident's fix expressed as data. Only the runner's config path
is filled in here, because it is the one this repo already records (plan 0024,
`external:cihost-runner-config`); each remaining `config=-` is filled by the
session that owns that service at enrolment, and `config=-` means "this service
has no gated config file", not "unknown". Guessing a config path in a
control-plane file would gate the wrong file and leave the real one unguarded.

A new service is added by a reviewed PR editing this file, **never by an
environment variable**. Beyond plan 0013's reason (the file is what an operator
reads to answer "is this protected", and an env var is unversioned and invisible
to the next session): the incident's two daemons differed *precisely* by
environment — plist `PATH` + `DOCKER_HOST` versus login `PATH` — and that
difference was the failure. Enrolment that depended on the caller's environment
would inherit the bug it is meant to close.

**A service with no row is not protected.** `fleet-svc` refuses an unenrolled
name rather than passing the operation through; `docs/service-lease.md` states
plainly that protection is opt-in per row, and that raw `launchctl` on an
unenrolled service is untouched by any of this.

### 2.8 TTL: 60 minutes, and what expiry does not do

Service leases are granted `--ttl 60`, against `fleet-claim`'s 240 default.

A service lease's TTL is a **recovery** parameter, not a work-duration one. It
bounds how long a **dead** holder blocks someone else from restarting shared
infrastructure. Branch work tolerates 240 (nobody else needs that branch); a
wedged runner with red CI does not. 60 min is also far longer than any turn
cadence, so it stays clear of `docs/takeover.md`'s flap trap, where a ttl shorter
than the gap between turns emits one `lease-orphaned` per cycle and turns a
misconfiguration into event noise instead of a visible fault.

**What expiry actually does to the grant path, which is not what an earlier draft
of this section said.** `_refuse_conflicting_holder` skips any lease for which
`lib.is_orphaned(rec)` is true (`bin/fleet-claim:184`), and for an `active` lease
`is_orphaned` is exactly `now - liveness > ttl_minutes` (`bin/fleetlib.py:277`).
So past the ttl the second session does **not** need `--takeover`: a plain
`--assign` is granted. Measured on a scratch ledger at this commit, with this
plan's own `--ttl 60`:

```
$ fleet-claim --assign '{"type":"service","host":"cihost","service":"cihost:forgejo-runner"}' \
      --holder session-aaa --ttl 60          ->  service--cihost-forgejo-runner--001
$ fleet-claim --activate service--cihost-forgejo-runner--001
$ fleet-claim --assign <same resource> --holder session-ccc
  fleet-claim: ...--001 already holds this resource (holder='session-aaa', state=active)
$ touch -t <now-90min> $FLEET/sessions/session-aaa/hb
$ fleet-claim --assign <same resource> --holder session-ccc
  service--cihost-forgejo-runner--002        # exit 0 — GRANTED, no takeover
```

Two `active` rows, two holders, one resource — and both satisfy §2.4 step 3. That
is why **step 4 exists**: the grant path cannot be the exclusion, so the wrapper
is. This is not a defect in `fleet-claim` — the orphan skip is deliberate and
tested (`test_an_orphaned_lease_does_not_block_a_successor`: plan dispatch must
assign a successor before retiring a dead lease) — which is precisely why the fix
belongs in `fleet-svc` and §3 can keep `fleet-claim` untouched.

**Liveness is not free, and on opshost today it is not there at all.** `fleet-claim
--activate` writes `sessions/<holder>/hb` **once**; only plan 0005's Stop-hook
heartbeat refreshes it, and plan 0005 is `ready`, not `done`. Measured on opshost on
2026-09-08, the operator's `~/.claude/settings.json` carries one `PreToolUse` hook
(`fleet-secret-guard`) and one `Stop` hook (`claude-workspace-autosync.sh`) — no
fleet heartbeat. So without that install, **every** service lease derives orphaned
60 minutes after activation whether or not its holder is alive, and step 4 is not
a backstop for an edge case but the only thing standing. Off-opshost it is worse:
`bin/fleet-heartbeat` gives up *silently* when no ControlMaster is up, and cihost
is the host the runner lives on. **Installing plan 0005's hook on every host that
holds a service lease is a precondition of this plan**, recorded in
`docs/service-lease.md` and re-stated in §5 — not because the gate fails without
it, but because without it every long-held service lease spends most of its life
looking dead, and a fleet where the normal state is "orphaned" teaches people to
ignore the word.

Expiry itself does exactly what Principle 4 says and nothing more: `fleet-status`
derives orphanhood, marks once and emits `lease-orphaned`; the lease becomes
**claimable** — by `--assign` as well as by `--takeover`, per the measurement
above. **Expiry never stops the service, never unbinds the pid, and never restarts
anything.** The process keeps running exactly as it was; only ownership becomes
available, and step 4 is what makes the ambiguity visible rather than silent.

This is where the rule agreed by hand on 2026-09-07 — "runner-config edits go
through one session" — stops being a memory in three people's heads and becomes a
row that two commands can check.

### 2.9 Visibility

- `fleet-svc status` — service rows with unit, holder, `activated`, ttl, bound pid
  and `primary` label (and `also` labels, reported, never targeted), and the
  **config sha state**: `ok`, `DRIFT` when the config file's current sha differs
  from the lease's `config_sha`, or `UNKNOWN` when the sha could not be read.
  Drift is **displayed, never acted on** — a raw edit outside the wrapper is a
  finding for a human, not a trigger.
- `bin/fleet-status` — additive only: the existing row dict gains the lease's
  `binding`, and `service` rows print `pid=<n> label=<l>` after the holder.
  Nothing else about the sweep changes. **Conditional on §3's fallback not
  having fired:** if `bin/fleet-status` was dropped from `paths` because 0005
  was not `done`, this bullet and its §4 counterparts move to the follow-up
  together.

**The config sha is computed on the service's own host, and that is a network read
whenever the service is not local.** The only day-one row with a `config=` is
`cihost:forgejo-runner`, whose file lives on **cihost** while the ledger lives on
opshost — so `fleet-svc status` run on opshost cannot compute that sha locally, and a
local read would either fail or, worse, find an unrelated file at the same
absolute path and report `ok`. The sha is read through §2.6's reuse-only channel,
one connecting invocation, and **a channel that is down renders `UNKNOWN`, never
`ok`** — an unreadable config is not an unchanged config, and `ok` is the one
answer that would let drift hide. `fleet-status` is unchanged in this respect: it
renders whatever `binding` holds and computes nothing.

The lease and holder half **is** one local read on opshost, no network, and that is
the part that matters most: the incident's third party killed the wrong process
because the answer to "whose is this" existed nowhere. Read verbs never require a
lease (§2.3), and `status` degrades — `UNKNOWN` sha, holder still shown — rather
than refusing, because the fail-closed rule in §3 is about **mutating** verbs.

## 3. Boundaries

- **Do NOT apply `docs/enforcement.md`'s polarity rule to this gate.** That
  document says every check blocks only on positive evidence and degrades **open
  with a loud WARN** — ledger unreachable, no ControlMaster — and for
  `fleet-prepush` that is right, because a false block there freezes every push on
  the host (the 2026-08-27 guard incident at push granularity) while a missed block
  costs one coordination accident. **Here the asymmetry inverts.** A missed block
  *is* the incident: two supervisors, seven red CI runs, launchd respawning inside
  3 s. A false block costs one operator one service operation, and they are not
  frozen — the refusal names the holder, and raw `launchctl` remains the documented
  escape hatch. So `fleet-svc` **fails closed**: no ledger, no service operation.
  Fail-closed is safe here *because* the tool is cooperative and bypassable, which
  is the same Principle 5 that made fail-open right next door.
- **Do NOT bind runtime state into `resource`, however plainly `fleet-sim` does
  it.** Measured above: it silently disarms `_refuse_conflicting_holder`, and the
  first successful `start` would be what disarmed it. `sim` binds `udid` there
  correctly because sim rows express capacity; `service` rows express exclusivity,
  and exclusivity needs an immutable identity. Use `binding` at top level.
- **Do NOT name the resource by launchd label or systemd unit.** Measured above:
  two labels over one config produce two accepted leases. The canonical unit name
  is the identity; labels are enrolment data.
- **Do NOT treat the lease grant as the exclusion, and do NOT delete §2.4 step 4
  as redundant.** It looks redundant beside step 3 and it is not: past the ttl
  `_refuse_conflicting_holder` skips the orphan and grants a second `--assign`
  (measured, §2.8), so two `active` rows on one unit is a reachable state and both
  holders pass step 3. Step 4 is the only thing that turns that into a refusal.
  Anyone tidying it away will have a green DoD and the incident back.
- **Do NOT "fix" this by making `fleet-claim` block on orphans.** That skip is
  deliberate and tested — plan dispatch assigns a successor *before* retiring a
  dead lease, and blocking would strand the plan whenever that assign failed. The
  asymmetry is the point: recovery wants the grant permissive, exclusivity wants
  the operation strict, and those are two different tools.
- **Do not add event types.** `lease-*` already exists and no new type is needed
  here. A `service-started` / `service-stopped` pair is the obvious follow-up and is
  deliberately not taken: `SPEC.md` and its `EVENT_TYPES` copies are already leased
  by plans **0014, 0016, 0021, 0025 and 0028**, and opening a sixth lane on them is
  precisely the collision class this plan exists to close. The wrapper therefore
  emits **no event of its own** — the lifecycle events `fleet-claim` already emits
  (`lease-assigned`, `lease-activated`, `lease-released`) answer *who took this
  service and when*, and the lease's `binding` answers *what pid*. Reusing an
  existing `lease-*` type for a start would put a false lifecycle transition in the
  audit log, which is worse than the gap. `fleet-sim` sets the precedent: it binds
  a UDID and emits nothing.
- **Do not gate read-only operations** (§2.3). A lease that diagnosis needs is a
  lease that diagnosis will route around.
- **Never reap, never auto-takeover, and never signal a pid the lease does not
  bind.** At refusal the tool stops and names the holder — it does not stop the
  other session's daemon to make room. This is `fleet-sim`'s "refuses, never reaps"
  and Principle 4, and it is the exact behaviour whose absence made the incident:
  both sessions reaped what they had not claimed.
- **Do not build the deploy wrapper.** infra ROADMAP row 14 (`lib/deploy.sh`) is
  the `service` lease's other consumer and stays row 14; `SPEC.md` names it as an
  enforcement point, not as this plan's deliverable. This plan grants the lease
  that wrapper will later require.
- **Do not decide the cihost runner's label split.** Whether the LaunchAgent or the
  LaunchDaemon survives is the two owning sessions' call, and plan 0024's
  `docker_host: "-"` must stay `-` regardless. This plan gives them the lease to
  make that decision *under*; making it here would be a third session changing
  cihost's supervision, which is the incident with better manners.
- **Files this plan touches that other plans lease** — sequenced, not concurrent:
  `bin/fleet-status` is in plan 0003 (`done`) and plan **0005-heartbeat**
  (`ready`); this plan's change is additive to `_rows()` only, and lands **after**
  0005, not beside it. `bin/fleet-svc`, `config/services.conf`,
  `docs/service-lease.md` and `tests/test_fleet_svc.py` are new and leased by
  nobody. `bin/fleetlib.py`, `bin/fleet-claim`, `bin/fleet-watch` and
  `docs/enforcement.md` are **not touched at all** — §2.5 shows the design needs no
  change to them, and that is what keeps this plan out of the lanes held by 0005,
  0007, 0012, 0013, 0014, 0015, 0016 and 0021. **`SPEC.md` is the one exception,
  and it is deliberately minimal:** §2.1 needs its `service` example changed from
  `edgehost:minos.service` to `edgehost:minos`, one token, no `EVENT_TYPES` copy involved
  — sequenced after 0014 / 0016 / 0021 / 0025 / 0028 like the event follow-up in
  §5, as its own PR, and NOT bundled into this plan's branch. Until it lands the
  discrepancy is documented rather than fixed (§2.1). Re-sweep the lanes at that
  point rather than trusting this list, which ages.
- **`depends_on` names `0005-heartbeat`, and that is a note to a human, not a
  guard** (review 2300 M1). Nothing reads the field: `grep -rn depends_on bin/`
  returns nothing, and `fleet-watch.cycle()` dispatches every `status: ready`
  plan carrying no marked PR, in sorted order up to `CAP`, with no dependency
  and no path check. `spawn()` then assigns only a `branch` lease, leaving the
  `paths` lease to each implementer session — and `_refuse_conflicting_holder`
  compares resources by exact dict equality, so two `paths` leases with
  different glob lists that both cover `bin/fleet-status` are both granted.
  **On the armed path the dispatcher is a program, so it is the implementer
  session — you, reading this — that checks 0005 is `done` before touching
  `bin/fleet-status`.** The one mechanical backstop that exists,
  `fleet-prepush` (`bin/fleet-prepush:429-441`), **does not run for this repo
  today**, checked rather than inferred: `~/dev/eunomia/.git/hooks/pre-push`
  does not exist, and a linked worktree's `git rev-parse --git-path hooks`
  resolves to that same directory, so no dispatched worktree of this repo has
  one either. Note what does NOT establish this, because it is the tempting
  shortcut: `config/repos.conf` carries `operator/eunomia dispatch extlane` with
  no `enforce`, but the flag and the hook are independent — only `fleet-repo`
  writes the flag, `fleet-install-hooks` is standalone and writes nothing to
  that file, and `fleet-repo disable --enforce` clears the flag while printing
  that the hook is STILL INSTALLED (`bin/fleet-repo:399-404`). So look at the
  hooks directory of the checkout you are pushing from; a missing token in a
  config file proves nothing. Do not budget for it. Even where it is installed
  it blocks only when ALL of these hold, each verified in the source rather than
  assumed: a `paths` lease exists on this repo, is `state=active`, and is held
  by a **different** session (`:429-432`); the pushed commits actually match its
  globs; `FLEET_PUSH_OVERRIDE` is not `1` (`:357`, `:467`); and the ledger is
  readable — off-opshost with no ControlMaster it warns and **allows** the push
  (`:353`), by the deliberate degrade-open polarity of `docs/enforcement.md`.
  So it is a backstop for the case where 0005's lane is already live and
  claimed, and nothing at all for the window that matters here — 0005 `ready`,
  unclaimed, this repo unenrolled. If 0005 is not `done`, the honest move is to
  drop `bin/fleet-status` from `paths` and ship the `binding` column as its own
  follow-up (see §2.9 and §4, whose binding-column bullets are conditional on
  this), because a dependency the dispatcher never consults is the paper
  control this plan exists to replace with a real one.
- **This is cooperative tooling, not enforcement.** A session that runs raw
  `launchctl bootout` bypasses every word of this plan, and the wrapper cannot and
  will not stop it. That is Principle 5, stated plainly rather than over-claimed:
  bypassing the gate is a **review finding**, not something the gate prevents. The
  wrapper's job is to make the honest path easy and the collision visible.

## 4. Definition of done

- **One owner, while liveness is current:** a second `fleet-claim --assign` for
  the same `{type,host,service}` naming a different holder is refused, and the
  refusal names the current holder and the lease id. Asserted for a lease that is
  `assigned` **and** for one that is `active` with a `binding` already written —
  the second case is the regression test for §2.5.
- **One owner, past the ttl — the §2.4 step 4 test, and the one that fails on a
  plan without it.** Age the holder's `sessions/<holder>/hb` beyond `ttl_minutes`,
  confirm a plain `--assign` by a second session is **granted** (this asserts the
  precondition, not the fix — if `fleet-claim` ever changes, this test says so),
  activate it, then assert that **every mutating verb refuses for BOTH holders**,
  names both lease ids, and the stub `FLEET_LAUNCHCTL` argv file is empty. A DoD
  that omits this bullet is green on a gate with the hole.
- **Identity is the unit, not the label:** enrolling one unit with two labels
  yields one resource, and a second session claiming that unit is refused. A verb
  is addressed by `<host:unit>` and never by a label.
- **A two-label row starts one supervisor:** with `primary=` and a non-empty
  `also=`, a successful `start` produces exactly one stub invocation, naming the
  `primary` label in the row's `domain`; nothing is invoked for `also` labels, and
  `fleet-svc status` still reports them.
- **Supervisor and domain come from the row:** a `supervisor=systemd` row drives
  the `FLEET_SYSTEMCTL` stub and never `FLEET_LAUNCHCTL` (and the reverse), and a
  `domain=gui` row's target string differs from a `domain=system` row's. Asserted
  on the argv the stub records, not on a code path.
- **Wrong host refuses:** a `<host:unit>` naming a host that is not this machine
  refuses, names both hosts, and the stub records nothing.
- **`kill` re-resolves the pid:** with `binding.pid` present but the supervisor
  reporting a different pid (or the same pid with a different `started_at`), `kill`
  **refuses** and the stub records no signal. A respawn between `stop` and `kill`
  is the case, and it is three seconds wide.
- **No lease, no action:** `fleet-svc start` with no active lease exits non-zero,
  prints holder + `activated` + ttl, and **performs nothing** — proven by a stub
  `FLEET_LAUNCHCTL` that records its argv to a file, asserted empty. Same for
  `stop`, `kickstart`, `bootout`, `kill` and `edit-config`.
- **Wrong holder, no action:** an ACTIVE lease held by another session refuses
  identically; the stub records nothing.
- **Bind under the lock:** with the lease held, a successful `start` writes
  `pid`, `started_at`, `label`, `config_sha` and `bound_at` into
  `record["binding"]`, `resource` stays byte-identical to what was assigned, and a
  holder change under the lock aborts the bind with a WARN rather than writing.
- **Config sha:** `fleet-svc edit-config` updates `config_sha`; a raw edit behind
  the wrapper's back leaves the sha stale, and **`fleet-svc status`** shows
  `DRIFT` while **nothing is stopped, restarted or rewritten** as a result
  (asserted: stub argv empty on a drift render). With the stub `ssh` failing, the
  same render shows **`UNKNOWN`, never `ok`** — asserted explicitly, because `ok`
  on an unreadable config is the one output that hides drift. **`fleet-status`
  is deliberately NOT named in this bullet:** computing `DRIFT` means re-reading
  the config on the service's host, which §2.9 places in `fleet-svc status`
  alone — `fleet-status` renders the stored `binding` and computes nothing.
  Asserting `DRIFT` of it would force an implementer to add a network read to
  `bin/fleet-status`, the one file this plan shares with 0005, blowing the
  "additive to `_rows()` only" bound that §3's whole sequencing argument rests
  on.
- **Every bullet above naming `fleet-status` is conditional on §3's fallback
  not having fired.** If `bin/fleet-status` was dropped from `paths` because
  0005 was not `done`, those assertions move to the follow-up PR with the
  column, and this plan's DoD is met without them — stated here because a DoD
  is read as a checklist by someone who has not just re-read §3, and a plan
  whose own DoD cannot be satisfied by its own instructions is worse than one
  that admits the branch.
- **Unenrolled name:** `fleet-svc start unknown:thing` refuses by name; the stub
  records nothing.
- **Fail closed:** with the ledger unreachable — `EUNOMIA_FLEET_DIR` **pointed at
  a path with no `leases/` directory**, and off-opshost with `ssh -O check` failing —
  every mutating verb refuses with a message naming the ledger as the reason; the
  stub records nothing. Read verbs still work. (Not "`EUNOMIA_FLEET_DIR` absent":
  `fleetlib.fleet_dir()` defaults to `~/dev/.fleet`, which is the real ledger on
  opshost, so an unset variable would either test against production or force
  `fleet-svc` to demand a variable no other tool demands.)
- **Connections counted, not eyeballed, and the budget is TWO:** the off-opshost path
  is driven against a stub `ssh` on `PATH` that appends one line per invocation;
  the test asserts the `-O check` gate is present, that no invocation omits
  `ControlMaster=no` or `ProxyCommand=false`, and that a full `fleet-svc start`
  makes **exactly two** connecting invocations — the lease read (steps 3-4) and the
  remote bind (step 8), with the local supervisor call between them (§2.6). A test
  that asserts one is a test that passes only on an implementation that binds
  blind.
- **Never reaps:** with another session's active lease binding a pid, `stop` and
  `kill` refuse and the stub records nothing — no fallback path signals it.
- `python3 bin/fleet-plan lint plans/0029-service-lease.md` passes, including with
  `status: ready` substituted in a scratch copy.
- No `paths` overlap with plans 0021 / 0022 / 0023 / 0026 / 0028; the one shared
  file, `bin/fleet-status` (plan 0005), is declared sequenced in §3. `SPEC.md` is
  **not** in this plan's `paths` — its one-token example fix is a separate PR (§3).
- Full suite green: `python3 -m pytest tests/`.

## 5. Handoff

Record, for whoever picks this up:

- **The first real refusal**, verbatim, and the question that decides whether the
  gate works: *could the operator act on it without ssh-ing to the host?* If the
  refusal did not carry holder, `activated` and ttl, or if they had to go and look
  on cihost anyway, the visibility deliverable failed even though the block worked
  — that is the incident's third-party failure, not a cosmetic one.
- **Why identity is the canonical unit and not the label**, with the two-label
  experiment, because the label is the obvious choice and it is wrong.
- **Why the binding is top-level**, with the `--002` result — anyone tidying this
  toward the `fleet-sim` shape re-opens the hole, and the code will look *more*
  consistent afterwards.
- **Why §2.4 step 4 exists**, with the ttl measurement from §2.8. It is the single
  most deletable-looking line in the design and the one that carries the guarantee.
  Record whether it ever fired, and if so whether the second holder was actually
  dead or merely quiet — that answer is what tells the next session whether the
  heartbeat install or the ttl is the thing to change.
- **Whether plan 0005's heartbeat hook was installed on every host holding a
  service lease** before this gate was operated, and what happened where it was
  not. Without it a live holder derives orphaned 60 minutes after activation
  (§2.8), so "orphaned" stops meaning anything; note how often step 4 fired for
  that reason rather than a real collision.
- **Why this gate fails closed while `fleet-prepush` fails open**, in terms of the
  cost asymmetry and the escape hatch, so the next person does not "fix" the
  inconsistency in either direction.
- **The TTL's job** (recovery, not work duration) and whether 60 min proved right
  in practice — if a takeover was ever needed, whether it came too early or too
  late.
- Whether any enrolled service was operated raw during the period, which one, and
  why. A cooperative gate's real metric is how often the honest path was the easy
  one.

**The follow-up this plan deliberately leaves open: `service-started` /
`service-stopped` events.** §3 defers them; the handoff is what the next session
needs in order to decide them, and the evidence for that decision can only be
collected by running this gate.

- **What it would be.** Two additions to `SPEC.md`'s closed event-type set, emitted
  by `fleet-svc` after a successful mutating verb, carrying the lease id in `lease`
  and `{unit, label, pid, verb}` in `detail`. No new machinery: the events lock,
  `fleet-emit` and `fleet-events --since` already do the work. SPEC says additions
  require a SPEC PR, so that PR *is* the feature.
- **Why it is not here.** `SPEC.md` and its two `EVENT_TYPES` copies are leased by
  plans 0014, 0016, 0021, 0025 and 0028. A sixth concurrent lane on the same file
  is the collision class this plan exists to close, and closing a collision class by
  causing one is not a trade worth making for awareness that the lease record
  already mostly provides. **Sequenced after those land, not beside them** — and
  worth re-sweeping the lanes at that point rather than trusting this list, which
  ages.
- **The evidence to carry, and the question it answers.** The lease's `binding`
  records *current* state — one pid, one label, one sha. It cannot show a
  *sequence*, and the incident's actual signature was a sequence: kill → respawn
  inside ~3 s → kill → respawn, seven CI runs deep. So record, for each incident or
  near-miss in the period: **did answering it need the history of service
  transitions, or only who holds the lease and what is bound right now?** If every
  question was answered by `fleet-svc status`, the closed set stays closed — it is
  closed on purpose, and an event type nobody reads is a permanent surface bought
  for a hypothetical. If any question needed the sequence, that is the trigger, and
  this bullet is the justification already written.
- **What would make it urgent rather than optional:** a second flapping incident, or
  a supervised service that legitimately restarts often enough that "is it flapping"
  stops being answerable by looking. Note either if seen.

## 6. Resources

- lease: branch `feat/service-lease`; paths as in the front matter.
- lease: none of `service` type — this plan builds the gate, it does not operate a
  service. Tests drive a stub `FLEET_LAUNCHCTL` and a stub `ssh`; **no launchd
  object on cihost, edgehost or vaulthost is touched by this work.**
- Enrolling the day-one rows is a data change in this PR; installing the discipline
  (operators using `fleet-svc` instead of raw `launchctl`) is a human act
  afterwards, documented in `docs/service-lease.md` — never performed by CI.
