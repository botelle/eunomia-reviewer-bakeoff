---
id: 0151-a-style-pr-carries-its-screenshots
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-style-evidence"
  - "bin/orchestrator"
  - "tests/test_fleet_style_evidence.py"
  - "tests/test_orchestrator_style_review.py"
  - "docs/style-evidence.md"
  - "plans/0151-a-style-pr-carries-its-screenshots.md"
depends_on:
  - "path:bin/fleet-style"
---

# A style pull request carries its screenshots, committed by the orchestrator

## 1. Goal

Before every review round of a pull request that `fleet-style route` sends to
`style_reviewer`, the orchestrator photographs the base and the head with the
repository's declared command. It commits the images to the pull request
branch in a dated folder, in their own commit after the code, and writes the
before/after grid into the pull request body with raw URLs pinned to that
commit (ADR-0025 §6). The owner reads the grid, the reviewer reads the files,
and the folder stays in the repository as a visual history.

## 2. Deliverables

### What is true on `main` today (2026-10-22)

- `bin/orchestrator`:
  - `review_position(plan_text)` returns `plan_reviewer` or `code_reviewer`
    from the plan's lease.
  - `expected_reviewers(repo, position)` maps `fleet-models reviewers` order to
    the reviewer accounts.
  - The review loop calls `dispatch_review(repo, pr, sha, plan_path, log)` once
    per round (line ~3169) and once from the steward (line ~4045).
    `dispatch_review` runs `~/agent/dispatch-review.py <repo> <pr> --post
    --no-followups` and passes no lane information.
- The orchestrator holds a worktree whose commit identity `set_commit_identity`
  sets (line ~226). It reaches the forge over ssh with the agent socket it
  allowlists (`_ENV_ALLOW`). It pushes nothing itself today. The implementer
  session pushes.
- `stamp_marker` appends to a pull request's body and verifies by reading it
  back. It never replaces the implementer's text. The post-approval freeze
  (plan 0032) forbids pushing into an approved pull request.
- `bin/fleet-sim boot <udid>` refuses without an active `sim` lease for this
  host held by `EUNOMIA_SESSION`, and refuses a fourth booted simulator.
  `FLEET_SIMCTL` is its test seam.
- `fleet-watch`, and so every orchestrator, runs on opshost. That is the host where
  iOS builds and simulators belong.
- `bin/fleet-style` (plan 0150) answers `declared`, `route` and `verify`.
  `docs/style-review.md` defines the folder layout, its `README.md` and the
  PR-body grid.

### D1. `bin/fleet-style-evidence produce`

`fleet-style-evidence produce <repo> <pr> [--plan <path>] --worktree <dir> --base <sha> --head <sha>`
does the following. Without `--plan`, the pull request has no plan and the
evidence id is `pr<pr>`. That is how a session produces evidence by hand for a
hand-made pull request, which ADR-0025 §3 routes by the same rule.

1. Reads the declaration with `fleet-style declared`. It refuses an undeclared
   repository and any `platform` other than `ios-simulator`. It also refuses
   unless `<head>` is the worktree's checked-out commit and the pull request's
   current head.
2. Creates a detached worktree at base, outside the run's worktree. It reads
   `screenshot.command` from the **base** commit's blob into a temporary
   executable outside both trees, and records that blob's SHA.
3. Takes a `sim` lease, creates a simulator with the declared `device` and the
   declared `runtime` passed literally, boots it through `fleet-sim`, and checks
   in `simctl list devices -j` that the booted device reports that runtime. In a
   `finally`, it shuts the simulator down, deletes it, and releases the lease.
4. Runs `<command> --out <dir> --udid <udid> --themes <a,b> --appearances <x,y>`
   once in the base tree and once in the head tree, each bounded by
   `timeout_minutes`. The command must exit 0 and write
   `<dir>/<theme>/<appearance>/<screen>.png`. Nothing else counts.
