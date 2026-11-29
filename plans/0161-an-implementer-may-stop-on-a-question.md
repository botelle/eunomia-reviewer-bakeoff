---
id: 0161-an-implementer-may-stop-on-a-question
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "SPEC.md: `plan-question` joins the closed event set, with its detail paragraph, in this change (tests/test_event_type_sync.py); Principle 4 and docs/plan-dispatch.md are updated by the ADR-0027 docs PR this plan depends on."
paths:
  - "bin/implementer-preamble.md"
  - "bin/orchestrator"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "tests/test_orchestrator_question.py"
  - "tests/test_event_type_sync.py"
  - "plans/0161-an-implementer-may-stop-on-a-question.md"
depends_on: [path:docs/adr/0027-an-implementer-may-stop-on-a-question-and-an-answer-resumes-it.md]
---

# An implementer may stop on a question instead of guessing

## 1. Goal

An implementer whose plan does not decide something the work depends on can
end its session with a structured question. The orchestrator posts that
question where the plan's work lives, records `plan-question`, and holds the
lease. The run stops as a question, not as a failure. So the decision reaches
someone who can make it, instead of being guessed and found later in review or
rework.

## 2. Deliverables

This is ADR-0027 §1, §2 and §4's first half (the record). Measured 2026-10-26:
0 of the 93 `plan-failed` events in the previous 30 days cite ambiguity, a
missing decision or a question. Implementers guess.

- **D1. `bin/implementer-preamble.md`** gains a section, "When the plan does
  not decide". If the plan, its ADRs and its flow spec are all silent on a
  behaviour the work depends on, the implementer pushes what it has. It then
  ends its final message with exactly one fenced block tagged
  `plan-question`, holding JSON:
  `{"section": "<plan section found silent>", "question": "...", "why": "...", "blocking": true, "options": ["...", ...]}`.
  Everything except `options` is required. The preamble says plainly that a
  question about something the plan does decide is a defect in the run, and
  that a question is not a way to hand off work.
- **D2. The orchestrator reads it.** After the implementation session ends,
  and before the review loop, the orchestrator reads the session's final
  result text (the same text it already writes to the transcript). If that
  text holds a `plan-question` block:
  - It validates the block: exactly one, valid JSON, required fields present,
    `question` under 2,000 characters. Anything else is a `plan-failed` with
    reason `malformed plan-question`, because a broken question must not
    look like a run that asked nothing.
  - It scans `question`, `why` and `options` with the same patterns
    `redact_transcript()` uses. A match is a `plan-failed` with reason
    `plan-question carried a secret`, and nothing is posted.
  - It mints `question_id` = `q-<lease id>-<n>`.
  - It posts a comment with `post_comment()`: on the plan's marked PR when one
    exists, or otherwise on a new issue in the plan's repo titled
    `Question on plan <plan id>`. The comment carries the question, the
    section, the options, and the line
    `Answer with a comment whose first line is: Answer: <question_id>`.
  - It emits `plan-question` with `detail`: `plan`, `question_id`, `section`,
    `question`, `blocking`, and `where` (`{"pr": n}` or `{"issue": n}`).
  - It holds the lease as `_stop()` does, but with no `plan-failed` event and
    no failure page.
- **D3. The event.** `plan-question` joins `EVENT_TYPES` in `bin/fleet-emit`,
  the copy in `bin/fleet-events`, and SPEC.md's closed set, with its detail
  paragraph. `tests/test_event_type_sync.py` keeps all three in step.
- **D4. No block, no change.** A session whose result holds no
  `plan-question` block behaves exactly as today.

## 3. Boundaries

- **A question is not a `plan-failed`.** ADR-0027 §1. A question paged as a
  failure would be triaged as a failure: mopsus would compose a brief, and the
  owner would read a handle for something that only needs an answer.
- **Hold the lease. Don't release it.** Releasing returns the plan to the
  pool, and a fresh dispatch would meet the same silence and ask again
  forever (the same reason `_stop()` holds it). Plan 0162's answer is what
  resumes it.
- **Parse one structured block, never prose,** because a regex over "I wasn't
  sure whether…" would turn every hedge into a page, and miss the questions
  that are phrased as statements. The implementer opts in by writing the
  block.
- **Scan before posting.** The question is posted to a forge thread and
  recorded in the event log, and Principle 6 forbids secret material in
  `~/dev/.fleet/`. A question that quoted a credential it had read would put
  it in both.
- **Don't build the answer path here.** Resuming on `Answer:` is plan 0162. If
  this plan merges first, a question waits until 0162 lands, which is the
  safe direction: the plan does not proceed.

## 4. Definition of done

1. A fake implementer session whose result ends with a valid `plan-question`
   block produces:
   - one `plan-question` event carrying the detail fields;
   - one comment on the marked PR, through a stub forge, carrying the
     `Answer: <id>` instruction;
   - a lease still held;
   - and no `plan-failed`.
2. With no marked PR, the question goes to a new issue, and `where` names
   it.
3. Two blocks, invalid JSON, or a missing `section` each give one
   `plan-failed` with reason `malformed plan-question`, and post nothing.
4. A `question` carrying a token that `redact_transcript()` would redact
   gives a `plan-failed`. Nothing is posted, and the event holds no part of
   the token.
5. A result with no block takes today's path unchanged. The existing
   orchestrator tests pass untouched.
6. `tests/test_event_type_sync.py` passes, with `plan-question` in all three
   copies.
7. `python3 -m pytest tests/ -q` is green.

## 5. Handoff

Record the block format exactly, since operator/intakebot plan 0015 reads the event
and the fleet's implementers write the block. Also record the comment wording,
and where a question goes when no PR exists.

## 6. Resources

The lease above. No credentials beyond the orchestrator's own.
