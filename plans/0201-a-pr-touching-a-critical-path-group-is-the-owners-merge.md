---
id: 0201-a-pr-touching-a-critical-path-group-is-the-owners-merge
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-merge"
  - "bin/fleet-attest"
  - "tests/test_fleet_merge_critical_paths.py"
  - "tests/test_fleet_merge.py"
  - "tests/test_fleet_attest.py"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "plans/0201-a-pr-touching-a-critical-path-group-is-the-owners-merge.md"
depends_on:
  - "path:config/model-catalog.pin.json"
  - "path:operator/eunomia:docs/adr/0031-a-model-policy-may-scope-a-repository-group-to-paths.md"
  - "0180-an-external-is-an-owner-attestation"
  - "path:docs/declared-behaviour/README.md"
---

# A pull request touching a critical path group is the owner's merge, even on an autonomous repository

*(Amended by the owner, 2026-11-12.)* This plan's declared-behaviour lease is
now `docs/declared-behaviour/fleet-merge.md`, not
`docs/declared-behaviour.md`. Plan 0221 splits that document into one file per
program, so that plans which declare different programs stop sharing a leased
file. Where this plan says `docs/declared-behaviour.md`, read: its `bin/fleet-merge` entry,
in `docs/declared-behaviour/`. The new `depends_on` edge,
`path:docs/declared-behaviour/README.md`, is met once plan 0221 has landed.
It is a real dependency: this plan writes into the layout 0221 creates.

Statements below that this plan waits for another plan on
`docs/declared-behaviour.md` no longer hold.

