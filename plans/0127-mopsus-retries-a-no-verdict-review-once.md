---
id: 0127-mopsus-retries-a-no-verdict-review-once
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "SPEC.md Principle 4's exceptions gain ADR-0021's case, with a Revisions entry; no event, lease or schema change (review-requeued already exists)"
paths:
  - "bin/mopsus"
  - "tests/test_mopsus_review_retry.py"
  - "docs/mopsus.md"
  - "SPEC.md"
  - "plans/0127-mopsus-retries-a-no-verdict-review-once.md"
depends_on:
  - "path:docs/adr/0021-a-review-that-ended-without-a-verdict-is-retried-once.md"
---

# mopsus retries a review that ended without a verdict, once

## 1. Goal

When a reviewer ends without a `VERDICT` line, mopsus reruns that review round
once at the same head, without waiting for the owner. A second such stop at the
same head pages instead.

## 2. Deliverables

ADR-0021. Measured 2026-10-09 and re-read 2026-10-11: `review_attempt` holds two
`no-verdict` rows, deployplane#10 (ordinal 1, `claude-fable-5-1`) and eunomia#822
(ordinal 2, `claude-opus-5-5`). Each orchestrator log ends
`review-stopped detail=round 1: review dispatch failed … rounds=0`. Nothing
retried either. `bin/mopsus`'s `_HELD_QUERY` reads only
`outcome = 'quota' AND (ordinal = 1 OR ordinal IS NULL)`.

- **D1. The held queue reads `no-verdict` rows**, at any ordinal, beside `quota`
  rows. The rest of ADR-0016's path is reused: the head check, the one-at-a-time
  lock, the same reviewer, the resume request for a plan, `dispatch-review.py
  --post` for a PR with no orchestrator, and `review-requeued` before each retry.
- **D2. No probe for this kind.** A `no-verdict` row skips the model probe and the
  wait on a reset. It takes the next free retry slot.
- **D3. A limit of one for this kind.** One retry per repo, PR and head, and none
  when `review_retry_limit` is `0`. A second `no-verdict` row at that head
  escalates with a page naming the PR, the head, the reviewer and both session ids.
- **D4. Superseded only by the same reviewer.** A `no-verdict` row is settled by a
  later row at the same repo, PR and head **from the same reviewer**: a
  `review_attempt` row with the same `ordinal`, or a `review` row with the same
  `model` (the `review` table carries the model and the posting account, not the
  ordinal). A row from the other reviewer does not settle it.
- **D5. `quota` rows are read at any ordinal too.** ADR-0016 §1 as amended by
  ADR-0013 §4 says a usage-limit stop at any ordinal qualifies; the query still
  says ordinal 1.
- **D6. `docs/mopsus.md` and `SPEC.md`** (Principle 4's exceptions and a Revisions
  entry) describe the new case.

## 3. Boundaries

- **Don't treat the other reviewer's review as proof this one ran.** On
  deployplane#10 rev2bot's review landed two seconds after revbot's stop, at the
  same head. The existing "any later row at this head supersedes" rule would
  drop the retry every time, because with two reviewers there is always a later
  row. That is why D4 compares ordinals.
- **Don't retry more than once**, because a reviewer that produces no verdict
  twice on one commit is failing for a reason a third run will not change, and
  each run is a full review round of spend.
- **Don't probe the model first.** The probe exists to detect a reset after a
  usage limit (ADR-0016 §3). Here nothing ran out, so a probe would spend a
  request to learn nothing and delay the retry by `review_probe_minutes`.
- **Don't act on the orchestrator's `review dispatch failed` text.** ADR-0016 and
  ADR-0018 both refuse a reason string as evidence, since the same text appears
  for failures that must not be retried. The `review_attempt` row is the evidence.
- **Don't widen D5 beyond the query.** The probe, the limit and the escalation for
  `quota` stay exactly as plan 0090 built them; only which rows are read changes.
- **Don't post as the owner.** mopsus never writes `respawn` (ADR-0016 §6).

## 4. Definition of done

1. A `no-verdict` row at ordinal 2, with a later `review` row from the other
   reviewer's model at the same head, is retried. Prove the test fails under the old "any later row"
   rule.
2. The same row, with a later `review` row from its own model, is not retried.
3. After one retry, a second `no-verdict` row at that head is not retried and
   pages once.
4. No model probe runs for a `no-verdict` row.
5. A `quota` row at ordinal 2 is held and retried as an ordinal-1 row is.
6. `review_retry_limit = 0` retries nothing of either kind.
7. The full suite passes.

## 5. Handoff

Record how the two kinds share the lock and how their limits differ, and whether
the two rows of 2026-10-09 were already settled by the owner's respawns when this
landed, so nobody expects a retry of them.

## 6. Resources

The `paths` lease above. `tests/test_fleet_watch.py` is not leased; plan 0090's
precedent of importing its fixtures applies.
