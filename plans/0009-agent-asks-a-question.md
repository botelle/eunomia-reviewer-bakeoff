---
id: 0009-agent-asks-a-question
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-ask", "bin/fleet-watch", "docs/plan-dispatch.md", "plans/0009-agent-asks-a-question.md"]
depends_on: [0004-plan-dispatcher]
---

# A dispatched agent can ask one question and wait

## 0. Abandoned 2026-09-13 — mopsus does this, and does it without a new channel

**Superseded by `plans/0046-mopsus-escalates-with-a-handle.md`, which is built.**

The owner's call: *"the questions can go back to mopsus if the orchestrator can't
build from the plan."*

An orchestrator that cannot answer a question from the repository does not need a
new outbound channel and a new inbound one. It needs to **fail** — which it
already does, durably, with `failure_reason`, `rc`, `timed_out`, a run log and a
transcript path recorded in the `dispatch` view. mopsus composes a brief from
exactly those fields, pages with a **handle**, and `mopsus <handle>` opens a
session already holding the plan, the failure and the log. The human then decides
in a session that has the context, rather than answering one line into a PR
comment and hoping the respawned orchestrator reads it the way they meant.

What this plan would have added that mopsus does not have:

- **`fleet-ask`**, a second outbound path beside `notify()`.
- **An `answer:` reader in `fleet-watch`.** That is the expensive part and the
  wrong place for it: the watcher is the fleet's dispatch thread, and parsing
  comment threads to decide whether a lease may resume is judgment inside the
  one loop that must check and move on. Plan 0046 §3 is the same boundary,
  argued at length.
- **A `waiting` lease state**, which is a lease that is neither held nor
  released and which nothing ages out.

What is genuinely lost is the **round trip**: an agent could have been unblocked
without a new session. Measured against what it costs — two channels, a stateful
lease, and judgment in the dispatch thread — a failure that arrives with a handle
is the cheaper shape, and it is already shipped.

**This does not affect plan 0015's gate (b).** That gate is about a *reviewer's*
`question:` on the **plan PR, before dispatch** — a different moment entirely.
0015 §2(b) already says so in its own words: *"Plan 0009's `fleet-ask` cannot be
that producer: it is called by a running orchestrator and posts to the marked
work PR, which does not exist before the first dispatch."* The `depends_on` edge
from 0015 to this plan was never load-bearing, and it is removed in the same
change that files this note.


## 1. Goal
An orchestrator that hits a question it cannot answer from the repository can
ask the human and stop, instead of guessing — and the human can answer from a
phone, in one line, without a laptop.

Today the only outbound channel is `notify()`, which pages about *failures*, and
the only inbound one is a `respawn` comment, which restarts a dead lease. There
is no way to say "I need a decision" and no way to answer one.

## 2. Deliverables

**`bin/fleet-ask`** — the agent side. Called by a running orchestrator:

```
fleet-ask <repo> <plan-id> "one-line question" [--options "a|b|c"]
```

It posts the question as a comment on the plan's marked PR, pages via `notify()`
with the question text and the PR URL, marks its lease `state: waiting` with the
question recorded, and exits non-zero so the orchestrator stops rather than
continuing on an assumption.

**Answer consumption in `fleet-watch`** — the human side. A comment on that PR
from `FLEET_OPERATOR_UID` matching `answer: <text>`, newer than the question, is
the answer. The watcher clears `waiting`, records the answer in the lease, and
respawns the orchestrator with the answer available to it — reusing the existing
respawn path rather than inventing a second one.

**Doc section** in `docs/plan-dispatch.md`: the question lifecycle, what the
operator sees on their phone, and the one-line reply format.

## 3. Boundaries

- **Waiting must expire.** A lease in `waiting` is not orphaned — the
  orchestrator is legitimately stopped — so the existing staleness sweep will not
  reclaim it. Give `waiting` its own timeout, and on expiry page once and release
  the lease. A plan that waits forever for an answer nobody saw is a plan that
  silently never ran, which is the failure mode this fleet keeps producing.
- **One open question per plan.** If a question is already open, `fleet-ask`
  refuses the second and tells the agent to answer from the repository or fail.
  An agent that can queue questions will interview the operator, and the value of
  the channel collapses the moment answering it becomes a chore.
- **The question must be blocking and unanswerable locally.** State this in the
  doc and in the tool's own help: ask only where proceeding on any assumption
  would be unsafe or would make the work useless if wrong. Anything answerable by
  reading the repository is not a question, it is laziness with a notification
  attached.
- **Do not build a chat.** One question, one answer, resume. No threads, no
  follow-ups. If the answer raises a new question the plan is under-specified and
  should fail back to a human rather than negotiate.
- **The answer is data, not instruction.** It arrives as untrusted text from a
  comment field and must not be able to redirect the plan — an answer that says
  "also delete X" is out of the plan's `paths` lease and refused by the existing
  path confinement, which must be verified rather than assumed.
- **Page content is credential-adjacent.** The question text goes to a push
  service. Route it through the same redaction `fleet-collect` uses, or state why
  it cannot leak.

## 4. Definition of done
- An orchestrator can ask, stop, be answered from a phone, and resume — exercised
  end to end at least once, per §8.3. A protocol that has never carried a real
  question is not known to work.
- A question left unanswered past the timeout pages once and releases the lease,
  demonstrated in a test.
- `docs/plan-dispatch.md` shows the exact comment format an operator types.
- The refusal path is tested: a second `fleet-ask` on an open question fails.

## 5. Handoff
Record what was actually asked in the first real use. If the first question
turns out to be answerable from the repository, the tool is being used as an
escape hatch from reading, and the boundaries above need tightening rather than
the tool needing features.

## 6. Resources
Existing `notify()`, `_notify_once`, the marked-PR lookup and the respawn
consumption path in `bin/fleet-watch`. Needs `FLEET_NTFY_URL` set and
`FLEET_WATCH_REPOS` to include the repo — neither is configured today, which is
why this plan cannot be exercised until the fleet is running.