*(Amended by the owner, 2026-11-17, answering the implementer's question on
#1561.)* D3 grows `bin/fleet-merge`'s `ENFORCING` from 13 entries to 17, and two
assertions outside the original lease pin the old set:
`tests/test_fleet_merge.py::test_enforcing_names_the_plan_list` checks
`len(ENFORCING) == 13`, and
`tests/test_fleet_attest.py::test_enforcing_equals_fleet_merge_enforcing`
checks that `bin/fleet-attest`'s own copy equals `bin/fleet-merge`'s. The lease
now includes `bin/fleet-attest`, `tests/test_fleet_merge.py` and
`tests/test_fleet_attest.py`, and D3 covers both copies. Plan 0180, which held
`tests/test_fleet_merge.py`, is done, so the Boundaries bullet naming it as 0180's
lease no longer holds.

## 1. Goal

On an autonomous repository, `bin/fleet-merge` (mergebot) does not merge a `src`
or `tests` pull request whose diff touches the paths of a `critical: true`
repository group in `config/model-policy.json`. The PR is left for a human, as
on a critical repository (ADR-0031 §6).

## 2. Deliverables

### Why, verified 2026-11-03 against origin/main 8c9a33e

- `decide_src()` (`bin/fleet-merge:476`) runs ten checks, and `decide_tests()`
  a shorter list. Neither reads the model policy. Autonomy is decided per
  repository only (`autonomy()`, `:218`). So nothing narrows autonomy by path
  today.
- Plan 0198 adds `critical: true` to repository groups and
  `fleet-models.critical_globs(repo)`, matched with `bin/fleet-style`'s
  `match()`. This plan is the consumer ADR-0031 §6 names. `path:config/model-catalog.pin.json`
  holds it until 0198 is on `main`.
- `fleetforge.list_pull_files` returns the whole listing or `(0, None)`, never a
  truncated one (`bin/fleetforge.py:768`). That makes a "touches nothing
  critical" answer safe to rely on.

### D1. The check

A new check, **`4b critical paths`**, placed after check 4 (protected paths)
and before check 5, in `decide_src`. The same check runs in `decide_tests` as
**`t3b critical paths`**, after `t3 files`:

- load `bin/fleet-models` as a sibling module, the way `fleet-merge` already
  loads `fleetlib` and `fleetforge` (`_load`), and call
  `critical_globs(repo)`;
- for each changed file, take both `filename` and `previous_filename` (the
  existing `_names()`). If any name matches any critical glob, `Refuse("4b
  critical paths", "<file> is in critical group <group>")` (the tests form uses
  `t3b`). `critical_globs` returns `(group, glob)` pairs, so the message
  names both;
- a `PolicyRefused` (policy or catalog unreadable, hash mismatch) is
  `Undecidable`. It pages once per episode and never merges. A policy that
  cannot be read cannot be known to leave a path non-critical.

The check reads the policy from this checkout's `config/` (the eunomia pin),
like every other `fleet-models` reader. It does not read a policy from the PR's
repository or the PR's head.

### D2. Counted everywhere the list is named

- `bin/fleet-merge`'s module docstring and `decide_src` docstring say "ten
  checks". Update them to name eleven, with `4b`.
- `docs/fleet-merge.md`: the numbered list gains 4b, the `tests` list gains
  t3b, and "What it never touches" gains "a PR touching a critical path group
  (ADR-0031 §6)". Add a short section saying that `critical` on a group never
  makes a critical repository autonomous. The repository's own autonomy is
  still check 1.
- `docs/declared-behaviour.md` `bin/fleet-merge` **Purpose**: a pull request
  touching a critical path group is left alone and logged with check `4b`/`t3b`,
  and a pull request changing the policy, the catalog, its pin or
  `bin/fleet-models` is left alone at check 4. An unreadable policy is an
  undecidable read (pages).

### D3. ENFORCING gains the policy's files (ADR-0031 §7)

ADR-0031 §7 (amended at ddf3f47) puts `config/model-policy.json`,
`config/model-catalog.json` and `config/model-catalog.pin.json` on the merger's
list of enforcing files (ADR-0019 §4), so mergebot never merges a change to them.
Add those three to `ENFORCING`, plus `bin/fleet-models`, which reads them for
check 4b, because a change to the reader can loosen the gate as surely as a
change to the file. A PR touching any of the four refuses at check 4 and in the
`tests` list it already fails `t3`. `docs/fleet-merge.md`'s check-4 list names
all four.

Add the same four to `bin/fleet-attest`'s `ENFORCING` by hand. That copy is
the detective control for mergebot's preventive one, and is deliberately not
imported from `bin/fleet-merge`, so keep it a separate literal. In
`tests/test_fleet_merge.py`, change `test_enforcing_names_the_plan_list` to
expect 17 entries. Change nothing else in either file.

This is live protection, not bookkeeping. `fleet-config get autonomy --repo
operator/eunomia` reads `autonomous` (layer repo, set 2026-10-17), so without
this change mergebot would merge a planned eunomia PR that weakens the policy, the
catalog, its pin, or the code that reads them.

## 3. Boundaries

- **Do not reason that the enforcing-file change is moot on eunomia.** eunomia
  is autonomous today (since 2026-10-17), because the owner made it so, and the
  policy files are what ADR-0031 §7 protects. Test it on an autonomous
  repository.
- **Never merge on doubt.** An unreadable policy, a refused catalog or an
  unreadable file list is `Undecidable`, never "no critical paths", because a
  merge gate that fails open on a read error gates nothing on the day it matters.
- **Do not let a group make a repository autonomous, or less critical.** Check
  1 is unchanged and runs first. A critical repository is still not touched at
  all, not even to log (ADR-0031 §6 last sentence; `docs/fleet-merge.md`).
- **Match with 0198's matcher, not `fnmatch` or `startswith`,** because
  `fnmatch`'s `*` crosses `/`. A second matcher would disagree with the one that wrote the
  tiers file and the restricted view, and a disagreement here is a merge.
- **Check both names of a rename,** because moving a file out of `core/`
  touches `core/`. `_names()` already returns both, so use it.
- **Do not add a model call, a comment, a label or an auto-merge.** fleet-merge
  is a program (ADR-0019 §4). The refusal is a log line, like every other
  check. The owner sees the PR unmerged, and the log says why.
- **Do not edit `bin/fleet-models`.** It is 0198's lease, and `critical_globs`
  is the whole interface this plan needs.
- **Keep the new tests in their own file.** In `tests/test_fleet_merge.py` and
  `tests/test_fleet_attest.py`, touch only the two assertions D3 names. Do not
  make `bin/fleet-attest` import `ENFORCING` from `bin/fleet-merge`, or weaken
  the equality test: two independent copies that must agree is the control.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_fleet_merge_critical_paths.py`, with a tmp checkout whose policy
  has a `critical: true` group `{"repos": ["operator/a"], "paths": ["core/**"]}`
  and a stub forge on which every other check passes:
  - a `src` PR changing `core/x/Y.java` is not merged, and the log line names
    `4b critical paths` and the file;
  - a PR renaming `core/x/Y.java` to `api/Y.java` is not merged;
  - a PR changing only `api/x.py` is merged;
  - a `tests` PR under `tests/lane/**`, with a critical group covering
    `tests/lane/**`, is refused at `t3b`;
  - an unreadable policy (bad JSON, or a catalog hash mismatch) pages and
    merges nothing;
  - a critical repository is still not touched (no log line);
  - a whole-repository `critical` group on an autonomous repository refuses
    every `src` PR there at 4b, and the repository's own autonomy is still
    read first (check 1);
  - `ENFORCING` contains the four policy files, in `bin/fleet-merge` and in
    `bin/fleet-attest`, and `test_enforcing_equals_fleet_merge_enforcing`
    passes unchanged;
  - on an autonomous repository, a `src` PR whose only change is
    `config/model-policy.json`, with every other check stubbed to pass, is not
    merged. The log line names `4 protected paths` and the file. The same holds
    for `config/model-catalog.json`, `config/model-catalog.pin.json` and
    `bin/fleet-models`;
- **Prove the alarm:** remove the 4b call in a scratch copy, show the first test
  merges, and restore it. Record the result in `docs/fleet-merge.md`.
- D2's documents updated.

## 5. Handoff

Record why an unreadable policy is undecidable rather than permissive, and why
the policy files joined `ENFORCING`. Name the follow-up: lynceus showing a PR
held at 4b as the owner's merge.

## 6. Resources

- ADR-0031 §6 and §7 and ADR-0019 §4, as amended on
  `adr-0031-path-scoped-model-policy` at ddf3f47 (§6 is now a bullet in
  ADR-0019 §4). Also ADR-0019 §1–§3, `docs/fleet-merge.md`, plan 0108.
- `bin/fleet-merge` `decide_src`, `decide_tests`, `_names`, `_handle`,
  `ENFORCING`. Plan 0198's `critical_globs`.
- No cross-repository call.
- Lease ordering: depends on 0198 through
  `path:config/model-catalog.pin.json`, which 0198 creates. That edge also
  orders it behind every open plan 0198 waits on for `docs/declared-behaviour.md`.
  Plan 0180 shares `bin/fleet-merge`, `docs/fleet-merge.md` and
  `docs/declared-behaviour.md`, and is named directly. Among this set, 0201 goes
  first after 0198. 0200 waits for it on `docs/declared-behaviour.md` through
  `path:tests/test_fleet_merge_critical_paths.py`.
