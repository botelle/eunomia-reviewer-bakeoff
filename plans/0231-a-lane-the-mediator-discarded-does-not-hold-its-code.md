---
id: 0231-a-lane-the-mediator-discarded-does-not-hold-its-code
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-merge"
  - "tests/test_fleet_merge_harness_gap.py"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "plans/0231-a-lane-the-mediator-discarded-does-not-hold-its-code.md"
depends_on: []
---

# A lane the mediator discarded as a broken test no longer holds back the code it tested

## 1. Goal

`fleet-merge` check 9 accepts an implementation whose only failing lane
tests are ones the mediator found to be test faults, with verified
evidence, and whose lane `fleet-triage` closed for that reason. Every other
failure still blocks.

## 2. Deliverables

### Why (measured 2026-11-15)

- **intakebot#141 (plan 0031) could only land by a hand merge.** Its meeting at
  `fe5b043` ran 11 lane tests. 5 passed and 6 failed. `fleet-triage` classed
  all 6 as `test-harness-gap`, each with a citation into the lane's own test
  file that the wrapper verified. Examples: the harness wraps a FastAPI app as
  WSGI, it inserts into a table whose schema it never created, and it picks the
  wrong callable as the loader. On that ruling plan 0176 closed the lane (#142)
  and `fleet-deps` posted `eunomia/meeting` success. mergebot still refused
  #141 on every pass: `not merged at check 9 integration tests: 6 of 11 tests
  are not pass` (`~/dev/.fleet/merge.log`). The owner merged it by hand.
- **The fleet trusts the ruling for the lane but not for the code.** 0176 acts
  on the class to throw the tests away. Check 9 (`_check_integration_tests` in
  `bin/fleet-merge`) reads `findings.json` only, never the triage beside it.
  So tests the fleet has already discarded block their implementation forever.
  0176's §3 left merging to "mergebot's rules", and nobody revisited check 9.
- **ADR-0006 §8 asked for this step and still says "Unmet".** "A vendor's
  classification of a failure is an input, never a finding … Triage is a
  code-aware step." Plan 0103 built that step. This plan's filing PR amends §8
  to say so, and to say what this plan builds: a verified `test-harness-gap`
  ruling is a finding that check 9 reads.

### D1. Check 9 accepts a discharged failure

In `bin/fleet-merge`, `_check_integration_tests` keeps every refusal it has
today, with one exception. When the only reason left is non-pass tests, it
reads `triage.json` from the same directory as `findings.json`
(`<work root>/meetings/<plan>/<head-sha12>/`). It passes only if **all** of
these hold:

1. `triage.json` exists and parses. Its `findings_digest` equals the sha256 of
   the `findings.json` bytes this check just read. Its `impl_sha` equals the
   head, its `plan` and `repo` match, and its `failure` is null.
2. **Every** non-pass test in the findings (keyed by lane runner and test id)
   appears in exactly one `dispositions[].tests` entry for that runner, with
   class `test-harness-gap`. Those classes come from verified items only:
   `fleet-triage` turns an unverified item into `undetermined`. Any other
   class, or a missing test, refuses.
3. Each disposition that carries such a test has `action: "close"` and
   `closed: true`.
4. **On the forge, each such lane PR is closed and not merged right now.** That
   is one `GET /pulls/<n>` per lane, through the module's existing read path. A
   lane a person reopened means a person disputes the ruling, so the check
   refuses until that is settled.
5. At least one test in the findings is `pass`. If every test failed as a test
   fault, no lane test exercised the code at all, and that is not evidence
   that the code works.

On a pass, the merge log line is
`merged (check 9: <k> lane tests discharged as test-harness-gap)`, so the
first time this happens can be found in `merge.log`. On a refusal, the reason
names the first condition that failed, for example
`9 integration tests: 6 of 11 tests are not pass; triage: test x is undetermined`.

### D2. Docs

- `docs/fleet-merge.md`, check 9: the discharge rule, its five conditions,
  and why: a test the fleet discarded cannot also block its code. Remove the
  "Known gap" paragraph only if this plan makes it untrue. It is about
  reviewer-approved lanes, so it most likely stays.
- The declared-behaviour entry for `bin/fleet-merge`: one line for the new
  pass and one for the new refusal text. **Edit whichever layout is on
  `main`.** If plan 0221 has split the document, edit
  `docs/declared-behaviour/fleet-merge.md`. Never create the layout that is
  not on `main`, because 0221's reader reports a gap when both layouts exist.

## 3. Boundaries

- **Only `test-harness-gap` discharges a failure.** `implementation-defect`
  says the code is wrong. `spec-or-contract-defect` and `skip-needs-contract`
  say nobody yet knows what the code should do. `undetermined` says the
  mediator could not tell. None of those is evidence the code is right.
- **Do not read the mediator's raw output (`raw`, `items`) for the class.**
  Read `dispositions[].tests` only, because that is the record 0176 acted on.
  It has already turned every unverified item into `undetermined`. Reading
  `raw` would let an item whose evidence failed verification through.
- **Do not trust a `triage.json` for other findings**, because a meeting re-run
  at the same head writes new findings. The digest match is what ties the
  ruling to exactly the results it judged. A stale ruling must refuse, not
  carry over.
- **Do not change `bin/fleet-triage`, `bin/fleet-meet` or `bin/fleet-deps`**,
  because this plan only reads their records. If a record lacks something
  check 9 needs, stop and say so in the PR rather than adding a field.
- **Do not discharge on a lane a person reopened**, because reopening is how
  the owner disputes a ruling (0176 §3, "reopening is a person's decision").
  The forge read in condition 4 is what sees that. The local `closed: true`
  cannot.
- **Do not relax checks 1-8, 10, or 0228's checks**, because each guards
  something different. In particular, check 8 still requires the
  implementation's own CI to be green, and that is the other half of the
  evidence the code works.
- **A critical repository is not affected**, because `fleet-merge` never
  merges one. Change nothing about that guard.

## 4. Definition of done

- `tests/test_fleet_merge_harness_gap.py` (new, using the doubles and `env`
  fixture in `tests/test_fleet_merge.py`), each case against a fake forge and a
  temporary work root:
  - #141's shape: 5 pass and 6 fail, a triage with matching digest and head,
    one disposition `close`/`closed: true` with all 6 as `test-harness-gap`,
    and the lane PR closed on the forge: merges, with the D2 log line.
  - The same with one of the 6 as `implementation-defect`, as `undetermined`,
    or missing from the disposition: refused, with the reason naming it.
  - Digest mismatch (findings rewritten after triage), `impl_sha` of another
    head, `failure` set, or no `triage.json`: refused.
  - Lane PR reopened on the forge: refused. Disposition `keep` or
    `closed: false`: refused.
  - All tests fail, all as `test-harness-gap`, lane closed: refused under
    condition 5.
  - All tests pass, with no `triage.json`: merges exactly as before.
- `python3 -m pytest tests/test_fleet_merge_harness_gap.py tests/test_fleet_merge.py tests/test_fleet_merge_owner_ready.py -q`
  passes, together with 0228's and 0229's test files when they exist on
  `main`. The full suite the repo's CI runs also passes.
- `python3 bin/fleet-plan lint plans/0231-a-lane-the-mediator-discarded-does-not-hold-its-code.md`
  reports 0 problems.

## 5. Handoff

In the PR body, list any open implementation PR that this rule would merge on
the first pass after the pin advances. Read them from `merge.log` refusals at
check 9 and their `triage.json`, so the owner knows what to expect.

## 6. Resources

- `bin/fleet-merge`: `_check_integration_tests`, `decide_src`
- `bin/fleet-triage`: the `dispositions` record, `lane_disposition` (verified
  items only), and the close path from plan 0176
- `docs/meeting-triage.md`: "The triager's answer is a claim, and the wrapper
  checks it" (the evidence rule per class)
- `docs/adr/0006-blackbox-test-lanes.md` §8, as amended by this plan's filing
  PR
- `~/dev/.fleet/work/meetings/0031-intakebot-serves-the-document-templates/fe5b043bf961/`
  (`findings.json`, `triage.json`): the real case
