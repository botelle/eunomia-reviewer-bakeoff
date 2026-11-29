---
id: 0034-a-merge-reaches-every-session
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-pin-advance", "launchd/org.eunomia.fleet-pin-advance.plist", "tests/test_pin_advance.py", "SPEC.md", "plans/0034-a-merge-reaches-every-session.md"]
depends_on: [0029-service-lease]
---

# A merged commit reaches every session without a human

## 1. Goal

A commit that has been reviewed and merged to a protected trunk reaches the
pinned worktrees that sessions actually execute, without anyone typing a
`git checkout`, and without a pin ever advancing to something a human did not
merge.

## 2. Deliverables

**Why this is worth changing.** Every scheduled unit runs from
`~/.local/share/pins/<repo>`, never from `~/dev/<repo>`, so a merge changes
nothing until a pin moves. On 2026-09-10 the owner was asked to move a pin **five
times in one day**, once between each merge and the fix taking effect. Between
those, the fleet ran code it had already replaced — including, twice, a bug that
had been fixed on `main` an hour earlier.

- **`SPEC.md`** — amend principle 4. It currently reads, in full:

      4. **Nothing automated acts on staleness.** Expiry makes a lease claimable
         and emits an event; takeover is always an explicit claim by a
         human-spawned successor.

  That is about **leases**, and it is right about leases. It has also been read
  as covering pins, and `check_pins` cites it: *"the watcher's contract is that
  it spawns, emits and notifies, never acts on staleness."* The amendment must
  say what is now permitted and what is not, quote the superseded text verbatim,
  and use the `## Revisions` section established on 2026-09-10.

- **`bin/fleet-pin-advance`** — fast-forwards a pin, under section 3's conditions.
  It reuses `pin_status` rather than re-deriving state; that function already
  separates every case this must refuse.
- **`launchd/org.eunomia.fleet-pin-advance.plist`** — the mover is a unit, not a
  session. A session that could advance a pin could choose what every other
  session loads.
- **`tests/test_pin_advance.py`** — one refusal test per state in section 3.

## 3. Boundaries

- **Fast-forward only. Never `reset`, never `checkout` a ref that is not a
  descendant of HEAD.** A mover that can move a pin *backwards* can serve old
  code deliberately, which is the same capability as installing a chosen commit
  and is precisely what the pin exists to prevent. Verify with
  `git merge-base --is-ancestor HEAD <target>` and refuse otherwise — including
  when the two have diverged.

- **Advance only from `stale`. Every other state `pin_status` reports is a reason
  to stop, and it already names them:** `dirty` means someone patched the pin in
  place, so advancing destroys both their change and the evidence of it;
  `attached` means it is on a branch and is not a pin at all; `not-a-repo` and
  `missing` mean the thing being advanced is not what anyone thinks; and
  `unfetchable` means the ref could not be refreshed, so "stale" is not even
  known — answering from a stale remote is the fail-open this fleet keeps
  rediscovering. Do not collapse these into a truthiness check.

- **Only to a commit on the trunk of a repo the BROKER vouches for.** The entire
  safety argument is merge-is-ignition: on a protected repo, reaching `main`
  required a reviewed human merge, so advancing to it adds no authority that was
  not already exercised. On an unprotected repo that is false, and the mover
  would be laundering an unreviewed push into every session. Ask the broker, the
  same way `fleet-watch` does before dispatching; `ok: false` means do not move.

- **A resident watcher does not pick up a new pin.** Since #266 `fleet-watch`
  runs resident, so it holds the code it loaded at start and advancing the pin
  underneath it changes nothing until it restarts. Restarting it is a supervised
  operation that needs the `service` lease (plan 0029, `bin/fleet-svc`) — it is
  not a `launchctl kickstart`. Decide deliberately whether this plan restarts the
  watcher or only reports that a restart is due, and say which in the handoff. A
  mover that silently leaves the scheduler on old code is worse than no mover,
  because the pin then *reads* current.

- **Do not treat this as re-opening the guard question.** `fleet-secret-guard`
  no longer executes from a pin — it is root-owned under `/usr/local/libexec`
  and `operator` cannot write it, which is what makes this proposable at all. The
  orchestrator, the implementer preamble and the skill corpus still come from
  pins, so the surface is real but narrower. Do not move the guard back into a
  pin to simplify anything.

## 4. Definition of done

- `python3 -m pytest tests/test_pin_advance.py` passes, with one test per
  refusal in section 3.
- A `--dry-run` reports what it would advance and writes nothing.
- Advancing emits an event and the run is visible in the log; a refusal says
  which state caused it, by name.
- A pin whose target is not a descendant of HEAD is refused, and a test proves
  it with a real diverged repository rather than a mock.
- `SPEC.md` quotes the superseded principle verbatim.

## 5. Handoff

Record: whether the watcher is restarted or only reported; what happens to a pin
whose repo the broker cannot reach (it must not be "advance anyway"); and whether
`fleet-pin-watch` and this unit should merge, given both now read `pin_status`.

## 6. Resources

- `bin/fleet-watch` — `pins()`, `pin_status()`, `check_pins()`; the last states
  its non-acting contract, which this plan changes.
- `SPEC.md` — principle 4, and the `## Revisions` convention from 2026-09-10.
- `bin/fleet-svc`, `config/services.conf` — the service lease, plan 0029.
- `docs/plan-dispatch.md` — why scheduled units execute from a pin.
