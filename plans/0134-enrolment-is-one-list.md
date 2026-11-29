---
id: 0134-enrolment-is-one-list
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the units read the repository and pin lists from config/repos.conf in the checkout they run from instead of from their own environment; what is dispatched, refused or advanced for a given list is unchanged, and creating a missing pin stays owner-run (SPEC Revisions 2026-09-10)"
paths:
  - "bin/fleet-watch"
  - "bin/fleet-pin-advance"
  - "bin/fleet-rebase"
  - "bin/fleet-record"
  - "bin/fleet-repo"
  - "launchd/org.eunomia.fleet-watch.plist"
  - "launchd/org.eunomia.fleet-rebase.plist"
  - "launchd/org.eunomia.fleet-pin-advance.plist"
  - "launchd/org.eunomia.fleet-pin-watch.plist"
  - "docs/deploy.md"
  - "docs/plan-dispatch.md"
  - "docs/rebase.md"
  - "docs/fleet-record.md"
  - "tests/test_pin_set_covers_the_fleet.py"
  - "tests/test_enrolment_is_one_list.py"
  - "plans/0134-enrolment-is-one-list.md"
  - "plans/0013-fleet-repo-enable.md"
depends_on: []
---

# Enrolling a repo is one reviewed line: the units read config/repos.conf instead of hand-filled copies of it

## 1. Goal

Merging a pull request that adds a `repo:` line to `config/repos.conf` is the
whole of enrolling a repository: once the eunomia pin reaches that commit, the
watcher scans it, the rebase sweep and `fleet-record` see it, and the pin units
track its pin, with no edit to any installed plist.

## 2. Deliverables

### What is there now

Enrolling `operator/intakeapp` on 2026-10-13 took four steps in three places:

1. a reviewed PR adding the `repo:` line to `config/repos.conf` **and** the pin
   path to `FLEET_PINS` in two launchd plists in this repo (#880; CI failed
   until both plists carried it, `tests/test_pin_set_covers_the_fleet.py`);
2. a hand edit of `FLEET_WATCH_REPOS` in the **installed**
   `org.eunomia.fleet-watch` plist on opshost, then bootout and bootstrap;
3. a hand edit of `FLEET_PINS` in the two **installed** pin plists, which was
   not done: the installed pin units on opshost still list three pins
   (eunomia, techne, `~/agent`) against 42 in this repo's plists, so plan
   0122's "the pin set equals the watch list" holds in the repository and
   not on the host;
4. `fleet-pin-advance --create-missing`, run by hand.

`docs/deploy.md` calls step 2 the "remaining gap", and `bin/fleet-repo` prints
"fleet-watch does not read this file yet" on every run. Steps 2 and 3 exist
only because each installed unit carries its own copy of a list that is
already reviewed on `main`.

**D1. One reader.** One function returns, from `config/repos.conf` in the
checkout the calling unit runs from (`BIN.parent / "config" / "repos.conf"`,
which for every scheduled unit is the eunomia pin), the list of repositories
carrying the `dispatch` flag and the list of all listed repositories. It
reuses `bin/fleet-repo`'s existing `read_conf` parser, which already accepts
the old `extlane` tokens. A file that cannot be read, or that parses to no
`repo:` lines at all, is **unreadable**, which is a different answer from an
empty list (§3).

**D2. The watcher reads it.** `fleet-watch`'s `repos()` returns the
`dispatch` repositories from D1. `FLEET_WATCH_REPOS` is no longer read for the
list. If it is still set in the environment and names a different set, the
watcher logs one `WARN` per cycle naming what differs, and scans only what
`repos.conf` says.

**D3. The pin list reads it.** The pin set used by `fleet-pin-advance` and by
`fleet-watch`'s `check_pins` is `~/.local/share/pins/<name>` for every
repository in `repos.conf`, plus the entries of `FLEET_PINS`, which now means
**pins that are not a listed repository** (today only `~/agent`, talos's
deployed checkout). The `path=ref` syntax is kept for those entries.

