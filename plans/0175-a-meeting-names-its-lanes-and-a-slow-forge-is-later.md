---
id: 0175-a-meeting-names-its-lanes-and-a-slow-forge-is-later
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "bin/fleet-meet"
  - "tests/test_meeting_sweep.py"
  - "tests/test_fleet_meet.py"
  - "docs/test-lane.md"
  - "docs/declared-behaviour.md"
  - "plans/0175-a-meeting-names-its-lanes-and-a-slow-forge-is-later.md"
depends_on: ["0171-a-plan-waits-for-an-overlapping-plan-to-merge"]
---

# A merged implementation's meeting names its lanes, and a forge that does not answer in time means "later"

## 1. Goal

The meeting sweep's job passes `fleet-meet` the lane PRs it already knows, so a
meeting never lists every pull request the repository has had. When a forge read
still does not finish, the meeting exits `75` and the sweep retries it, instead of
exiting `1` and never retrying that pair of heads.

## 2. Deliverables

### Why (measured 2026-10-29/30)

- Of the 13 merged-implementation meeting jobs for eunomia in launchd, 11 exited
  `1`. `~/dev/.fleet/pages.jsonl` has 30 "meeting refused" pages. A dry run of the
  0166 meeting gave `fleet-meet: the pull-request listing did not finish (listing
  ended failed (status 0)); refusing to choose lanes from a partial list`.
- `discover()` drains `list_pulls(repo, state="all")`, which is every PR eunomia has
  had: about 1,200, 50 per page. `fleet-meet` builds its client with
  `timeout=orch.forge_timeout()`, 60 s unless `FLEET_FORGE_TIMEOUT` says otherwise. Timed with
  curl the same night, a `state=all` page took 19 s to more than 120 s (page 1 did
  not answer within 120 s), and even `state=open` page 1 took 13 s. Page 1 alone
  outlasts the 60 s limit, and `fleetforge` reports that transport failure as status `0`.
- The sweep already holds the lane PR numbers: `_meeting_lanes()` reads them from
  `lane-ended` events and reads each one's head to build `pair`. `meeting_job`
  then drops them and calls `fleet-meet` with no `--lane`, which makes `fleet-meet`
  rediscover them by listing everything. `fleet-meet` with `--lane` reads only
  the named PRs (`run()` step 2).
