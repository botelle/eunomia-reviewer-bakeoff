---
id: 0122-every-fleet-repo-has-a-pin
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: the pin set grows to every repo in config/repos.conf; creating a missing pin is an explicit owner-run flag, so SPEC Revisions 2026-09-10's refusal of `missing` by the scheduled mover is unchanged"
paths:
  - "launchd/org.eunomia.fleet-pin-advance.plist"
  - "launchd/org.eunomia.fleet-pin-watch.plist"
  - "bin/fleet-pin-advance"
  - "tests/test_fleet_pin_advance.py"
  - "tests/test_pin_set_covers_the_fleet.py"
  - "docs/deploy.md"
  - "plans/0122-every-fleet-repo-has-a-pin.md"
depends_on: []
---

# Every repository fleet-watch scans has a pin, and the two lists cannot drift apart

## 1. Goal

Every repository in fleet-watch's `FLEET_WATCH_REPOS` has a pin under
`~/.local/share/pins/<repo>` that `fleet-pin-advance` keeps on `main`. A test
fails whenever the pin list and the watch list disagree.

## 2. Deliverables

### What is there now (measured 2026-10-07)

`FLEET_PINS` in `launchd/org.eunomia.fleet-pin-advance.plist` and
`launchd/org.eunomia.fleet-pin-watch.plist` lists three paths: eunomia,
techne and `~/agent`. fleet-watch scans 41 repositories. lynceus has a pin
directory that is not in the list, so nothing advances it (HEAD 798cabb, a day
old).

Readers that resolve a repository's plans from its pin therefore see nothing
for 38 of them. lynceus's Failed filter (lynceus plan 0024) is one. In the
app, every failure in those repositories reads "may already be resolved", as
an orange paragraph listing each missing path, and the Failed count stays
inflated. A pin is the fleet's one sanctioned way to read a repository's
`main` locally, so the gap belongs here and not in each reader.

**D1. `FLEET_PINS` covers every repository in `config/repos.conf`.**

*(Revised after review: the repository copy of `fleet-watch.plist` ships
`FLEET_WATCH_REPOS` empty, and it is filled in by hand at install, so it is not
a source anything in the repository can check against. `config/repos.conf` is
the reviewed list, with 41 `repo:` lines.)*

In both pin plists, list one entry per `repo:` line, as
`~/.local/share/pins/<repo-name>`. Keep `~/agent`, which is talos's deployed
checkout and its own entry. Both plists carry the identical list.

**D2. `tests/test_pin_set_covers_the_fleet.py`.** It reads `config/repos.conf`
and the two pin plists, and asserts that:
- the set of `repo:` names equals the set of pin directory names in each
  `FLEET_PINS`, minus the documented extras such as `~/agent`;
- the two `FLEET_PINS` strings are identical;
- neither pin plist sets a non-empty `FLEET_WATCH_REPOS`.

So the reviewed repository list and the pin list change together, in one PR.
The installed `FLEET_WATCH_REPOS` on opshost is filled in by hand and is out of
this plan's reach. Name that remaining gap in `docs/deploy.md`.

**D3. A missing pin is created only by an explicit owner-run flag.**
*(Revised after review: SPEC Revisions 2026-09-10 names `missing` a hard
refusal for the scheduled mover, and that stays.)* Add
`fleet-pin-advance --create-missing`. It is never set in either plist, and is
run by hand once after deploy and again whenever `repos.conf` grows. For a
`missing` pin whose repository the broker vouches for (the same verdict an
advance needs), it clones it:
- over the fleet's ssh remote
  (`ssh://git@forge.example:2222/operator/<repo>.git`);
- with no checkout, then detached at the vouched `origin/main`.

It logs `created`. Nothing else changes: `dirty`, `attached`, `not-a-repo`,
`unfetchable`, a non-fast-forward, and a broker that cannot vouch are all
still refused. A repository with no `main` rule stays refused and is never
created. Extend `tests/test_fleet_pin_advance.py` for:
- created when vouched;
- refused when the broker refuses or cannot determine;
- never created on a path that exists but is not a repository.

**D4. Measure the fetch load before and after.** Each run fetches every pin
over one ssh key, and the plist's own comment records `unfetchable` refusals
clustering at the front of the list. Record one run's wall-clock with three
pins and with the full set, and the `unfetchable` count over a day after the
change. Put both in `docs/deploy.md`. If the unfetchable rate rises above
today's (78 of 854 runs), say so in the handoff; do not add parallelism here.

**D5. `docs/deploy.md`.** Say that the pin set equals the watch list, which
test enforces it, and that a missing pin is created only for a vouched
repository.

## 3. Boundaries

- **Never put `FLEET_WATCH_REPOS` in either pin unit.** *Why it matters:* the
  pin-watch plist's own comment says it arms plan dispatch in a second
  process. The lists stay in sync through D2's test, not by a pin unit reading
  the watch list.
- **Create only what an advance could reach.** *Why it matters:*
  `fleet-pin-advance` is safe to automate because a vouched `main` already
  needed a reviewed human merge (plan 0034, SPEC Revisions 2026-09-10).
  Creating a pin at that same commit adds no authority. Creating one for an
  unvouched repository would.
- **Do not restart anything that reads a pin.** *Why it matters:* the module
  docstring says so. Restarts go through `fleet-svc` under a service lease.
- **Do not change readers (lynceus, talos).** *Why it matters:* they already
  read `~/.local/share/pins/<repo>`. Making the pins exist is the whole fix,
  and a reader change would be a second plan in another repository.
- **Deploying the plists is `fleet-deploy`'s job (plan 0087).** Do not hand-load
  them. *Why it matters:* a hand-loaded unit runs code no merge produced.

## 4. Definition of done

1. `tests/test_pin_set_covers_the_fleet.py` passes. Removing one repository
   from either `FLEET_PINS` makes it fail. Record that in the PR body.
2. `tests/test_fleet_pin_advance.py` passes with D3's cases.
3. A dry run of `fleet-pin-advance --create-missing` against the new list on
   opshost, recorded in the PR body, shows `would create` for each missing
   vouched pin and `refuse` for the unprotected repositories. It must not
   actually create anything. A run without the flag still refuses `missing`
   exactly as today.
4. The full suite passes.

## 5. Handoff

After the merge and `fleet-deploy`, the owner runs `fleet-pin-advance
--create-missing` once. List which pins it created, which were refused and
why, and D4's measurements. Tell the owner that
lynceus's "may already be resolved" warning should then name only the
repositories with no `main` rule.

## 6. Resources

- `bin/fleet-pin-advance` (`pin_status` dispatch ~136, `main` ~307), and
  `bin/fleet-watch` `pins()` (~1400);
- the three plists under `launchd/`;
- `fleetlib.pin_advance_local_refusal`;
- plans 0034 (pin advance) and 0087 (deploy);
- lynceus plan 0024 (the reader that surfaced this).
