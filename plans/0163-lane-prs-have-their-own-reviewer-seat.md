---
id: 0163-lane-prs-have-their-own-reviewer-seat
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "bin/fleet-meet"
  - "tests/test_repo_models.py"
  - "tests/test_reviewer_runner.py"
  - "tests/test_fleet_meet.py"
  - "tests/test_orchestrator_lane_review.py"
  - "tests/test_talos_contract_live.py"
  - "docs/per-repo-models.md"
  - "docs/test-lane.md"
  - "plans/0163-lane-prs-have-their-own-reviewer-seat.md"
depends_on: []
---

# Test-lane pull requests have their own reviewer seat, `lane_reviewer`

## 1. Goal

eunomia has a multi reviewer position, `lane_reviewer`, that the owner can
set per repo or by default from the lynceus grid. talos plan 0034 makes
`dispatch-review.py` review a test-lane pull request with the runners in
that seat. This plan supplies the position and its migration. It also makes
the orchestrator and `fleet-meet` expect the same reviewers, so a lane pull
request is reviewed by, and judged against, one seat.

**Which model reviews is decided in talos, not here.** The orchestrator
passes no position to `~/agent/dispatch-review.py`, which resolves its own
(`reviewer_position`, `resolve_reviewers`). So lane reviews leave Fable only
when both this plan and talos 0034 are live and the default rows are set.
Neither plan alone changes the model.

## 2. Deliverables

### What is there now (measured 2026-10-26)

- Plan 0139 (merged 2026-10-16) has the orchestrator review every lane pull
  request when it first opens (`review_opened_lanes`). Its account check is
  `expected_reviewers(repo, "code_reviewer")`, and `bin/fleet-meet:246`
  uses the same. talos resolves `code_reviewer` for a lane pull request,
  which defaults to `sub-fable` #1 and `sub-opus-5-5` #2. With two lanes per
  plan, that is two Fable reviews per plan. eunomia #1057, #1061 and #1071
  each got revbot and rev2bot reviews.
- The owner, 2026-10-26: "why are all these wip tests still spawning
  revbot reviews and charging up fable?" The owner's decision: a new
  `lane_reviewer` position, two ordinals, defaulting to models other than Fable,
  editable in lynceus.
- `repo_model` carries `CHECK (position IN (...))`. `bin/fleet-models`
  `_migrate` widens it by rebuilding the table, guarded by
  `"'style_reviewer'" in sql` (plan 0150). `bin/fleet-db-migrate` does not
  restate DDL.
- `fleet-models reviewers <repo> <pos> --json` with a position the pin
  doesn't know exits 2. argparse prints `invalid choice` on stderr. A known
  position with no reviewer is a `Stop`, exit 3.

**D1. The position.** Add `lane_reviewer` to `POSITIONS` and
`REVIEWER_POSITIONS` in `bin/fleet-models`. It is multi, so not in
`SINGLETON`. Every reviewer check applies to it unchanged: `validate_runner`
at a reviewer position, the full-version rule, and ADR-0026. The `reviewers`
subcommand's `position` choices gain it. **The seat holds at most two
ordinals:** `set` at ordinal 3 or higher is refused with a message naming the
cap. A third row would make `expected_reviewers` raise `Stop` and halt every
lane review, and ADR-0019 names exactly two reviewer accounts.

**D2. The migration lives in `_migrate`.** Change the guard so the rebuild
runs when the stored CHECK does not name `'lane_reviewer'`. The new table's
DDL comes from `_repo_model_ddl`, which now names both. A database already
at 0150's shape rebuilds once. A second run does nothing. The rebuild keeps
0150's shape: one `BEGIN IMMEDIATE` transaction, copy, compare counts, roll
back on any mismatch. Record the row counts on a copy of the live database.

