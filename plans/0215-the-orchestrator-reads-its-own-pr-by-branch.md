---
id: 0215-the-orchestrator-reads-its-own-pr-by-branch
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "bin/fleetforge.py"
  - "tests/test_orchestrator_pr_by_branch.py"
  - "tests/test_orchestrator.py"
  - "tests/test_orchestrator_session.py"
  - "tests/test_orchestrator_review.py"
  - "tests/test_orchestrator_lane_status.py"
  - "tests/test_orchestrator_lease_settle.py"
  - "tests/test_orchestrator_question.py"
  - "tests/test_orchestrator_plan_hints.py"
  - "tests/test_orchestrator_freeze.py"
  - "tests/test_forge_backends.py"
  - "tests/test_fleetforge.py"
  - "tests/fakes/forge.py"
  - "docs/forge.md"
  - "plans/0215-the-orchestrator-reads-its-own-pr-by-branch.md"
depends_on: []
---

# The orchestrator reads its own pull request by branch, not by listing every PR

## 1. Goal

No orchestrator code path reads the repository's full pull-request list. A
run finds the PR on its own lease branch with one forge call, so eunomia
crossing 1,000 pull requests (about 2026-11-19) does not stop every run.

## 2. Deliverables

### Why, verified 2026-11-07 against the installed pin

- `read_pulls` (`bin/orchestrator`, ~3462) reads
  `paged(forge.list_pulls, repo, state="all", cap=20)` at 50 per page, so it
  reads at most 1,000 PRs. It succeeds only when the listing runs to the end
  (`EXHAUSTED`). A capped read counts as unreadable, is retried, and then the
  run stops.
