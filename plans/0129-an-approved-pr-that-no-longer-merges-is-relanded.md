---
id: 0129-an-approved-pr-that-no-longer-merges-is-relanded
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: one more owner comment verb beside `rebase`; no lease shape or event type changes"
paths:
  - "bin/fleet-rebase"
  - "tests/test_fleet_rebase.py"
  - "docs/rebase.md"
  - "plans/0129-an-approved-pr-that-no-longer-merges-is-relanded.md"
depends_on: []
---

# An approved pull request that no longer merges is re-landed from a comment

## 1. Goal

When an approved pull request conflicts with `main`, or needs `main`'s newer
commits, the owner comments `reland`. The fleet opens a replacement pull
request from a fresh branch off `main` carrying the same commits, and points
the old one at it. Nothing is ever pushed into the approved branch.

## 2. Deliverables

### The gap, measured 2026-10-07

An approved pull request is frozen. `forgejo-safe-push.sh` refuses any push to
it, and `fleet-rebase` (plan 0115) refuses it too (check 2). So when eunomia#693
was approved and then conflicted with `main`, no tool could move it:

- The steward's `unfreeze` grant (plan 0032) accepted the instruction and
  resolved the conflicts in its worktree. Then `forgejo-safe-push.sh` refused
  the push. The grant can never be spent while that guard has no override, and
  the owner's rule is that it has none.
- The way out was done by hand three times in one session: talos#145 → #148,
  eunomia#693 and #794 → #804, and hosttools#43 → #50. Each was a fresh
  branch off `main`, the commits replayed, a new PR, a new review, and the old
  PR closed with a pointer.

**D1. `fleet-rebase <repo> <pr> --reland`, and the `reland` comment verb.**
`--sweep` reads `reland` exactly as it reads `rebase`: a line holding only the
word, from `FLEET_OPERATOR_UID`, newer than the head commit. It refuses unless:
1. the pull request is open, based on `main`, with its head in the same
   repository;
2. it **does** carry an undismissed APPROVED review (an unapproved one is
   `rebase`'s case, and the refusal says so);
3. no live session holds the branch, with the same check as `rebase`.

Then, in a fresh temporary clone:
- create `<head-branch>-relanded-<n>` from `origin/main`, with the first free
  `n`;
- replay the pull request's commits onto it with `git rebase --onto`;
- **if the replay conflicts, stop.** Push nothing. Reply with the conflicting
  paths and say that a conflicted re-land needs a session (D3);
- push the new branch with `forgejo-safe-push.sh`. It has no PR yet, so the
  guard allows it;
- open the replacement pull request with `forgejo-open-pr.sh`. Its body starts
  with `Follows: #<pr>` and says it replaces it, and it copies the old body. It
  carries **no** `Plan:` marker, which stays on the original;
- reply once on the old pull request, `reland: <comment id>`, with the new
  PR's number. Do not close the old one (D2).

**D2. The old pull request is closed when the replacement merges.** A second
pass of `--sweep` handles this. For each open pull request with a
`reland: … → #<new>` reply whose `#<new>` is merged, close it with one comment
naming the merge. If `#<new>` was closed unmerged, do nothing.

**D3. A conflicted re-land goes to the steward.** The steward's frozen-branch
ack already offers a follow-up branch. Add one sentence to it, in
`docs/rebase.md` only, since the ack text is plan 0124's. To re-land with
conflicts, instruct the steward to "rebase onto main on a fresh branch and open
a replacement PR", which it can do because the fresh branch is not frozen. No
code change in `bin/orchestrator`.

**D4. `docs/rebase.md`.** Describe `reland` beside `rebase`: when to use each,
every refusal, and the three hand-made re-lands as the reason.

**D5. `tests/test_fleet_rebase.py`:**
- an approved, conflict-free PR → a new branch, a new PR with `Follows:`, one
  reply, and the old PR still open;
- an unapproved PR → refused, and the refusal names `rebase`;
- a replay conflict → nothing pushed, and the reply lists the paths;
- a live lease → refused;
- the sweep closes the old PR only after the replacement is merged;
- `n` increments when `-relanded-1` already exists;
- the push goes through `forgejo-safe-push.sh` and never bare `git push`.

## 3. Boundaries

- **Never push to the approved branch, and never dismiss an approval.** *Why
  it matters:* an approved PR is merged the moment the approval lands
  (`fleet-rebase` check 2's own reason). A push races the merge or silently
  discards the owner's approval. A fresh branch does neither.
- **Never resolve a conflict mechanically.** *Why it matters:* a conflict is a
  judgement about two changes. On #693 it took a session and a re-review. The
  verb stops and says so.
- **No `Plan:` marker on the replacement.** *Why it matters:* dedupe counts a
  marked PR in any state. Two marked PRs for one plan confuse the watcher. The
  original keeps the marker, and the replacement says `Follows:`.
- **Dispatch no review and merge nothing.** *Why it matters:* the same as
  `rebase`. The reply comment is the record. Review dispatch is the normal
  path for a new PR.
- **Do not change `forgejo-safe-push.sh`, the `unfreeze` grant, or
  `bin/orchestrator`.** *Why it matters:* the guard having no override is the
  owner's standing rule. This plan makes the sanctioned route, a fresh branch,
  a verb. It does not weaken the guard.

## 4. Definition of done

1. D5's cases and the full suite pass.
2. **Prove the alarm:** let `--reland` accept an unapproved PR and watch that
   test fail, then restore it. Let it push after a conflict and watch that
   test fail, then restore it. Record both in the PR body.
3. `fleet-rebase <repo> <pr> --reland --dry-run` on a real approved PR prints
   what it would create and changes nothing. The PR body quotes it.

## 5. Handoff

Owner steps: add `reland` to `MINOS_VERBS` on edgehost beside `rebase` (see
eunomia#823, since `rebase` itself is not switched on yet), and note it in
pr-proxy's verbs runbook. Until then the verb works from a comment typed in
Forgejo.

## 6. Resources

- `bin/fleet-rebase` (plan 0115): the sweep, the checks, the fresh-clone push;
- `~/bin/forgejo-safe-push.sh` and `~/bin/forgejo-open-pr.sh` (hosttools);
  both are calls into another repository, so each call site needs a comment
  naming `operator/hosttools`, the path and the commit (ADR-0022; no contract
  entry, since eunomia is not a contract repository);
- plans 0032 (the freeze), 0124 (the ack wording), 0115 (`rebase`);
- eunomia#693, #794, #804; talos#145, #148; hosttools#43, #50.