**D4. The rebase sweep and `fleet-record` read it.** `fleet-rebase --sweep`
and `fleet-record` take the `dispatch` repositories from D1 instead of
`FLEET_WATCH_REPOS`.

**D5. The shipped plists stop carrying the lists.**
`launchd/org.eunomia.fleet-watch.plist` and `org.eunomia.fleet-rebase.plist`
drop `FLEET_WATCH_REPOS`; the two pin plists' `FLEET_PINS` shrinks to
`/Users/operator/agent`. Each plist's comment says where the list now comes
from. `tests/test_pin_set_covers_the_fleet.py` changes to assert that: no
plist names a per-repo pin or a watch list, and the pin set D3 computes from
`repos.conf` covers every listed repo.

**D6. `fleet-repo` and the docs tell the truth.** Remove the "does not read
this file yet" note from `bin/fleet-repo`. `fleet-repo enable` prints that the
change takes effect when its pull request merges and the eunomia pin reaches
that commit, and that a new repository's pin still has to be created once with
`fleet-pin-advance --create-missing` (§3). Update `docs/deploy.md` (replace
"Remaining gap" with the new rule and the one owner step that is left),
`docs/plan-dispatch.md`, `docs/rebase.md` and `docs/fleet-record.md` where
they describe the env var as the source.

**D7. Replace plan 0013.** Set `plans/0013-fleet-repo-enable.md` to
`status: abandoned`, with a first line under its title saying it is replaced
by this plan and why: its `fleet-repo` and `repos.conf` were built by other
plans, and its design (an admin token reading `repos.conf` from `main` through
the contents API) was overtaken by the protection broker and the pins. The
filing pull request makes this edit; the implementer leaves it as filed.

**D8. Tests** in `tests/test_enrolment_is_one_list.py`:

1. a `repos.conf` with three repos, two flagged `dispatch`: the watcher, the
   rebase sweep and `fleet-record` each see exactly the two;
2. the pin set is the three pin paths plus a `FLEET_PINS` extra, with a
   `path=ref` extra keeping its ref;
3. `FLEET_WATCH_REPOS` set to a different list: the scan uses `repos.conf`
   and one warning names the difference;
4. `repos.conf` missing, unreadable, or with no `repo:` lines: the watcher
   scans nothing **and pages once**, the same path an undetermined broker
   takes; it never falls back to `FLEET_WATCH_REPOS`;
5. the pin-watch mode (`--check-pins`) still returns before any cycle is
   reached, with `repos.conf` present and listing `dispatch` repositories.

## 3. Boundaries

- **Read the file from the checkout the unit runs from, never from
  `~/dev/eunomia` and never through the Forgejo API.** *Why it matters:* the
  shared clone sits on whatever branch the last session left (ADR-0005), so a
  working-copy read would make an unmerged edit take effect with no review.
  The pin is `main` as the broker vouched for it, the same authority plan
  files already ride. Plan 0013's contents-API read needed an admin token,
  which the broker design retired; do not reintroduce one.
- **Unreadable is not empty.** *Why it matters:* an empty list makes the
  watcher log "nothing to scan" and return, which is indistinguishable from a
  quiet fleet. A missing or unparseable `repos.conf` must page once and scan
  nothing, the shape `fleet-watch` already uses for an undetermined broker
  verdict, so a bad pin or a bad merge is noticed instead of silently
  stopping dispatch.
- **The file is intent; the broker is authority.** *Why it matters:* a
  `dispatch` line must not skip the per-cycle protection verdict.
  Protection can be weakened after enrolment, and a cached "eligible" is how a
  repo stays vouched for after the property stopped holding. Nothing about the
  per-repo verdict changes here.
- **Do not make `--create-missing` automatic, and do not set it in any plist.**
  *Why it matters:* SPEC Revisions 2026-09-10 permits the scheduled mover to
  fast-forward a `stale` pin and nothing else; `missing` stays a refusal, and
  plan 0122 kept creation owner-run for that reason. Changing that is a SPEC
  revision and an owner decision, filed separately if the owner wants it, not
  something this plan does in passing.
