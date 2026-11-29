---
id: 0135-git-runs-inside-the-meeting
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: the meeting runner's sandbox admits the metadata of the directories above the worktree, the store and the scratch directory, and the scratch directory moves to the per-user temporary directory; what a meeting runs, the findings document and its exit codes are unchanged"
paths:
  - "bin/fleet-meet"
  - "config/meeting-runner.sb"
  - "tests/test_fleet_meet.py"
  - "plans/0135-git-runs-inside-the-meeting.md"
depends_on: []
---

# Git runs inside the meeting

## 1. Goal

A lane test that runs `git`, in its own temporary directory or in the
implementation worktree, gets the same result under `fleet-meet`'s sandbox as
without it, so a meeting's errors are about the implementation and not about
the sandbox.

## 2. Deliverables

### What is true on `main` today (80404f8, 2026-10-14)

- `config/meeting-runner.sb` denies `file-read*` under the real home, then
  admits `subpath` reads of `WORKTREE`, `STORE`, `PYSITE` and `SCRATCH`, and
  (since #884) `file-read-metadata` on the one literal `WORKTREE_PARENT`.
- `bin/fleet-meet` `_new_scratch()` makes the scratch directory under
  `<work root>/meetings/.scratch/`, which is under the real home. It is
  removed in a `finally` at the end of each lane run (`run_lane`).
- Measured on opshost, 2026-10-14, macOS 27.2, under the profile as merged:
  - `git init --bare <scratch>/tmp/m.git` exits 128, `fatal: cannot mkdir
    …: Operation not permitted`. The sandbox log records `git deny(1)
    file-read-metadata /Users/operator/dev`. Plain `mkdir` and Python's
    `os.mkdir` into the same directory succeed: git checks every parent from
    the top before creating a directory, and they do not.
  - `git -C <meeting worktree> rev-parse HEAD` and `git status --short` exit
    128, `fatal: Invalid path '/Users/operator/dev': Operation not permitted`.
    Git resolves the worktree's real path by walking its parents.
  - Unconfined, all of these succeed. With the scratch directory under the
    system temporary directory, `git init`, `git commit` and `git log`
    succeed confined.
- The first real meeting (plan 0130, lane #879 against #861, after #884)
  recorded 6 errors, all from a fixture's `git init --bare` exiting 128.
  revbot's review of #884 raised the same cause as a MEDIUM.

### D1. Metadata of every directory above the worktree, the store and the scratch directory

The profile admits `file-read-metadata`, and nothing else, on each directory
strictly between the real home and each of `WORKTREE`, `STORE` and `SCRATCH`,
as `literal` paths. It replaces #884's single `WORKTREE_PARENT` rule, which
becomes one of them.

A sandbox profile has a fixed number of rules, so the profile carries a fixed
number of literal slots, filled by `bin/fleet-meet` with `-D`. A chain longer
than the slots is a host-level failure (exit 1, no findings document, the same
class as a failed start-up probe), never a silent truncation. A path that is
not under the real home needs no slot. Unused slots are filled with a path
that is already admitted, never left unset (an unset `param` is a profile
error) and never with a path outside those chains.

### D2. The scratch directory leaves the home directory

`_new_scratch()` creates the scratch directory under the per-user temporary
directory (`tempfile.gettempdir()` of `fleet-meet`'s own process, as a real
path), not `/private/tmp`, which every user shares. Everything else about it
stays: one per lane run, the same contents, removed in the same `finally`.
A run that dies before its `finally` leaves its directory for the operating
system to clean, not in the fleet tree.

### D3. #884's three LOW findings (issue #885)

- The comment beside `--rootdir` in `bin/fleet-meet` says what `--rootdir` is
  for (a root that does not depend on a repository's ini files), not that it
  limits what pytest reads above the worktree. The profile does that.
- The parameter list in the header of `config/meeting-runner.sb` names every
  parameter `fleet-meet` fills.
- A test that CI runs (not the live tier) asserts on `_sb_params`' output for
  a worktree, store and scratch under a stand-in home, and on the profile's
  text: every metadata rule is `file-read-metadata` with `literal`, and none
  is `file-read*`, `subpath` or `regex`.

### D4. Tests

In `tests/test_fleet_meet.py`, live tier (`FLEET_MEET_LIVE=1`), with the work
root under the real home as #884's live test does:

- a lane test that runs `git init --bare` in its `tmp_path`, then `git init`,
  `git commit --allow-empty` and `git log` there: passes confined;
- a lane test that runs `git rev-parse HEAD` and `git status --short` in the
  implementation worktree: passes confined;
- the control for each: the same lane with the D1 rules removed, through the
  same test-only seam #884's test used, fails;
- from inside the lane: the listing of each admitted directory, a sibling
  file's metadata, and the contents of a file in each admitted directory are
  all denied (`PermissionError`).

### D5. Where the explanation lives

The header of `config/meeting-runner.sb` says what the metadata rules admit
and why, with the 2026-10-14 measurement, and `_new_scratch()`'s docstring
says where the scratch directory is and why. `docs/test-lane.md` is not
changed here (see §3).

## 3. Boundaries

- **Do not widen to `subpath` or `file-read*` on any directory above the
  worktree.** `subpath` on `~/dev` would admit every repository's checkout and
  `~/dev/.fleet/fleet.db`, which is what the home rule exists to keep from a
  vendor's test. Metadata on a `literal` path says that one directory exists
  and when it changed, and nothing else.
- **Do not admit the metadata of every path under the home directory**
  (`file-read-metadata` with `subpath` on `REAL_HOME`). It is the
  smallest-looking fix, and it lets a confined test learn whether any file in
  the home directory exists: a private key, a token file, a keychain.
  Existence is information.
- **Do not fix this by changing the lane's tests or the PATH.** Both
  `/usr/bin/git` and Xcode's own `git` binary fail the same way; the denial is
  the walk, not the binary. A lane's tests are vendor-written and are not this
  program's to edit.
- **Do not keep the scratch directory in the fleet tree "to be safe".** It
  holds nothing a later run reads, and under the home directory it is where
  crashed runs accumulate (23 directories there on 2026-10-14).
- **Do not use `/private/tmp`.** It is shared by every user of the machine;
  the per-user temporary directory is not.
- **Do not edit `docs/test-lane.md`**, although it describes this profile.
  Plan 0104 leases it and its implementation is still open (#863), so a
  second lease would hold this fix until 0104 is done. The profile's header
  carries the explanation; the doc catches up in 0104's re-land or after it.
- **Do not touch `bin/fleet-lane`, `bin/orchestrator` or `bin/fleet-watch`.**
  `bin/fleet-lane` and the steward are being changed by plans 0101 and 0104,
  and this change is wholly inside the meeting runner.
- **Do not record a meeting whose sandbox could not be built.** A chain longer
  than the slots must fail the run, because a findings document from a broken
  sandbox would be read as findings about the implementation, and it is never
  retried until a head moves (the reason exit 1 writes no document today).

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_meet.py` passes, with
   `pytest-randomly`, as CI runs it; the D3 test is among them.
2. `FLEET_MEET_LIVE=1 python3 -m pytest -q tests/test_fleet_meet.py` passes on
   opshost. Each D4 control fails with the D1 rules removed; record that.
3. Rerun the plan 0130 meeting
   (`bin/fleet-meet operator/eunomia 0130-a-pr-can-be-reviewed-on-the-cloud-credit --impl 861 --lane 879`)
   if both PRs are still open, and record the counts. The 6 errors from a
   `git init` exiting 128 are gone or are errors for another reason, which is
   named. If either PR is closed or merged, say so and rely on item 2.
4. A full `pytest` run shows no new failures.

## 5. Handoff

- The number of slots chosen, and the deepest chain on opshost and on cihost.
- Whether anything other than git was found walking parent directories.
- The plan 0130 meeting's counts after the change, and for each remaining
  error or failure one line on whether it is about the implementation, the
  tests or the sandbox, marked as the implementer's reading, not a triage.

## 6. Resources

- lease: the `paths` above.
- prior art: #884 (the `WORKTREE_PARENT` rule and its live test), plan 0102
  (the profile and its measurements), issue #885 (D3).
- measurements: the 2026-10-14 probes are reproduced by running `git init
  --bare` and `git -C <worktree> rev-parse HEAD` through `fleet-meet`'s
  `_argv` with `USE_PROFILE` on and off.
