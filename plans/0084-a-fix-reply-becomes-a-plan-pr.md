---
id: 0084-a-fix-reply-becomes-a-plan-pr
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-followups"
  - "docs/followups.md"
  - "tests/test_fleet_followups.py"
  - "plans/0084-a-fix-reply-becomes-a-plan-pr.md"
depends_on:
  - 0083-a-deferred-finding-is-triaged-on-a-schedule
  - "path:docs/measurements/followup-triage-accuracy.md"
---

# The owner's `fix` on a follow-up issue becomes a plan PR in that repo

## 1. Goal

A top-level `fix` from the owner on a triaged follow-up issue produces one plan
pull request in that issue's repo. The plan covers the items the triage marked
`holds`, is filed at `ready`, is reviewed like any plan, and is linked from the
issue. The owner's merge of that PR remains the only ignition.

## 2. Deliverables

Plan 0083 leaves `fix` recorded but unacted. This plan acts on it with the
machinery that already turns work into code: a plan on `main` at `ready`,
dispatched by the watcher, implemented, reviewed and merged. Nothing here
writes code.

- **D1. On `fix`** (same authorisation as 0083's verbs: top-level, newer than
  the latest triage comment, from `FLEET_OPERATOR_UID`), the next run:
  1. Refuses, with one comment on the issue, when the repo is not
     dispatchable: the broker's verdict is not `ok`, or the repo is not in the
     watcher's list. A plan there would never ignite.
  2. Picks the next plan id by sweeping `plans/` on **every** branch of the
     repo, not just `main`.
  3. Runs one session, with the same read-only tools and checkout as 0083,
     that drafts the plan from the `holds` items and their evidence, in the
     `docs/feature-plans.md` format. §3 Boundaries is required, and `paths`
     lists only files the evidence names.
  4. Runs `fleet-plan lint` on the draft. If it fails, it comments the lint
     output on the issue and files nothing.
  5. Opens the plan PR as implbot through the same helper sessions use
     (`forgejo-open-pr.sh`), with no `Plan:` marker, and a body naming the
     issue and the triage SHA. It then dispatches its review with
     `dispatch-review.py --post --no-followups` (an existing talos flag,
     `args.no_followups`, checked 2026-09-25). The review's findings stay
     on the plan PR, because a plan PR's deferred findings filed as a new
     follow-up issue would feed back into this loop.
  6. Comments the PR link on the issue.
- **D2. One plan PR per issue.** An issue whose triage comment links an open
  plan PR is skipped by both triage and `fix` until that PR closes. When the
  plan PR merges, the issue gets a comment and is closed, and the plan's own
  dispatch carries the work from there. **The owner's merge of the plan PR is
  the verb**: 0083's "never close without the owner's verb" holds, because a
  merge by `FLEET_OPERATOR_UID` is the owner deciding the items now live in a
  plan. The closing comment names the plan and says the items are tracked
  there, not fixed. A plan PR closed without a merge reopens nothing and
  closes nothing, and the issue returns to triage.
- **D3. `docs/followups.md`** gains the `fix` path.

## 3. Boundaries

- **Never merge, and never file a plan that is not `ready`-shaped.** *Why it
  matters:* merge is ignition, and the owner holds it. A plan filed at
  `ready` is the convention (`file-a-plan`), and lint at `ready` is what makes
  §3 load-bearing.
- **Draft from `holds` items only.** *Why it matters:* an `unclear` item has
  no evidence that it is still true. A plan built on it sends an implementer
  to fix what may already be fixed, which is the most common defect a filed
  plan has.
- **`paths` may name only files in the evidence.** *Why it matters:* the path
  lease is what stops two lanes writing one file, and a lease invented from
  prose collides with plans the drafter never read.
- **Do not start until 0083's accuracy is recorded.** *Why it matters:* a
  `holds` verdict that is wrong turns into a paid implementer session. The
  gate is the `path:` dependency on
  `docs/measurements/followup-triage-accuracy.md`. That file lands on `main`
  only in a reviewed PR that records 0083 §5's measurement, so "0083 is done"
  alone does not start this plan.

## 4. Definition of done

- `fix` on an issue with 2 `holds` and 1 `gone` item opens one plan PR whose
  body names the issue, whose plan covers the 2 `holds` items only, and which
  passes lint. A review is dispatched and the issue gets the link.
- A plan id taken on an unmerged branch is skipped (stub branches with
  `plans/0090-*` on one of them yield `0091`).
- A repo whose broker verdict is not `ok` gets one refusal comment and no PR.
- A draft that fails lint gets the lint output as a comment and no PR.
- A second `fix` while the plan PR is open does nothing.
- `python3 -m pytest tests/test_fleet_followups.py -q` passes under
  `pytest-randomly`.

## 5. Handoff

Record the first three plan PRs it opened: whether each passed review without
a HIGH, and whether the owner merged it.

## 6. Resources

- lease: branch `feat/0084-…`; paths above
- plan 0083 (verdicts, verbs, checkout, session)
- `docs/feature-plans.md`; `bin/fleet-plan lint`
- `~/bin/forgejo-open-pr.sh`; talos `dispatch-review.py --post`
- the broker: `~/run/forgejo-broker.sock` `/forgejo/protection/<repo>`
