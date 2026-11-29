---
id: 0164-asking-is-bounded-and-the-owners-answer-wins
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: no new event, lease or comment protocol; one new bounded fleet-config key and a prompt-framing change, both under ADR-0027 §4–§5 as already recorded in SPEC Principle 4's fifth exception."
paths:
  - "bin/fleet-watch"
  - "bin/orchestrator"
  - "bin/fleet-config"
  - "tests/test_fleet_watch_answer.py"
  - "tests/test_orchestrator_question.py"
  - "plans/0164-asking-is-bounded-and-the-owners-answer-wins.md"
depends_on: [path:tests/test_fleet_watch_answer.py]
---

# Asking is bounded, the owner's answer wins, and an answer never outranks the plan

## 1. Goal

A plan resumes on intakebot's answers at most `question_limit` times. After that,
only the owner's answers resume it. A correcting owner answer to a question
intakebot already answered resumes the plan once more. Every resumed session is
told that its plan, ADRs and flow spec win over any answer. So ADR-0027 §4 and
§5 hold in code.

## 2. Deliverables

These are ADR-0027 §4 and §5, which review added after plans 0161 and 0162
were approved. This plan builds on 0162's answer detection and resume.

- **D1. `question_limit`**, a new `bin/fleet-config` key with a built-in
  value of 3, bounded 1 to 10, counted per plan over `question-answered`
  events whose `answerer_uid` is `FLEET_INTAKEBOT_UID`. When a intakebot answer
  would exceed it, fleet-watch writes no resume request. It pages the owner
  once, naming the plan and the count, and from then on it acts only on
  answers from the owner's uid for that plan.
- **D2. The owner outranks intakebot.** An `Answer: <id>` from the owner's uid,
  posted after a intakebot answer to the same id was consumed, writes one more
  resume request with reason `question-answered-by-owner`. A second owner
  answer to the same id does nothing. Intakebot answering after the owner does
  nothing.
- **D3. Plan-first framing.** The resumed implementer's answer block, from
  plan 0162 D3, opens with a fixed line: the plan, its ADRs and its flow spec
  win over this answer. If they conflict, stop with a new `plan-question` for
  the owner rather than follow the answer.
- **D4. No self-answer.** fleet-watch refuses an `Answer:` from any uid in the
  implementer set (`_is_implementer()`), even if that uid is the owner's or
  intakebot's. That cannot happen in this fleet's configuration, so the case is
  logged as a configuration error.

## 3. Boundaries

- **Count intakebot answers only, and never the owner's.** The bound exists
  because each automated resume buys a session with no person in the loop
  (ADR-0012 and ADR-0016 bound theirs for the same reason). An owner answer is
  a person in the loop, and bounding it would block the owner from their own
  fleet.
- **Don't let a correction stack.** Allow one owner correction per question
  id, because otherwise an answer thread becomes a loop of resumes that
  nobody bounded.
- **Keep the framing a fixed line in code, not configuration.** This is the
  same reasoning as plan 0147's quoting. The words that tell a session the
  plan outranks relayed text are the guard, and a knob that blanked them would
  remove the guard.

## 4. Definition of done

1. With `question_limit` 2, the third intakebot answer on one plan writes no
   resume request and pages once. An owner answer afterwards resumes it.
2. An owner `Answer:` after a consumed intakebot answer for the same id writes one
   request. A second owner answer, or a intakebot answer after the owner's, writes
   none.
3. The captured resumed prompt begins its answer block with the fixed
   plan-first line.
4. `fleet-config` refuses `question_limit` values 0 and 11.
5. An `Answer:` from an implementer uid is refused and logged.
6. `python3 -m pytest tests/ -q` is green.

## 5. Handoff

Record the default limit, and how the owner reads a plan's intakebot-answer count.

## 6. Resources

The lease above. No credentials.

## 7. Handoff (as built)

- Default `question_limit` is 3 (range 1–10, env `FLEET_QUESTION_LIMIT`). The owner
  reads a plan's intakebot-answer count from `events.jsonl`: `question-answered` events
  whose `answerer_uid` is `FLEET_INTAKEBOT_UID`, joined by `question_id` to the
  `plan-question` event whose `detail.plan` names the plan.
- A correcting owner answer finds its question by repo and plan, since a resumed plan
  holds a later lease than its question id names. It waits for the resumed session
  to end, like any resume request.
