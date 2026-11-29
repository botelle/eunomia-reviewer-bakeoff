---
id: 0170-fleet-stalled-names-a-dependency-hold-held-not-red
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: fleet-stalled gains a fifth reported state, held, which is never paged; fleet-deps gains a read-only helper. No event, lease, table or status-context change."
paths:
  - "bin/fleet-stalled"
  - "bin/fleet-deps"
  - "tests/test_pr_hold.py"
  - "tests/test_stalled.py"
  - "docs/stalled.md"
  - "plans/0170-fleet-stalled-names-a-dependency-hold-held-not-red.md"
depends_on: []
---

# fleet-stalled names an implementation PR that only `eunomia/deps` blocks `held`, not `red`, and does not page it

## 1. Goal

When the only failing context at an implementation PR's head is `eunomia/deps`,
`fleet-stalled` reports the PR as `held`, with the reason that status gives, and
does not page it. One read-only function in `bin/fleet-deps` defines "held" for
every caller. Plan 0169's drain reuses it.

## 2. Deliverables

### What is true today (measured 2026-10-27)

- `fleet-stalled` reads only the **combined** commit state. When an
  implementation PR's plan has an unmet `depends_on`, `fleet-deps` posts
  `eunomia/deps` = `failure`, so the combined state is `failure`. The PR is then
  reported and paged as `red` ("genuinely failing"), although no build is
  broken.
- **A plan PR is never held.** `docs/feature-plans.md` says a plan PR is
  merged once it is approved, and its `depends_on` gates only *dispatch*
  (plan 0159). `fleet-deps` posts `success` on a plan PR for that reason
  (ADR-0019 §2). A plan PR waiting for a review is a real `unreviewed` stall,
  whatever its plan's edges are, and this plan does not change how one is
  reported.
- A prose `HOLD` in a PR title is not a hold the fleet can read. Plan 0152,
  which tried to parse one, was abandoned.

### D1. `pr_hold(forge, repo, sha)` in `bin/fleet-deps`

`sha` is the PR head. It returns one of three answers.

- **`("held", description)`**: the latest `eunomia/deps` status at `sha`
  created by the `agent_merger` account is `failure` **and** its description is
  the unmet-dependency form `_decide_plan` writes
  (`plan <id> waits on <dep>: …`). "Latest" is the `_own_latest` rule, and a
  status from any other account is ignored, as `fleet-deps` already ignores it.
  Every other `failure` (a malformed or missing `Plan:` id, a plan not on main
  or not ready, a lane's meeting failure) is **not** held: it is a real fault
  the owner must fix, and stays `red` and paged. Match it through one constant
  or function that `_decide_plan` also uses to build the description, so the
  two cannot drift.
- **`("unreadable", detail)`**: the status list could not be read.
- **`None`**: anything else: no `eunomia/deps` status, `success`, `pending`, or
  a `failure` that is not the unmet-dependency form. `fleet-deps` posts
  `pending` when its own reads fail and already pages for that itself
  (`fleet-deps once`), so `pending` is not a hold.

`_own_latest` returns `None` both on a read failure and when there is no
status. `pr_hold` must tell those apart: refactor `_own_latest` to return the
read failure, or read the list itself. It must not report a failed read as
`None`.

`pr_hold` posts nothing and writes nothing. It does not call
`_plan_dependency_block`. `fleet-deps once` and its statuses do not change.

### D2. `held` in `fleet-stalled`

`classify_pr` decides in this order, and the first match wins:

1. **`red`**, `stale-base` or the existing logic: a context **other than**
   `eunomia/deps` is `failure` or `error`. Read the latest status per context
   from the combined endpoint's de-duplicated `statuses` array, never raw
   `list_statuses` output. A lane that failed and was re-run green is not
   red. This is today's red/stale-base classification over that set, unchanged.
2. **`held`**: `pr_hold` says held. `pr_hold`'s `unreadable` is a trouble,
   handled like any other unreadable read.
3. Otherwise today's classification, with `eunomia/deps` taken out of the
   state it reads, except when it is a `failure` that is not held: that is
   still `red`. When `eunomia/deps` was the only context and it is `success` or
   `pending`, the PR is classified as one with no other status is today, so a
   PR that is genuinely unreviewed still pages.

`STATES` gains `held`. It is printed in the run's report line like the other
states but **never paged**, and it does not use up the `(repo, PR, head)` page
key. When the hold clears on the same head, the PR is classified normally and
pages once, as today.

### D3. Docs

`docs/stalled.md` gets:

- the fifth state, its precedence, and why it does not page;
- that a plan PR is never `held`, because its edges gate dispatch, not review;
- that a prose title `HOLD` is not read.

### D4. Tests

`tests/test_pr_hold.py`, with a stubbed forge:

- `eunomia/deps` `failure` from `agent_merger` → held, with its description;
- the same status from another account → `None`;
- an older `failure`, then a newer `success` from `agent_merger` → `None`;
- latest `pending` → `None`;
- `failure` with "plan id … is not a plan id", "plan … is not on main", or
  "meeting: …" → `None`;
- no `eunomia/deps` status → `None`;
- the status list read fails → `unreadable`, never `None`;
- `pr_hold` makes no write call on the forge stub.

`tests/test_stalled.py`:

- implementation PR red only on `eunomia/deps` with a "waits on" description →
  `held`, no page;
- red only on `eunomia/deps` with "is not a plan id" → `red`, paged;
- `eunomia/deps` `pending` and no other context, no review → `unreviewed`, paged,
  and no trouble line;
- red on `eunomia/deps` **and** on another context → `red`, paged as today;
- another context once failed, then re-run green, with `eunomia/deps` failing →
  `held`, not `red`;
- a plan PR with green CI and no review → `unreviewed`, paged, as today;
- the hold clears on the same head and the PR is unreviewed → pages once.

## 3. Boundaries

- **Never hold a plan PR.** *Why it matters:* the owner's rule (plan 0159,
  `docs/feature-plans.md`) is that a plan PR is reviewed and merged once
  approved, and its edges hold dispatch. Holding one would silence the
  `unreviewed` page that is the only signal it needs a review. The first
  version of this plan did that. Both reviewers of eunomia#1140 caught it.