- **The pin-watch unit must never dispatch.** *Why it matters:* it runs
  `fleet-watch` in a mode that is supposed to return before `cycle()`. Until
  now that was also guaranteed by the unit having no `FLEET_WATCH_REPOS`
  (`test_no_pin_unit_arms_dispatch`). Once the list comes from a file every
  unit can read, the mode's early return is the only guard, so D8.5 must
  prove it with the list present.
- **Do not put the reader in `bin/fleetlib.py`.** *Why it matters:* fleetlib
  is the ledger's only writer and is leased by many plans; a list parser does
  not belong there, and adding it would make this plan collide with every
  plan that touches the ledger. Reuse `bin/fleet-repo`'s `read_conf`, loaded
  the way `bin/fleet-pin-advance` already loads its siblings.
- **Do not edit the installed plists on opshost.** *Why it matters:* this plan
  changes the repository. Reinstalling the four units from the pin is the
  owner's step after merge (§5), done once, and it is the step that removes
  the hand-filled lists from the host.
- **`bin/fleet-watch` is also leased by plans 0104 and 0106.** *Why it
  matters:* the dispatcher runs overlapping plans one after another, so this
  plan may wait for those leases. Keep the `fleet-watch` change to `repos()`,
  `pins()` and the unreadable-file page, so a rebase over their changes stays
  small.

## 4. Definition of done

1. `python3 -m pytest -q` passes in full; quote the summary line. D8's five
   tests and the rewritten `test_pin_set_covers_the_fleet.py` are among the
   passes.
2. **Prove the alarm**, and record each red run in the PR body:
   - make D1 return an empty list for an unreadable file, and watch D8.4 fail;
   - make `repos()` fall back to `FLEET_WATCH_REPOS` when the file is
     missing, and watch D8.4 fail;
   - remove the pin-watch mode's early return, and watch D8.5 fail;
   - add a per-repo pin back to one pin plist, and watch the plist test fail.
3. Run `bin/fleet-watch` in dry-run against this worktree's `repos.conf` with
   `FLEET_WATCH_REPOS` unset, and quote the line listing the repositories it
   would scan; it must name the same set `fleet-repo list` prints with the
   `dispatch` flag.
4. `grep -n FLEET_WATCH_REPOS launchd/*.plist` prints only comments.

## 5. Handoff

For the owner, after merge and once the eunomia pin has advanced to the merge
commit: the one-time reinstall of `org.eunomia.fleet-watch`,
`org.eunomia.fleet-rebase`, `org.eunomia.fleet-pin-advance` and
`org.eunomia.fleet-pin-watch` from the pin (bootout, wait for exit, enable,
bootstrap, as `docs/deploy.md` describes), then `fleet-pin-advance --dry-run
--create-missing` to see which of the listed repositories still have no pin.
That dry run will list most of the fleet, because the installed pin units have
tracked three pins until now; say so, and say how long one creation took.

Record in the PR body which units read the list after this change and which
still read an environment variable for anything, so the next enrolment can be
checked against it.

## 6. Resources

- `bin/fleet-watch` `repos()` (~294), `pins()` (~1404), `check_pins` (~1828),
  the "nothing to scan" return (~3453) and the undetermined-broker page.
- `bin/fleet-pin-advance` `_conf_repos` (~281), `REPOS_CONF` (~59), and how
  it loads siblings; `bin/fleet-repo` `read_conf` (~110), `CONF` (~55).
- `bin/fleet-rebase` `--sweep` (~33, ~676), `bin/fleet-record` (~81).
- `docs/deploy.md` "The pin set equals the watch list (plan 0122)";
  `tests/test_pin_set_covers_the_fleet.py`.
- SPEC.md "Revisions 2026-09-10" (what the scheduled pin mover may do).
- Plan 0013 (the design this replaces), plan 0122 (the pin set).
