---
id: 0031-comment-ack-protocol
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves and no event types change; the thread is the ledger, so nothing new is recorded in the fleet tree"
paths: ["bin/orchestrator", "tests/test_orchestrator*.py", "docs/plan-dispatch.md", "plans/0031-comment-ack-protocol.md"]
depends_on: [0011-review-loop]
---

# Orchestrator part 2c — the pull request is the command channel, and the thread is the ledger

## 1. Goal

A running orchestrator can be steered from a phone: a comment on the marked PR
becomes an instruction, is acknowledged in the thread, and is never executed
twice. A **successor** process, started fresh with no memory, reconstructs which
instructions are consumed and which are pending by reading the thread alone.
`UNBUILT_PHASES` loses its third entry.

## 2. Deliverables

- **Actionable is defined narrowly.** A comment is an instruction when it is
  authored by the numeric `FLEET_OPERATOR_UID`, is not yet acknowledged, and is
  processed in ascending **comment id** order.
- **`Ack: #<comment-id>`** posted as a reply for each instruction consumed. That
  reply *is* the ledger — there is no local state file — so a successor
  reconstructs consumed-versus-pending from the thread it can read.
- **An edit to an already-acked comment is not an instruction.** It stays
  consumed.
- **Deleting an ack re-arms its instruction**, and that is a feature, not a hole:
  only the owner and admins can delete comments here, so ack-deletion is the
  explicit human gesture for "run that again".
- **Comments from any other author are quoted as data** in the orchestrator's
  reply and explicitly not acted on.
- **The steward phase.** The wrapper does not exit at DoD-verified. It stays
  alive — heartbeating its lease, polling comments, invoking the model only when
  an instruction arrives — until the marked PR reaches a terminal state, then
  releases and exits.
- **Tests**: a successor reconstructs state from a thread alone; an edited acked
  comment produces no action; deleting an ack re-arms exactly one instruction;
  a comment from another author is quoted and not acted on; instructions arrive
  in id order when their timestamps are out of order.

## 3. Boundaries

- **Order by comment id, never by timestamp.** Ids are immutable; an edited
  comment's timestamp moves. Sorting by time lets an edit reorder the queue, and
  the queue's order is the difference between "fix the test then push" and "push
  then fix the test".
- **Bind the author check to the numeric user id, never the login.** A rename must
  not be able to grant instruction authority. This is the same rule the respawn
  path already follows.
- **Do not keep a local ack ledger.** The thread is the ledger precisely because
  the successor is a different process on a possibly different host, and the
  fleet's own disposability argument says it may have nothing of the predecessor's.
  A local file would be correct exactly until the case it exists for.
- **Do not treat an edited acked comment as new work.** It closes an injection
  path: an old, consumed comment quietly rewritten into a new instruction. The
  rule is uniform — consumed is consumed — so there is nothing to get subtly
  wrong.
- **Do not defend against ack-deletion.** It reads like tampering and is the
  opposite: the deliberate human re-run gesture, available only to people who can
  already delete comments here.
- **Do not act on any other author's comment, even to be helpful.** Quote it as
  data. Today only the owner and the bots can comment on these repos; the
  boundary is written for the day that changes, and it is much easier to write
  now than to retrofit after someone is surprised.
- **The steward loop is a Python loop, not a model session.** Idle stewarding must
  cost nothing — a model kept warm for hours waiting for a comment is the
  difference between this being free and this being unaffordable.
- **Everything written to the thread passes the secrecy filter.** SPEC Principle
  6, and the 2026-08-17 leak rode exactly a raw dump into a visible place.

## 4. Definition of done

- A successor started with no local state, against a thread containing three
  instructions and two acks, executes exactly the third.
- An edited acked comment changes nothing; the ack still stands.
- Deleting one ack causes exactly that instruction to run again, and no other.
- A comment from a non-owner uid is quoted in a reply and produces no action.
- Instructions whose timestamps are out of order still execute in id order.
- `--ready` still exits non-zero, naming one remaining phase.

## 5. Handoff

Record what the first real instruction was and whether the ack landed before the
work started or after — a successor arriving in that window is the case the
ordering rules exist for, and it is worth knowing whether it is narrow or wide.

## 6. Resources

- lease: branch `feat/orchestrator-comment-ack`; paths as in front matter.