- **One definition of "held".** *Why it matters:* plan 0169's drain must skip exactly
  what this reports as held. A second implementation would drift, and the
  owner would see a PR reported `held` and then retried, or the other way
  round. `pr_hold` lives in `bin/fleet-deps` because that file owns
  `eunomia/deps`.
- **Only an unmet dependency is a hold.** *Why it matters:* `fleet-deps` posts
  `failure` for several faults. A typo in a `Plan:` line or a plan that is not
  `ready` would otherwise be silenced forever, while nothing ever clears it.
- **Read only.** *Why it matters:* `fleet-stalled` dispatches, rebases and comments on
  nothing (plan 0060). `fleet-watch`'s owner-met cache, which
  `_plan_dependency_block` writes when given a `plan_id`, gates dispatch. A
  helper that wrote it from a PR head would let fleet-watch trust a check that
  ran against unmerged text.
- **A real failure outranks a hold.** *Why it matters:* a broken build behind a hold is
  still broken, and once the hold clears it would otherwise surface with no
  page.
- **Don't change who counts as the reviewer.** *Why it matters:* `FLEET_REVIEWER` and the
  rest of the classification are plan 0060's, and a PR that only `rev2bot` has
  reviewed is correctly `unreviewed`.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_pr_hold.py tests/test_stalled.py` passes with
   `pytest-randomly`.
2. A full `pytest` run shows no new failures.
3. `python3 bin/fleet-stalled --dry-run` against the live forge prints a report.
   Paste it in the PR body with the counts of `held` and `red`.

## 5. Handoff

- Paste the DoD 3 output.
- Plan 0169 calls `pr_hold(forge, repo, sha)`. Do not rename it or change its
  signature without changing 0169.

## 6. Resources

- `bin/fleet-stalled` (`classify_pr`, `commit_state`, `STATES`); `bin/fleet-deps`
  (`_own_latest`, `CONTEXT`, `decide`, `_decide_plan`'s `pending` descriptions);
  `bin/fleetforge.py` (`get_commit_status`, `list_statuses`).
- Plans 0060, 0107, 0152 (abandoned), 0159; ADR-0019; the two reviews of
  eunomia#1140.
