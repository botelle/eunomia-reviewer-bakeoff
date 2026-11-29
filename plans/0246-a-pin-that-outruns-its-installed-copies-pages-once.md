---
id: 0246-a-pin-that-outruns-its-installed-copies-pages-once
status: done
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "bin/fleet-pin-advance"
  - "config/installed-copies.conf"
  - "tests/test_pin_installed_copies.py"
  - "docs/declared-behaviour/fleet-pin-advance.md"
  - "plans/0246-a-pin-that-outruns-its-installed-copies-pages-once.md"
depends_on: []
---

# When a pin advances past files that are installed as root from it, the owner is paged once, with the files named

## 1. Goal

`fleet-pin-advance` compares each file listed in `config/installed-copies.conf`
with the copy in its pin, on every run. When they differ it pages the owner
once, naming the pin, its commit and the files. When they match again it
pages once more. It installs nothing.

## 2. Deliverables

### Why (owner, 2026-11-17)

On 2026-11-17 at 19:45 the owner merged talos#318, which changed five files
under talos's `reviewer-uid/`. At 19:57 `fleet-pin-advance` moved the talos
pin (`/Users/operator/agent`, listed in `FLEET_PINS`) onto that merge and sent
its usual "Pin advanced" page. The copies of those files under
`/usr/local/libexec/fleet/bin/` are root-owned and dated 2026-11-09.
`dispatch-review.py` compares the two before every review and refuses on a
difference, so every review on a Codex seat was refused from then on, on
eight repositories. The first sign the owner saw was a pull request thread,
an hour later.

The "Pin advanced" page said nothing about installed files, because
`fleet-pin-advance` does not know any exist. The owner asked for a job that
watches the talos pin and alerts when it advances. `fleet-pin-advance` is
already that job, already runs every 30 minutes from launchd
(`org.eunomia.fleet-pin-advance`), and already pages. So this plan gives it
the one fact it lacks. No new launchd unit is needed.

### D1. `config/installed-copies.conf`

One row per installed file:

    <pin path> <file, relative to the pin> <installed path>

- `#` comments and blank lines are allowed. All three fields are required.
  The pin path and the installed path are absolute. The relative path may not
  contain `..` or start with `/`.
- A malformed row, or the same installed path twice, refuses the whole file
  with the line number, as `config/deployed.conf` does.
- It ships with the talos reviewer files as installed on opshost on 2026-11-17,
  with `/Users/operator/agent` as the pin path:

  | File under `reviewer-uid/` | Installed under `/usr/local/libexec/fleet/` |
  |---|---|
  | `review-claude`, `review-codex`, `review-antigravity`, `review-muse`, `review-local` | `bin/` |
  | `repo-read-broker.py`, `probe-repo-access.py` | `bin/` |
  | `reviewwrap.py` | `lib/` |
  | `codex-review.sb`, `review-antigravity.sb`, `review-muse.sb` | `share/` |

### D2. The comparison, on every run

After the advance pass, whether or not anything advanced, for each pin path
that has rows:

- compare the SHA-256 of each pair. A file missing on either side, or
  unreadable, counts as different, and the page says "missing" or
  "unreadable" for it;
- a pin path that is not a directory is reported on stdout and skipped. It is
  not a difference, because a host that does not carry that pin has nothing
  installed from it.

State is one file per pin path under `<fleet dir>/installed-copies/`, holding
the sorted list of differing installed paths and whether a page was
delivered for that exact list.

### D3. The pages

Sent with `watch.notify`, as this program's other pages are.

- **Differ.** Title `Installed files are behind their pin`. Body: the pin
  path, its short commit, the count, and each differing installed path, at
  most ten, then "and N more". One page per distinct list: the same list on
  the next run pages nothing, and a list that changes pages again.
- **Match again.** Title `Installed files match their pin again`, sent once,
  only when a "differ" page had been delivered.
- A page that `notify` does not deliver is not recorded as sent, so the next
  run tries again.
- No page contains a command, a file's contents or a digest.

`--dry-run` prints what it would page and writes no state.

