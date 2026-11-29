---
id: 0132-the-review-loop-ends-when-every-configured-reviewer-approves
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the orchestrator's reading of posted reviews changes; no event, lease or CLI changes"
paths:
  - "bin/orchestrator"
  - "tests/test_orchestrator_multi_review_verdict.py"
  - "plans/0132-the-review-loop-ends-when-every-configured-reviewer-approves.md"
depends_on: []
---

# The review loop ends when every configured reviewer has approved, whatever the severity bar

## 1. Goal

The orchestrator calls a pull request approved only when **each reviewer
configured for that repository** has an APPROVED review at the head. A
reviewer that withholds, for a finding of any severity its bar counts, sends
the run to a fix round with that reviewer's findings.

## 2. Deliverables

### What is there now (`bin/orchestrator`, `head_outcome`, since #761)

- **Approved** means every account *that posted* at the head has an APPROVED
  latest review. An expected reviewer that posted nothing does not count
  against it.
- **Blockers** are the HIGH findings from every review at the head
  (`blocking_findings`). A non-approving review with no HIGH yields no
  blockers, and `review_loop` then stops with "verdict COMMENT … with no
  parseable blocking finding".

The owner named the rule on 2026-10-11: every agent reviewer approves, and
the loop must not hang on HIGH versus MEDIUM, because a repository's bar may
be MEDIUM. Two gaps remain against it.

1. **A reviewer can withhold for a MEDIUM and the loop stops, not fixes.**
   talos decides each verdict against the repository's `review_bar`
   (`fleet-config`, `high|medium|low`). At `medium`, a MEDIUM withholds, and the
   posted verdict is COMMENT with no HIGH in it. The orchestrator re-derives
   "blocking" as HIGH only, finds nothing, and stops.
2. **A missing reviewer reads as approved.** If rev2bot posts nothing (a stop, a
   usage limit, a forge error), revbot's APPROVED alone satisfies
   `head_outcome`.

