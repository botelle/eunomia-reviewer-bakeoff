---
id: 0168-a-usage-limit-stop-is-settled-by-its-own-reviewer
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: changes which review_attempt rows mopsus treats as settled (ADR-0028 §1); no event, lease, table or config change"
paths:
  - "bin/mopsus"
  - "tests/test_mopsus_quota_settle.py"
  - "tests/test_mopsus_review_retry.py"
  - "docs/mopsus.md"
  - "plans/0168-a-usage-limit-stop-is-settled-by-its-own-reviewer.md"
depends_on:
  - "path:docs/adr/0028-a-reopened-usage-limit-drains-the-reviews-it-stopped.md"
---

# A usage-limit stop is settled only by its own reviewer, so the held review queue is no longer empty

## 1. Goal

mopsus's held review queue contains every `quota` stop whose own reviewer has
not since reviewed that head. A review posted by the other reviewer no longer
hides the stop.

## 2. Deliverables

### What is true today (measured 2026-10-27 on opshost)

- `review_attempt` holds 30 `quota` rows from 2026-10-20 to 2026-10-27, all at
  ordinal 1 (revbot on `claude-fable-5-1`). **Every one** has a `rev2bot`
  review at the same head, posted in the same round.
- `_not_superseded_review_attempts` drops a `quota` row when *any* `review` row
  exists at the head (ADR-0016 §2 as first written). The row never reaches
  `held_review_queue`, so the queue is empty. `review_retry_sweep` returns
  before probing, so nothing is logged and nothing pages.
- The ledger has 3 `review-requeued` events, ever, and all are `no-verdict`.
  No `quota` stop has ever been retried. On the 2026-10-27 reset the owner
  dispatched about 20 by hand.
- Plan 0149 already settles a `no-verdict` row by its own ordinal's account
  (`roles["second_reviewer" if ordinal == 2 else "reviewer"].account`, live and
  not dismissed or stale). Plan 0131 proposed the same fix for `quota` and was
  abandoned on 2026-10-11 over premises that 0149 later corrected. Its D1 and
  D2 are what this plan builds.

### D1. One settling rule for `quota` and `no-verdict`

In `_not_superseded_review_attempts`, a `quota` row is settled exactly as a
`no-verdict` row is now: by a later `review_attempt` at the same repo, PR, head
**and ordinal**, or by a live (`dismissed = 0`, `stale = 0`) `review` row at that
head from that ordinal's account. Remove the `same = row["outcome"] == NO_VERDICT`
special case rather than adding a second one. A `budget` row follows the same
rule.

### D2. The forge-side check follows the same rule

`held_review_queue` currently skips a non-`no-verdict` row when the newest
review at the head is the primary reviewer's. Make it skip any row, whatever
its outcome, only when that row's **own** reviewer has a review at the head.
Read that from the forge's reviews at the head (`orch.reviews_at`, which
already excludes dismissed and stale reviews), not just the newest one,
because with two reviewers the newest says nothing about the other.

This **adds** a forge-side settle for `no-verdict` rows, which today skip the
check entirely. It is the same rule ADR-0021 §4 already states, applied on the
forge as well as in `fleet.db`, and D4 tests it.

### D2b. What else reads these rows: `review_stop_sweep`

`review_stop_sweep` iterates `_not_superseded_review_attempts(db, ("quota",))`
and calls `fquota.close` for each row, so D1 also hands it about 30 rows it
never saw. `fquota.close` refuses evidence dated at or before the scope's last
`opened_at`, and refuses evidence that has already closed it. So a stop older
than the last reopening closes nothing. A stop newer than that does close the
`model:` gate, which is the intended behaviour for a real new stop. Leave
the sweep's code alone. Pin both cases with a test.

### D3. `docs/mopsus.md`

State the settling rule once, for every outcome, citing ADR-0028 §1.

### D4. `tests/test_mopsus_quota_settle.py`

With a temporary `fleet.db` and a stubbed forge:

- a `quota` row at ordinal 1 plus a `rev2bot` (second-reviewer) review at the head
  → **held**. This is the 2026-10-27 case, and it must fail on today's code.
- the same row plus a live review by the ordinal-1 account → settled;
- the same row plus a **dismissed** or **stale** ordinal-1 review → held;
- a later `review_attempt` at the same head, ordinal 2 → held; ordinal 1 →
  settled;
- a `quota` row at ordinal 2 plus an ordinal-1 review → held;
- a `no-verdict` row whose own reviewer has a review on the forge at the head
  (but no `review` row in `fleet.db` yet) → settled (D2's new check). Its other
  behaviour is unchanged. Edit an existing test in
  `tests/test_mopsus_review_retry.py` only where it pinned the old any-review
  rule for `quota`, or the missing forge check for `no-verdict`, and say which
  in the PR body;
- `review_stop_sweep` over an unhidden `quota` row stopped **before** the gate's
  last `opened_at` → the gate stays open; one stopped **after** it → the gate
  closes (D2b).

## 3. Boundaries

- **Don't change what a retry does, only which rows qualify.** *Why it matters:* the probe,
  the lock, the limits and the pages belong to plans 0090, 0127 and 0146, and
  plan 0169 changes the drain. Doing both here would make a regression in one
  look like the fix for the other.
- **Don't identify a reviewer by its model.** *Why it matters:* ADR-0024 lets both ordinals
  run one model, and a backfilled `review` row has a NULL model. The ordinal and
  the posting account are the identity.
- **Don't hard-code `rev2bot` or `revbot`.** *Why it matters:* the accounts are role
  configuration (`lib.agent_roles()`), and a rename must not reopen this bug.
- **Don't treat a dismissed or stale review as settling.** *Why it matters:* the forge has
  withdrawn its verdict at that head, so for the reviewer it is as if no review
  had run.
- **Don't edit `SPEC.md`.** *Why it matters:* ADR-0028's spec change goes through its own
  `docs` pull request (ADR-0014), and this rule is not in the spec.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_mopsus_quota_settle.py tests/test_mopsus_review_retry.py`
   passes with `pytest-randomly`. The first D4 case fails when D1 is reverted
   (`prove-the-alarm`), and the PR body says so.
2. A full `pytest` run shows no new failures.
3. Read-only check against the live `~/dev/.fleet/fleet.db`:
   `_not_superseded_review_attempts()` returns the rows above whose only review at
   the head is `rev2bot`'s (at least rowids 84 and 86, unless they have since been
   reviewed). The PR body records the count.

## 5. Handoff

- Record the before/after count from DoD 3 in the PR body.
- Once this is on the pin, the existing one-an-hour sweep starts retrying.
  That is expected. Plan 0169 is what makes it drain.

## 6. Resources

- `bin/mopsus`: `_not_superseded_review_attempts`, `held_review_queue`,
  `NO_VERDICT`, `BUDGET`; `bin/orchestrator`: `reviews_at`, `verdict_at`.
- ADR-0016 §2, ADR-0021 §4 (as amended by ADR-0024), ADR-0028 §1; plans 0131 (abandoned) and
  0149.
