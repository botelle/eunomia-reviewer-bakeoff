---
id: 0065-a-reviewer-is-configurable-and-always-fable
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "docs/per-repo-models.md"
  - "tests/test_reviewer_runner.py"
  - "plans/0065-a-reviewer-is-configurable-and-always-fable.md"
depends_on:
  - "path:bin/fleet-models"
---

# A repo can add an nth reviewer, and no repo can quietly buy a cheaper one

## 1. Goal

`plan_reviewer` and `code_reviewer` become settable — and the only runners they
accept are Fable ones, so the "Fable on every PR" ruling stops depending on
nobody adding a flag.

## 2. Deliverables

### Two of the seven positions cannot be set at all

Measured 2026-09-21:

```
$ fleet-models set operator/eunomia code_reviewer sub-fable
fleet-models: 'sub-fable' is not a runner bin/orchestrator's RUNNERS carries
              (known: ['api-sonnet', 'local-qwen', 'sub-opus', 'sub-sonnet'])
```

Plan 0048 created rows for all seven of ADR-0009 §1's agentic positions, and
**`RUNNERS` has no Fable entry**, so the two reviewer positions accept nothing
meaningful. The owner's request — *"we should be able to add or remove
additional model reviewers"* — has a schema and no vocabulary.

### And the reason it is missing is a policy, not an oversight

`~/agent/dispatch-review.py`:

```python
MODEL = "claude-fable-5-1"   # not configurable — see the policy note above
```

> **Fable on every PR, hard stop.** There is no cheap tier and no docs
> exemption… *If you are tempted to add a `--model` flag, read that sentence
> again.* — the operator, 2026-08-26

**So adding `sub-fable` to `RUNNERS` is not sufficient; it is dangerous on its
own.** The moment reviewer positions accept a runner, a repo can be set to
`code_reviewer = sub-sonnet` and the ruling is broken on a repository nobody is
watching, silently, per repo.

**D1 — `sub-fable` in `RUNNERS`**, `--model claude-fable-5-1`, `local_cli`, the
same shape as `sub-opus`. The id is pinned exactly: `claude-fable-5.1` and
`claude-fable-51` are both rejected by the catalog.

**D2 — `REVIEWER_POSITIONS` accept Fable runners only.** `fleet-models set`
refuses any other runner for `plan_reviewer` or `code_reviewer`, naming the
policy and its date in the refusal. Enforced **at write and at read**, because a
row written before this lands must not become live by surviving.

**D3 — the check is a property of the runner, not a name match.** A `fable`
substring test breaks the day a runner is called `api-fable` or `sub-fable-6`.
`Runner` gains a `family` field; the rule is `family == "fable"`.

**D4 — the policy moves from a comment into code that refuses**, and
`dispatch-review.py`'s note is cited as its origin rather than replaced. That
file is in `operator/talos`, unversioned here, and **this plan does not change
it** — see §3.

**D5 — `docs/per-repo-models.md`** and **D6 — `tests/test_reviewer_runner.py`**.

## 3. Boundaries

**This plan does not make `dispatch-review.py` read `repo_model`.** *Why it
matters:* that file lives in `operator/talos` and is the thing that actually
spends the Fable quota. Wiring it here would mean a eunomia plan changing
another repository's unversioned tool, and the review pipeline is the one
mechanism that must not break while being changed. This plan makes the
configuration *expressible and safe*; consuming it is a talos change with its
own review.

**A reviewer row is recorded and not yet read — and the docs must say so.** *Why
it matters:* after this lands, `fleet-models set … code_reviewer sub-fable`
succeeds and **changes nothing about what runs**. A reader who assumes otherwise
configures a second reviewer and waits for a review that never comes. That is
the same "control the operator will believe" failure ADR-0009 §1 named when it
refused dropdowns for mechanical positions.

**Never add a Fable runner that is not pinned.** *Why it matters:* `MODEL` in
`dispatch-review.py` carries a warning that the id is exactly
`claude-fable-5-1`, and that two plausible spellings are rejected by the
catalog. A runner that resolves a family alias would move the reviewer's model
without a decision, which is the half of the ruling that survives even when the
other half is relaxed.

**Do not relax the rule for `tester`, `mediator` or the supervisors.** *Why it
matters:* the ruling names reviews, and those positions have no equivalent
policy. Extending the restriction would be inventing one; leaving them open is
the status quo the owner chose.

**Enforce at read as well as write.** *Why it matters:* the table already exists
and already accepts rows for these positions through a direct write. A
write-time check alone leaves any pre-existing or hand-inserted row live, and
the read is what a dispatch actually obeys.

## 4. Definition of done

- `fleet-models set <repo> code_reviewer sub-fable` succeeds; the row reads back
  with layer `repo`.
- `fleet-models set <repo> code_reviewer sub-sonnet` is **refused**, and the
  message names the 2026-08-26 ruling and the runners that would be accepted.
  Same for `plan_reviewer`.
- `implementer`, `tester`, `mediator`, `impl_supervisor` and `test_supervisor`
  still accept `sub-sonnet` — asserted, so the restriction cannot creep.
- A `code_reviewer` row holding a non-Fable runner, **inserted directly into the
  table**, is refused at read with the same message — asserted by writing it
  with raw SQL, since no supported path can create it.
- The check reads `Runner.family`, not the runner's name: a fixture runner named
  `sub-sonnet-fable-ish` with `family="claude"` is refused, and one named `x`
  with `family="fable"` is accepted.
- `sub-fable`'s argv pins `claude-fable-5-1` exactly — asserted against the
  literal, so a "tidy" to `claude-fable-5.1` fails.
- `docs/per-repo-models.md` states that reviewer rows are **recorded and not yet
  read**, and names what would have to change in `operator/talos` for them to be.
- `python3 -m pytest tests/test_reviewer_runner.py -q` passes.

## 5. Handoff

Record whether anyone tried to set a non-Fable reviewer. The refusal is the
policy's first enforcement in code rather than in a comment, and whether it ever
fires is the evidence for whether the comment was load-bearing.

Record what talos needs in order to read these rows. This plan deliberately
stops at expressible-and-safe, and the next plan is the one that spends.

## 6. Resources

- `~/agent/dispatch-review.py` (`operator/talos`) — `MODEL` and the 2026-08-26
  policy note this encodes
- [ADR-0009](../docs/adr/0009-a-lane-may-have-a-supervisor.md) §1 — reviewers as
  an agentic position, and §3's "any position takes any runner in the registry",
  which this narrows for two positions and states why
- `plans/0048-a-repo-chooses-its-models.md` — the table and the precedence chain
- `bin/orchestrator` `RUNNERS` — the registry D1 extends