### D4. Docs

`docs/declared-behaviour/fleet-pin-advance.md`: the config file, the two
pages, the state directory, and that this program never installs.

## 3. Boundaries

- **Never install, copy or `sudo`**, because the files are root-owned on
  purpose: the review accounts run them through a sudoers line, and a user
  job that could rewrite them could rewrite what runs as the reviewer. The
  page is the action, as it is in `fleet-drift`.
- **Do not hold the pin back when an advance would make the files differ**,
  because the owner asked for an alert, and holding the talos pin also holds
  every other talos change behind a root step. If the owner later wants the
  hold, it is its own plan.
- **Do not add a launchd unit**, because `org.eunomia.fleet-pin-advance`
  already runs this program every 30 minutes with `/Users/operator/agent` in
  `FLEET_PINS`. A second unit over the same pin is the two-supervisors shape
  `config/services.conf` warns about.
- **The list is a config file in this repository, not read from talos**,
  because a cross-repository manifest needs a talos plan first and this
  alert is wanted now. The cost is stated: a file talos starts installing
  later is not watched until a row is added. `dispatch-review.py`'s own
  refusal still catches that case; it is the alert that would be missing.
- **Compare on every run, not only after an advance**, because the files can
  also differ after a hand checkout of the pin, a restore, or an install from
  the wrong tree, and the 2026-11-17 state would have been found by a run
  that advanced nothing.
- **A page names paths only**, because pages reach a phone and are recorded
  in `pages.jsonl`.
- **Do not change what `fleet-pin-advance` advances or refuses**, because
  plan 0034's refusals are the reason it may run unattended.

## 4. Definition of done

- `tests/test_pin_installed_copies.py` (new), with a temporary fleet
  directory, a temporary pin and a temporary "installed" directory, and
  `notify` replaced by a recorder:
  - All pairs equal: no page, and the state file records an empty list.
  - One installed file differs: one page with the title above, the pin path,
    its short commit and that installed path. A second run pages nothing.
  - A second file then differs too: one more page, listing both.
  - The files are made equal again: one "match again" page, then nothing on
    the next run.
  - Equal from the start, never paged: no "match again" page.
  - An installed file is missing, and one is unreadable: each is listed with
    its word, and the page contains no digest.
  - Twelve differing files: ten listed, then "and 2 more".
  - `notify` returns false: the next run pages again for the same list.
  - A pin path that is not a directory: no page, one stdout line, exit 0.
  - A malformed row, a relative installed path, a `..` in the file path and a
    duplicate installed path each refuse the file and name the line.
  - `--dry-run` prints the would-be page and leaves no state file.
  - The shipped `config/installed-copies.conf` parses, and every row's pin
    path is `/Users/operator/agent`.
- `tests/test_fleet_pin_advance.py`, `tests/test_pin_advance.py` and
  `tests/test_pin_paging.py` pass unchanged.
- The full suite CI runs passes, `tests/lane/**` included, unchanged.
- `python3 bin/fleet-plan lint plans/0246-a-pin-that-outruns-its-installed-copies-pages-once.md`
  reports 0 problems.

## 5. Handoff

In the PR body: the output of `fleet-pin-advance --dry-run` on opshost with the
shipped config. On 2026-11-17 after the owner's reinstall every pair was
equal, so it should print no would-be page; if it prints one, list the files.

The change takes effect when the eunomia pin advances onto the merge. The
launchd unit starts a fresh process each run, so no restart is needed.

## 6. Resources

- `bin/fleet-pin-advance`: `main`, the two `watch.notify` calls, the
  `FLEET_PINS` reader
- `bin/fleet-drift` and `config/deployed.conf`: the one-page-per-spell shape
  and the refuse-the-whole-file rule
- `docs/declared-behaviour/fleet-pin-advance.md`
- `tests/test_pin_paging.py`: how the existing pages are tested
- talos `reviewer-uid/README.md` section 13, and `dispatch-review.py`
  `wrapper_is_current` (the refusal this alert gets ahead of)
