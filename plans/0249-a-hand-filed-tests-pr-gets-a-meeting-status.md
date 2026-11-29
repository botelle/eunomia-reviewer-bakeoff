---
id: 0249-a-hand-filed-tests-pr-gets-a-meeting-status
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-deps"
  - "tests/test_meeting_status.py"
  - "docs/deps-status.md"
  - "docs/declared-behaviour/fleet-deps.md"
  - "plans/0249-a-hand-filed-tests-pr-gets-a-meeting-status.md"
depends_on: []
flow: none
---

# A hand-filed tests PR gets a meeting status, and a missing one pages

## 1. Goal

A pull request that changes only `tests/lane/**` and is not a test-lane PR
gets a definite `eunomia/meeting` status, so the owner can merge it without
lifting the required check. Any other PR whose `eunomia/meeting` stays absent
for longer than a set time pages the owner once, naming why.

## 2. Deliverables

### Why (owner, 2026-11-18)

"this is at least the 2nd time we've had to release this meeting lane. It
feels like it could use some attention to make it resilient."

`eunomia/meeting` has been a required context on `operator/eunomia` main
since 2026-11-16, and the rule applies to admins. Two hand-filed `tests/lane`
pull requests could not merge, because `bin/fleet-deps` posts no
`eunomia/meeting` on them:

- **#1551** (`tests/lane: 0189 and 0191 read the declared-behaviour text from
  either layout`). It merged on 2026-11-16 at 19:21:30 -05:00, and the
  protection rule was rewritten 22 s later.
- **#1631** (`tests: the 0153 lane cases no longer expect Codex at tester`).
  It merged on 2026-11-18 at 15:00:19Z, inside a two-minute window in which
  `eunomia/meeting` was removed from the required contexts and then restored.

The cause, verified against origin/main:

- `decide_meeting()` asks `_tests_markers()`, and a changed file under
  `tests/lane/` counts as a lane marker.
- With no `agent/tests/` branch and no `Tests-for:` line, the marker names
  no plan id, so `decide_meeting()` returns `None` at its `not plan` test,
  before `meet.lane_problem()` is ever called. No status is posted, ever.
- Both PRs were authored by implbot, the lane author account, so the author
  is not what tells a hand-filed tests PR apart from a lane. The missing
  branch and `Tests-for:` markers are.
- `tests/test_meeting_status.py::test_changed_file_under_tests_lane_is_a_marker`
  pins exactly that outcome.

No status is also posted in other cases, and `docs/deps-status.md` ("Absent
is a state") explains why. `pending` would stop the review the meeting itself
waits on (ADR-0002 §2). `failure` for an unread lane would never clear.
Absent is therefore correct while a lane genuinely waits. The defect is that
nobody hears about it when it never ends: an unreadable findings document, a
refused lane shape, a lane whose meeting never runs.

### D1. A hand-filed tests PR gets `success`

In `decide_meeting()`, a PR gets `success` with the description
`not a lane: hand-filed tests PR, owner merge` when **all** of these hold:

1. Every changed file is a plain change under `tests/lane/`: no rename, and
   no file anywhere else. This is the same file test as `bin/fleet-merge`'s
   `t3 files` check.
2. The branch is not under `agent/tests/`, and the body has no `Tests-for:`
   line.
3. The body carries no `Plan: <id>` line, so an implementation PR never takes
   this route.

D1 does not look at the author. implbot, the lane author account, filed both
PRs above, so a test on the author would leave the very PRs this plan exists
for without a status.

Any other PR with a lane marker is handled exactly as today.

This does not let anything merge without the owner. `bin/fleet-merge`
(mergebot) sends a PR to `decide_tests` only when its body has a `Tests-for:`
line (the `kind = decide_tests if _TESTS_LINE...` line in `_handle`). A D1 PR
has none, so it goes to `decide_src`, which refuses it at `2 plan marker`
because it has no `Plan:` line. `t4 author` never runs for it, and would
admit implbot anyway. main still needs two approvals from revbot and
rev2bot. The owner is the only one who merges these.

### D2. A missing `eunomia/meeting` pages once

In `fleet-deps`'s pass, the trigger is `decide_meeting()` returning `None`
for an open PR to main. The pass reads no status to decide this. So that the
page can say why, `decide_meeting()` (or a helper beside it) reports the
reason it returned `None`. The reasons are:

- `tests marker without a plan id` (the `not plan` or bad-id return);
- `lane refused: <lane_problem text>`;
- `findings document unreadable: <path>`;
- `no findings document at this head`;
- `implementation open or merged at another head`;
- `listed in not_run`;
- `files could not be listed`.

Two markers, both in the existing `deps-notified` directory through
`_marker()`, with two different keys:

- a **since** marker, `<slug>--<n>--meeting-since-<head12>`. It is written
  once, on the first pass that sees `None` at that head, and holds that time.
  A later pass reads it and never rewrites it.
- a **sent** marker, `<slug>--<n>--meeting-<head12>`, which is the key passed
  to `_page_once`. It must differ from the since key, because `_page_once`
  creates its marker with `O_EXCL` and does not page if the file already
  exists.

On every pass where `decide_meeting()` returns `None`, both names go into the
repo's `keep` set, because `_clear_stale` deletes every `<slug>--*.pending`
not in `keep` at the end of the repo's pass. Without that the since time
resets every pass and nothing ever pages. `fleet-merge`'s
`_page_owner_ready` handles the same trap the same way.

When the since time is older than `FLEET_DEPS_MEETING_ABSENT_PAGE_H`, call
`_page_once` with the sent key. That setting defaults to 6 hours, and 0 turns
paging off. The page is titled `eunomia/meeting absent` and its body says
`<repo>#<n>: <reason>, since <time>`. A new head has new keys, so it starts a
new episode. When `decide_meeting()` returns a status, or the PR closes, its
names are left out of `keep` and `_clear_stale` removes both markers.

