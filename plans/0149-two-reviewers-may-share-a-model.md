---
id: 0149-two-reviewers-may-share-a-model
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: mopsus settles a no-verdict review_attempt by the stopped reviewer's own account instead of its model, and fleet-meet stops refusing two reviewer approvals that carry one model. No event, lease or table changes."
paths:
  - "bin/mopsus"
  - "bin/fleet-meet"
  - "tests/test_mopsus_review_retry.py"
  - "tests/test_fleet_meet.py"
  - "docs/mopsus.md"
  - "docs/change-management.md"
  - "plans/0149-two-reviewers-may-share-a-model.md"
depends_on:
  - "path:docs/adr/0024-no-review-requires-a-named-model.md"
---

# Two reviewers may run the same model

## 1. Goal

Both reviewer ordinals can be configured with the same runner, so two fresh
instances of one model review the same pull request independently, and nothing
in eunomia breaks or refuses because they share a model (ADR-0024).

## 2. Deliverables

### What is true on `main` today (2026-10-21)

- `bin/mopsus` `_not_superseded_review_attempts` settles a `no-verdict` row by a
  later `review_attempt` with the same ordinal, or by a `review` row at the same
  head with the same **model** (`sql += " AND model IS ?"`). With both ordinals
  on one model, the other reviewer's review settles this reviewer's stop: the
  stop leaves the held queue, is never retried, and the pull request waits for
  an approval that never comes, with no page. ADR-0021 §4 forbids exactly that.
- `bin/fleet-meet` `approval_by_the_reviewers` refuses a lane whose two
  reviewer approvals carry one model (`the reviews carry the same model`), a
  rule from plan 0138 and ADR-0013 §4 that ADR-0024 withdraws.
- `docs/change-management.md` C3 reads "approved at its head by two reviewers
  on different models".
- `bin/fleetlib.py` `agent_roles()` names the `reviewer` (ordinal 1) and
  `second_reviewer` (ordinal 2) accounts.

### D1. mopsus settles a stopped review by its own account

A `no-verdict` row at ordinal N is settled by a later `review_attempt` at the
same repo, PR and head with ordinal N (as today), or by a `review` row at that
head whose `reviewer` is ordinal N's account, with `dismissed = 0` and
`stale = 0`. Ordinal 1 or NULL is `agent_roles()["reviewer"]`; ordinal 2 is
`agent_roles()["second_reviewer"]`. The `model` column plays no part. How a
`quota` row is settled is unchanged (ADR-0016 §2).

### D2. fleet-meet accepts two approvals from one model

`approval_by_the_reviewers` no longer compares the reviews' models. Every other
check stands: both accounts, `APPROVED`, at the head, provenance `head=` and
`tools=none`. The finding records each review's model (`read_models`, in
`read_by` order), so two instances of one model can be compared later.

### D3. Docs

- `docs/mopsus.md`: the settling rule for `no-verdict` names the account, not
  the model.
- `docs/change-management.md` C3: "approved at its head by both reviewer
  accounts"; the model is recorded, not compared.

### D4. Tests

- `tests/test_mopsus_review_retry.py`: both ordinals with one model, a
  `no-verdict` row at ordinal 2 and a later `review` row from the ordinal 1
  account: the row is held and retried. The same with a later `review` row
  from the ordinal 2 account: settled. A row from its own account with
  `dismissed = 1`: not settled. Show the first test fails when the match goes
  back to `model`.
- `tests/test_fleet_meet.py`: both reviewers approved at the head with
  `tools=none` and one model: the lane runs and records both models. The
  existing same-model refusal test is removed, not skipped.

## 3. Boundaries

- **Do not identify a reviewer by its model anywhere in this change**, because
  ADR-0024 §4 makes ordinal and account the identity; the model is a record.
- **Do not change the `quota` settling rule**, since that is ADR-0016's and
  ADR-0024 does not amend it.
- **Do not change the `fleet-models` rows here**, because which runner fills a
  position is the owner's configuration, set after this merges.
- **Do not edit `SPEC.md`**, because nothing in the specification moves.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_mopsus_review_retry.py tests/test_fleet_meet.py`
   passes with `pytest-randomly`.
2. `git grep -n -i "same model" bin/` shows no check that compares reviewer
   models. Record the output.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- Whether any live `review_attempt` row changed from settled to held when D1
  landed (a read of `fleet.db`, recorded).
- That the owner can now set both reviewer ordinals to one runner.

## 6. Resources

- ADR-0024; ADR-0021 §4 as amended; plan 0131 (abandoned; its D1 is this D1,
  without the `quota` change); plan 0138.
