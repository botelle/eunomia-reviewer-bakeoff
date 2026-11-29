---
id: 0222-a-plan-question-event-carries-its-why-and-options
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "tests/test_plan_question_event_fields.py"
  - "docs/plan-dispatch.md"
  - "docs/declared-behaviour.md"
  - "plans/0222-a-plan-question-event-carries-its-why-and-options.md"
depends_on: []
---

# A plan-question event carries its why and its options

## 1. Goal

The `plan-question` event records the implementer's `why` and `options`
beside the question, so a client that reads the event (intakebot, and through it
the owner's Intakeapp inbox) can show why the question matters and offer one
button for each option.

## 2. Deliverables

This is step 2 of the sequence "the owner answers a fleet question in
Intakeapp". Today `handle_plan_question` in `bin/orchestrator` posts the whole
question on the forge thread, but the event it emits holds only `plan`,
`question_id`, `section`, `question`, `blocking` and `where`. The `why` and
the `options` reach the comment and nothing else. intakebot reads the event and
never the thread (intakebot plan 0015), so it cannot show either.

- **D1. The event.** The `emit("plan-question", …)` detail gains `why` (the
  string, as validated) and `options` (the list, as validated; `[]` when the
  implementer offered none). Both are the values `read_plan_question`
  returned, after `question_carries_secret` passed. Nothing else in the
  detail changes, and no existing key is renamed.
- **D2. Tests, `tests/test_plan_question_event_fields.py`.** A valid question
  with two options emits both fields with the exact strings. A question with
  no `options` key emits `options: []`. A question refused for a secret
  emits no `plan-question` at all (today's behaviour, pinned here so the new
  fields cannot leak one). `bin/fleet-events --type plan-question --json`
  over a log holding the new event prints both fields.
- **D3. Docs.** `docs/plan-dispatch.md` and `docs/declared-behaviour.md`
  name the two fields where they describe the event.

No route or screen changes.

## 3. Boundaries

- **Do not change what a valid question is,** because
  `bin/implementer-preamble.md` is the contract every implementer was given,
  and a question that was valid yesterday must still stop the run today. No
  new limit on the number or length of options belongs here; a reader that
  wants a limit applies it when it shows them.
- **Do not change the comment or `ANSWER_INSTRUCTION`,** because the
  `Answer: <question id>` first line is what `fleet-watch` and `load_answer`
  match (ADR-0027 §3), and it is the path that still works when intakebot is
  down. The owner stops typing it because intakebot posts it for him, not
  because the line changes.
- **Do not change `fleet-watch`'s page text or timing,** because the page is
  the backstop for a intakebot outage, where the comment it describes is the
  only working answer path. How soon it fires is the `question_page_minutes`
  setting, which the owner changes without a plan.
- **Emit the fields only after the secret check,** because the event log is
  read by other services and survives in `fleet.db`. `options` and `why` are
  already scanned by `question_carries_secret`; keep the emit after it, as
  it is today.
- **Do not touch `tests/lane/test_0161_plan_question_contract.py`,** because
  lane tests belong to the test lane (ADR-0006), and adding keys to the
  event does not break a test of the existing ones.
- **Do not add the fields to `question-answered`,** because that event
  records who answered and which comment, and a reader joins the two by
  `question_id`.

## 4. Definition of done

1. `python3 -m pytest tests/test_plan_question_event_fields.py tests/test_orchestrator_question.py -q`
   is green.
2. `python3 -m pytest tests/ -q` shows no new failure against `main`.
3. `python3 bin/fleet-plan lint plans/0222-a-plan-question-event-carries-its-why-and-options.md`
   reports 0 problems.

## 5. Handoff

Record one emitted event's detail, keys only, and whether `bin/fleet-events`
needed any change to pass the fields through (it is not in the lease; if it
does need one, stop with a `plan-question` instead of widening the lease).

## 6. Resources

- The lease above.
- intakebot plan 0027 (operator/intakebot) waits for this on the eunomia pin with a
  `pin:` edge on `tests/test_plan_question_event_fields.py`.