- eunomia had 821 pull requests on 2026-11-07 (`X-Total-Count`), adding
  about 12 a day (#1212 on 10-29 to #1411 on 11-06). It reaches 1,000 around
  2026-11-19 to 21. From then on every eunomia implementer run would fail
  at `verify_marked_pr`, after all its work is done.
- Six callers use it. Five want exactly one PR, the one whose head is this
  lease's branch, and filter the whole list down to it: `post_question`,
  `_open_implementation_pr` (and through it `fold_plan_hints`),
  `verify_marked_pr` and `verify_followup_pr`. The sixth,
  `_lane_pr_listing`, wants the PRs under `agent/tests/<plan_id>/`.
- Forgejo answers the first question directly:
  `GET /repos/{o}/{r}/pulls/{base}/{head}`. It was measured on 2026-11-06:
  200 in 0.9 s, and it also finds a merged PR whose branch has been deleted.
  That is one call where today there are 17 pages.
- Plan 0209 moves fleet-watch's dedupe onto a webhook-fed ledger and states
  "Do not change the orchestrator's own full listing". Nothing else covers
  this.

### D1. `fleetforge` can fetch a PR by base and head

Add one verb, `get_pull_by_branch(owner, name, base, head)`, to both forge
classes in `bin/fleetforge.py`, beside `get_pull`. It returns the
decoded PR, or a not-found result the caller can tell apart from a read
failure (404 is "no such PR", anything else is unreadable). Before relying
on it, measure what Forgejo returns when two PRs share one head, for
example a closed one and a newer open one, and write the answer in the
method's docstring. If it is not the newest, the callers must not trust it
alone (D2).

### D2. The five single-PR callers use it

`post_question`, `_open_implementation_pr`, `verify_marked_pr` and
`verify_followup_pr` replace `read_pulls` plus the head filter with
`get_pull_by_branch(…, "main", branch)`. Each keeps its own checks exactly
as they are today: the `Plan:` marker, the `Follows: #N` line, the base,
the plan status at head. They keep their own retry of a transient read
(`read_pulls`' backoff is the precedent). Unreadable is still never "no".

If D1 found that Forgejo may return an older PR for a shared head, add a
second read: the list of `state=open` PRs, which is bounded by the open
count, not the history. Prefer an open PR on the branch over a closed one,
as today's head filter effectively does.

### D3. The lane PRs are read by branch too

`_lane_pr_listing` wants the lane PRs under `agent/tests/<plan_id>/`. Its only
consumer, `derive_lanes`, already knows each runner it is asking about
(from `lane-dispatched` events and the lane leases). So each lane PR's head is
known exactly: `agent/tests/<plan_id>/<runner>`.

Replace the listing with one `get_pull_by_branch(…, "main",
f"agent/tests/{plan_id}/{runner}")` per known runner, and keep today's
`_is_implementer` check on each result. No listing remains, capped or not.

*Why not "open PRs only":* a lane PR that has merged or closed still
decides its lane's state in `derive_lanes`. *Why not a capped listing with a
loud failure:* the review of #1413 found that a capped listing stops
`refresh_test_lanes` before `review_opened_lanes` runs, so lane reviews would
stall at the same cap this plan exists to remove.

### D4. `read_pulls` goes, or is unreachable from a run

When D2 and D3 are done, no run path calls `read_pulls`. Delete it, or, if
a test or tool still imports it, leave it with a docstring line saying that
no run path calls it and why.

## 3. Boundaries

- **Do not loosen any caller's check.** *Why:* `verify_marked_pr` is what
  turns a session's work into a verified dispatch. The listing is the only
  thing this plan changes. A marker, base or status check dropped in passing
  would let an unmarked or wrong-base PR count as done.
- **Unreadable is never "no PR".** *Why:* `read_pulls`' docstring records
  the 2026-09-09 run thrown away over one HTTP blip. A 404 from the
  by-branch call means "no PR". A timeout or 5xx means retry, then
  unreadable, exactly as today.
- **Do not change fleet-watch, fleet-deps, mopsus or the dedupe path.**
  *Why:* plan 0209 owns fleet-watch's listing and its ledger. Two plans
  rewriting the same dedupe would collide, and 0209's boundary already keeps
  out of the orchestrator.
- **Do not raise the page cap as the fix.** *Why:* a bigger cap only moves
  the date, and the full listing is also the cost: 17 pages per read, at
  several reads per run.
- **`bin/fleetforge.py` is on mergebot's enforcing list.** *Why it matters
  here:* the implementation PR is the owner's merge (ADR-0019 §4). Add only
  the one read verb, and no write. A read verb cannot change what mergebot
  decides, but the reviewer must be able to see that at a glance.
- **Tests never call the real forge.** Use the fake forge in
  `tests/test_orchestrator.py`. The other orchestrator test files are leased
  so their fakes can gain the new verb. The set was taken on 2026-11-07 from
  every test file that defines a `list_pulls` fake and reaches a D2 or D3
  caller: `question` (`post_question`), `plan_hints` (`fold_plan_hints`),
  `freeze` (`verify_followup_pr`), and `session`, `review`, `lane_status` and
  `lease_settle`. `tests/fakes/forge.py`, the shared fake behind
  `tests/test_review_scenarios.py`, is leased too *(added by the owner,
  2026-11-08)*: it fails loudly on any request path it does not model, and
  the first run's CI failed 12 scenarios on `GET /pulls/{base}/{head}`.
  Teach it that one path, the way it models the others, and nothing else.
  `tests/test_forge_backends.py` records each verb's shape for
  both backends, so the new verb needs a row there. If the session finds
  another file the change breaks, it stops and names that file in the
  handoff. It does not edit outside the lease. Change only their forge doubles and
  the assertions about listing calls, never what a test proves about a
  caller's checks.
- **`docs/forge.md` gains the new verb's row, and nothing else.**

## 4. Definition of done

- `python3 -m pytest tests/test_orchestrator_pr_by_branch.py tests/test_orchestrator.py tests/test_fleetforge.py -q`
  passes. The new file covers:
  - each of the four D2 callers finds its PR with **no** `list_pulls` call,
    asserted on the fake forge's call log;
  - a 404 from the by-branch call reads as "no PR", and a 500 then success
    recovers through the retry;
  - with a fake repository of 1,200 PRs, `verify_marked_pr` succeeds. On
    today's code this test fails at the cap, and the session shows that
    failing run;
  - `derive_lanes` finds an open and a merged lane PR through the by-branch
    call, with no `list_pulls` call.
- One live, read-only check, recorded in the PR body: `get_pull_by_branch`
  against operator/eunomia for a merged PR whose branch is deleted, and for
  a branch with no PR (404).
- The full suite has no failures beyond those already failing on `main`.

## 5. Handoff

In the PR body:

- What Forgejo returns for two PRs on one head (D1), and whether D2 needed
  the open-PR fallback.
- **The deadline.** This must be merged and on the pin before eunomia
  passes 1,000 PRs. Give the count on the day of the PR.

## 6. Resources

- `bin/orchestrator`: `read_pulls`, `post_question`,
  `_open_implementation_pr`, `fold_plan_hints`, `verify_marked_pr`,
  `verify_followup_pr`, `_lane_pr_listing`, `derive_lanes`.
- `bin/fleetforge.py`: `get_pull`, `list_pulls`, `paged`.
- Plan 0209 §3 (the boundary this plan fills), ADR-0019 §4 (the enforcing list).
