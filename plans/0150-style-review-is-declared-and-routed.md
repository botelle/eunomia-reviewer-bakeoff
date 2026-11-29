---
id: 0150-style-review-is-declared-and-routed
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-style"
  - "config/style-review.json"
  - "bin/fleet-plan"
  - "bin/fleet-models"
  - "bin/fleet-arena"
  - "bin/fleet-db-migrate"
  - "tests/test_fleet_style.py"
  - "tests/test_fleet_plan.py"
  - "tests/test_repo_models.py"
  - "tests/test_reviewer_runner.py"
  - "tests/test_provenance_class.py"
  - "tests/test_fleet_arena.py"
  - "tests/test_fleet_db_migrate.py"
  - "tests/test_talos_contract_live.py"
  - "docs/style-review.md"
  - "docs/per-repo-models.md"
  - "docs/feature-plans.md"
  - "plans/0150-style-review-is-declared-and-routed.md"
depends_on:
  - "path:docs/adr/0025-a-style-only-change-may-take-a-style-review-inside-declared-paths-with-screenshots.md"
---

# The style review is declared per repository and routed by one function

## 1. Goal

eunomia can say, for any repository, plan and set of changed files, whether a
pull request takes the style review (ADR-0025 §3) or the normal one. It can
also say whether the committed screenshots at a head are valid evidence
(ADR-0025 §6–§7). One module answers both questions, and lint, the
orchestrator and talos's dispatcher all call it.
`style_reviewer` exists as a reviewer position, and no repository is declared
yet, so nothing is routed differently when this merges.

## 2. Deliverables

### What is true on `main` today (2026-10-22)

- `bin/fleet-models`: `POSITIONS` has seven entries and `REVIEWER_POSITIONS` is
  `("plan_reviewer", "code_reviewer")`. `PROVENANCE_POSITIONS["us-hosted"]` is
  `POSITIONS`, while `us-open` and `cn-open` list no reviewer position. `SCHEMA`
  fixes the position set in a `CHECK` on `repo_model`, so a new position needs a
  table rebuild (ADR-0014's Consequences already say so for its own three
  positions, which are not built). The exit-3 hint in `cmd_reviewers` names a
  runner (`fleet-models set default {position} sub-fable`).
- `bin/fleet-arena` builds `arena_cell_assignment` with its own copy of that
  `CHECK`, and `assign` iterates `models.POSITIONS` (line ~343). Adding a
  position there without changing arena would make every new arena cell fail
  its insert.
- `bin/fleet-db-migrate` calls each owner's `_migrate(con)` when it has one
  (line ~52). Its docstring says "Only additive DDL runs … Nothing is dropped".
- `bin/fleet-plan lint` checks `REQUIRED_FM`, `status`, `zone`, sections, id,
  `depends_on` and `repairs`, and nothing about review routing. Its scalar
  reader keeps an inline `# comment` as part of the value.
- talos's `contracts/eunomia-calls.json` lists `fleet-models-reviewers` with
  `positions: [plan_reviewer, code_reviewer]`. `tests/test_talos_contract_live.py`
  fails a contract whose `accept` rule it does not implement.
- No file in `bin/`, `config/` or `docs/` mentions a style review.

### D1. `config/style-review.json`, shipped empty

```json
{"v": 1, "repos": {}}
```

An entry, keyed by `owner/repo`, holds:

- `paths`, a non-empty list of patterns for **text** files;
- `binary_paths`, an optional list of patterns where binary files (images,
  fonts, asset-catalog images) may change. Each one is a deliberate,
  separately reviewed declaration (ADR-0025 §2, §9);
