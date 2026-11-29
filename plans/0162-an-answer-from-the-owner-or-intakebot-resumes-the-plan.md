---
id: 0162-an-answer-from-the-owner-or-intakebot-resumes-the-plan
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "SPEC.md: `question-answered` joins the closed event set, with its detail paragraph, in this change (tests/test_event_type_sync.py). Principle 4's fifth exception is the ADR-0027 docs PR's."
paths:
  - "bin/fleet-watch"
  - "bin/orchestrator"
  - "bin/fleet-config"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "tests/test_fleet_watch_answer.py"
  - "tests/test_orchestrator_question.py"
  - "tests/test_event_type_sync.py"
  - "plans/0162-an-answer-from-the-owner-or-intakebot-resumes-the-plan.md"
depends_on: [path:tests/test_orchestrator_question.py]
---

# An answer from the owner or intakebot resumes the plan

## 1. Goal

An `Answer: <question id>` comment from the owner's uid or the intakebot gateway's
uid resumes the plan that asked. The resumed session gets the question and the
answer quoted verbatim, and a question nobody answers pages instead of
waiting silently. So a question that plan 0161 stopped on is settled, and the
work continues on the answer instead of a guess.

## 2. Deliverables

This is ADR-0027 §3 and §4's second half. It is built on plan 0161's
`plan-question` event, plan 0090's `resume_request` table, plan 0091's
`--resume`, and plan 0147's way of quoting owner text into a session.

- **D1. Finding the answer.** Each cycle, `bin/fleet-watch` reads the forge
  thread named by `where` for every held lease with an unanswered
  `plan-question`. The first comment that meets all of these is the answer:
  - its first line is exactly `Answer: <question_id>`;
  - it is newer than the question comment;
  - its author's numeric uid is `FLEET_OPERATOR_UID` or `FLEET_INTAKEBOT_UID`.

  For that comment, fleet-watch emits `question-answered` (`question_id`,
  `answerer_uid`, `comment_id`, `answered_at`). It then writes one
  `resume_request` row for the lease, with reason `question-answered` and the
  comment id. Both happen before it acts. A comment from any other uid is
  logged and ignored. With `FLEET_INTAKEBOT_UID` unset, only the owner's uid
  counts.
- **D2. Consumed once.** The resume request is consumed exactly as plan 0090's
  are: one resumed successor, under the dispatch cap, only while the lease
  still names the stopped holder. A second `Answer:` for the same id is
  ignored.
- **D3. The resumed session.** `orchestrator --resume`, given a
  `question-answered` resume, puts a block in the implementer's prompt. The
  block holds the question, its section, and the answer comment's body,
  verbatim, between delimiters, framed as the answer to a question the plan
  left open. It then acks the comment with `Ack: #<comment id>` (plan 0031),
  so no later round re-reads it.
- **D4. Pages.** A `plan-question` with no answer pages once after
  `question_page_minutes`, a new `bin/fleet-config` key with a built-in value
  of 240, bounded 30 to 2880. It pages once more after four times that.
  The page names the question id and where it was posted.
- **D5. The event.** `question-answered` joins `EVENT_TYPES` in
  `bin/fleet-emit`, in `bin/fleet-events`, and in SPEC.md's closed set, with
  its detail paragraph.

## 3. Boundaries

- **Bind to the numeric uid, never a login,** because a rename must not grant
  answer authority. That is the rule `respawn` and the command channel already
  follow (`docs/plan-dispatch.md`, `owner_uid()`).
- **An answer resumes its one question, and nothing else.** ADR-0027 §3. The
  intakebot uid's comment is not a `respawn`, an instruction, an approval or a
  merge. A intakebot comment that is not `Answer: <id>` for a `plan-question`
  that is open on this lease does nothing. The owner's existing command
  channel is unchanged.
- **Quote the answer, and frame it.** The answer is text from a relayed
  person or an agent, and it reaches a session that holds a write token.
  Quoting it between delimiters, as the answer to the named question, is the
  same discipline plan 0147 uses for owner guidance. It must not be spliced
  into the prompt as instructions.
- **Never answer on a timer.** ADR-0027 §4: an unanswered question pages,
  and it never expires into a guess.
- **Don't record the answer text in the event log.** It lives in the forge
  thread, which is ground truth (Principle 3). The event carries ids and
  times, so Principle 6's scan has nothing new to catch.

## 4. Definition of done

1. A stub thread with a valid `Answer:` from the owner's uid gives one
   `question-answered` event and one `resume_request` row, and the next cycle
   spawns one resumed successor.
2. The same comment from intakebot's uid does the same. From any other uid, from a
   login that matches but a uid that does not, or with `FLEET_INTAKEBOT_UID`
   unset for intakebot's uid, nothing happens.
3. An `Answer:` older than the question, or naming another question id, is
   ignored. A second valid `Answer:` after consumption writes no second
   request.
4. The resumed implementer's prompt, captured by a fake session, contains the
   question and the answer between the delimiters, and the comment is acked.
5. An unanswered question pages once at the configured minutes and once more
   at four times that, and never again. `fleet-config` refuses 10 and 5000.
6. `tests/test_event_type_sync.py` passes with `question-answered` in all
   three copies.
7. `python3 -m pytest tests/ -q` is green.

## 5. Handoff

Record the answer comment's format, which operator/intakebot plan 0015 writes, and
the owner steps.

**The answer comment's format.** A top-level comment on the thread named by the
`plan-question` event's `where` (`{"pr": n}` or `{"issue": n}`), whose **first
line** is exactly `Answer: <question_id>` (for example `Answer: q-<lease id>-1`),
posted after the question. Everything after the first line is the answer, and is
quoted to the resumed session verbatim. The author's numeric uid must be
`FLEET_OPERATOR_UID` or `FLEET_INTAKEBOT_UID`.

**What was built.** `question_sweep` in `bin/fleet-watch` emits
`question-answered` and writes a `resume_request` (new nullable columns `reason`
and `comment_id`, added in place), and pages unanswered questions at
`question_page_minutes` (default 240, bounds 30..2880) and four times that.
`orphan_sweep` consumes the request, and spawns with `EUNOMIA_ANSWER_COMMENT`;
`--resume` is passed only when the branch is on origin, since a question can be
asked before anything was pushed. The resumed lease is spawned only once the
stopped lease is orphaned, so an answer can wait up to the lease ttl.

**Owner steps** (this plan's merge is held on them): set `FLEET_INTAKEBOT_UID` on the
fleet-watch and orchestrator units, then bootout and bootstrap each. Until it is
set, only the owner's uid can answer.

## 6. Resources

- The lease above.
- **Owner steps, which this plan's merge is held on:**
  - set `FLEET_INTAKEBOT_UID` (the `intakebot` Forgejo user's numeric id) on the
    fleet-watch and orchestrator units, with bootout and bootstrap, because
    an environment change needs a fresh bootstrap.
  - Until it is set, only the owner can answer, which is the safe default.
