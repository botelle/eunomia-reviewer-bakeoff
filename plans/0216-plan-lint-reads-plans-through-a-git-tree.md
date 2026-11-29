---
id: 0216-plan-lint-reads-plans-through-a-git-tree
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-deps"
  - "bin/fleetforge.py"
  - "tests/test_fleet_deps_plan_lint_tree.py"
  - "tests/test_fleet_deps.py"
  - "tests/test_forge_backends.py"
  - "docs/forge.md"
  - "plans/0216-plan-lint-reads-plans-through-a-git-tree.md"
depends_on: []
---

# `eunomia/plan-lint` reads `plans/` through a git tree, so it finishes on eunomia

## 1. Goal

`eunomia/plan-lint` posts `success` or `failure` on every plan PR in every
dispatch repository, eunomia included, within one fleet-deps pass. It reads
the plan directory through the git trees API and caches plan files by blob
sha.

## 2. Deliverables

### Why, measured 2026-11-07

- Plan 0177 (#1404, merged 2026-11-06) added `eunomia/plan-lint` to
  `bin/fleet-deps`. `_read_plan_dir` lists `plans/` at the PR head with
  `forge.list_contents(repo, "plans", ref=sha)`, then reads every entry with
  `get_contents`.
- On operator/eunomia that listing takes **110 s** (`GET
  /contents/plans?ref=6c1ae7b49`: 194 entries, 263 KB). Forgejo computes each
  entry's last commit. fleet-deps' request times out first, and the status
  is posted as `pending — plans/ listing unreadable (HTTP 0)`. It never
  clears.
- It hit #1401, #1289 and #1415, every eunomia PR that touched `plans/`.
  Minos refuses a merge unless the combined state is `success`
  (`merge_block_reason`), so the owner had to merge #1415 in the web UI.
  Forgejo allowed it because `plan-lint` is not a required context.
- The same answer, through `GET /git/trees/<plans tree sha>`, took **0.27 s**:
  194 entries, `truncated: false`. One raw file read took 0.33 s.

### D1. Two read verbs in `fleetforge`

Add `get_git_tree(repo, sha)` and `get_git_blob(repo, sha)` to both forge
classes, beside `get_contents`. Use Forgejo's `/git/trees/{sha}` and
`/git/blobs/{sha}`, or the backend's equivalent. Follow the existing verbs'
`(status, body)` contract: 404 is "not there", and any other failure is
unreadable. Record their shapes in `tests/test_forge_backends.py` and add
their rows to `docs/forge.md`. **Read verbs only.**

### D2. `_read_plan_dir` uses them

1. Read the head commit's root tree. Find the `plans` entry, then read that
   tree. A repository with no `plans/` entry is the existing "no plans"
   case (today's 404 branch).
2. For each `*.md` blob entry, take its text from a cache keyed by **blob
   sha**, or read it with `get_git_blob` and store it. The cache lives under
   `lib.fleet_dir()` (a new `plan-lint-blobs/` directory, one file per sha).
   It never touches the repository's checkout. A blob sha names its content,
   so a cached entry is never stale.
3. Read `governance.yaml` from the root tree the same way.
4. Write the files into the temporary directory exactly as today, so
   `plan_lib.lint()` and the rest of `decide_plan_lint` are unchanged.

Any read that fails leaves the status `pending` with a reason naming the
call and its HTTP status, as today. Unreadable is never `success`.

### D3. Bound the cache

Prune blob files not read for 30 days, at most once per pass. A missing
cache directory is created. An unreadable cache file is treated as a miss
and re-read from the forge.

### D4. Docs

- `docs/declared-behaviour.md` is NOT in this plan's lease *(amended by the
  owner, 2026-11-09)*. Its `plan-lint` row, which should say what the status
  reads (git trees and blobs by sha) and writes (the blob cache), is updated
  by the next plan that leases that file. Name the exact row text in the
  handoff so that plan can carry it.

## 3. Boundaries

- **Do not edit `docs/declared-behaviour.md`.** *Why:* every eunomia plan
  that changes behaviour leases it, so holding it here put this plan sixth in
  a one-at-a-time queue, while the flapping `plan-lint` status it fixes keeps
  Minos from merging anything. The owner chose a stale row for a few days
  over that wait (2026-11-09).

- **Lint what the PR head contains, nothing else.** *Why:* plan 0177's
  rule is that nothing is executed from the PR, and only `plans/*.md` and
  `governance.yaml` at the head sha reach `lint()`. Reading by tree and blob
  sha keeps exactly that set. Reading a working checkout, or `main` instead
  of the head, would lint the wrong text.
- **Do not change `plan_lib.lint()`, the context name, or when the status is
  posted.** *Why:* eunomia's own CI runs the same `lint()`. This plan
  changes how the files are fetched, nothing else.
- **Do not make `plan-lint` a required context, and do not touch mergebot's
  checks.** *Why:* requiring it is the owner's call through the broker. A
  status that could not finish should never have been required.
- **`bin/fleet-deps` and `bin/fleetforge.py` are on mergebot's enforcing
  list (ADR-0019 §4).** *Why it matters here:* the implementation PR is the
  owner's merge. Add only read verbs, so a reviewer can see at a glance that
  nothing mergebot decides on has changed.
- **Never cache by path or ref.** *Why:* a path's content changes between
  heads, and a stale plan would lint clean when the PR's version is broken.
  Only the blob sha is content-addressed.
- **Tests never touch the real fleet dir or the real forge.**

## 4. Definition of done

- `python3 -m pytest tests/test_fleet_deps_plan_lint_tree.py tests/test_fleet_deps.py tests/test_forge_backends.py -q`
  passes. The new file covers:
  - a fake forge whose `list_contents` would take longer than the timeout
    is never called;
  - a PR changing one plan in a 200-plan tree costs 3 tree reads and
    exactly 1 blob read when the other 199 blobs are cached, and 200 blob
    reads on a cold cache;
  - a changed blob sha for the same path is read again and linted, so no
    stale pass;
  - a failed tree or blob read → `pending`, naming the call;
  - no `plans/` → today's no-status behaviour;
  - `governance.yaml` absent and present;
  - the cache prune keeps a blob read today and removes one untouched for
    31 days.
- **Prove the alarm.** Key the cache by path in a scratch copy and show the
  stale-blob test failing.
- One live, read-only check, recorded in the PR body: one fleet-deps pass
  (or `decide_plan_lint` called directly against the live forge) on an open
  eunomia plan PR posts `success` or `failure`, with the wall time.

## 5. Handoff

- The live check's result and timing, cold cache and warm.
- Whether any other fleet-deps or fleetforge path calls `list_contents` on a
  large directory, named for a follow-up rather than changed here.

## 6. Resources

- `bin/fleet-deps`: `_read_plan_dir`, `decide_plan_lint`,
  `_changed_plan_files`, the plan-0177 block comment.
- `bin/fleetforge.py`: `get_contents`, `list_contents`, both backends.
- Plan 0177 and #1404; ADR-0019 §4.
- Lease overlap: `bin/fleetforge.py` with plan 0215 (the deadline plan).
  fleet-watch runs them one after the other, 0215 first. That is intended.
  Until this plan lands, eunomia plan PRs merge through the web UI.
