---
id: 0139-a-lane-pr-is-reviewed-when-it-opens
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the orchestrator dispatches the configured reviewers on a test-lane pull request once, at its head, when it first sees it opened; the reviews are tool-less because the dispatcher makes every lane review tool-less (talos plan 0028). No event, lease or table changes."
paths:
  - "bin/orchestrator"
  - "tests/test_orchestrator_lane_status.py"
  - "docs/test-lane.md"
  - "plans/0139-a-lane-pr-is-reviewed-when-it-opens.md"
depends_on: []
---

# A lane pull request is reviewed when it opens

## 1. Goal

A test-lane pull request gets both configured reviewers' reviews without a
person dispatching them, so the owner's read (and, on an autonomous
repository, plan 0138's reviewers' read) can follow as soon as the lane
lands.

## 2. Deliverables

### What is true on `main` today (2026-10-16)

- Plan 0104 dispatches a plan's test lanes beside its implementation lane,
  and the orchestrator writes `Test-lane:` lines into the implementation pull
  request (`derive_lanes`, `refresh_test_lanes`), from the review loop and
  from the steward. A lane that opened its pull request reads
  `opened #<n>`.
- Nothing dispatches a review on that lane pull request.
  `docs/test-lane.md` says "no review is dispatched on it, by anyone
  automatic", because the reviewer used to hold `Bash` and probe at the head.
- talos plan 0028 (talos#172, deployed to `~/agent`) makes the dispatcher
  review any pull request from `agent/tests/**`, or touching `tests/lane/**`,
  without tools whatever it is told, and writes `tools=none` in the
  provenance. So the reason for the rule above is gone.
- On 2026-10-16 the first automatically dispatched lane, eunomia#922
  (plan 0138), opened at 17:06Z. Its implementation was approved at 18:02Z
  and merged at 18:24Z. #922 had no review until one was dispatched by hand
  at about 22:30Z.

### D1. Review a lane pull request once, when first seen opened

Where `refresh_test_lanes` derives a lane as `opened #<n>`, the orchestrator
dispatches a review of `#<n>` through the same `dispatch_review` path the
review loop uses (`--post --no-followups`), once per lane pull request head:

- only when the lane pull request is open, carries `Tests-for: <plan>` in its
  header block, and has head branch `agent/tests/<plan>/<runner>` (the
  checks `fleet-meet`'s `lane_problem` makes; reuse, do not restate);
- only when no review by each expected reviewer
  (`expected_reviewers(repo, "code_reviewer")`) already stands at that head;
- not in the foreground of the review loop or the steward poll: started as a
  child whose exit is not waited on by the loop, and recorded on a run-log
  line of the existing `test-lanes` phase with `review=<n> head=<sha8>`. A second dispatch at the
  same head is never started by the same process, and a later process that
  sees reviews standing at the head starts none.

A failed dispatch is logged and paged once per lane head; it never stops the
loop or the steward.

### D2. The record is a report line

The dispatch is logged under `test-lanes`, a phase `fleet-watch` already
reads past (`LANE_REPORT_PHASES`), so a steward that dispatched a lane review
is still read as waiting on a human and does not hold a dispatch slot. No
new phase word is introduced, so `bin/fleet-watch` does not change.

### D3. Tests

In `tests/test_orchestrator_lane_status.py`, with the forge and
`dispatch_review` stubbed:

- a lane derived `opened #12` with no reviews at its head: one dispatch for
  `#12`, one run-log line, and a second refresh at the same head dispatches
  nothing;
- reviews by both expected reviewers already at the head: no dispatch;
- a pull request whose branch or `Tests-for:` line does not match: no
  dispatch;
- a dispatch that raises: logged, paged once, and the refresh still returns;
- the lane head moves (a new push): one new dispatch at the new head.

### D4. Docs

`docs/test-lane.md`: the "no review is dispatched on it, by anyone
automatic" item says what happens now and why it is safe (talos plan 0028),
and the plan 0104 steward section names the dispatch.

## 3. Boundaries

- **Do not let the orchestrator decide the reviews are tool-less**, because
  that is the dispatcher's rule (talos plan 0028), enforced where the review
  runs; a second copy here would drift from it. This plan only decides when
  to ask.
- **Do not wait for the review in the loop or the steward**, because a review
  takes minutes and the steward's job is to read owner instructions every
  poll; a blocked steward is the failure #902's review named.
- **Do not add a new run-log phase**, because `fleet-watch` would read it as
  spending and the steward would hold a dispatch slot until its next line;
  `test-lanes` is already a report phase, and `bin/fleet-watch` is leased by
  plan 0140.
- **Do not approve, merge or comment on a lane pull request from the
  orchestrator**, because the reviewers' accounts and the owner do that; the
  orchestrator only asks for reviews.
- **Do not dispatch on a lane pull request of another plan**, since the
  orchestrator is stewarding one plan and its lane lines name only that
  plan's lanes.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_orchestrator_lane_status.py` passes with
   `pytest-randomly`.
2. A full `pytest` run shows no new failures.

## 5. Handoff

- The first lane pull request reviewed this way: its number and how long
  after it opened the reviews landed.

## 6. Resources

- plan 0104 (lanes, `Test-lane:` lines, the steward); talos plan 0028.
- eunomia#922 (the first automatic lane, reviewed by hand).