*(Revised 2026-10-12.)* A third gap is not this plan's: `review_loop` read
"approved" off the newest review when `head_outcome` said otherwise
(eunomia#848 and #850). eunomia#865 fixed that by hand, and it is on `main`
(merge 4053e49, 2026-10-12; #865 replaced #859, which was closed unmerged).
Build on its `withholding_reviews` and `reviewer_accounts` helpers.

### Who posts what (revised after review, measured 2026-10-12)

The first review of this plan said ordinal 2 posts under `revbot` on a
critical repository. That was true until talos plan 0022 deployed. It is not
true now: the second reviewer posts its own verdict under `rev2bot` on every
repository. eunomia is critical, and eunomia#837, #847, #848 and #850 each
carry a `rev2bot` review at the head, with `Review-provenance-ordinal: 2` and
`Review-provenance-role: verdict`.

Two things in the tree still describe the old shape, and both stay correct to
handle:
- the `reviews_at` docstring ("or, on an autonomous repo, a second account's
  verdict"). **Correct it** to say the second reviewer posts as its own
  account on every repository, since talos plan 0022;
- `_shape_739()` in the tests, two reviews by `revbot` (one an
  annotation). Reviews of that shape still exist on old heads. **Keep that
  fixture and the tests that use it, unchanged.** See D3 for how its HIGH
  still reaches the fix round.

**D1. The expected reviewers come from configuration.** For the pull
request's position (`plan_reviewer` for a plans-kind PR, `code_reviewer`
otherwise, the same rule `dispatch-review` uses):
- read `fleet-models reviewers <repo> <position> --json` from this checkout's
  `bin/`;
- map reviewers **by their order in that list, not by ordinal number**.
  `fleet-models` never reuses an ordinal, so a re-added second reviewer is
  ordinal 3 and is still the second reviewer;
- the first maps to the `reviewer` role's account (`lib.agent_roles()`);
- the second maps to `FLEET_SECOND_REVIEWER_ACCOUNT`, default `rev2bot`. Plan
  0106 D1 adds that role to the table; use it if present, otherwise read the
  env key with that default;
- a third or later reviewer has no account. Stop the round with
  `reviewer <n> of <position> has no account`. Never drop it silently.

A position with one configured reviewer expects one account.

**Fail closed.** If `fleet-models reviewers` or `fleet-config get review_bar`
exits non-zero or prints something unparseable, the round stops with that
command and its exit code in the failure reason. It never falls back to
"the accounts that posted", which is the incident.

**D2. Approved means every expected account approved.**
`head_outcome(at_head, expected)` returns approved only when each expected
account's latest review at the head is APPROVED. A review at the head by an
account that is not expected never makes the round approved, and never blocks
it either. It is quoted in the log.

**D3. A reviewer that withholds sends its own findings to the fix round.** For
each expected account whose latest review at the head is not APPROVED, take
that review's findings **at or above the repository's `review_bar`**, read
with `fleet-config get review_bar --repo <repo> --json` from this checkout's
`bin/`. If that selects nothing but the review does carry findings, send all
of them: the reviewer withheld for something, and its own words are the best
evidence of what. Pass them verbatim, as `build_fix_prompt` does today. Only a
non-approving review with **no** parseable finding at all keeps today's stop.

Read findings from **every review that account posted at the head**, not only
its latest. On the old #739 shape the second reviewer's HIGH sits in an
earlier review by the same account, and it must still reach the fix round.

**D4. A missing reviewer is a stop, not a fix round.** If an expected account
has no review at the head, the round is not approved and no fix session is
started, because a fix cannot produce a missing review. Stop with a failure
reason naming the account, `round N: <account> posted no review at <sha>`.

*(Revised after review.)* mopsus retries only what left a `review_attempt` row
with outcome `no-verdict` or `quota` (plan 0127), and it refuses to act on
reason strings. So a stop or a usage limit is retried by it, and a post that
never landed (dispatch-review exited 0) is **not**. That case waits for the
owner's `respawn`. Say so in the failure reason: `… — respawn to re-review`.
Do not add a mopsus classification here.

**D5. The bound is unchanged.** `review_bound(repo)` still caps the rounds.
When it is exhausted with a reviewer still withholding, the failure reason
names which accounts still withhold and how many findings each has open.

**D6. Tests in `tests/test_orchestrator_multi_review_verdict.py`:**
1. both expected accounts APPROVED → approved;
2. revbot APPROVED, rev2bot COMMENT with a HIGH → a fix round with rev2bot's
   HIGH;
3. bar `medium`: revbot APPROVED, rev2bot COMMENT with only a MEDIUM → a
   fix round with that MEDIUM (today this stops);
4. bar `high`: a withholding review carrying a HIGH and two MEDIUMs sends the
   HIGH only;
5. a withholding review whose findings are all below the bar sends all of
   them;
6. revbot APPROVED and **no** rev2bot review → not approved, no fix
   session, and the reason names rev2bot;
7. one configured reviewer, APPROVED → approved, and rev2bot is not expected;
8. an APPROVED review from an unexpected account does not approve the round;
9. the bound exhausted → the reason names the withholding accounts;
10. the #739 shape (`_shape_739()`: two reviews by `revbot`, the HIGH in
    the earlier one) with one configured reviewer → a fix round that carries
    that HIGH;
11. `reviewers --json` returns ordinals 1 and 3 → the expected accounts are
    still the reviewer account and `rev2bot`;
12. `fleet-models reviewers` exits 3 → the round stops, naming the command,
    and nothing is approved;
13. three configured reviewers → the round stops with `reviewer 3 of … has no
    account`.

The existing tests in this file pass **unchanged**. If one has to change, say
which and why in the PR body. A regression guard is never rewritten to fit.

## 3. Boundaries

- **The wrapper still never approves and never rejects.** *Why it matters:*
  `review_loop`'s docstring. It reads verdicts the reviewers posted. This plan
  changes *whose* verdicts are required and *which findings* go to the fix
  session. It adds no judgement of its own.
- **Do not decide severity in the orchestrator.** *Why it matters:* talos
  already applied the bar when it chose APPROVED or COMMENT. Re-deriving
  "blocking" here as HIGH-only is the defect. The bar is read only to choose
  which of a withholding reviewer's findings to hand over, and D3's fallback
  sends them all, so the choice can never hide the reason.
- **Do not skip a review here.** *(Amended 2026-10-12.)* The loop keeps
  calling the dispatcher every round, as it does today. *Why it matters:* the
  owner's rule is that a reviewer with a verdict at an unchanged head is not
  asked again. talos plan 0027 does that inside the dispatcher, which then
  spawns nothing and exits 0. A second skip here would be a second definition
  of "already reviewed", and the two would drift.
- **Keep the round bound.** *Why it matters:* MEDIUMs are filed as follow-ups
  on a `high`-bar repository precisely so that review does not go on for ever.
  A `medium` bar is the owner's choice to spend more rounds, and the bound is
  still what ends them.
- **A missing review is never fixed by an implementer.** *Why it matters:* a
  fix session told "rev2bot posted nothing" has nothing to change. It would push
  an empty or invented commit and burn a round.
- **Read reviewers and the bar from this checkout's `bin/`, not the pin.** *Why
  it matters:* the orchestrator already runs from the pin, and these are its
  own repository's programs. They are not cross-repo calls and need no
  call-site evidence (ADR-0022).

## 4. Definition of done

1. D6's thirteen cases and the full suite pass.
2. **Prove the alarm:** restore HIGH-only blockers and watch case 3 fail.
   Restore "accounts that posted" and watch case 6 fail. Put both back, and
   record each failure in the PR body.
3. The PR body quotes, for one real pull request with two reviews at its head,
   what the new `head_outcome` returns: the expected accounts, each one's
   verdict, and the findings selected.

## 5. Handoff

Tell the owner which repositories have a `review_bar` other than `high`, since
those are where fix rounds will now run for MEDIUMs. Also say that the forge
rule should whitelist exactly the configured reviewers, so the owner's
approval cannot stand in for one of them. That is a protection change, made
with `forgejo-set-dual-review.sh`.

## 6. Resources

- `bin/orchestrator`: `reviews_at`, `head_outcome` (~2580), `parse_findings`,
  `blocking_findings`, `review_loop`, `build_fix_prompt`, `review_bound`;
- `bin/fleet-models reviewers`, `bin/fleet-config get review_bar`;
- eunomia#761 (the multi-review reader this extends); plans 0106 (roles), 0127
  and 0131 (the stopped-review retry); talos plan 0022 (rev2bot posts its own
  verdict);
- the incident: hosttools#62 merged with rev2bot's HIGH standing, 2026-10-11.

*(Amended 2026-10-12.)* eunomia#865 is merged, so nothing waits on it. Plan
0127 (eunomia#837) is still open and also leases `bin/orchestrator`. It
changes `bin/mopsus` and the retry path, not `head_outcome` or `review_loop`.
**Do not wait for it.** Build on `main` as it is, and rebase if #837 merges
first.

Plan 0133 (eunomia#852) is a different answer to a neighbouring question:
where a fix lands when one reviewer has approved. This plan does not depend on
it. eunomia#865 and hosttools#78 (both merged) answer that question by
pushing to the same branch, because a pull request one reviewer withholds on cannot merge.
