---
id: 0007-fleet-cr
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-cr", "bin/fleetlib.py", "config/secret-patterns.conf", "docs/change-requests.md", "docs/launch-preamble.md", "tests/test_fleet_cr.py"]
depends_on: [0002-fleet-emit-events, 0003-fleet-claim]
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

# Change-requests + the launch preamble (roadmap row 5)

## 1. Goal
An integrator-owned shared file (`project.yml`, a lockfile, an `OWNERSHIP.yml`)
stops being the thing two parallel lanes silently fight over. A lane that needs a
change to a file it does not own **files a request** instead of editing it; the one
lane that owns the file **applies** requests serially. And every session starts from
a written preamble that claims its lease, announces itself, and reads the tail —
so "I didn't know another session was in there" stops being a failure mode.

## 2. Deliverables
- **`bin/fleet-cr file|apply|list`** — the change-request queue over
  `cr/<repo>/<lane>-<nnn>.json` (SPEC §Change-request record):
  - `file`: write a new CR (`intent` prose and/or a `patch` unified diff; at least
    one). Allocates `<lane>-<nnn>` under `locks/cr-<repo>.lock`, emits `cr-filed`.
  - `apply`: **integrator lane only.** Transitions `filed → applied` under the
    per-file locking protocol, records the applying commit, emits `cr-applied` with
    that commit in `detail`. Refuses a CR already `applied`/`rejected`.
  - `list`: read-only, filterable by repo/lane/state; no lock (readers never lock).
- **CR schema validation** — a shared validator (`fleetlib.validate_cr`) enforcing
  the closed record shape, `state ∈ {filed,applied,rejected}`, the intent-or-patch
  invariant, and the **no-secret-in-patch** rule (Principle 6: this tree is rendered
  by atlas). Reused by `file` and `apply`.
- **`docs/change-requests.md`** — when to file vs. edit; the integrator-lane
  contract; how a PR body's `needs: <CR-id>` becomes a merge-queue condition
  (checked as `state=applied` **and** applying commit reachable from main via the
  Forgejo API — the log is awareness, not authority, Principle 3).
- **`docs/launch-preamble.md`** — the copy-paste session-open template: set
  `EUNOMIA_SESSION`, emit `session-spawned`, claim-or-activate the named lease, read
  `controls.yml` for the repos it touches, read the event tail, write `status.md`
  before long operations. Template, not code; the enforcement lives in the CLIs.

## 3. Boundaries
- **`apply` is the only serial writer; `file` and `list` are not gated on lane.**
  Anyone may file; only the integrator lane applies. `apply` refuses when
  `EUNOMIA_SESSION` is not the lane's holder (checked against the lane's active
  lease), so a non-owning lane cannot self-apply around the queue.
- **`apply` records the applying commit but never *makes* it.** It marks the CR and
  emits; the actual edit+commit is the integrator's own act in their own PR. The CR
  ledger records that an apply happened and against which commit — it is not a
  code-mutation engine. (Same discipline as the merge queue: the ledger observes,
  Forgejo state is authority.)
- **A patch that contains secret material is refused at `file` time, loudly.** The
  validator runs the same structural deny-list shape as the secret-guard config; a
  CR is public tree. No `apply` can launder a secret in after the fact — `apply`
  re-validates.
- **`needs:` is a *condition*, not an *action*.** Filing or applying a CR never
  merges anything; row 5 only writes the queue and documents the condition. The
  merge-queue side (row 7, minos) is what reads `needs:` and gates on it. Keep the
  two apart: this PR must not reach into merge logic.
- **Ids are path components — validate before pathing.** `<repo>`, `<lane>`, and the
  CR id go into file paths; each is regex-gated before it can traverse (the 1522 H1
  lesson: no `/`, no bare `..`). `list --repo`/`--lane` filters validate too.
- **`list` and `apply` degrade one malformed CR file, never the whole queue.** A
  hand-corrupted `cr/*.json` warns on stderr and is skipped; the rest still report
  (the non-integer-ttl lesson from row 4).
- **No CR auto-expiry, no auto-reject.** A stale `filed` CR is a human decision to
  reject (recorded), never a timer (Principle 4).

## 4. Definition of done
- `file` with `--intent` writes a well-formed CR, allocates the next `<lane>-<nnn>`
  atomically under two concurrent filers, emits exactly one `cr-filed`.
- `file` with a `--patch` containing a token-shaped line exits non-zero, writes
  nothing, and names the rule (never echoes the secret).
- `apply` by the lane's holder flips `filed → applied`, stamps the applying commit,
  emits `cr-applied`; a second `apply` of the same CR is refused.
- `apply` by a session that is not the lane's active-lease holder is refused before
  any write.
- `list --state filed --repo operator/sniff` returns only matching CRs, takes no
  lock, and tolerates one corrupt file in the directory (warns, continues).
- A traversal-framed id/lane/repo (`../../x`, `w1--../../etc`) is refused before
  pathing; no file is created outside `cr/`.
- `validate_cr` rejects: unknown state, neither intent nor patch, extra keys.
- `docs/launch-preamble.md` and `docs/change-requests.md` exist; the preamble's
  fenced commands run against a scratch fleet dir (executed in a test, per row 4).
- `python3 -m pytest tests/ -q` green on system 3.9.

## 5. Handoff
Record: why `file` is unrestricted but `apply` is lane-gated; why the CR ledger
records-but-does-not-make the applying commit; that `needs:` is deliberately inert
here and consumed only by row 7; the secret-in-patch refusal shares the
secret-guard's deny-list shape (one source of truth for "what a secret looks like");
and the traversal-before-pathing rule now applies to CR ids too.

## 6. Resources
- lease: branch `feat/fleet-cr`, paths as in front matter. No sims, no services.
- Depends on `fleet-emit` (row 2) for `cr-filed`/`cr-applied` and the locking
  protocol + `validate_*` helpers in `fleetlib` (rows 3–4). Branch off main only
  after PR #9 merges (shared `fleetlib.py`).