**D3. The orchestrator and `fleet-meet` expect the lane seat by talos 0034's
rule.** `review_opened_lanes` and `fleet-meet`'s `expected_reviewers` call a
shared helper, with the same rule talos 0034 (talos#197) applies when it picks
the model. It uses `lane_reviewer` when
`fleet-models reviewers <repo> lane_reviewer --json` exits 0, whatever the
count. Otherwise it uses `code_reviewer`:
- exit 2 (an older pin);
- exit 3 (no reviewer).

Each fallback logs one line naming the repo and the exit code. Any other
failure stays a `Stop`. The accounts are unchanged: ordinal 1 posts as
revbot, ordinal 2 as rev2bot.

**A one-row seat is allowed, and it is visible.** talos then posts one
review, and the orchestrator expects that one account. `fleet-merge` still
requires both reviewer accounts for a `tests` PR (ADR-0019 §4), so on an
autonomous repository that lane waits for the owner instead of
auto-merging. `docs/per-repo-models.md` says so.

**D4. Docs.** `docs/per-repo-models.md` lists `lane_reviewer`, its two-row
cap, its fallback, and what a one-row seat does to auto-merge. In `docs/test-lane.md`, the paragraph on who reviews
a lane pull request names the seat, and says talos 0034 is the part that
picks the model.

**D5. Tests.**
- `lane_reviewer` validates and takes two ordinals. A local, unwired or
  unpinned runner is refused there, with the same message as at
  `code_reviewer`.
- `_migrate` widens a table at 0150's CHECK, keeps every row, and is a
  no-op the second time. A `set default lane_reviewer 1 ...` succeeds
  afterwards.
- The helper chooses `lane_reviewer` with one row and with two. It chooses
  `code_reviewer` on exit 2 and on exit 3, with one log line each. Any other
  failure is a `Stop`.
- `set ... lane_reviewer 3 ...` is refused.
- `tests/test_talos_contract_live.py` seeds default `lane_reviewer` rows, as
  plan 0150 D7 did for `style_reviewer`. talos's
  `reviewers {repo} lane_reviewer` contract call is then exercised, not
  tolerated as exit 3.
- `review_opened_lanes` and `fleet-meet` resolve the same accounts for a
  lane pull request.

## 3. Boundaries

- **Do not try to pick the model from eunomia.** *Why it matters:* talos
  `dispatch-review.py` resolves the reviewers itself. Passing a position
  through `FLEET_REVIEW_CMD` would add a second, author-writable route to
  the choice, beside `is_lane_pr`. Model choice for lane pull requests is
  talos 0034's.
- **The accounts stay the role table's.** *Why it matters:* `fleet-merge`
  merges a `tests` PR on both reviewer accounts' approvals (ADR-0019 §4). It
  checks accounts, not models, so changing the model behind an account
  changes nothing it relies on.
- **Fall back to `code_reviewer`; never expect nobody.** *Why it matters:*
  an empty expectation reads as "nothing to wait for", and on an autonomous
  repository that is a lane pull request merging unreviewed.
- **No default model in code.** *Why it matters:* ADR-0026 keeps runners in
  configuration, and plan 0150 left the style reviewer's default to the
  owner. §5 is the owner step.
- **Lease overlap, stated:** plan 0154 (on main, building) leases
  `bin/orchestrator`, `tests/test_reviewer_runner.py` and
  `docs/per-repo-models.md`. Open plan PRs 0155–0157 and 0160 lease
  `bin/orchestrator` too. The fleet runs overlapping leases one after
  another, and this plan touches only the reviewer constants, `_migrate`,
  and the lane-review account check.

## 4. Definition of done

1. D5's tests and the existing suite pass, including
   `tests/lane/test_fleet_meet_autonomous_reviewers.py`.
2. **Prove the alarm.** Break each of these, watch its test fail, restore
   it, and record each failure in the PR body:
   - keep `_migrate`'s old guard;
   - allow ordinal 3;
   - make `fleet-meet` keep `code_reviewer` while the orchestrator moves.
3. The migration's row counts are recorded from a copy of the live database.

## 5. Handoff

**Owner step after merge and pin advance.** The plan suggests different
models for the two arms (ADR-0019 §3), neither of them Fable:

    bin/fleet-models set default lane_reviewer 1 sub-opus-5-5
    bin/fleet-models set default lane_reviewer 2 sub-sonnet-5

Tell the owner that the model only changes once talos 0034 is deployed to
`~/agent` as well. Lynceus shows the columns once lynceus 0039 is built.

## 6. Resources

- Plan 0139 (lane review on open), plan 0150 (`style_reviewer`, `_migrate`'s
  current guard).
- `bin/fleet-models` `_migrate` (~292), `_repo_model_ddl`.
- `bin/orchestrator` `review_opened_lanes`, `expected_reviewers` (~2822).
- `bin/fleet-meet` `expected_reviewers` (~246).
- talos plan 0034 (talos#197), lynceus plan 0039 (lynceus#153), ADR-0019
  §3–§4, ADR-0026.
