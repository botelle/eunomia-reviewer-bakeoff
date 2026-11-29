---
id: 0015-ignition-gate
status: draft
repo: operator/eunomia
zone: public
tier: 3
spec_impact: none
paths: ["bin/fleet-watch", "bin/fleetlib.py", "bin/fleet-plan", "docs/plan-dispatch.md", "tests/test_ignition_gate.py", "tests/test_fleet_watch.py", "plans/0015-ignition-gate.md"]
depends_on: [0004-plan-dispatcher]
---

# Ignition needs evidence on the plan

## 1. Goal
A merged `status: ready` plan dispatches only when three things are
true of the tree that was actually merged — a reviewer approved *that* tree, no
question it raised is still open, and its declared effect on `SPEC.md` is
covered by its own lease.

What a passing gate then *dispatches* is `plans/0016-independent-test-lane.md`.

## 2. Deliverables

### The gate — three checks

Issued concurrently, every failure reported in one message rather than one per
cycle.

### (a) Reviewed — at the head SHA that was merged, not the SHA on `main`

An `APPROVED` review from the reviewer account whose `commit_id` equals the
**merged tree**, resolved from `merge_commit_sha` — *not* from `head.sha`.

`head.sha` is a moving pointer, not a record. Forgejo's PR converter populates
it from the **live tip of the head branch whenever that branch still exists**,
falling back to `refs/pull/N/head` only once the branch is gone — and this fleet
keeps merged branches (`feat/split-fleet-tokens` from #50 and
`fix/round7-plan-defects` from #53 are both still on origin). So any post-merge
push to the branch, including from a stale worktree, moves `head.sha`, no review
matches, and the gate refuses the plan "naming both SHAs" while sending the
operator after a discrepancy that is an artefact of the field.

Resolve it from the merge instead: when `merge_commit_sha` names a merge commit,
the tree that was reviewed is its **second parent**; for a squash or a
fast-forward, `merge_commit_sha` itself is that content. Both are immutable once
written.

Not the commit on `main`: a merge commit or a squash writes a *different* SHA
there, so `commit_id == <sha on main>` is false for every non-fast-forward
merge — a gate written that way refuses every plan while naming two SHAs that
can never match. A review's `commit_id` is the PR head at review time, and the
PR head at merge is the only SHA the two can share.

Nor `official: true`. Measured across six rounds on eunomia #42: `official`
tracks the reviewer's *most recent* review, not a review at head — 1877 was
official while sitting on `a9cfb750`, which was not head.

A field for this **does** exist, and an earlier draft of this plan wrongly said
none did: Forgejo reviews carry **`stale`**, which flips on a head push and
clears for reviews at the new head, and `bin/fleet-reviews:178` already stores
it. Observed on this very PR — review 1908 on `6717cfaf` reads `stale: true`
while 1927 at head reads `stale: false`. The `commit_id` comparison stays the
check anyway, because it names the exact tree rather than a flag relative to a
moving head; `stale` is corroboration, not the mechanism.

**And "an APPROVE exists at that SHA" is not "the reviewer approves that SHA".**
`bin/fleet-reviews:65` records that Forgejo keeps `state=APPROVED` on a dismissed
review and sets a `dismissed` flag — which is why its own approval count at line
200 is `APPROVED AND NOT dismissed`. A human-dismissed approval would satisfy a
naive check. Two reviews at one SHA are possible too — a comment round, then a
re-review with no push between — and this plan gave no ordering rule. So the
check reads **the reviewer's latest, non-dismissed review at that SHA**, and that
one review decides: APPROVED passes, anything else refuses.

**Finding the plan's PR is part of this deliverable, not an assumption — and
it is the LAST commit to touch the plan, not the first.** `marked_pr` is the
wrong lookup: it finds *implementer* work PRs carrying `Plan: <id>`, and a plan
PR carries no marker. And the *introducing* PR is not the one that made the plan
dispatchable: every plan on `main` from 0009 to 0015 arrived as `status: draft`,
the flip to `ready` is a later change, and on an ignition repo that is a second
PR. Plans are amended after introduction too — `a2b9174` rewrote 0012 and 0013
post-merge. Binding to the introducing PR would let an APPROVE on the original
draft satisfy this check for a plan whose body a later PR replaced, which is the
"approval of an earlier tree" this gate exists to refuse.

The lookup cannot go through the commits-by-path API. That endpoint is
`git rev-list main -- <path>` with default history simplification, and a clean
merge commit is TREESAME to its first parent, so the merge that landed the plan
does not appear in it at all.

So go the other way: **list merged pull requests newest-first and take the first
whose changed files include `plans/<id>.md`** (`/pulls/{n}/files`). That is the
PR whose head is the tree to check, it works for merge-commit, squash and
fast-forward alike, and it does not depend on how history is simplified. Bound
the scan the way `FLEET_PR_PAGE_CAP` bounds the existing one; if no PR in that
window touched the file, refuse and say so rather than widening silently. A squash or fast-forward
merge makes that SHA the commit on `main` itself, which the same match still
finds. If no PR matches, the plan reached `main` by some path this gate cannot
audit — refuse and say so.

**State the residual honestly:** an approval at the merged head proves the
reviewed tree equals the *branch* tree, not that it equals `main` after the
merge. Only `block_on_outdated_branch` would close that, and it is off. Say so
rather than implying the check is stronger than it is.

### (b) No question left open — with a producer that actually exists

A question posted on the plan's PR refuses ignition until it is resolved —
**and a question is bound to the SHA it was asked at.**

Resolution is an `answer:` from `FLEET_OPERATOR_UID` newer than the question.
That is the only path — see the paragraph on silence below.

Plan 0009's `fleet-ask` could not be that producer: it was called by a *running*
orchestrator and posted to the marked work PR, which does not exist before the
first dispatch. **0009 is abandoned as of 2026-09-13** — a post-dispatch question
is a failure, and a failure reaches the human through mopsus with a handle. This
plan's `depends_on` edge to it is removed with it; by the argument in this very
paragraph the edge was never load-bearing. A gate whose producer never fires is the "test that could not
fail" shape this plan argues against, so the producer is named — **and named as
an external prerequisite, because it is not in this lease**:
`revbot`'s review prompt must emit a `question:` line on the plan PR when
it is blocked. ADR-0003 §1 records that review dispatch is
`~/agent/dispatch-review.py`, which lives outside this repository and is
unversioned, so nothing under `paths` can change it and no test under `tests/`
can assert it. This plan therefore promises **the reader**, and lists the
producer alongside oracle row 21 as a prerequisite someone must land elsewhere.
Until they do, the check is inert — stated here rather than discovered by a gate
that never fires.

**Resolution is by the human, never by the reviewer's silence.** An earlier
revision said a later review at a newer head that does not repeat the question
resolves it. That is unsound: each review round is a fresh session with no
memory of the last, so a question going unmentioned is evidence of nothing. Only
an `answer:` from `FLEET_OPERATOR_UID` clears it — the human is the one stateful
party in the loop. The post-dispatch analogue is **mopsus**: after ignition a
question is a failed run, and the brief plus its handle is how it reaches a
person.

### (c) SPEC impact declared, and covered by the plan's own lease

`spec_impact` is required front matter: `none`, or a description of what moves.

**The check is that the plan's `paths` cover the files the declaration implies
— not that the named thing already exists.** The earlier formulation ("the named
target must resolve on `main`") refused its own motivating case: plan 0014
declaring `session-killed` names an event that by definition is *not yet* on
`main`, because adding it is the point.

The real #42 defect was a lease gap, and a lease gap is checkable before a line
is written: 0014 needed `SPEC.md` and **both** copies of `EVENT_TYPES`
(`bin/fleet-emit:36`, `bin/fleet-events:32`), and its `paths` covered none of
them until review round 3 and round 5 found it.

**For the check to catch that, the mapping has to be specified — `spec_impact` is
free text.** A rule of "names a SPEC section → `paths` must include `SPEC.md`"
would ship a `SPEC.md`-only check while this plan and the ADR claim it covers the
`EVENT_TYPES` gap. So the mapping is:

| a declaration naming… | requires in `paths` |
|---|---|
| a SPEC section | `SPEC.md` |
| an **event type** | `SPEC.md`, `bin/fleet-emit` **and** `bin/fleet-events` — both copies, which is the 0014 defect exactly |
| a lease or ledger shape | `SPEC.md` and `bin/fleetlib.py` |

Unrecognised text is **not** silently a pass: it refuses, naming what it could
not map. A free-text field that quietly satisfies a gate is the shape this whole
plan exists to refuse.

`bin/fleet-plan` learns `spec_impact` as a lintable key so a missing declaration
fails at plan time rather than at ignition.

Per ADR-0003 this remains the **advisory** ask. The authoritative
"has an architectural decision moved?" gate lives at pull-request time, where a
diff exists; ADR-0003 rules `fleet-watch` out of it explicitly, because at
dispatch the implementer has not run.

## 2b. What a passing gate dispatches

Two lanes in parallel — an implementation lane and an independent test lane that
holds no repository and no credential. That is **`plans/0016-independent-test-
lane.md`**, split out of this plan: the gate is three API reads in
`fleet-watch`, while the dispatch topology changes the lease model, the cap and
adds a provider. Keeping them in one plan produced five review rounds of drift
between files that all had to agree.

This plan is done when the gate refuses or passes correctly. What a pass then
spawns is 0016's.

## 3. Boundaries

- **This gate reads evidence and grants nobody authority.** revbot still
  cannot merge, so an APPROVE alone ignites nothing. Do **not** implement it by
  returning the reviewer to any approvals whitelist — that is the self-forgeable
  shape `main_is_protected()` refuses, and the two checks would contradict.
- **Branch protection and this gate answer different questions.** Protection
  answers *who may write `main`*: on an ignition repo the approvals whitelist is
  humans-only with `required_approvals: 1`, because a two-approval rule with one
  human on the whitelist is unsatisfiable.
- **Fail closed, but never conflate "no" with "could not tell".** An unreadable
  review list, a 5xx, an `EHOSTUNREACH`, a token that lost its scope — none is a
  missing approval. They take the one-shot page path.
- **Bind authorisation to numeric ids, never display names.**

## 4. Definition of done

Gate:
- An APPROVE at a SHA other than the merged PR's `head.sha` → refused, naming
  both; an APPROVE **at** that head with a merge commit on `main` → **passes**
  (the case the earlier formulation could never satisfy).
- REQUEST_CHANGES at the merged head → refused.
- The plan-PR lookup resolves for a merge-commit merge, a squash and a
  fast-forward; no match → refused with that reason.
- An unanswered `question:` → refused even with a valid approval. The test
  asserts **the reader**: given a `question:` comment and no newer `answer:`,
  the gate refuses. It cannot assert the producer — that is
  `~/agent/dispatch-review.py`, outside this repository and unversioned — so the
  producer is listed in §6 as an external prerequisite, and until it lands this
  check is inert by construction rather than by a test that cannot fail.
- A plan whose `spec_impact` names a SPEC section while its `paths` omit
  `SPEC.md` → refused. A plan declaring an addition that is *not yet* on `main`,
  with `paths` covering it → **passes**.
- `fleet-plan lint` fails a plan with no `spec_impact`.
- 403/401/HTTP 0/5xx → "not determinable", paged, never rendered as refused.
- All failures reported in one message; the three checks issued before any is
  awaited.

## 5. Handoff
Record what the first real refusal was, and whether the operator could act on
the message without opening the PR. That is the whole test of whether reporting
all three failures together was worth the code.

## 6. Resources
- lease: the `paths` above. `bin/fleet-watch` is shared with 0013 and
  `bin/fleetlib.py` with 0012/0013/0014 — **sequenced, not concurrent.**
- **Not blocked on oracle row 21.** The gate is three API reads and a lint key;
  the Gemini dependency belongs to `0016-independent-test-lane`, which this plan
  dispatches but does not contain. Splitting them is what freed this one to
  land.
