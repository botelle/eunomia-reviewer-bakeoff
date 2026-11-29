---
id: 0131-a-stopped-review-is-settled-by-its-own-reviewer
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: changes which review_attempt rows mopsus treats as settled; no event, lease or schema change"
paths:
  - "bin/mopsus"
  - "tests/test_mopsus_review_retry.py"
  - "docs/mopsus.md"
  - "plans/0131-a-stopped-review-is-settled-by-its-own-reviewer.md"
depends_on:
  - 0127-mopsus-retries-a-no-verdict-review-once
repairs: [0127-mopsus-retries-a-no-verdict-review-once:scope]
---

# A stopped review is settled only by its own reviewer, whichever way it stopped

*(Abandoned 2026-10-11, before dispatch. Reviews 4343 and 4344 (eunomia#846)
found it rested on two wrong premises: that ADR-0013 lets two reviewers share a
model, and that eunomia has no second-reviewer role, which plan 0106 added. The
cause of the stops it addressed is removed in talos plan 0026.)*

## 1. Goal

mopsus decides whether a stopped review still needs a retry by asking whether
*that reviewer* has since run at that head. It asks the same question for a
usage-limit stop as for a no-verdict stop, and it identifies the reviewer by
ordinal and posting account, never by model.

## 2. Deliverables

ADR-0021 §4 as amended 2026-10-11. The findings are reviews 4301 and 4302 on the
plan 0127 PR (eunomia#833). Read against the plan 0127 implementation at
`030fc126` (eunomia#837), which must be on `main` before this starts:

- `_not_superseded_review_attempts` settles a `no-verdict` row by a later
  `review_attempt` with the same ordinal, or a `review` row with the same
  **model**. Two reviewers configured with one model settle each other, and a
  `review` row with a NULL model never settles anything.
- A `quota` row is now read at any ordinal (0127 D5), but its settling rule is
  unchanged: any later row at the head. With two reviewers the other one's
  review is always later, so a `quota` stop at ordinal 2 is read and then
  dropped.
- `held_review_queue` skips the forge-side "newest review is the primary
  reviewer's" check for `no-verdict` rows only. A `quota` row at ordinal 2 is
  dropped there as well.

- **D1. One settling rule for both outcomes.** A stopped row at ordinal N is
  settled only by a later row at the same repo, PR and head from the same
  reviewer: a `review_attempt` row with ordinal N, or a `review` row whose
  `reviewer` account is that ordinal's. Ordinal 1 (or NULL) is the reviewer
  role's account from `lib.agent_roles()`. Any other ordinal is any reviewing
  account that is not that one.
- **D2. The forge-side check follows the same rule.** In `held_review_queue`, a row
  is dropped as already reviewed only when the review at the head was posted by
  that row's own reviewer, for `quota` and `no-verdict` alike.
- **D3. `docs/mopsus.md`** states the rule once, for both outcomes.

## 3. Boundaries

- **Don't identify a reviewer by its model.** ADR-0013 lets a repository configure
  both reviewer ordinals with one model, and a `review` row ingested without a
  provenance line has a NULL model, so the model is neither unique nor always
  present. The posting account and the ordinal are.
- **Don't name the second reviewer's account in `bin/mopsus`.** It is talos
  configuration (talos plan 0022), and eunomia's role table has only the
  primary reviewer. "Not the primary reviewer's account" is true whatever the
  second account is called, and survives a rename.
- **Don't change what a retry does**, only which rows qualify. The lock, the
  probe for `quota`, the two limits and the pages are plan 0090's and plan
  0127's, and both have tests that pin them.
- **Don't treat a dismissed or stale review as settling**, because a review the
  forge dismissed did not leave a verdict at that head. The `review` table
  carries `dismissed` and `stale`; a settling row has both zero.
- **Don't edit `SPEC.md` here.** Nothing in the specification moves, and ADR-0014
  routes a specification change through a `docs` pull request.

## 4. Definition of done

1. Two reviewers with the same model: a `no-verdict` row at ordinal 2 with a later
   `review` row from the primary account at the same head is retried. Prove the
   test fails when matching goes back to the model.
2. A `quota` row at ordinal 2 with a later `review` row from the primary account is
   held and retried, in the database path and in the forge-side check.
3. A `quota` row at ordinal 1 with a later `review` row from the primary account is
   not retried, as today.
4. A later `review` row from the stopped row's own account with `dismissed = 1` does
   not settle it.
5. The full suite passes.

## 5. Handoff

Record the rule as one sentence, and whether any live row in `review_attempt`
changed from settled to held when this landed.

## 6. Resources

The `paths` lease above. Plan 0127's implementation leases the same three files,
so this runs after it, which `depends_on` holds.
