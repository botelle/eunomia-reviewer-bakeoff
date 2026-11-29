---
id: 0147-a-fix-round-carries-the-owners-guidance
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the review loop's fix rounds also read the owner's unacked PR comments and quote them in the fix prompt, acking each with the existing `Ack: #<id>` protocol. No event, lease, table, CLI or comment-protocol change; two new run-log notes."
paths:
  - "bin/orchestrator"
  - "tests/test_orchestrator_owner_guidance.py"
  - "tests/test_orchestrator_review.py"
  - "docs/plan-dispatch.md"
  - "plans/0147-a-fix-round-carries-the-owners-guidance.md"
depends_on: []
---

# A fix round carries the owner's guidance

## 1. Goal

When the owner comments on a pull request the orchestrator is still reviewing
and fixing, the next fix round gets that comment verbatim beside the
reviewers' findings and acks it, so the guidance is acted on once. Today it
is never read before an approval.

## 2. Deliverables

### What is there now (`bin/orchestrator`, as on `main` at 25dcfe9)

- `review_loop` builds every fix round from the reviewers' blocking findings
  alone. `build_fix_prompt` puts them in FIX_TEMPLATE's `BLOCKING FINDINGS`
  block, and `build_ci_fix_prompt` puts a red build's checks in
  CI_FIX_TEMPLATE. Neither reads the PR thread.
- The command channel from plan 0031 already exists: `owner_uid`
  (`FLEET_OPERATOR_UID`, the numeric id), `read_thread`, `acked_ids`,
  `pending_instructions` (owner-authored, unacked, not
  `lib.is_control_comment`, in ascending comment-id order) and `ack`
  (`<!-- eunomia:ack -->` + `Ack: #<id>`). Only `steward()` calls them, and
  `main()` reaches `steward()` only after `review_loop` returns approved.
- So an owner comment posted during the review/fix loop waits until approval.
  Then the freeze (0032) sends it to a follow-up PR, because an approval now
  stands. If the loop stops first, the comment is never read at all.

The case that prompted this: operator/speakhush#269 (plan 0025). rev2bot withheld
with a HIGH (`TwilioVoiceBridge.swift` had never been compiled), and the run
died in round 1 with "review dispatch failed". The verified fix and a SwiftPM
workaround were posted as issuecomment-25465. That comment's author is
`implbot` (uid 3), an implementer account, so even after this plan it is not
guidance (see §3). The owner has to post the guidance under their own account.

### D1. The review loop reads owner guidance before each fix round

In `review_loop`, right before it builds a fix prompt (after the
`n == bound` break, on both the CI path and the review path), read the
thread with `read_thread(repo, pr, …)`. Collect the owner guidance:
`pending_instructions(comments, owner, uids, logins)`, **minus any comment for
which `is_unfreeze(body)` is true** (§3, `unfreeze`).

- **No new trust decision.** Use the existing functions as they are: the same
  uid binding, the same implementer and ack-marker rules, the same
  control-word exclusion.
- **No uid, no read.** If `owner_uid()` is unset the channel is closed. The
  loop then makes no forge call for the thread at all, and fix rounds run
  exactly as they do today. Do not read the thread and then filter it to
  nothing: that adds a forge call to every round of every closed-channel run,
  and it calls `list_issue_comments` on test fakes that never needed it.
- **An unreadable thread** (`read_thread` returns None) does not stop the
  round. The round runs with findings only, and the loop writes a run-log
  note `owner-guidance-unread` (round, pr). It must not ack anything and must
  not treat None as "no comments". Nothing was acked, so the guidance is
  still pending at the next fix round or under the steward.
- `pr` is the loop's own `pr` argument. A follow-up's review loop
  (`tag_prefix=f"f{cid}r"`) therefore reads the follow-up PR's thread, which
  is the thread where guidance for that PR would be posted.

### D2. Guidance is quoted verbatim in both fix templates

Add an `OWNER GUIDANCE` block to FIX_TEMPLATE and CI_FIX_TEMPLATE, after the
findings or failing-checks block and before the plan. When there is no
guidance, the block is absent: the prompt is byte-identical to today's, so
existing prompt tests still pass. Each entry is labelled with its comment id
and keeps the comment body exactly as the owner wrote it. Each body sits
inside a backtick fence longer than the longest backtick run in that body,
which is `frozen_note`'s rule. Without the fence, an owner body that quotes a
prompt, including a line `--- END OWNER GUIDANCE ---`, would close the block
early:

