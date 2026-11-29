---
id: 0136-a-bad-enrolment-line-pages
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "bin/fleet-record"
  - "docs/fleet-record.md"
  - "docs/deploy.md"
  - "tests/test_enrolment_bad_line.py"
  - "tests/test_fleet_record.py"
  - "plans/0136-a-bad-enrolment-line-pages.md"
depends_on: []
repairs: [0134-enrolment-is-one-list:scope]
---

# A line of config/repos.conf the parser cannot read pages, and fleet-record reads the pinned list

## 1. Goal

A mistyped line in `config/repos.conf` is reported to the owner instead of
silently dropping that repository from dispatch, and `fleet-record` reads the
repository list from the eunomia pin wherever it is run from.

## 2. Deliverables

### What is there now (plan 0134 as built, on `main` since #888)

- `conf_repos()` in `bin/fleet-watch` calls `fleet-repo`'s `read_conf` and
  discards its second return value, `_errs`. `read_conf` skips a line with an
  unknown flag (`unknown flag(s) [...] on operator/x`), a line that is not a
  `repo:` line, and a `repo:` with no name. So one typo in a reviewed merge
  removes that repository from dispatch, the rebase sweep, `fleet-record` and
  the pin set, and nothing pages: the file still has other `repo:` lines, so
  the "unreadable" page in `_cycle` does not fire. Both reviewers of plan
  0134's filing PR (#886) raised this as MEDIUM; it was built as filed.
- `bin/fleet-record` loads `fleet-watch` from its own `BIN` and so reads
  `config/repos.conf` from `BIN.parent`. `docs/fleet-record.md` describes it
  as run by hand (a backfill, and the owner steps before it runs), and it has
  no shipped launchd unit. Run from `~/dev/eunomia`, it takes the list from
  whatever branch that shared clone is on, which plan 0134's first boundary
  forbids. Also raised on #886.

**D1. Parse errors are returned, not dropped.** `conf_repos()` returns the
parse errors alongside the two lists (keep the existing callers' return shape
working; add the errors in a way `repos()` and `pins()` callers do not have to
change for).

**D2. The watcher pages on them.** In `_cycle`, when the parse errors are
non-empty: log one `WARN` per cycle listing each `file:line: message`, and
page once per distinct set of errors (`_notify_once` with a key derived from
the error text, cleared when the file parses cleanly), titled so the owner can
tell it from the existing "Watcher cannot scan" page. Every line that does
parse is still scanned: a typo in one line must not stop dispatch for the
rest of the fleet. The page names the repository on each bad line where the
line has one, and says it is not being scanned.

**D3. `fleet-record` reads the pinned list.** `fleet-record` takes the
repository list from `~/.local/share/pins/eunomia/config/repos.conf`, through
the same reader, regardless of the directory it was started from, and prints
the path it read in its first line of output. If that file is unreadable it
refuses to run and says so; it does not fall back to its own checkout.

**D4. Docs.** `docs/fleet-record.md` says where the list comes from and why.
`docs/deploy.md`'s plan 0134 section adds the parse-error page to what an
enrolment PR can trigger.

**D5. Tests** in `tests/test_enrolment_bad_line.py` and
`tests/test_fleet_record.py`:

1. a `repos.conf` with three valid lines and one `repo: operator/x dispach`:
   the three are scanned, `operator/x` is not, one warning lists the line, and
   exactly one page is sent across two cycles;
2. the bad line fixed: the page key is cleared, and a new, different typo
   pages again;
3. a file whose only `repo:` line is bad: the existing "Watcher cannot scan"
   page fires (nothing parses), and the new page names the line;
4. `fleet-record` started with its working directory and `BIN` pointing at a
   checkout whose `repos.conf` differs from the pin's: it reads the pin's list
   and prints that path;
5. the pin's `repos.conf` missing: `fleet-record` exits non-zero with a
   message, and does not read its own checkout's file.

## 3. Boundaries

- **A bad line must not stop the fleet.** *Why it matters:* the failure being
  fixed is silence, not a missing safety stop. Failing closed on any parse
  error would turn one typo in a reviewed merge into "no plan dispatches
  anywhere", a larger outage than the one prevented. Scan what parses; page
  about what does not.
- **Do not guess the flags of a bad line.** *Why it matters:* a line that
  does not parse might have meant `enforce` only, or might be a repository
  being removed. Treating it as `dispatch` would dispatch to a repository
  nobody approved for it. It is not scanned, and the page says so.
- **Do not change `read_conf`'s parsing rules or its writer.** *Why it
  matters:* `bin/fleet-repo` regenerates the whole file and carries
  unparseable lines through verbatim (`kept`), so an operator's typo is never
  turned into a deletion. This plan only stops the watcher discarding the
  errors that parser already reports.
- **Do not read `config/repos.conf` from `~/dev/eunomia` or the cwd in
  `fleet-record`.** *Why it matters:* the shared clone sits on whatever branch
  the last session left (ADR-0005), so a hand run would record against an
  unreviewed list. The pin is `main` as the broker vouched for it.
- **Do not change how the resident watcher checks pins.** *Why it matters:*
  0134 as built keeps the dispatch cycle on `FLEET_PINS` only and gives the
  full derived set to `--pins-only`, so the resident loop does not fetch every
  pin each cycle. That split is correct and is not this plan's subject.
- **`bin/fleet-watch` is also leased by plan 0106 (blocked) and by plan 0104
  (filed, held).** *Why it matters:* the dispatcher runs overlapping leases one
  after another. Keep the `fleet-watch` change to `conf_repos()` and the one
  block in `_cycle`, so a rebase over their changes stays small.

## 4. Definition of done

1. `python3 -m pytest -q` passes in full; quote the summary line, with D5's
   tests among the passes.
2. **Prove the alarm**, recording each red run in the PR body: discard the
   errors again in `conf_repos()` and watch D5.1 fail; make `fleet-record`
   read `BIN.parent`'s file and watch D5.4 fail; make the page key ignore the
   error text and watch D5.2 fail.
3. Run `bin/fleet-watch --dry-run` against a copy of `repos.conf` with one
   line mistyped, and quote the warning it prints.

## 5. Handoff

Say what the new page's title and body look like, so the owner recognises it
on a phone, and whether anything else in the fleet reads `repos.conf` through
a path other than `conf_repos()` and so still drops bad lines.

## 6. Resources

- `bin/fleet-watch` `conf_repos()` (~300), `repos()`, `pins()`, and the
  "Watcher cannot scan" block in `_cycle` (~3513); `_notify_once` and
  `_clear_notified`.
- `bin/fleet-repo` `read_conf` (~110): what it reports and why it keeps bad
  lines.
- `bin/fleet-record` `repos()` (~80); `docs/fleet-record.md`.
- The reviews on #886 (the two MEDIUM findings this repairs).
