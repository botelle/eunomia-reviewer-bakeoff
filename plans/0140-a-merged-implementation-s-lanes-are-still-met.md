---
id: 0140-a-merged-implementation-s-lanes-are-still-met
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-watch runs fleet-meet and then fleet-triage, as a supervised job, for a lane whose implementation pull request has merged and whose meeting has not run at the current pair of heads. The steward still meets lanes while the implementation is open. No event type, lease shape or table changes."
paths:
  - "bin/fleet-watch"
  - "tests/test_meeting_sweep.py"
  - "docs/plan-dispatch.md"
  - "plans/0140-a-merged-implementation-s-lanes-are-still-met.md"
depends_on: []
---

# A merged implementation's lanes are still met

## 1. Goal

Every lane a plan dispatched is met against its implementation, and triaged,
even when the implementation pull request merged before anyone read the lane,
so a lane's tests are never written and then never run.

## 2. Deliverables

### What is true on `main` today (2026-10-16)

- The steward (plan 0104 D4) runs `fleet-meet`, then `fleet-triage`, while
  the implementation pull request is approved and open. It ends when the pull
  request merges (`steward-end … state=merged`).
- `fleet-meet` runs a lane only once the owner has approved the lane pull
  request at its head (plan 0102; plan 0138 adds the reviewers' read on an
  autonomous repository). That read can come after the merge.
- On 2026-10-16 plan 0138's implementation (#923) was approved at 18:02Z and
  merged at 18:24Z, 78 minutes after its lane (#922) opened. Nothing met #922
  afterwards. Plan 0130's lanes (#879, #912) were met only by hand.
- `fleet-meet` accepts a merged implementation pull request and, since #918, a
  merged lane pull request.

### D1. The meeting sweep

Once per `fleet-watch` cycle, after `lane_sweep`, `meeting_sweep()` looks at
every lane that ended `pr-opened` in the last 14 days, read from the
`lane-ended` events (`plan`, `runner`, `pr`, and the repository on the
event). For each lane whose implementation pull request (the implbot pull
request carrying `Plan: <plan>`, as `fleet-meet` finds it) is **merged**:

- if a findings document already exists for that implementation head and
  every lane head it records is the lane's current head (the check
  `orchestrator.findings_current` makes; reuse it), do nothing;
- otherwise start one supervised job (the same launchd/popen spawn path
  `spawn_lane` uses, its own label prefix) that runs
  `fleet-meet <repo> <plan> --impl <pr>` and, only on exit 0,
  `fleet-triage <repo> <plan> --impl-sha <merged head>`.

Exit 75 from `fleet-meet` (no lane has its read yet) is not an error and is
retried no sooner than 30 minutes later for the same pair of heads. Any other
non-zero exit pages once per pair of heads and is not retried for that pair.
An open implementation is left to its steward.

### D2. One job per plan at a time

A plan with a meeting job still running gets no second one; the job holds a
marker under the fleet directory that the sweep checks, released when the job
exits. A job that dies leaves a marker older than one hour, which the sweep
ignores and replaces, logging that it did.

### D3. Tests

`tests/test_meeting_sweep.py`, with the forge, the event file and the spawn
stubbed:

- a merged implementation with one approved lane and no findings: one job
  started, with the argv above;
- findings current for the pair of heads: nothing started;
- the lane's head moved since the findings: a job started;
- an open implementation: nothing started (the steward's);
- `fleet-meet` exit 75: no triage, and no new job for that pair for 30
  minutes; exit 1: one page, no retry for that pair;
- a lane-ended event older than 14 days: ignored;
- a running marker: no second job; a marker older than an hour: replaced.

### D4. Docs

`docs/plan-dispatch.md`: after the steward's meeting step, a paragraph on the
sweep: when it runs, what it starts, and its retry rules.

## 3. Boundaries

- **Do not run `fleet-meet` or `fleet-triage` inside the watcher's cycle**,
  because a meeting runs a test suite (up to 15 minutes) and the cycle must
  stay short; start a supervised job, as lanes are started.
- **Do not meet an open implementation from the watcher**, because the
  steward does that and two meetings of one pair would race on the findings
  file.
- **Do not approve a lane pull request, or change `fleet-meet`'s
  precondition**, because the read is the owner's (or, on an autonomous
  repository, the reviewers', plan 0138); the sweep only makes sure a read
  lane is met.
- **Do not change `bin/orchestrator` or `bin/fleet-lane`**, because plan 0139
  leases `bin/orchestrator` and plan 0141 leases `bin/fleet-lane`, and this
  needs neither: the checks it reuses are imported, not edited.
- **Do not list every pull request each cycle**, because plan 0093 made a
  cycle read the forge once; the lanes come from the event file, and only
  their own pull requests are read.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_meeting_sweep.py` passes with
   `pytest-randomly`.
2. A full `pytest` run shows no new failures.
3. After deploy, eunomia#922 (plan 0138), once the owner has approved it at
   its head, is met against #923 by the sweep without anyone running
   `fleet-meet`. Record the job's log line and the findings path.

## 5. Handoff

- The first lane met by the sweep, and how long after its approval.
- Whether 14 days is the right window, from the events seen.

## 6. Resources

- plan 0104 (steward meeting step), plan 0102 (`fleet-meet`), plan 0103
  (`fleet-triage`), plan 0093 (one forge read per cycle).
- eunomia#922 and #923 (the case that showed the gap).
