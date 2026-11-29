---
id: 0138-an-autonomous-repos-lane-is-read-by-its-reviewers
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-meet's precondition on an autonomous repository also accepts the tool-less approvals of two distinct configured reviewers at the lane head (ADR-0019 §3-§4); on a critical repository it is unchanged. The findings document records which reader it was. No event, lease or table changes."
paths:
  - "bin/fleet-meet"
  - "config/meeting-findings.schema.json"
  - "tests/test_fleet_meet.py"
  - "plans/0138-an-autonomous-repos-lane-is-read-by-its-reviewers.md"
depends_on: []
---

# An autonomous repository's lane is read by its two reviewers

## 1. Goal

On a repository whose `autonomy` is `autonomous`, `fleet-meet` runs a lane
that both of the repository's code reviewers have approved at its head in
reviews made without tools, so the owner is not a step in every change there
(ADR-0019 §4). On a critical repository nothing changes.

## 2. Deliverables

### What is true on `main` today (2026-10-15)

- `bin/fleet-meet` `approval_by_the_human` accepts only an `APPROVED`,
  undismissed, non-stale review at the lane head by the `merger` role, never
  by an agent account. Every finding records `independent_reader: false`, and
  the schema pins that value (`"enum": [false]`, ADR-0006 §5).
- ADR-0019 §4 says that on an autonomous repository a `tests` pull request
  (under `tests/lane/**`, carrying `Tests-for:`) is approved by both §3
  reviewers (`revbot` and `rev2bot`) at the head, "each dispatched without
  shell or write tools". So under ADR-0019 a lane on an autonomous repository
  has its approval and still cannot be met without the owner (issue #826 §1).
- Every repository is `critical` today (`fleet-config get autonomy`,
  2026-10-15), so the conflict is not live yet. It becomes live the first
  time the owner makes a repository autonomous.
- `bin/orchestrator` `expected_reviewers(repo, position)` already names the
  accounts that must approve, by the order `fleet-models reviewers` gives. It
  returns ONE account when a repository has a single `code_reviewer` row,
  which is the default, and raises `Stop` when `fleet-models` cannot answer.
- Every review the dispatcher posts ends with a trailer of three lines, in
  this order: `Review-provenance: model=…; session=…; <extra fields>;
  same-session-as-author=…` (matching talos `post-review.py`'s
  `PROVENANCE_RE`), then `Review-provenance-ordinal: <n>`, then
  `Review-provenance-role: verdict`. The extra fields include `head=<sha>`
  and, since talos#172 (plan 0028, merged 2026-10-16, deployed to
  `~/agent` at `9d1d278`), `tools=none` or `tools=checkout`. Measured on
  eunomia#912's two reviews, 2026-10-16: `… head=14881e9c…;
  file-list=complete; model-source=configured; tools=none;
  same-session-as-author=…`.
- talos plan 0028 is built and merged (talos#172): the dispatcher reviews a
  lane pull request without tools whatever it is told.

### D1. The reviewers' read, on an autonomous repository only

`fleet-meet` reads the lane's repository's `autonomy` through `fleet-config`
(the same read `bin/fleet-record` makes). Unreadable is `critical`.

On `autonomous`, a lane also passes the precondition when
`orchestrator.expected_reviewers(repo, "code_reviewer")` returns **at least
two distinct accounts**, and for every one of them that account's latest
**verdict** on the lane pull request (its latest review whose state is
`APPROVED` or `REQUEST_CHANGES`; a later plain `COMMENT`, such as an
annotation, does not replace it):

- is `APPROVED`, not dismissed and not stale;
- has `commit_id` equal to the lane head read once in `read_lane`;
- ends with the dispatcher's trailer: the body's last non-blank lines are a
  contiguous block of lines each beginning `Review-provenance` (the trailer
  above), and that block holds exactly one line matching `PROVENANCE_RE`
  (copied into `fleet-meet` with a comment naming talos `post-review.py` and
  its commit), whose extra fields include `head=<that same sha>` and
  `tools=none`, each exactly once. A `Review-provenance` line anywhere above
  that trailing block is ignored, whatever it says.

The two reviews' `model=` values must differ (ADR-0019 §3: two independent
models). Fewer than two accounts, a `Stop` from `expected_reviewers`, or any review
failing a check means the reviewers' path does not pass that lane, with a
reason naming the account and the check. None of these is a host-level
failure (exit 1): the lane is `not_run` with that reason, and if no lane
passes by either path the run ends as today, exit 75 with no document.

`fleet-meet`'s module docstring and its exit-75 message say which approval
lets a lane run on each kind of repository, not only the human's.

The human's approval still passes on either kind of repository, as today.
On `critical` only the human's does.

### D2. The document says who read it

Each finding gains two optional properties (not in the schema's `required`
list, so a document written before this plan, such as `fleet-triage`'s test
fixtures, still validates): `reader`, `human` or `reviewers`, and
`review_ids`. For a lane passed by
D1, `read_by` is the reviewer accounts joined with `,` in
`expected_reviewers` order, `review_id` is the first reviewer's review id,
the new `review_ids` lists every reviewer's review id in the same order, and
`read_at` is the later submission time. A lane passed by the human has
`reader: human` and `review_ids` holding its one id.

`independent_reader` stays `false` for both. The reviewers also approve the
implementation on an autonomous repository, so ADR-0006 §5's independence
does not hold for them either; the schema's `$comment` says so, and its
`enum` is unchanged.

### D3. Tests

In `tests/test_fleet_meet.py`, with the forge stubbed as the suite already
does:

- autonomous, both reviewers approved at the head with `tools=none` and
  different models: the lane runs, with `reader: reviewers`, both review ids,
  and `independent_reader: false`;
- autonomous with a single configured reviewer whose approval is otherwise
  perfect: `not_run` ("fewer than two reviewers");
- autonomous, `expected_reviewers` raising `Stop`, with one other lane
  approved by the human: the reviewer-read lane is `not_run` naming the
  `Stop`, the human-read lane runs, the document is written, exit 0; with no
  human-approved lane, exit 75 and no document;
- autonomous, an approval followed by a plain `COMMENT` from the same account
  at the same head: the approval is the verdict that counts;
- autonomous, each of these `not_run` with a reason naming the account and
  the cause: one reviewer missing; one approval at an older head; a
  provenance line saying `tools=checkout`; no provenance line; both reviews
  with the same `model=`; a body whose text carries a forged
  `Review-provenance: … tools=none …` line above the real trailer, whose
  provenance line says `tools=checkout`;
- the real trailer of eunomia#912's two reviews, copied as fixtures, passes
  the trailer check;
- critical, both reviewers approved with `tools=none` and no human approval:
  `not_run`, exactly as today;
- `autonomy` unreadable: treated as critical;
- the human's approval still passes on an autonomous repository.

## 3. Boundaries

- **Do not accept a reviewer approval on a critical repository**, because
  ADR-0019 §2 keeps every change on a critical repository behind the owner,
  and the meeting is part of that change.
- **Do not accept a reviewer approval without `tools=none` in its
  provenance**, because a review made with tools has run probes in a checkout
  of vendor code, which is the thing the human read was there to prevent.
  Until talos plan 0028 is deployed no review carries the field, so D1 can
  only refuse; that is the correct failure.
- **Do not accept fewer than two distinct reviewers, or two reviews by one
  model**, because ADR-0019 §3 requires two independent reviewers running
  different models, and the default configuration has only one
  `code_reviewer` row. A single approval is half of that, never a substitute.
- **Do not search a review body for a provenance line**, because the body
  above the trailer is model-authored and can quote one. Only the trailing
  block of `Review-provenance` lines, written by the dispatcher, counts.
- **Do not record the reviewers' read as independent**, because on an
  autonomous repository those same reviewers approve the implementation;
  `independent_reader` describes ADR-0006 §5's property, which neither
  reader has.
- **Do not edit `docs/test-lane.md`** although it describes this precondition,
  since plan 0104 leases it and its implementation (#902) is still open. The
  schema's `$comment` and `approval_by_the_human`'s docstring carry the rule;
  the doc catches up after 0104.
- **Do not decide the reader from the PR body or the branch name**, because
  both are author-writable; reviews and their provenance are posted by the
  reviewer accounts.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_meet.py` passes with
   `pytest-randomly`, as CI runs it.
2. `bin/fleet-meet operator/eunomia <plan> --impl <pr> --dry-run` against a real
   critical repository behaves exactly as before. Record the output.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- Whether any repository was autonomous when this was built.
- How `fleet-config`'s `autonomy` read was made (command and failure mode),
  for the mergebot merger (plan 0108), which needs the same read.

## 6. Resources

- ADR-0019 §2–§4; issue #826 §1.
- plan 0102 (`fleet-meet`'s precondition and why it is not
  `approval_stands`).
- talos plan 0028 (talos#170); talos `post-review.py` `PROVENANCE_RE`.
- the reviews of the earlier versions of this plan: eunomia#905 (`daa549e4`)
  and eunomia#908 (`df955ee8`, whose "last non-blank line" rule would have
  refused every real review).
