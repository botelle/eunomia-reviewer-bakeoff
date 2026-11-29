---
id: 0145-a-lane-pr-carries-its-meeting-status
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-deps also posts an eunomia/meeting commit status, under mergebot, on each open pull request's head: on a lane pull request once its meeting against the merged implementation has a result, and success on a pull request with no tests markers. No event, lease or table changes."
paths:
  - "bin/fleet-deps"
  - "bin/fleet-merge"
  - "tests/test_meeting_status.py"
  - "tests/test_fleet_deps.py"
  - "tests/test_fleet_merge.py"
  - "docs/deps-status.md"
  - "plans/0145-a-lane-pr-carries-its-meeting-status.md"
depends_on:
  - "0107-a-required-status-holds-what-a-pr-depends-on"
  - "0140-a-merged-implementation-s-lanes-are-still-met"
---

# A lane pull request carries its meeting status

## 1. Goal

A lane pull request shows on its head whether its tests have met the merged
implementation and how that went, and once the owner requires the status on
`main`, a lane that failed its meeting or never had one cannot be merged.

## 2. Deliverables

### What is true on `main` today (2026-10-23)

- fleet-watch's meeting sweep (plan 0140) meets a plan's lanes when its
  implementation merges, then runs `fleet-triage`. The result is a findings
  document under `<work root>/meetings/<plan>/<impl-sha12>/findings.json` and a
  triage comment on the **implementation** pull request. The lane pull request
  shows nothing.
- On 2026-10-22 and 10-23 the owner merged lane pull requests from Minos whose
  meetings had failed (#933, #934, #943, #956, #966) and lanes whose
  implementations had not merged (#1001, #1047 and others). Nine lane files
  failed on `main` and were removed by #1049.
- `bin/fleet-deps` (plan 0107) posts `eunomia/deps` under `mergebot` on every
  open pull request. It runs `FLEET_DEPS_TOKEN_CMD` as a single program path,
  where every other `*_TOKEN_CMD` runs through `sh -c` (#1045), so a command
  with arguments is refused before any pull request is read.
- `fleet-meet` `lane_problem` decides what is a lane pull request: branch
  `agent/tests/<plan>/<runner>`, `Tests-for:`, and the author role.

### D1. `eunomia/meeting` on lane pull requests

For each open pull request that `fleet-meet`'s `lane_problem` accepts as a lane
of plan P, `fleet-deps` reads P's findings documents from the work root and
takes the newest document that records this lane at its current head **and
whose implementation is merged at the head the document names**: one read of
the implementation pull request per plan per pass, `merged` true and its merge
head equal to the document's `impl.head_sha`. A meeting against an open
implementation never counts, so a lane cannot pass before its implementation
merges.

- no such document: **no status is posted.** A missing required status blocks
  the merge, and a `pending` one would also stop the review dispatcher from
  reviewing the lane, which the meeting needs first (ADR-0002 §2);
- the lane ran (`run.outcome` is `ran`), recorded at least one test, and every
  test is `pass`: `success`, "met: N passed";
- anything else recorded for this lane (a failure, error, skip, timeout,
  collection error, zero tests, or a refusal): `failure`, naming the counts or
  the outcome;
- listed in `not_run`: **no status**, as if unmet. `not_run` means the lane
  was not read yet, and a `failure` would block the review it is waiting for
  (ADR-0002 §2), while the meeting sweep's `findings_current` does not retry a
  `not_run` lane, so the state could never clear.

A lane head that moved after its meeting has no document at that head, so it
has no status until it is met again. A findings document that cannot be read
or fails its schema posts nothing for that plan and logs once per pass. The
description names the findings path. Posting follows plan 0107's D3 (only on
change) and D4 (the identity check).

### D2. `success` on a pull request with no tests markers

An open pull request gets `eunomia/meeting` `success`, "not a lane pull
request", only when it has none of the tests markers: a branch under
`agent/tests/`, a `Tests-for:` line, or a changed file under `tests/lane/`
(the markers plan 0108 D1b reads). A pull request with a marker that
`lane_problem` refuses gets **no status**, so a lane-shaped pull request that is
malformed cannot pass the gate. This lets the context be required on `main`
without holding pull requests that are not tests.

### D3. The token commands run through a shell (#1045)

`fleet-deps` runs `FLEET_DEPS_TOKEN_CMD`, and `fleet-merge` runs
`FLEET_MERGE_TOKEN_CMD`, with `sh -c`, as fleet-watch's helper does. Both run
them today as a single argv element. Without this `fleet-deps` posts no status.

### D4. Docs

`docs/deps-status.md` describes `eunomia/meeting`, its states and the absent
state, says it is what shows a lane pull request is ready to merge, and gives
the owner step below.

### D5. Tests

`tests/test_meeting_status.py`, with findings documents and the forge built in
the test:

- no document: nothing posted;
- all pass at the current head: `success`;
- a failure, an error, a skip, a timeout, zero tests and a refusal: each
  `failure` with its description;
- a `not_run` entry: nothing posted;
- a passing meeting whose implementation pull request is open, or merged at a
  different head: nothing posted;
- the lane head moved after the meeting: nothing posted for the new head;
- a pull request with a tests marker that `lane_problem` refuses (wrong
  author, missing `Tests-for:`): nothing posted;
- a pull request with no tests marker: `success`;
- an unreadable findings document: nothing posted, one log line;
- a second pass with nothing changed posts nothing.

`tests/test_fleet_deps.py` and `tests/test_fleet_merge.py`: a token command
with arguments (`printf 'tok'`) is run and its output used.

## 3. Boundaries

- **Do not post `failure` for a lane that was not read**, because a failing
  context stops its review and nothing re-meets it; absent is correct.
- **Do not post `pending`**, because the review dispatcher waits on a pending
  status and the meeting waits on the review; absent is the state that blocks
  the merge without blocking the review.
- **Do not run CI on lane branches to get a status**, because the reason lane
  branches skip CI (vendor code unread on the runner) still holds; the meeting
  is the sandboxed run.
- **Do not post as implbot**, because implbot authors the lane pull requests
  and a status from the author certifies nothing; `mergebot` posts, as for
  `eunomia/deps` (ADR-0019 §5).
- **Do not make a triaged failure green**, since a lane whose failures are test
  defects is closed, not merged; `failure` is the correct state for it.
- **Do not change branch protection here**, because protection is applied by
  hosttools `forgejo-sync-protection.sh`; the owner step names the change.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_meeting_status.py tests/test_fleet_deps.py`
   passes with `pytest-randomly`.
2. After deploy, every open pull request carries `eunomia/meeting` or, for an
   unmet lane, carries none. Record each lane's state.
3. A full `pytest` run shows no new failures.

**Owner step:** add `eunomia/meeting` to `main`'s required status contexts on
`operator/eunomia` (`enable_status_check: true`), after D2 has posted on every
open pull request, so nothing is held by a context it never received.

## 5. Handoff

- The lane pull requests' states on first deploy, and whether Minos shows the
  context.
- That mergebot's lane merge (the 0108 amendment, #952) reads `eunomia/meeting`.
- That `tests/lane/test_fleet_deps_contract.py`, removed by #1049, can return
  now that D3 fixes #1045.

## 6. Resources

- plan 0107 (`fleet-deps`), plan 0102 (findings), plan 0140 (the meeting
  sweep), `fleet-meet` `lane_problem`, ADR-0002 §2, ADR-0019 §4–§5.
- #951 (the first version; review 5115's HIGH is D1's absent state), #1045, #1049.
