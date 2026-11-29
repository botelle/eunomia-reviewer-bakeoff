---
id: 0112-a-failed-dispatch-can-be-requeued-by-its-owner
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No event type is added: the release is fleet-release's own `lease-released`, under the caller's session. ADR-0012 already names this human act; this plan puts guards on it."
paths:
  - "bin/fleet-requeue"
  - "tests/test_fleet_requeue.py"
  - "docs/requeue.md"
  - "docs/declared-behaviour.md"
  - "plans/0112-a-failed-dispatch-can-be-requeued-by-its-owner.md"
depends_on: []
---

# A failed dispatch can be requeued by its owner, and only a dead, failed one

## 1. Goal

`fleet-requeue <repo> <plan-id>` hands a failed dispatch back to the watcher.
It releases that dispatch's lease only after proving the run is dead, recorded
as failed, and left no marked PR. A person, or a UI calling the CLI, can then
retry a plan without `fleet-release --force` and a lease id typed by hand.

## 2. Deliverables

### D0. The gap, measured 2026-09-29. Re-measure before relying on it.

A failed orchestrator keeps its lease on purpose (`_stop` in `bin/orchestrator`,
ADR-0012 Context), and the watcher skips a plan while its dispatch lease is
live. Recovery comes in three forms:

| state | route |
|---|---|
| failed, **open** marked PR | owner posts `respawn` (`orphan_sweep`) |
| failed, **closed/merged** marked PR | owner posts `redispatch` (plan 0086) |
| failed, **no** marked PR, retryable class | mopsus releases it, up to `retry_limit` (ADR-0012) |
| failed, **no** marked PR, any other class | **`fleet-release <lease-id> --force` in a terminal on opshost** |

The last row is common. In the 2026-09-28 sweep, six leases were in it:

- talos 0014, a 429 from before plan 0094 existed;
- eunomia 0071, a 429 on the monthly spend limit;
- eunomia 0086, where the session exited 0 with no PR;
- eunomia 0062 and keyvault 0004, whose work was pushed with no PR;
- ares 0005, where routing was refused.

`fleet-release --force` is the wrong tool for this job. It will take over **any**
lease, including a live run's, if given a mistyped id. It checks nothing about
failure or PRs. The lease id is a truncated slug that nobody remembers
(`branch--feat-0014-the-reviewers-transcript-is-pu--001`). And
`EUNOMIA_SESSION` has to be set by hand. In one session on 2026-09-28, the
first attempt failed on that last point, and an agent's attempt was blocked by
its permission classifier.

### D1. `bin/fleet-requeue <repo> <plan-id> [--dry-run]`

The command resolves the plan's dispatch lease with `fleet-watch`'s own
`dispatch_leases()`, keyed by `(repo, plan_id)`. It releases the lease only when
**all** of these hold, and each refusal names the condition that failed:

1. **Exactly one dispatch lease** for `(repo, plan_id)` is in state `active` or
   `assigned`. None: "nothing to requeue". More than one: refuse and list them.
2. **It is dead.** `fleetlib.is_orphaned(rec)` is true. A lease within its
   heartbeat TTL belongs to a running orchestrator, and releasing it is a
   takeover.
3. **The run failed.** A `plan-failed` event names this lease id and is newer
   than the lease's `activated`. A dead lease with no failure recorded is a
   crash, and `orphan_sweep` pages about it. The reason it died is unknown, so a
   retry would be a guess.
4. **No marked PR, and the check could be made.** Use `fleet-watch`'s
   `marked_pr`, the way mopsus's `_marked_pr_check` does. `"unreadable"` refuses.
   If a marked PR exists, the refusal names the gesture that fits instead:
   `respawn` for an open PR, `redispatch` for a closed or merged one.

When all four hold, it runs `bin/fleet-release <lease> --force`, which stays the
one writer of `lease-released`. It prints the lease id, the recorded failure
reason, and "the watcher re-dispatches under the cap". `--dry-run` runs every
check, prints what it would release, and writes nothing.

**Identity.** The command uses `EUNOMIA_SESSION` when it is set. Otherwise it
uses `owner-<user>` (from `$USER`), validated by `fleetlib`'s session-id rule,
so the event's actor names who acted. It never borrows `mopsus` or an
orchestrator's id.

### D2. `docs/requeue.md`

Covers the table from D0, each refusal and what to do instead, and why it never
spawns.

### D3. `docs/declared-behaviour.md`

Adds a `bin/fleet-requeue` entry in the form the other verbs use.

## 3. Boundaries

- **Don't spawn, and don't write a lease except through `fleet-release`.** ADR-0012
  §4 says a release is not a dispatch. The watcher re-dispatches under the cap
  and the quota gate (plan 0094). A verb that spawned would bypass both.
- **Don't release a live lease, whatever the caller says.** There's no
  `--force` on this verb, because that is the whole difference from
  `fleet-release --force`. A UI will call this verb, and a UI can be tapped by
  mistake.
- **Don't count as, or consume, mopsus's `retry_limit`.** Don't emit
  `plan-requeued`, since mopsus counts those events as its automated releases
  (ADR-0012 §2 bounds *automated* releases). An owner's retry is a judgment,
  and folding it into that count would make mopsus stop early after a human
  helped.
- **Don't require a retryable class.** ADR-0012's retryable list exists because
  no person is in the loop. Here a person is, and "should this plan run again"
  is theirs to decide. The four checks make it safe; they don't make it
  wise.
- **Don't treat an unreadable forge as "no PR".** ADR-0012 §1 has the same rule,
  because requeuing a plan that does have a marked PR releases a lease onto a
  plan dedupe will never dispatch again, and nothing pages.
- **Don't add a UI, a forge comment gesture, or a network listener here.** This
  is the CLI, and ADR-0001 in `operator/tiphys` requires every UI verb to exist
  here first. Which surface calls it, whether tiphys on opshost or a LAN-gated
  lynceus route, is a separate decision with its own plan.
- **Don't edit `bin/fleet-watch`, `bin/mopsus` or `bin/fleet-release`.** Import
  and call them. Plan 0086 leases `bin/fleet-watch`, and a second copy of
  `marked_pr` or `dispatch_leases` would drift from dedupe's.

## 4. Definition of done

`tests/test_fleet_requeue.py` covers each case against a temporary leases
directory and events file, with `marked_pr` stubbed:

1. A dead, failed lease with no marked PR is released: `lease-released` is
   emitted with the caller's actor and `forced: true`.
2. A lease within its TTL is refused (check 2), and nothing is written.
3. A dead lease with no `plan-failed`, or one older than `activated`, is
   refused (check 3).
4. An open marked PR is refused and names `respawn`, a closed one names
   `redispatch`, and `"unreadable"` is refused.
5. Two live leases for one `(repo, plan_id)` are refused and both are listed.
   So are zero.
6. `--dry-run` writes nothing in the success case.
7. With `EUNOMIA_SESSION` unset, the actor is `owner-<user>`. An invalid
   `$USER` refuses.
8. The test suite and `fleet-plan lint` pass.

## 5. Handoff

Record the first real requeue: the plan, its failure reason, and whether the
re-dispatch succeeded. List every lease that `--dry-run` would release on the
live tree on the day this merges.

## 6. Resources

The `paths` lease above. `docs/declared-behaviour.md` is also leased by plan
0095 (`ready`), so the two run one after the other. The files that D1 imports
and never edits: `bin/fleet-watch` (`dispatch_leases`, `marked_pr`),
`bin/fleetlib.py` (`is_orphaned`, `session_id` rules), `bin/fleet-release`.