- `evidence_dir`, a repo-relative directory, `docs/screenshots` when absent;
- `screenshot`, an object with:
  - `platform` (closed set: `ios-simulator` only);
  - `command` (a repo-relative path);
  - `runtime` (a literal identifier, for example
    `com.apple.CoreSimulator.SimRuntime.iOS-26-5`);
  - `device`;
  - `scale` (an integer from 1 to 3, the device's pixels per point);
  - `themes` and `appearances` (non-empty lists of names matching
    `[a-z0-9][a-z0-9-]*`);
  - `max_image_kb` (an integer from 50 to 1000, 300 when absent);
  - `timeout_minutes` (an integer from 1 to 60).

There is no `default` entry, and one is refused: a fleet-wide style path would
declare files in repositories nobody looked at.

### D2. `bin/fleet-style`, the one decision

A CLI and a module, loaded by path the way `bin/fleet-models` loads its
siblings. It is stdlib only.

- `fleet-style declared <repo> --json` prints
  `{"repo", "declared", "paths", "evidence_dir", "screenshot"}` and exits 0,
  with `declared: false` and nulls when the repository has no entry. It exits 2,
  naming the line and the rule, when the file is malformed.
- `fleet-style route <repo> --pr <n> --plan-file <file|none> --changes <file> --git-dir <dir> --base <sha> --head <sha> --override <full|none> --json`
  prints `{"position", "review", "reasons", "evidence_folder", "screenshot"}`.
  `--changes` is the forge's changed-file list as JSON: `filename`, `status`,
  and `previous_filename` for a rename. `position` is `style_reviewer` only
  when every ADR-0025 §3 condition holds:
  - **opt-in.** With a plan file, the plan text says `review: style` and its
    `repo:` is `<repo>`. With the literal `none`, the pull request has no plan
    and is routed by its diff alone. The evidence id is the plan id, or `pr<n>` when
    there is no plan.
  - `<repo>` is declared, and `--override` is `none`. The caller passes `full`
    for an owner-account `Review: full` line. Every option is always present,
    so the call has one argv shape for the contract.
  - Once the plan's own file is dropped, every change, rename old paths
    included, is one of:
    - a text file matching a `paths` pattern. A file that
      `git diff --numstat <base> <head>` reports as binary (`-`) must instead
      match a `binary_paths` pattern;
    - a file **added** under one folder `<evidence_dir>/<YYYY-MM-DD>-<id>/`.
  - That folder's name carries a real calendar date and this pull request's
    id.
  - Every added file in it is `README.md` at its root or
    `<theme>-<appearance>/<screen>-before.png` / `-after.png`, using declared
    names, with `<screen>` matching `[a-z0-9][a-z0-9-]*`.
  - `git ls-tree <base> <evidence_dir>/` shows no folder of that name, and no
    change under `<evidence_dir>` has any status other than `added`.
  - `fleet-models reviewers <repo> style_reviewer` resolves as many ordinals as
    `code_reviewer`.

  Otherwise `position` is `code_reviewer`, and `reasons` names each condition
  that failed, in a fixed order. The caller supplies the plan text, because
  talos reads it from the base branch, and this function must not decide where
  it comes from. Exit 0 means the routing was decided. Any failure to decide is
  a non-zero exit, and callers treat that as `code_reviewer`.
- `fleet-style verify <repo> --pr <n> --plan-id <id|none> --git-dir <dir> --base <sha> --head <sha> --json`
  checks the committed evidence at `<head>` and prints
  `{"ok", "folder", "code_head", "problems", "images", "total_bytes"}`.
  `ok` is true only when all of these hold:
  - `<head>`'s own commit changes only files inside the one new evidence
    folder, and nothing in that folder exists at `<head>^1`, so every file in
    it came from the evidence commit;
  - the folder's `README.md` evidence block (D8) names `<head>^1` as
    `code_head`, names `<base>`, and names the declared `runtime` and `device`;
  - its date equals the folder's date;
  - every declared theme × appearance holds `before` and `after` for the same
    non-empty set of screens;
  - every image decodes as PNG: signature, IHDR, every chunk's CRC, and IDAT
    inflating to the size IHDR implies;
  - no image carries a chunk outside `IHDR PLTE IDAT IEND tRNS sRGB gAMA cHRM`,
    which is how "metadata stripped" is checked;
  - no image exceeds `max_image_kb`;
  - every image's SHA-256 appears in the README block **and** in the
    producer's record, and the two lists are equal. The record is
    `<fleet dir>/style-evidence/<owner>/<repo>/<n>/<head>.json`, written by
    plan 0151's producer, outside every repository.

  Everything in the repository is read from git objects (`git show`,
  `git ls-tree`), never from a working tree. Exit 0 means it decided, whether
  `ok` is true or false.
- Matching is written for this file and is not `fnmatch`. A pattern is split on
  `/`. `**` is zero or more whole segments, while `*` and `?` work within one
  segment. There are no character classes, and matching is case-sensitive.
  Path normalisation happens before matching: a path that is absolute, holds a
  `..` or `.` segment, or has an empty segment does not match anything.
- Declaration checks run at every read. A pattern is refused when it is empty,
  absolute, holds `..`, starts with `**`, or is `*` alone. It is also refused
  when it matches any probe in a fixed list:
  - a `tests`, `Tests` or `*Tests` segment;
  - `*.strings`, `*.stringsdict` or `*.xcstrings`;
  - `plans/x.md`, `docs/x.md` or `.forgejo/workflows/x.yml`;
  - `.gitignore`, `project.yml` or `*.pbxproj`;
  - `screenshot.command` itself;
  - anything under `evidence_dir`.

  The same checks apply to `binary_paths`. A `paths` pattern whose literal
  suffix names a binary type (`.png`, `.jpg`, `.pdf`, `.ttf`, `.otf`, `.car`,
  or anything under `*.xcassets/` other than `Contents.json`) is refused, so a
  binary can only be declared under `binary_paths`. `evidence_dir` is refused
  when it is absolute, holds `..`, or lies under a pattern. A refused value makes the file malformed, not undeclared.

### D3. `style_reviewer` in `bin/fleet-models`

- Add it to `POSITIONS` and `REVIEWER_POSITIONS`. It is a list position, not
  singleton. `us-open` and `cn-open` stay without it.
- `SCHEMA`'s `CHECK` names it. A `_migrate(con)` rebuilds `repo_model` when the
  stored `CREATE TABLE` text lacks it. The rebuild runs in one `BEGIN IMMEDIATE`
  transaction: create the new table, copy every row, compare counts, drop the
  old table, and rename. It rolls back on any mismatch. `connect()` and
  `fleet-db-migrate` both reach it. The columns stay exactly as they are.
- `cmd_reviewers`'s exit-3 hint says `<runner>` instead of naming one
  (ADR-0024 §1).
- No row is written. `default` gets no `style_reviewer` row here.

### D4. `bin/fleet-arena` keeps its own position set

`assign` iterates an `ARENA_POSITIONS` tuple equal to today's seven, with a
comment saying why it is not `models.POSITIONS`: arena cells record bakeoff
assignments, and its table's `CHECK` was fixed when they were written.

### D5. `bin/fleet-db-migrate`'s docstring

It says what is now true: owners' `_migrate` may rebuild a table to widen a
`CHECK`, copying every row, and nothing else is dropped.

### D6. `fleet-plan lint` reads `review:`

- If present, the value must be exactly `full` or `style`.
- For `style`, lint refuses when any of these hold:
  - `repo:` is not declared;
  - `paths` lacks `<evidence_dir>/*-<id>/**`, the plan's evidence lease, which
    is the orchestrator's commit of the screenshots;
  - any other `paths` entry, besides `plans/<id>.md`, neither equals a declared
    pattern nor is a literal path that one matches.

  `tier` plays no part, because style is style whatever the tier
  (ADR-0025 §1).

  Each message names the entry or the field. The check calls `fleet-style`
  in-process and reads the `config/` beside the running `fleet-plan`, which is
  the pin's when the plan is in another repository.

### D7. The contract rule talos will use

`tests/test_talos_contract_live.py` gains:

- an accept rule `json-style-route`: an object whose `position` is
  `style_reviewer` or `code_reviewer`, whose `review` is `style` or `full`, and
  whose `reasons` is a list;
- an accept rule `json-evidence-verdict`: an object with a boolean `ok` and a
  list `problems`;
- placeholders `{plan_file}` (a temporary plan with `review: style`),
  `{changes_file}`, `{git_dir}` (a temporary repository the module builds),
  `{base}`, `{head}`, `{plan_id}` and `{pr}`.

A unit test applies each rule to a synthetic entry, because talos's contract
does not carry the entries until talos plan 0031.

The module also seeds a `style_reviewer` default row from `SEED_RUNNER` into
the head database, since `ci.yml` seeds only `code_reviewer` and
`plan_reviewer` (lines ~576–577). It seeds the baseline database too, but only
when the baseline's `fleet-models` knows the position. A baseline that predates
this plan refuses the row, and that refusal must not fail the baseline step.
Without this, talos 0031's `style_reviewer` case would exit 3 at head and at
baseline and pass with a warning, never tested. `ci.yml` is not leased here:
it is `deploy` kind under ADR-0014, and plans 0113 and 0148 lease it.

### D8. Docs

- `docs/style-review.md`, new, is what plan 0151 and talos plan 0031 build
  against:
  - the declaration format and the matching rules;
  - the routing table;
  - **the evidence folder.** The layout is
    `<evidence_dir>/<YYYY-MM-DD>-<plan-id>/<theme>-<appearance>/<screen>-before.png`
    and `-after.png`. The date is the day the images were taken. A dated
    folder on the default branch is never modified or deleted, and a re-shoot
    is a new folder.
  - **The folder's `README.md`.** A before | after table with one row per
    screen × theme × appearance, as relative image links, readable in the
    forge's file view. Then the image count and the folder's total size. Then
    one fenced `json` evidence block: `v`, `id` (plan id or `pr<n>`), `pr`,
    `taken` (ISO-8601 UTC),
    `base`, `code_head`, `platform`, `runtime`, `device`, `command`,
    `command_blob` (its blob at `base`), and each image's `path`, `bytes` and
    `sha256`.
  - **The producer's record**: the same `images` list, plus `repo`, `pr` and
    the evidence commit, in the JSON file named in D2.
  - **The PR-body grid.** The same table between
    `<!-- style-evidence:begin -->` and `<!-- style-evidence:end -->`. Its
    images are raw URLs pinned to the evidence commit,
    `<forge>/<owner>/<repo>/raw/commit/<evidence-sha>/<path>`, because the
    branch is deleted on merge.
- `docs/per-repo-models.md` gains the position.
- `docs/feature-plans.md` gains `review:` in the front-matter block, with one
  paragraph on what it does and does not do.

## 3. Boundaries

- **Do not declare any repository in `config/style-review.json`.** Declaring
  one is the owner's decision, made in its own reviewed pull request. It also
  cannot be useful before plan 0151 and talos 0031 exist, because without
  evidence every style review is refused (ADR-0025 §7).
- **Do not declare speakhush's `ios/SpeakHush/Theme/**` in a test fixture as if
  it were real,** because `AppTheme.swift` holds copy and the room-to-mode
  mapping today (ADR-0025 Consequences). Use an invented repository in tests.
- **Do not use `fnmatch` for style patterns,** because its `*` crosses `/`:
  `ios/Theme/*` would match `ios/Theme/Sub/Session.swift`, and a pattern meant
  for one directory would cover its whole subtree. D2 states the matcher.
- **Do not read the plan's `review:` from anything but the text the caller
  passes,** because only the caller knows which commit it read. talos must read
  the base, since the head is author-writable.
- **Allow only additions in the evidence folder, in one new folder,** because
  the folders are a visual history (owner, 2026-10-22). A style PR that could
  modify or delete an existing dated folder could rewrite the record of an
  earlier re-skin. It could also smuggle a non-image file past the path check,
  and only `.png` files and that one `README.md` are allowed.
- **Check PNGs with the standard library (`zlib`, `struct`), not a new
  dependency or `sips`,** because talos runs this from the eunomia pin on
  whichever host reviews, and the check must mean the same thing everywhere.
- **Never route a binary file by `paths`,** because a reviewer can read every
  character of a text diff but cannot see what an image or font carries
  (ADR-0025 §9). A binary is style only under an explicit `binary_paths`
  pattern.
- **`--override` only ever tightens.** Route must never read an override that
  could loosen the review. The full review is the only thing an override can
  ask for.
- **Never make a decision failure route `style_reviewer`.** The full review is
  the safe answer to every doubt (ADR-0025 §3), so a non-zero exit, a malformed
  declaration or a `fleet-models` error all mean `code_reviewer`.
- **Do not add columns, timestamps or an index during the `repo_model`
  rebuild,** because the rebuild's only job is the `CHECK`. A second change in
  the same transaction makes a failed migration harder to read.
- **Do not write a `style_reviewer` row, default or per repo,** because which
  runner reviews is owner configuration (ADR-0013 §3, ADR-0024 §2). This plan
  names no runner and no model.
- **Do not add `style_reviewer` to fleet-arena's `CHECK`,** since that would be
  a second live table rebuild for a table that records past bakeoffs. D4 keeps
  arena on its own set.
- **Do not touch `bin/orchestrator` or `~/agent/dispatch-review.py`.** Those are
  plan 0151 and talos plan 0031, and keeping them out keeps this lease
  disjoint from open plan 0147 and plan PR 0144.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_style.py tests/test_fleet_plan.py tests/test_repo_models.py tests/test_reviewer_runner.py tests/test_provenance_class.py tests/test_fleet_arena.py tests/test_fleet_db_migrate.py tests/test_talos_contract_live.py`
   passes with `pytest-randomly`.
2. `tests/test_fleet_style.py` proves the following, each shown failing when
   the rule it guards is removed:
   - a path outside the patterns routes `code_reviewer`, naming the path;
   - a rename's old path outside routes `code_reviewer`;
   - `Theme/x.swift` does not match `theme/**`;
   - `a/*/c` does not match `a/b/x/c`;
   - fewer `style_reviewer` ordinals than `code_reviewer` routes
     `code_reviewer`;
   - a plan text without `review: style` routes `code_reviewer`;
   - a plan-less change inside the patterns routes `style_reviewer` with id
     `pr<n>`, and the same change with `--override full` routes
     `code_reviewer`;
   - a binary file under a `paths` pattern routes `code_reviewer`, and under a
     `binary_paths` pattern it is allowed;
   - a malformed declaration exits 2 from `declared` and routes `code_reviewer`
     from `route`;
   - each forbidden probe in D2 refuses a pattern that would match it;
   - each of the following routes `code_reviewer`:
     - an evidence file modified rather than added;
     - a second evidence folder;
     - an evidence folder that already exists at base;
     - a `.jpg` or a `notes.txt` in the folder;
     - a folder named for another plan;
     - `2026-02-30` as the date;
   - `verify` is not `ok` for each of the following:
     - a head commit that also changes a style file;
     - a README naming the wrong `code_head`;
     - a missing `-after.png`;
     - a PNG with one flipped byte;
     - a PNG with a `tEXt` chunk;
     - an image over the cap;
     - a PNG whose hash is missing from the producer's record;
     - a folder file already present at `<head>^1`.
3. A copy of a `repo_model` table in today's shape, with rows, migrates. Every
   row survives, `set <repo> style_reviewer <runner>` then succeeds, and a second
   migrate is a no-op. Run it against a copy of the live `fleet.db` too, never
   the live file, and record the row counts.
4. Lint refuses each of these:
   - `review: styel`;
   - a style plan in an undeclared repository;
   - a lease entry outside the patterns;
   - a style plan without its evidence lease.

   It accepts a declared style plan whose lease is inside, at any tier.

5. A full `pytest` run shows no new failures.
6. `git grep -n -i "fable\|opus\|sonnet" bin/fleet-style config/style-review.json docs/style-review.md`
   prints nothing.

## 5. Handoff

- Record why matching is not `fnmatch`, and which probes the declaration check
  refuses, so a later widening is a decision and not a slip.
- Record the migration's measured row counts on the copy of the live database.
- **Owner step after merge.** The owner chose the default on 2026-10-22: the
  `sub-opus-5-5` runner, at both ordinals the equal-ordinal rule needs today,
  because `code_reviewer` has two:

      bin/fleet-models set default style_reviewer 1 sub-opus-5-5
      bin/fleet-models set default style_reviewer 2 sub-opus-5-5

  Check the result with `bin/fleet-models reviewers <repo> style_reviewer --json`.
  It changes nothing until a repository is declared. The runner lives in this
  owner step, not in code.

## 6. Resources

- ADR-0025, ADR-0014 §1 and §6, ADR-0013 §3–§5, ADR-0024, ADR-0011 §2.
- Lease: the `paths` above. `bin/fleet-models` and `docs/per-repo-models.md`
  are leased by no open plan. `tests/test_talos_contract_live.py` was last
  leased by plan 0146, which is done.
