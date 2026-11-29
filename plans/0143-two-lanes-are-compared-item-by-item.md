---
id: 0143-two-lanes-are-compared-item-by-item
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-meet adds a comparison of a plan's lanes, item by item, to the findings document when two or more lanes saw the same prompt, and fleet-triage posts it as a table beside its classifications. No event, lease or table changes."
paths:
  - "bin/fleet-meet"
  - "bin/fleet-triage"
  - "config/meeting-findings.schema.json"
  - "tests/test_lane_comparison.py"
  - "docs/test-lane.md"
  - "plans/0143-two-lanes-are-compared-item-by-item.md"
depends_on:
  - "path:tests/test_lane_covers.py"
---

# Two lanes are compared, item by item

## 1. Goal

When two vendors test one plan from the same prompt, the owner sees, for
each plan item, whether both covered it, whether they agree on the
implementation, and where they contradict each other, because that is where
the specification is ambiguous (ADR-0006 §3).

## 2. Deliverables

### What is true on `main` today (2026-10-17)

- Each tester opens its own lane pull request; the owner chose to keep one
  pull request per tester (2026-10-17), so one vendor's defect does not block
  the other's tests.
- `fleet-meet` runs each approved lane separately and records per-test
  outcomes. `compare` says only whether lanes saw byte-identical, verified
  prompts.
- `fleet-triage` posts one comment per findings digest on the implementation
  pull request: classified failures with cited evidence, and the lane gaps it
  could verify as contradicted.
- Plan 0142 adds `covers` (the plan item ids a test names) to each test in
  the findings document. This plan depends on it.

### D1. The comparison

When the meeting has two or more lanes and `compare` says they are
comparable, the findings document gains `comparison`:

- `items`: one entry per plan item id (plan 0142's list), each with, per
  lane, the number of tests covering it and how many passed, failed or were
  skipped, and a `verdict`:
  - `agree-pass`: every lane covers it and all those tests pass;
  - `agree-fail`: every lane covers it and each has a failure;
  - `disagree`: every lane covers it, one lane's tests all pass and
    another's do not;
  - `one-lane`: only some lanes cover it;
  - `uncovered`: no lane covers it.
- `untagged`: per lane, the tests with no `covers`, with their outcomes.
- `lanes_missing`: lanes the plan dispatched that are not in this meeting
  (not run, not approved, refused), each with its reason, read from the
  meeting's own `not_run` and the plan's `lane-dispatched` events. When any
  lane is missing the comparison is marked `partial: true`.

When the lanes are not comparable, `comparison` is absent and the document
keeps `compare`'s reason.

### D2. Triage posts it

`fleet-triage`'s comment gains a `### Lanes compared` section before its
classifications: one table row per item (id, its first line, each lane's
pass/fail/skip counts, the verdict), then the untagged counts and any
missing lane. A `disagree` row links to the failing tests' entries in the
classified section when triage classified them. The section is rendered from
the findings document alone; no model writes it.

### D3. Gaps side by side

The comparison also carries each lane's gaps, as the lanes wrote them. Gaps
carry no item ids, so they are not matched to each other; the comment lists
them under the table, per lane, side by side and fenced, so the owner can see
what each vendor said it could not test. Triage's existing gap check is
unchanged.

### D4. Tests

`tests/test_lane_comparison.py`, with findings documents built in the test:

- two comparable lanes produce each of the five verdicts on suitably built
  outcomes;
- a missing lane marks the comparison `partial` and names its reason;
- lanes with different prompt hashes produce no `comparison`;
- the triage comment renders the table, the untagged counts, the missing
  lane and each lane's gaps, and contains no text that did not come from the
  document or the plan.

### D5. Docs

`docs/test-lane.md`: the comparison, the verdicts, and the triage section.

## 3. Boundaries

- **Do not merge the two lanes' pull requests or tests into one**, because
  the owner chose one pull request per tester: reviewers judge each vendor's
  suite on its own, and a combined pull request would let one vendor's HIGH
  block the other's sound tests.
- **Do not compare lanes that saw different prompts**, because then a
  disagreement is about their inputs, not the specification (ADR-0006 §3);
  `compare` already decides this.
- **Do not let a model write the table**, since it is a count over recorded
  outcomes; a model would be one more place for it to be wrong. Triage's
  model classifies failures, as now.
- **Do not open a plan or an issue from the comparison**, because turning
  findings into a follow-up plan is a separate decision, still to be designed
  with the owner.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_lane_comparison.py tests/test_fleet_meet.py tests/test_fleet_triage.py`
   passes with `pytest-randomly`.
2. The first plan met with both a `sub-antigravity` and a `sub-codex` lane,
   after plan 0142 is built, gets a triage comment with the table. Record its
   counts per verdict.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- The first real comparison's verdict counts, and how many `disagree` rows
  triage traced to a spec defect versus a test defect.

## 6. Resources

- ADR-0006 §3 (two vendors on one bundle), plan 0102 (`fleet-meet`), plan
  0103 (`fleet-triage`), plan 0142 (`covers`).
