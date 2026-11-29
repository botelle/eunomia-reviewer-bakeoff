---
id: 0123-respawn-is-not-an-instruction
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: the steward stops treating the watcher's control word as an instruction; no event, lease or CLI change"
paths:
  - "bin/orchestrator"
  - "bin/fleet-watch"
  - "bin/fleetlib.py"
  - "tests/test_orchestrator_steward.py"
  - "plans/0123-respawn-is-not-an-instruction.md"
depends_on: []
---

# A `respawn` comment restarts a run and is never also an instruction

## 1. Goal

A `respawn` comment is consumed by fleet-watch alone. The steward never runs
it as an instruction, so a respawn on a frozen PR does not open an identical
follow-up PR and pay for a second review.

## 2. Deliverables

### What happened, 2026-10-07

The owner commented `respawn` on eunomia#760, plan 0116, from Minos. The body
was `Respawn` plus a `_via minos (…)_` line.
1. fleet-watch's `_RESPAWN_RE` (`bin/fleet-watch` ~237) matched it, and the
   run resumed. Its review approved #760. That part was correct.
2. The resumed steward's `pending_instructions` (`bin/orchestrator` ~3144)
   returns every unacknowledged owner comment. It took the same comment as an
   instruction.
3. #760 was approved and so frozen, so the steward routed the "instruction" to
   a follow-up branch, `…-follows-760-c19875`. It opened eunomia#792, which
   was byte-identical to #760's head.
4. #792 got a full review (two reviewers, about 0.65M tokens) and was closed
   by hand.

Every respawn of a frozen PR will repeat this.

**D1. One definition of the control word.** Move `_RESPAWN_RE`
(`(?im)^\s*`?respawn`?\s*$`) into `bin/fleetlib.py` as `RESPAWN_RE`, with a
helper `is_control_comment(body) -> bool`. fleet-watch imports it and keeps
its behaviour exactly. Today the watcher is the only reader, so it must not
change.

**D2. The steward skips control comments.** In `pending_instructions`, an
owner comment for which `is_control_comment` is true is not returned. The
steward acknowledges it once (`ack(…)`) with a note saying it is a control
word consumed by fleet-watch, not an instruction. That way it never re-reads
as pending, and the PR thread shows why nothing was done.

**D3. Mixed comments stay instructions.** A comment that contains a
`respawn` line **and** other text, beyond the Minos `_via minos (…)_`
signature line, is still an instruction, and its full text runs as today. Only
a comment that is the control word alone, optionally with that one signature
line, is skipped. State the signature pattern in the helper's docstring.

**D4. Tests in `tests/test_orchestrator_steward.py`:**
1. `respawn` alone → not pending, and one ack is posted.
2. `Respawn` plus the Minos signature line → not pending.
3. `` `respawn` `` in backticks → not pending.
4. `respawn` followed by "and fix the flaky test" → pending, full text.
5. A non-owner `respawn` → unchanged: not pending, and handled by
   `foreign_comments` as today.
6. fleet-watch's existing respawn tests pass unchanged against the moved regex.

## 3. Boundaries

- **Never change what fleet-watch accepts as a respawn.** *Why it matters:* it
  is the owner's recovery lever, bound to the owner uid and to time (plan 0086,
  orphan sweep). This plan only moves the pattern and teaches the steward to
  ignore it.
- **Skip exactly the control word, never a near-miss.** *Why it matters:* an
  instruction silently dropped is worse than a duplicate review. Anything
  beyond the word and the Minos signature line runs as an instruction.
- **Ack, do not hide.** *Why it matters:* an unacknowledged owner comment reads
  as pending to any later steward. The ack line also tells the owner why there
  was no follow-up.

## 4. Definition of done

1. D4's cases pass, along with the full suite.
2. **Prove the alarm:** remove the steward's skip, watch case 1 fail, then
   restore it. Record this in the PR body.
3. `test_the_broker_imports_this_rule` and every fleet-watch respawn test pass
   unchanged.

## 5. Handoff

None beyond the PR body.

## 6. Resources

- `bin/orchestrator` `pending_instructions` (~3144), `ack`, the follow-up
  branch (~2935);
- `bin/fleet-watch` `_RESPAWN_RE` (~237) and its use (~3171);
- eunomia#760, #792 (the incident).
