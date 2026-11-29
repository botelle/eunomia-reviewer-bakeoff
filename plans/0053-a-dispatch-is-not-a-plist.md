---
id: 0053-a-dispatch-is-not-a-plist
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "bin/fleetjob.py"
  - "tests/test_fleet_watch.py"
  - "tests/test_dispatch_launcher.py"
  - "docs/plan-dispatch.md"
  - "plans/0053-a-dispatch-is-not-a-plist.md"
depends_on:
  - "path:tests/test_forge_call_sites.py"
---

# A dispatch is a job, and launchd is one way to start one

## 1. Goal

`bin/fleet-watch` starts an orchestrator run through an interface with a launchd
implementation and a systemd one, so the watcher — the single executable that has
to run on the customer's box — is not macOS-only.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

The service-manager seam this repository needs **already exists for supervised
services**: `config/services.conf` carries `supervisor=launchd|systemd` per row,
and `bin/fleet-svc` has `_launchctl()` (101), `_systemctl()` (105),
`_systemd_scope_args()` (360) and a supervisor field it validates (156). That is
plan 0029's work and it is done.

The coupling that remains is a **different concern in a different file**.
`bin/fleet-watch` starts each orchestrator run by writing a `.plist` and handing
it to `launchctl`:

- `JOB_DIR / f"{label}.plist"` (1494), written into `~/Library/LaunchAgents`
- `_launchctl("bootout", ...)` then `_launchctl("bootstrap", _domain(), path)`
  (1423–1424), with an `OSError` on a non-zero rc (1426)
- `_launchctl()` itself at 1514–1518, a bare `subprocess.run(["launchctl", ...])`
- the stale-job sweep globbing `org.eunomia.fleet-orch.*.plist` (1600)
- cancellation by `_launchctl("bootout", ...)` (1632)

`import plistlib` sits at line 81 of a module whose other imports are all
generic stdlib.

**D1 — `bin/fleetjob.py`**, a companion module in the `fleetlib` pattern (loaded
by `SourceFileLoader`, see §3), exposing what the watcher actually needs: start a
labelled one-shot job with an environment and a log destination; stop one by
label; list the labels this watcher owns.

**D2 — a launchd implementation** that is the current behaviour moved, not
rewritten: same plist contents, same `bootout`-then-`bootstrap` order, same
domain handling, same `org.eunomia.fleet-orch.*` label scheme.

**D3 — a systemd implementation** using transient user units
(`systemd-run --user --unit=<label>`), with `systemctl --user stop` for
cancellation and `list-units` for the sweep.

**D4 — the implementation is chosen by what the host has**, and the choice is
logged once per start. `~/Library/LaunchAgents` and `~/Library/Logs` become
strings inside the launchd implementation and appear nowhere else.

**D5 — `tests/test_dispatch_launcher.py`** proves start, stop and sweep against
both implementations with the supervisor command stubbed, the way
`tests/test_fleet_svc.py` already stubs `FLEET_LAUNCHCTL`/`FLEET_SYSTEMCTL`.

## 3. Boundaries

- **Do not route this through `bin/fleet-svc`.** `fleet-svc` gates *enrolled,
  long-lived, supervised* services: it resolves `<host:unit>` against
  `config/services.conf` and refuses an unenrolled name by name, and every
  mutating verb requires an ACTIVE `service` lease (plan 0029). An orchestrator
  run is a one-shot job with a generated label created per dispatch. Enrolling
  one row per dispatch would make `services.conf` unbounded and the lease
  meaningless — the lease exists so two sessions cannot act on *one* supervised
  process, and these are N processes that each exist once.
- **Do not replace the job with `subprocess.Popen`.** The plist is not
  ceremony. It makes the run outlive the watcher's own exit, gives it a
  supervisor-managed log, and makes cancellation a `bootout` by label (1632) that
  works from a later cycle in a different process. A plain child loses all three,
  and the loss is invisible until a watcher restart orphans a running
  orchestrator.
- **Do not reuse `config/services.conf`'s `supervisor=` field as the selector.**
  That field says how one *enrolled service* is supervised on the host it is
  enrolled on. The watcher needs to know what its own host offers, which has no
  row and would need one invented per deployment.
- **Do not sweep `Path.home()`.** It is used in 17 files in `bin/` and is
  already portable — it resolves correctly on Linux. The non-portable strings are
  `~/Library/LaunchAgents` and `~/Library/Logs` specifically, and
  `bin/fleet-bind:20`'s fallback log location. A probe that counted home-path
  references rather than macOS-only ones read this as 64 sites of mechanical
  work; it is these three.
- **Do not change the label scheme.** `org.eunomia.fleet-orch.<...>` is matched
  by the stale-job glob at 1600 and by the dedupe that keeps two watchers from
  double-dispatching. A systemd unit name has different legal characters — map
  the label, do not redesign it, and say in the handoff what the mapping is.
- **Do not `import fleetjob`.** Same reason as plan 0051's first boundary:
  `bin/fleet-watch` is loaded by `SourceFileLoader` from directories that are not
  on `sys.path`, and a new companion file must be added to the set
  `tests/test_forge_call_sites.py` declares, or the broker on vaulthost stops loading
  the watcher entirely.

## 4. Definition of done

- `grep -nE 'launchctl|plistlib|LaunchAgents|Library/Logs' bin/fleet-watch`
  returns nothing outside comments.
- Both implementations pass the same test body in
  `tests/test_dispatch_launcher.py` — start, stop, sweep — with the supervisor
  binary stubbed.
- A test asserts `bootout` precedes `bootstrap` in the launchd implementation.
  The order is load-bearing: `launchctl bootstrap` accepts an arbitrary plist at
  a path, and the comment at 1458–1484 records why re-bootstrapping over a live
  label is the hazard.
- The companion-file set from plan 0051 includes `fleetjob.py`, and its test
  fails with the filename when it is absent.
- `python3 bin/fleet-watch --dry-run` produces the same decisions as before.

## 5. Handoff

Record the label mapping between launchd labels and systemd unit names, and what
happens to a label that is legal in one and not the other — a dispatch that
cannot name its own job cannot be cancelled.

Record what the systemd implementation does about the log destination, and
whether it matches what the launchd one produces closely enough that
`docs/plan-dispatch.md`'s troubleshooting steps still work on both. If they
diverge, the doc is the deliverable, not the note.

## 6. Resources

- lease: branch; paths as declared above
- `plans/0029-service-lease.md`, `bin/fleet-svc`, `config/services.conf` — the
  seam that already exists, and why this is not it
- `docs/plan-dispatch.md` — what a dispatch is
- **Lease note:** this plan and 0051 both hold `bin/fleet-watch` and
  `tests/test_fleet_watch.py`. The `path:tests/test_forge_call_sites.py` edge
  serialises them.
