---
id: 0142-a-lane-test-says-what-it-covers
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-lane's prompt lists the plan's item ids and asks each test to name the ones it covers with a pytest marker; fleet-meet records those markers per test in the findings document. The result schema, the landing and the meeting's verdicts are unchanged."
paths:
  - "bin/fleet-lane"
  - "bin/fleet-meet"
  - "config/meeting-findings.schema.json"
  - "tests/test_lane_covers.py"
  - "docs/test-lane.md"
  - "plans/0142-a-lane-test-says-what-it-covers.md"
depends_on:
  - "0141-a-lane-prompt-carries-what-the-plan-touches"
---

# A lane test says what it covers

## 1. Goal

Every test a lane writes names the plan items it checks, and the meeting
records that, so two vendors' suites for one plan can be lined up item by
item even though their test names share nothing.

## 2. Deliverables

### What is true on `main` today (2026-10-17)

- Each tester (`sub-antigravity`, `sub-codex`) opens its own lane pull
  request for a plan, from the same prompt. `fleet-meet` runs each lane's
  tests against the implementation and records each test's node id, outcome
  and reason (its `meet_report` plugin). Nothing says which part of the plan
  a test is about.
- `fleet-meet`'s `compare` decides only whether two lanes saw byte-identical
  prompts. It does not compare what they tested.
- Plans name their items in two places: deliverables in §2, as `### D<n>.`
  headings or `**D<n>:**` bold leads (both forms are on `main`), and
  definition-of-done items in §4, as a numbered list.

### D1. The plan's item ids

`fleet-lane` derives the plan's item ids from the plan text: `D<n>` for each
deliverable heading or bold lead in §2, and `DoD<n>` for each numbered item
in §4, in order, deduplicated. A plan with none has an empty list.

### D2. The prompt asks for them

The preamble tells the tester the ids, each with its first line of text, and
asks it to mark every test with `@pytest.mark.covers("D2", "DoD4")` naming the
ids that test checks, and only those. A test may name none. The instruction
sits in the preamble, before the plan, in the order plan 0141 fixed, and
counts toward its budget.

### D3. The meeting records them

`fleet-meet`'s plugin registers the `covers` marker (so pytest does not warn
or fail on it) and writes, for each test, the ids its `covers` markers name.
Each test entry in the findings document gains `covers` (a list of strings)
and `covers_unknown` (ids named that are not in the plan's list, computed
the same way as D1 from the plan at the implementation head). Both are
optional in the schema, so a document written before this plan still
validates.

### D4. Tests

`tests/test_lane_covers.py`:

- id extraction from a plan with `### D1.` headings, one with `**D1:**` leads,
  one with a §4 numbered list, and one with none;
- the prompt names every id with its first line, in order, inside the budget;
- a meeting of a lane whose tests carry `covers` markers records them per
  test, and an id not in the plan lands in `covers_unknown`;
- a test with no marker records `covers: []`; pytest emits no unknown-marker
  warning for `covers`.

### D5. Docs

`docs/test-lane.md`: the ids, the marker, and the two new findings fields.

## 3. Boundaries

- **Do not let a missing marker fail a test or a lane**, because a blind
  tester may reasonably write a test it cannot attribute; an untagged test is
  still a test, and the comparison (plan 0143) reports it as untagged.
- **Do not infer coverage from test names or docstrings**, since two vendors
  name tests differently and a guess here would make the comparison report
  agreement or disagreement that is not there.
- **Do not change the lane result schema**, because the marker travels in the
  test code the tester already writes; a second channel for the same fact
  could disagree with the code.
- **Do not number items the plan did not number**, because an id the plan's
  author never wrote cannot be checked by a reviewer against the plan.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_lane_covers.py tests/test_fleet_meet.py tests/test_fleet_lane.py`
   passes with `pytest-randomly`.
2. The next real lane run (any plan) produces tests carrying `covers`
   markers, and its meeting's findings list them. Record which share of the
   tests were tagged, per runner.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- The share of tagged tests per runner on the first real lanes, and any id
  the testers invented.

## 6. Resources

- plan 0102 (`fleet-meet` and its plugin), plan 0141 (the prompt's order and
  budget), plan 0143 (the comparison that reads these fields).