5. Processes each image:
   - resizes it to point resolution (pixel size ÷ the declared `scale`) with
     `sips -Z`;
   - re-encodes it so no chunk outside `fleet-style verify`'s allowlist
     remains;
   - refuses it if it is still over `max_image_kb`, rather than recompressing
     until it fits.

   Video and GIF are never produced.
6. Writes the folder `<evidence_dir>/<YYYY-MM-DD>-<id>/`, dated today in
   UTC, with `<theme>-<appearance>/<screen>-before.png` and `-after.png`, and its
   `README.md` (table, count, total size, and the evidence block with every
   image's SHA-256). If this pull request
   already carries an evidence folder from an earlier round, that folder is
   removed in the same commit. It has never reached the default branch, so the
   pull request's net change stays one new folder. A folder that exists at base
   is never touched.
7. Commits only that folder as one commit, whose parent is `<head>`, with the
   worktree's identity and the subject `screenshots: <id> at <head-short>`. It
   writes the producer's record,
   `<fleet dir>/style-evidence/<owner>/<repo>/<pr>/<evidence-sha>.json` (mode
   0600), in the shape `docs/style-review.md` gives. It runs
   `fleet-style verify --head <evidence-sha>` and refuses unless `ok` is true.
   It then pushes the branch.
8. Writes the grid between `<!-- style-evidence:begin -->` and
   `<!-- style-evidence:end -->` in the body. The image links are
   `<forge>/<owner>/<repo>/raw/commit/<evidence-sha>/<path>`, with the forge
   base read from `FLEET_FORGEJO_URL`, and the section ends with the folder's
   total size. It replaces only that section, or appends it when it is absent,
   and verifies by reading back.

Exit 0 only when step 8 verified. Any other outcome exits non-zero and names
the step.

### D2. The orchestrator produces evidence before each round

For each review round, the orchestrator reads the pull request's changed files
from the forge and calls `fleet-style route` with the plan text it dispatched
from. When the answer is `style_reviewer`:

- if `fleet-style verify` is `ok` at the current head, it moves on;
- otherwise, when the pull request has no approval, it runs D1 and waits for CI
  on the new head as it does for any push;
- a non-zero exit from D1 is a `Stop` that pages and names the step;
- `expected_reviewers` is asked for the routed position.

When the answer is `code_reviewer`, nothing changes from today. The
`dispatch_review` argv is unchanged.

The route is asked before production on the code head. Plan 0150's route
counts only additions under one new evidence folder as allowed, so the
evidence commit does not change the answer.

### D3. Tests

- `tests/test_fleet_style_evidence.py` uses a stub `FLEET_SIMCTL`, a stub
  command, a stub `sips` and a temporary git remote. It covers:
  - the runtime is passed literally;
  - an empty `runtime` refuses before `simctl` runs;
  - the head's copy of the command is never executed, even when the head
    changed it;
  - a missing screen on one side refuses;
  - an image left over the cap refuses;
  - the simulator is deleted and the lease released on every exit path,
    failures included;
  - the evidence commit's parent is the code head and it changes only the
    folder;
  - a second round replaces the earlier round's folder in the pull request,
    and a folder that exists at base is never modified;
  - the body section is replaced and the implementer's text kept;
  - every raw URL is pinned to the evidence commit's SHA;
  - the producer's record lists exactly the committed images' hashes, and a
    run without `--plan` names the folder `<date>-pr<n>`.
- `tests/test_orchestrator_style_review.py` covers:
  - a `style_reviewer` route with no valid evidence produces it before
    `dispatch_review`;
  - valid evidence at head is not reproduced;
  - a produce failure stops the run without dispatching;
  - an approved pull request is never pushed to;
  - a `code_reviewer` route never calls the producer.

### D4. `docs/style-evidence.md`

What runs where, the command's argv contract, the simulator lifecycle, the size
rules, the hash record, and what each failure means. It also covers how a
session runs `produce` by hand on opshost for a hand-made pull request.

## 3. Boundaries

- **The orchestrator makes and commits the screenshots, never the implementer
  session,** because evidence the author produced is a claim. Plan 0004's rule
  is that guarantees live in code and only judgment lives in the session.
- **Run the base commit's command for both sides,** because the head is
  author-written. A pull request that could change the program photographing
  it could photograph anything. Plan 0150 also refuses the command's path as a
  style pattern. This is the second check, not a replacement for it.
- **The screenshots get their own commit, after the code,** so the code diff
  reviews without them (owner, 2026-10-22), and so `verify` can bind the images
  to their parent commit.
- **Name the runtime literally and quote every expansion,** because
  `simctl create` given no runtime, or an empty unquoted one, exits 0 on the
  newest installed OS. On opshost that is a beta no user runs
  (`build-an-ios-app`, measured). The README records the runtime the device
  reported, not the one requested.
- **Never use a simulator this run did not create,** because two sessions on
  one device photograph each other's builds. Boot only through `fleet-sim`,
  whose cap protects the build host's memory.
- **Write the hash record only from `produce`, outside every repository,**
  because it is the anchor ADR-0025 §9 relies on: an image an author slipped
  into the folder has no entry in it. A record kept in the product repository
  or the pull request would be author-writable, like the README.
- **Never modify or delete a dated folder that exists at base,** because the
  folders are the visual history. Only this pull request's own earlier folder
  may be replaced. It has never reached the default branch.
- **Never push into an approved pull request,** because the freeze (plan 0032)
  and `forgejo-safe-push.sh` rest on the same rule: a push either races the
  merge or dismisses the approval.
- **Pin every image URL to the evidence commit, never to the branch,** because
  the branch is deleted on merge and a branch URL would break in the record.
- **Replace only the marked section of the body,** because the body is the
  implementer's report. `stamp_marker` appends for the same reason.
- **Do not dispatch a review after a failed produce.** It would be refused for
  missing evidence (ADR-0025 §7), and the fix round would hand the implementer
  a failure it cannot fix. Stop and page.
- **Do not add an argument to the `dispatch-review.py` call,** because talos
  plan 0031 decides the routing itself from the pull request, through the same
  `fleet-style route`. A new argument would be a new cross-repo call surface,
  and two places would make the decision.
- **Do not add an environment override for the time bound,** since
  `config/impl-bounds.conf` set the precedent: a bound an unattended process can
  raise for itself is not a bound.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_style_evidence.py tests/test_orchestrator_style_review.py`
   passes with `pytest-randomly`. Show the "head's command never runs" test
   failing when the producer reads the command from head.
2. On opshost, `produce` against a scratch repository with a local bare remote and
   a stub command that writes PNGs does all of the following:
   - creates a simulator on the declared runtime, reports that runtime, and
     deletes it;
   - commits a folder that `fleet-style verify` passes.

   Record `xcrun simctl list devices` before and after, and the folder's total
   size.
3. A full `pytest` run shows no new failures.
4. `git grep -n -i "fable\|opus\|sonnet" bin/fleet-style-evidence docs/style-evidence.md`
   prints nothing.

## 5. Handoff

- The measured simulator lifecycle and folder size (DoD 2).
- How long a base-plus-head run took on the scratch repository, so the owner
  can choose `timeout_minutes` and `max_image_kb` for a real declaration.
- That no repository is declared yet, so this code is idle until the owner
  declares one.

## 6. Resources

- ADR-0025 §6–§7, `docs/style-review.md` (plan 0150), `build-an-ios-app`
  (runtime and simulator rules).
- Lease: the `paths` above. `bin/orchestrator` overlaps plan 0147 (open
  implementation PR #976) and plan PR 0144 (#950). Every orchestrator change is
  leased this way, and the fleet runs them one after another. The evidence
  folder in the product repository is leased by that repository's style plan,
  under its `<evidence_dir>/*-<id>/**` entry (plan 0150 D6).
- A `sim` lease on opshost per run.