Costs, stated plainly:

- A lane PR whose implementation is still waiting for review is absent with
  `implementation open or merged at another head`. That wait often passes 6
  hours, so expect one page per such lane head.
- If a status was posted at a head and the findings document later becomes
  unreadable, `decide_meeting()` returns `None` and the PR pages although a
  status exists. This is rare, and it is the price of reading no status.

D2 posts no status. Absent stays absent, for the reasons quoted above.

### D3. Docs

- `docs/deps-status.md` `## eunomia/meeting`:
  - add D1's row to the table;
  - in "Absent is a state", add that a long absence pages (D2), with the
    setting and its default.
- `docs/declared-behaviour/fleet-deps.md`: the D1 status, and the D2 page
  with its setting.

## 3. Boundaries

- **Do not post `pending` or `failure` for an absent meeting**, because
  `pending` holds the review the meeting waits on, and `failure` for an
  unread lane never clears (`docs/deps-status.md`). Paging is the signal.
- **Do not widen D1 past a tests-only PR.**
  - A PR that changes anything outside `tests/lane/` keeps today's handling,
    because the marker exists so lane tests can't ride along unreviewed with
    code (ADR-0014 §1).
  - A PR with any lane marker other than a changed file keeps today's
    handling too. That is a branch under `agent/tests/` or a `Tests-for:`
    line, and such a PR claims to be a lane.
- **Do not change `bin/fleet-merge`, `bin/fleet-meet` or the protection
  rule**, because `fleet-merge`'s routing (no `Tests-for:` line goes to
  `decide_src`) and its `2 plan marker` refusal (no `Plan:` line) are what
  keep D1's PRs as the owner's merge. A change that lets a PR with no `Plan:`
  line through `decide_src` would remove that safety. The required contexts
  are the owner's.
- **Do not read the findings document or the forge more often than today.**
  D2 works from what the pass already has, plus two marker files per PR, because
  a slow forge pass already costs the whole fleet's merges
  (`docs/deps-status.md`).

## 4. Definition of done

- `tests/test_meeting_status.py`:
  - `test_changed_file_under_tests_lane_is_a_marker` becomes D1's case. A PR
    by implbot (the lane author's login, as #1551 and #1631 were) changing
    only `tests/lane/test_a.py` on a non-lane branch, with no `Tests-for:`
    and no `Plan:`, gets
    `("success", "not a lane: hand-filed tests PR, owner merge")`.
  - New cases where D1 does not apply, each posting nothing as today:
    - the same PR also changing `bin/x`;
    - one changed file renamed into `tests/lane/`;
    - an `agent/tests/...` branch;
    - a `Tests-for:` line;
    - a `Plan: <id>` line.
  - The existing "posts nothing" cases still post nothing.
  - D2, run through `once()` so `_clear_stale` runs as in production:
    - a pass before the threshold, then a pass after it: exactly one page,
      with its reason. This shows the since time survives a pass.
    - two passes that are both already past the threshold: exactly one page.
    - a new head pages again once past the threshold.
    - a status appearing removes both markers.
    - at threshold 0 nothing pages.
  - The page counts in `tests/test_fleet_deps.py` stay as they are, because
    no case there waits past the threshold.
- `python3 -m pytest tests/test_meeting_status.py tests/test_fleet_deps.py -q`
  passes, and so does the full suite CI runs.
- `python3 bin/fleet-plan lint plans/0249-a-hand-filed-tests-pr-gets-a-meeting-status.md`
  reports 0 problems.

## 5. Handoff

- In the PR body, state that eunomia#1631's shape (implbot, branch
  `tests/0153-drop-codex-tester`, two files under `tests/lane/`) now gets D1's
  `success`, quoting the test that shows it.
- List the open PRs whose `eunomia/meeting` is absent when the PR is opened,
  each with its D2 reason.

## 6. Resources

- `bin/fleet-deps`: `decide_meeting`, `_tests_markers`, `_lane_result`,
  `_page_once`, `_clear`
- `bin/fleet-meet`: `lane_problem`
- `bin/fleet-merge`: `_handle`'s routing, `decide_src` (`2 plan marker`),
  `decide_tests` (`t3 files`), `_page_owner_ready` (the `keep` pattern)
- `docs/deps-status.md` `## eunomia/meeting`, and ADR-0002 §2
- eunomia#1551 and #1631, the two lifts
