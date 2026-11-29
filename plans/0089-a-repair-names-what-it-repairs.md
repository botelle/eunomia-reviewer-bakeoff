---
id: 0089-a-repair-names-what-it-repairs
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-plan"
  - "docs/feature-plans.md"
  - "docs/plan-graph.md"
  - "docs/plan-ledger.md"
  - "tests/test_plan_repairs.py"
  - "plans/0089-a-repair-names-what-it-repairs.md"
depends_on:
  - "path:tests/test_plan_graph.py"
  - "path:tests/test_plan_ledger.py"
---

# A plan that repairs another says which one, and what kind of defect

## 1. Goal

A plan can declare `repairs:`, which names the earlier plans it fixes, reverses
or completes, together with the class of the defect. `fleet-plan lint` checks
it, `fleet-plan graph` draws it, and `fleet-plan ledger` counts it against the
plan that was repaired. After this plan, "which plans needed repairing, and
why" is a query rather than a reading of prose.

## 2. Deliverables

### Why this is needed

`docs/measurements/plan-vs-pr-review.md` (eunomia#589) measured 71 dispatched
plans across eunomia, lynceus and infra. PR review findings were countable
from the forge. The defects that cost the most were not:

- a plan built before its dependency (0020, repaired by 0057);
- a lease missing a contract kept in two places (0014);
- a file lease written as a functional dependency (lynceus 0012 on 0011);
- decisions reversed (0004 by 0010, 0017 by 0080, 0065 by 0081).

Each of these exists only as a sentence in a later plan. The measurement had to
find them with a keyword scan and then read every hit by hand. The scan is
noisy, and it cannot count what it did not match.

**D1 — the field.** `repairs:` is a list whose entries have the form
`<plan-id>:<class>`, inline or as a block, parsed by the existing
`parse_list_field`. An absent field means `[]`. Classes are a closed set:

| class | meaning |
|---|---|
| `sequencing` | built in the wrong order, or an edge was missing or pointed the wrong way |
| `contract` | two plans disagreed about an interface, a schema or a shared constant |
| `scope` | the plan's deliverables or lease left out something it needed |
| `decision` | the plan's decision was reversed or superseded |
| `code` | the plan was right and the implementation was wrong |

**D2 — lint.** For each entry:
- the entry is malformed (no `:`, or an empty side): error, at any status;
- the class is not in the set: error, at any status, naming the set;
- the id resolves nowhere in this repo: error, the same rule `depends_on`
  applies to a plan-id edge;
- the entry names the plan itself: error.

**D3 — graph.** `fleet-plan graph` gains a top-level `repairs` list of
`{"from", "to", "class"}` in JSON, and a separate edge style in the rendered
output. `edges` is unchanged.

**D4 — ledger.** Each row gains `repaired_by`, a list of
`{"id", "class"}` naming the plans that repair it (an empty list when none do).
The table format shows the count and the classes. `counts` gains `repaired`,
the number of rows with a non-empty `repaired_by`.

**D5 — docs.** `docs/feature-plans.md` (the Format section: what the field is
for, the class table, and that it never gates dispatch). Also
`docs/plan-graph.md` and `docs/plan-ledger.md` (the new key and column).

**D6 — `tests/test_plan_repairs.py`.**

## 3. Boundaries

- **`repairs` never gates dispatch, and nothing in `fleet-watch` reads it.**
  *Why it matters:* it records history, not a prerequisite. A repair that gated dispatch
  would make the fixing plan wait on the plan it is fixing, which is exactly
  the kind of wrong edge in lynceus 0012 that this plan exists to make
  countable. D3 keeps it out of `edges` for the same reason: layering,
  unreachability and cycle detection all walk `edges`, and a repair edge in
  there would change every one of them.
- **Do not backfill existing plans.** The measurement lists candidates. Whether
  each one is a repair, and of which class, is the owner's judgment, recorded
  in that document as judgment. Adding them here would also put a dozen other
  plan files into this lease.
- **Do not infer `repairs` from plan prose.** Do not add a lint warning that
  scans for "supersedes" or "gap". *Why it matters:* the measurement ran that scan, and
  most of its hits were Resources lines and cross-references, not repairs. A
  heuristic that runs on every lint would turn that noise into warnings people
  learn to ignore.
- **The class set is closed. Do not add an `other` class or free text.**
  *Why it matters:* an open field cannot be counted. That is the lesson of `spec_impact`
  being free text (0015 §"the real #42 defect"). A defect that fits no class is
  a reason to amend this table in a reviewed PR, not to work around it.
- **Never write to the repaired plan's file.** The edge lives on the plan doing
  the repair, as `depends_on` does. *Why it matters:* the repaired plan is usually
  `done`. Editing it needs its own PR, it takes a lease on a file nobody is
  working on, and it rewrites the record of what was dispatched.
- **The ledger JSON only grows.** Add `repaired_by` and `counts.repaired`, and
  do not rename, remove or retype any existing key. *Why it matters:* lynceus serves this
  output unchanged to its app (`api/lynceus/plans.py`, `GET /api/v1/plans`),
  and its Swift model decodes `class` and the other row fields by name. An
  added key is ignored by that decoder. A changed one breaks the Plans screen
  in another repository, and no test here would see it.
- **`code` is a valid class, and lint accepts it without comment.** *Why it matters:* the
  measurement found that most HIGHs start in code. A repair plan for a code
  defect is the baseline the other classes are compared against. Leaving it out
  would make the counts say plans are worse than they are.

## 4. Definition of done

- `python3 -m pytest -q tests/test_plan_repairs.py tests/test_plan_graph.py
  tests/test_plan_ledger.py tests/test_fleet_plan.py` passes.
- The tests prove each D2 rule both ways, each with one case that passes and
  one that fails. They cover block and inline forms. They show that a plan with
  a `repairs` entry has identical `edges`, layers and unreachable set to the
  same plan without one. They show that `repaired_by` lands on the target row
  and not on the source row.
- `python3 bin/fleet-plan lint plans/*.md` reports nothing new on the current
  `main`, since no plan carries the field yet.
- A ledger JSON produced before and after the change, from the same fixture,
  differs only by the added keys. This is a test, not a manual check.

## 5. Handoff

No existing plan carries `repairs:` yet — per Boundaries, tagging the
measurement's candidates (0057→0020, 0080→0017, 0081→0065, and the rest) is
the owner's judgment to make in a reviewed PR, not something this plan does.

The first query against the field, run here against the real `plans/` on this
branch (`fleet-plan graph plans/*.md --format json`), returned `"repairs": []`
over 76 nodes — expected, since nothing has been tagged. That is also the
regression check: the same command against `main` before this plan returns no
`repairs` key at all, so the answer changed from "key absent" to "key present,
empty" and nothing else moved. The next session that tags a candidate should
re-run it and expect exactly one entry back.

## 6. Resources

- lease: branch `feat/0089-…`; paths as declared above. `plans/0015-ignition-gate.md`
  also lists `bin/fleet-plan`, but it is `draft` and holds no lease until it
  dispatches.
- `docs/measurements/plan-vs-pr-review.md` (eunomia#589, open when this was
  filed): the evidence and the candidate list. This plan does not need that PR
  merged to be built.
- `bin/fleet-plan`: `parse_list_field`, `lint`, `graph`, `ledger`.
- plans 0047 (graph) and 0061 (ledger): the two surfaces this extends.
- `api/lynceus/plans.py` and `ios/Lynceus/Plan.swift` in operator/lynceus: the
  ledger's consumer outside this repo.
