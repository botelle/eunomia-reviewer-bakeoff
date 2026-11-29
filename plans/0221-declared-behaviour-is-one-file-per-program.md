---
id: 0221-declared-behaviour-is-one-file-per-program
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-bundle"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/**"
  - "docs/test-lane.md"
  - "tests/test_declared_behaviour.py"
  - "tests/test_fleet_bundle.py"
  - "plans/0221-declared-behaviour-is-one-file-per-program.md"
depends_on:
  - "path:tests/lane/declared_text.py"
---

# Declared behaviour is one file per program

## 1. Goal

eunomia's declared behaviour lives in `docs/declared-behaviour/`, one file per
program, so that two plans which declare different programs no longer share a
leased file, and every reader of the document still receives the same text.

### Why, measured 2026-11-12 against origin/main 8dc8920

- A lease locks a file. `docs/declared-behaviour.md` is one file of 2,760 lines
  holding 65 program entries and 4 record entries. A plan that changes any
  program's exit codes or writes must lease the whole file.
- fleet-watch has recorded an overlap hold as a `plan-blocked` event since
  2026-10-31. Of the 192 recorded by 2026-11-11, 138 name this file as the
  shared path. The next file has 14.
- Of the 79 plans filed in the 30 days to 2026-11-12, 23 lease it.
- The owner agreed to the split on 2026-11-06 (issue #1388, option 1). The
  contract service in that issue (option 3) is not this plan.

## 2. Deliverables

### D1. The layout

- `docs/declared-behaviour/README.md` holds the text that is above the first
  program entry today: the title, the introduction, and the `## Programs`
  heading. It names no program.
- `docs/declared-behaviour/<name>.md` holds one program's entry, where
  `<name>` is the last path component of the entry's heading: `### bin/fleet-watch`
  goes to `fleet-watch.md`, `### tools/ctr-bench.py` to `ctr-bench.py.md`,
  `### openapi` to `openapi.md`. The file starts with that `### ` heading line,
  unchanged.
- `docs/declared-behaviour/records.md` holds everything from the `## Records`
  heading to the end of today's file.
- `docs/declared-behaviour.md` is deleted in the same commit.
- Every entry's text is moved, not rewritten. Do the move with a script and
  give the script in the pull request body; do not commit it.

### D2. `bin/fleet-bundle` reads either layout

- One function returns a repository's declared-behaviour text. If
  `docs/declared-behaviour.md` is a file, it returns that file's text, as
  today. Otherwise, if `docs/declared-behaviour/` is a directory, it returns
  `README.md`, then every other file except `records.md` in byte order of file
  name, then `records.md`, joined so that each part ends with exactly one
  blank line before the next.
- The bundle's `declared_behaviour` field carries that text. The field's name
  and type do not change.
- When neither exists, the gap is the one written today: `target` is
  `docs/declared-behaviour.md` and `reason` is `no declared-behaviour document`.
- When both exist, the bundle carries no declared-behaviour text and reports a
  gap with the same `target` and the reason `two declared-behaviour documents`.
- In the directory layout, a missing `README.md` or `records.md`, or a file
  that is not `.md`, is the same kind of gap, with a reason that names the
  file.
- `bin/fleet-bundle`'s entry in the new layout says all of the above.

### D3. Tests

- `tests/test_declared_behaviour.py` reads the text through D2's function, not
  from a path. Its existing checks keep their meaning: names match
  fleet-bundle's live report, record fields match `SPEC.md`, event types match
  `SPEC.md` and `fleet-emit`, and the egress gate passes.
- New checks, each proven by a case that fails:
  - every program file holds exactly one `### ` heading, on its first line;
  - a program file's name is the last path component of its heading, plus `.md`;
  - two entries never share a name;
  - `README.md` holds no `### ` heading.
- `tests/test_fleet_bundle.py` covers: single file, directory, neither, both,
  and a directory missing `README.md`.
- `docs/test-lane.md` line 56 names the single file; it now names both layouts.

## 3. Boundaries

- **Do not change what any entry says,** because this plan moves text and the
  review can only check a move if nothing else changes. A wrong or stale entry
  you notice goes in the handoff.
- **Do not add an index of programs to `README.md`,** because a file every
  plan must edit to add a program is the shared file this plan removes. The
  directory listing is the index, and D3's test compares it with fleet-bundle's
  report.
- **Do not keep `docs/declared-behaviour.md` as a generated copy,** because a
  plan that changes one program would have to regenerate it, and so lease it.
- **Do not make the assembled text depend on anything but file names and file
  bytes,** because the test lane's bundle must be the same on every host. No
  timestamps, no git calls, no locale-dependent sort.
- **Do not edit `bin/fleet-lane`.** Its gate 5 matches the gap's `target`
  string, and D2 keeps that string, so the gate works unchanged. The file is
  leased by other plans.
- **Do not edit `tests/lane/**`,** because a src pull request that touches it
  is not the fleet's to merge (`bin/fleet-merge`, protected paths), and the
  test lane's independence rests on it (ADR-0006). The one lane test that read
  the single file is changed first, by its own pull request; this plan's
  `depends_on` edge is the helper that change adds.
- **Do not split any other repository's document.** speakhush, lynceus, talos,
  intakebot and hosttools each keep `docs/declared-behaviour.md`, and D2 reads it
  as before. A repository splits its own when its own holds justify it.
- **Do not change `bin/fleet-triage`'s prompt text or `bin/fleet-plan`'s
  spec-lease lint,** because both name another repository's spec by the path
  that repository's `governance.yaml` gives, and eunomia has no
  `governance.yaml`.
- **Do not edit ADR-0006.** It requires a hand-written declared-behaviour
  document and names no path, so this layout does not conflict with it.
- **Do not build issue #1388's contract service here,** because the owner
  parked it. Keys, versions and scoped leases are that design's decisions.

## 4. Definition of done

- `docs/declared-behaviour.md` does not exist. `docs/declared-behaviour/` holds
  `README.md`, `records.md`, and one file for each of the 65 program entries on
  main at the time of the move.
- For every entry, the bytes from its `### ` heading to the line before the
  next heading are the same before and after. The pull request body gives the
  command that proves it and its output.
- `bin/fleet-bundle` on this repository reports no gap for the document, and
  the names in its `declared_behaviour` text match its live report.
- `python3 -m pytest tests/test_declared_behaviour.py tests/test_fleet_bundle.py tests/lane -q`
  passes with `tests/lane/**` unchanged.
- Each new check in D3 is shown failing on a constructed bad layout.
- A bundle built in a scratch copy of a repository that still has the single
  file is byte-identical to one built by the fleet-bundle on main before this
  change.
- `git grep -n 'docs/declared-behaviour\.md' -- bin tests docs ':!docs/adr' ':!docs/plans-need-parsing'`
  shows only lines about another repository's document or the single-file
  layout D2 still reads. The pull request body lists them.

## 5. Handoff

Record:

- the order the assembled text takes, and that it is no longer the order of
  the old file;
- any entry found wrong or stale and left unchanged;
- the open plans whose leases were moved to the new files by the plan pull
  request that filed this plan, and any plan filed since that still names the
  single file;
- that the `## Records` entries are still one file, and how many holds named
  `records.md` if any are recorded by then.

## 6. Resources

- Leases: the paths above. `docs/declared-behaviour/**` overlaps every plan
  that leases a file in that directory, so fleet-watch's overlap hold (plan
  0171) keeps this plan and those plans out of each other's way while either
  is in flight.
- This plan also leases `docs/declared-behaviour.md`, so it waits for any open
  pull request of a plan that still leases the single file.
- No services, no simulator slots.