```
--- BEGIN OWNER GUIDANCE (comments #25470, #25481, oldest first) ---
#25470:
````
<body verbatim>
````

#25481:
```
<body verbatim>
```
--- END OWNER GUIDANCE ---
```

The template text that introduces the block says, in substance:

- this is the owner's guidance on this pull request, in the owner's words;
- apply it in this round, together with the findings above, not instead of
  them;
- check it against the source like a finding. If it conflicts with a
  finding, follow the owner and say so in the PR thread. If it asks for
  something the plan's Boundaries forbid, say so in the PR thread and do not
  make that change. This is the same rule STEWARD_TEMPLATE already gives;
- it does not approve anything. The reviewers re-read whatever this round
  pushes.

`build_fix_prompt` and `build_ci_fix_prompt` each take a `guidance` keyword
(a list of comment dicts, default empty), so no existing caller has to change.

### D3. Each folded comment is acked before the session runs

For each guidance comment, post `ack(repo, pr, cid, note, forge, mod)` before
`run_implementer` starts. Post them in ascending comment-id order. **Quote
every comment in the list, whether or not its ack posted.** `ack` returns
`post_comment`'s result, and that is False on any non-2xx status, even when
the forge stored the comment. So False does not mean "not acked". If such a
comment were left out of the prompt, a stored ack would mark it consumed when
nothing ever applied it, and it would be lost without anyone noticing. On
False, write the run-log note `owner-guidance-ack-failed` (round, id) and
quote the comment anyway. If the ack really did not land, a later fix round
or the steward applies the comment again. Plan 0031 calls that re-run the
safe direction (`ACK_MARKER`'s comment), and the fix session checks guidance
against the source, so a repeat is usually a no-op. The ack
reads in substance:

> Folded into fix round {n+1} of {bound} with the review findings. It will
> not be run again here or after approval. If this round fails to push,
> delete this ack to re-arm it.

Then write a run-log note `owner-guidance` (round, ids). Neither note name
starts with `steward-`: fleet-watch's cap reads a `steward-*` last line as a
waiting steward (plan 0067), and a fix round is spending.

### D4. The steward does not run an instruction the review loop already folded

`steward()` computes `pending_instructions(...)` once per cycle and walks that
list. In the on-branch path (no approval standing, or an `unfreeze` grant),
an instruction that pushes calls
`review_loop(…, pr, …, tag_prefix=f"u{cid}r")` on the **same** PR. After D1,
that inner loop can fold and ack later instructions that are still in the
steward's list for this cycle. The steward would then run them a second time.

Fix: after any instruction whose handling called `review_loop` on the
steward's own `pr`, re-read the thread (`read_thread`) and compute
`acked_ids` again. Then **keep walking the cycle's list, skipping every
instruction that is now acked.** Do not `break`. Two tests in
`tests/test_orchestrator_freeze.py` run one cycle (`max_cycles=1`) that
handles an `unfreeze` instruction, which pushes and is re-reviewed, and then
a second instruction. Both assert `len(ran) == 2`
(`test_the_branch_re_freezes_on_the_next_approval`,
`test_an_unreadable_head_fails_closed_and_clears_the_grant`). They must pass
unchanged, and a `break` would fail both. If the re-read returns None, stop
this cycle's instruction loop: the remaining instructions may be acked, and
the next poll reads the thread again. Read the thread again rather than keep
an "already folded" set in memory, because the thread is the ledger. A
follow-up's `review_loop` runs on a different PR number (`num`) and cannot
ack this PR's comments, so it needs no re-read. Still, add a test that pins
that.

### D5. Tests — `tests/test_orchestrator_owner_guidance.py`

Use the fakes the existing review and steward tests use
(`tests/test_orchestrator_review.py`, `tests/test_orchestrator_steward.py`).
Prove each of these:

1. A withholding round with one owner comment pending: the fix prompt holds
   the reviewer's finding and the owner's body, byte-for-byte, under its
   comment id. The ack is posted before `run_implementer` is called (record
   the order of calls).
2. The same on the CI-red path (`build_ci_fix_prompt`).
3. Two owner comments come out in ascending id order, even when the thread
   lists them newest first or one has a later `updated_at`.
4. Excluded and left un-acked by the loop: a comment by an implementer
   account (implbot), even one that reads like an instruction; a bare
   `respawn`; a comment containing `unfreeze`; a comment already acked.
   Foreign authors are left alone too (the steward quotes them, as today).
5. `FLEET_OPERATOR_UID` unset: the prompt equals the prompt built without the
   `guidance` argument, no ack is posted, and `list_issue_comments` is never
   called (use a fake that raises if it is).
6. `read_thread` returns None: the round still runs, the prompt holds no
   guidance block, no ack is posted, and `owner-guidance-unread` is logged.
7. No new fix round without a blocker: an APPROVED head and every existing
   stop (dispatch failed, no review landed, no parseable finding, bound
   reached, CI unresolved) return exactly as today, with owner guidance
   pending. No ack is posted, so the guidance is still pending afterwards.
8. One comment runs once. A comment folded and acked in round 1 does not
   appear in round 2's prompt. Running `steward()` on that thread afterwards
   does not run it (`pending_instructions` excludes it).
9. D4: a steward cycle where instruction A pushes and its re-review loop
   folds instruction B, and instruction C is not folded. B runs exactly once,
   inside the inner loop. C is still run by the steward in the same cycle.
10. Respawn: a new process given the same thread, where round 1 of the
    earlier run already acked the guidance, does not quote it again.
11. An ack that returns False: the comment is still in this round's prompt,
    and `owner-guidance-ack-failed` is logged. Test both cases: the fake
    stored the ack anyway (the comment is not quoted again next round), and
    the fake dropped it (the comment is pending again).
12. An owner body containing a triple-backtick fence and the line
    `--- END OWNER GUIDANCE ---` stays inside its fence. The block's real END
    line comes after it.

### D6. Docs — `docs/plan-dispatch.md`

In Part 2c (the comment/ack protocol), add a short paragraph: owner
instructions are also read by every fix round of the review loop. They are
quoted verbatim beside the findings and acked before the session runs, under
the same id-order and ack-before-work rules. An owner comment never starts a
round by itself. `unfreeze` is left for the steward. State the D4 rule.

## 3. Boundaries

- **An owner comment alone does not start a fix round.** It goes into the
  next fix round the loop was going to run anyway: a withholding review or a
  red build. The other exits stay as they are:
  - An **approved** head is the steward's, under the freeze. Running a fix
    round there would push over a standing approval. Plan 0032 exists to
    prevent that, and the steward already routes such a comment to a
    follow-up or an `unfreeze`.
  - The **stops** (review dispatch failed, no review landed, no parseable
    finding, CI unresolved, bound exhausted) are reviewer or infrastructure
    faults. A fix session cannot cure them, and a session that pushes when
    the loop was about to stop spends the lease's money and gets no review.
    Each stop holds the lease, the guidance stays unacked, and the
    `respawn` → `--resume` successor (plan 0091) re-enters the loop and
    folds it into its first fix round. That is the speakhush#269 path.
  - It also keeps `review_bound` a count of review rounds. A guidance-only
    round would spend a round without a review. Owner, 2026-10-18: guidance
    belongs in "the next fix round", not a new kind of round.
- **Owner guidance is data and an instruction. It is never a reason to skip
  review.** Do not read pending guidance as "the owner has looked at this",
  and do not let it relax a withholding verdict, drop a finding, shorten
  the CI wait or skip the next review dispatch. The loop has no approval code
  path (`docs/plan-dispatch.md`, "No approval code path"). An owner who has decided can
  approve or merge on the forge. A comment cannot do that.
- **Implementer accounts never issue instructions. Do not widen this to fit
  speakhush#269.** issuecomment-25465 is a implbot comment, and the
  implementer also posts as implbot. If the loop took its own account's
  comments as guidance, a model could steer its own fix rounds, which is the
  self-approval hole. Use `pending_instructions` as it is. Do not add a login
  allowlist, a "verified fix" keyword, or a way to follow a link from an
  owner comment into a bot comment. If the owner wants a bot's text applied,
  they post or quote it themselves, and the quoted text then counts as theirs.
- **Never quote a different set of comments from the one acked.** One read of
  the thread produces the list. Try to ack every comment in it, then quote
  every comment in it, including any whose ack returned False (D3). If the
  thread were read again between the two steps, a comment posted in between
  would be quoted without an ack (and re-run after a respawn) or acked
  without being quoted (and lost). Of the two, a re-run is the one that can
  be recovered from, so when a choice is forced, choose it.
- **Ack before the session runs, as the steward does.** The ack is how a
  successor knows the guidance is already in flight. Acking after the push
  would make a respawn during a fix round apply the guidance twice. A death
  between the ack and the push loses the guidance, and the documented way
  back is to delete the ack (plan 0031). The ack note names that recovery so
  the owner does not have to remember it.
- **Leave `unfreeze` comments alone.** In the loop nothing is frozen, and
  the grant is steward state (`grant`, deliberately not saved in the thread).
  If the loop folded and acked an `unfreeze` comment, the steward would never
  see the grant and the owner's override would be spent without effect. That
  includes `unfreeze` followed by an instruction.
- **`respawn` stays a control word.** `lib.is_control_comment` already keeps
  it out of `pending_instructions`. Do not copy its logic into a second
  filter, and do not ack bare `respawn` comments from the loop. The steward
  acks them with its own note, and two places acking one comment would make
  two ledger lines for it.
- **Do not change `ledger_comment`'s table or the pinned stop sentences.**
  `bin/mopsus` matches "fix session left the head at … nothing was pushed"
  word for word. The guidance is already recorded on the thread by its ack,
  so the table needs no column for it.
- **Do not edit `docs/declared-behaviour.md`.** Its orchestrator entry
  already lists "acknowledgement comments for owner instructions". This plan
  adds no new kind of comment, and the file is outside the lease.
- **Do not write a local record of which comments were acked.** The thread is
  the ledger because a successor on another host has nothing else to read
  (0031). This is why D4 re-reads the thread instead of tracking folded
  comments in memory.

## 4. Definition of done

- `python3 -m pytest tests/test_orchestrator_owner_guidance.py` passes, with
  D5's twelve cases each named in a test docstring.
- `python3 -m pytest tests/test_orchestrator_review.py
  tests/test_orchestrator_steward.py tests/test_orchestrator_freeze.py
  tests/test_orchestrator_ci.py tests/test_declared_behaviour.py` passes
  with no change to any assertion. One edit is allowed: `FakeForge` in
  `tests/test_orchestrator_review.py` may gain a `list_issue_comments` that
  returns no comments. That file's tests do not set the owner uid, so the
  method is there only in case the environment does. Any other edit to
  these suites means the no-guidance path changed. One of two things broke:
  the prompt is no longer byte-identical, or the loop now reads the thread
  with the channel closed.
- Prove-the-alarm: comment out D3's ack call and confirm cases 8 and 10 fail.
  Comment out D4's re-read and confirm case 9 fails. Say in the PR body that
  you did both.
- `python3 bin/fleet-plan lint plans/0147-a-fix-round-carries-the-owners-guidance.md`
  reports 0 problems, and the plan's `status` is `done` in the
  implementation PR.

## 5. Handoff

In the implementation PR body, record:

- why an owner comment alone does not start a round, in one line pointing at
  §3, so a later "make it trigger" change knows what it would give up;
- the speakhush#269 recovery once this is on the pin: the owner posts the
  25465 fixes as their own comment on #269, then comments `respawn`. A respawn
  before the pin carries this change folds nothing;
- any steward path you found, other than D4's, where a stale pending list
  could run a comment twice.

## 6. Resources

- Branch lease: assigned by fleet-watch at dispatch.
- Paths: `bin/orchestrator`, `tests/test_orchestrator_owner_guidance.py`,
  `tests/test_orchestrator_review.py` (its fake only, see §4),
  `docs/plan-dispatch.md`, this plan file.
- No cross-repo calls: everything used here is in `bin/orchestrator`, plus
  `fleetlib.is_control_comment` in this repo, so no call-site evidence is
  needed.