- Exit `1` is recorded in `<key>.state` and the sweep never retries that pair
  (`if state.get("code") == 1: continue`). So one slow minute on the forge leaves a
  plan's lanes unmet until a lane or the implementation gets a new head. No lane
  gets a meeting status, mergebot never merges it, and the lanes pile up as open
  `WIP: tests:` PRs. On 10-29 the owner merged them by hand, and four failed on
  main (#1225).

### D1. The job passes the lanes it knows

- `--meeting-job` carries the lane PR numbers the sweep used to build `pair`, in
  the same sorted order. `meeting_job` calls `fleet-meet <repo> <plan> --impl <pr>`
  with one `--lane <n>` per lane. Changing `nargs`, or adding a separate
  comma-list argument, is the implementer's choice. A malformed lane list is
  usage exit `2` and starts nothing.
- `_meeting_spawn` passes them through on both spawn paths (launchd and Popen).
- `fleet-meet`'s own behaviour with `--lane` is unchanged: each named PR still
  goes through `lane_problem`, and through `read_lane`'s human-read precondition.

### D2. Discovery without `--lane` is unchanged

`discover()` keeps listing `state="all"`. The steward's `meeting_step`
(`bin/orchestrator`) runs `fleet-meet --impl <pr>` with no `--lane` every 15
minutes while an implementation is open. It must still find a lane that merged
before the implementation's last fix round: commit 794e5c0 and
`test_a_merged_lane_is_diffed_against_its_recorded_merge_base` exist for that
case (eunomia#912). Making the steward pass `--lane` too is a separate change.
D3 covers its slow listing: a listing that times out exits `75`, and the steward
already treats `75` as "later".

### D2. A forge read that does not finish is "later"

- In `fleet-meet`, a forge read that fails in transport exits `75`, with the same
  stderr line as today. Status `0` alone does not prove that: `fleetforge`
  also returns `(0, None)` for a verb the backend lacks, a malformed repo
  (`_dispatch`), and a request that `http.client` rejects before sending. The
  implementer separates a real transport failure (timeout, connection refused or
  reset, DNS) from those, for example with a distinct sentinel or exception from
  `Forge._request`, and only the transport failure becomes `75`. Every other `HostError` stays exit `1`: no
  `sandbox-exec`, a failed start-up probe, a store fetch failure, or a forge read
  that returned an HTTP status (401, 404 and so on).
- `meeting_job` pages a `75` once per `pair`, not on every retry. The page says
  "the forge did not answer in time; retrying every 30 minutes". Today a `75` pages
  nothing and a `1` pages every time. The first transport failure for a pair
  should still reach the owner, and a retry loop must not page every
  `MEETING_RETRY_SECS`.
- The sweep's existing `75` handling (retry after `MEETING_RETRY_SECS`) is what
  retries it. No new state value.

### D3. Docs

- `docs/test-lane.md` §fleet-meet: item 2 says a listing that times out exits
  `75`, not `1`, and the exit-code paragraph adds forge transport failure to `75`.
- `docs/declared-behaviour.md` `### bin/fleet-meet`: exit `75` now also covers a
  forge transport failure.

## 3. Boundaries

- **Do not raise `FLEET_FORGE_TIMEOUT` (`orch.forge_timeout()`) to make the
  listing fit.** The orchestrator's forge calls share it. A longer per-page wait
  hides a listing that grows with every PR the repo ever had: 60 s × 25 pages is
  25 minutes of a job whose limit is an hour. The fix is to stop reading what the meeting does not
  need.
- **Do not weaken the human-read gate.** `read_lane`'s precondition (the merger's
  approval, or on an autonomous repo the two reviewers') is why lane code can run
  at all (ADR-0006 §5). Passing `--lane` changes which PRs are read, never whether
  a lane must have been read before it runs.
- **Do not trust the lane list blindly because the sweep built it.** Each `--lane`
  still goes through `lane_problem`. The list comes from an event file on disk,
  and a hand-edited or stale event must not run a PR that is not a lane for this
  plan.
- **Do not change `discover()`'s `state="all"`**, because the steward's no-`--lane`
  meeting must still find a merged lane (D2). Restricting it to open PRs was in
  the first draft of this plan (eunomia#1226) and would have left a fix-round
  implementation with no findings document, which `fleet-merge` then refuses.
- **Exit `75` only for a transport failure.** A 401 or 404 is not "later,
  unchanged, may pass": it is a broken token or a deleted PR, and retrying it every
  30 minutes forever would hide it. Those stay `1` and page.
- **Do not delete or rewrite existing `<key>.state` files.** Clearing the pairs
  stuck at `1` is a one-off owner step after this lands, named in the handoff. A
  program that rewrites its own failure records on upgrade is how a real refusal
  gets silently retried.
- **Do not change where pages are delivered.** The installed
  `org.eunomia.fleet-watch.plist` has `FLEET_NTFY_URL` set and the `FLEET_ANGELIA_*`
  keys empty, so these pages went to ntfy only. Filling those keys is install
  configuration, not code, and the owner handles it separately.

## 4. Definition of done

- `python3 -m pytest -q tests/` green, with no network.
- `tests/test_meeting_sweep.py`:
  - the job argv carries the lane numbers the sweep read, in sorted order, on both
    spawn paths;
  - `meeting_job` calls `fleet-meet` with one `--lane` per lane, and with no
    `--lane` when given none;
  - a `75` pages once for a pair, and a second `75` for the same pair pages nothing;
  - the existing `test_exit_1_pages_once_and_is_not_retried` and
    `test_exit_75_no_triage_and_waits_30_minutes` still pass.
- `tests/test_fleet_meet.py`:
  - with `--lane`, `list_pulls` is never called (a stub forge that fails on
    `list_pulls` proves it);
  - with no `--lane`, `list_pulls` is still called with `state="all"`, and a merged
    lane found that way is still met;
  - a listing page that times out exits `75`; one with status `401` exits `1`;
    a malformed repo, or a verb the backend lacks, exits `1`, not `75`;
  - a `--lane` PR that fails `lane_problem` is still refused with exit `1`.

## 5. Handoff

- **The owner, after this is on the pin:** remove the
  `~/dev/.fleet/meeting-sweep/*.state` files (19 of 23 read `1` on 2026-10-30) whose `code` is `1` and whose page in
  `pages.jsonl` says "pull-request listing did not finish", so those pairs are
  met. List them first. Delete none whose page names another reason.
- **The owner, separately:** fill `FLEET_ANGELIA_URL/APP/USER/TOKEN_CMD` in the
  installed `org.eunomia.fleet-watch.plist` the way `org.eunomia.mopsus.plist`
  has them, so meeting pages reach the phone.
- Record in the PR body the measured listing time before and after for one real
  meeting dry run.

## 6. Resources

- `bin/fleet-watch`: `meeting_sweep`, `_meeting_spawn`, `meeting_job`, the
  `--meeting-job` argument, `EXIT_MEET_LATER`, `MEETING_RETRY_SECS`.
- `bin/fleet-meet`: `_drain`, `discover`, `run` (step 2), `main`'s exit mapping.
- `bin/fleetforge.py`: `Paged.outcome` / `failed_status` (read-only here).
- Plans 0102 (lane tests meet the implementation) and 0140 (a merged
  implementation's lanes are still met).
- eunomia#1225: the four lane files that reached main unmet on 2026-10-29.
