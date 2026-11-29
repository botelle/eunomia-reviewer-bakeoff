---
id: 0072-a-runner-has-a-provenance-class
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none — no SPEC section moves, no event type, no lease shape; `repo_model` gains no column and `EVENT_DETAIL_KEYS` is untouched, because the class is a property of the runner registry, not of a configuration row"
paths:
  - "bin/orchestrator"
  - "bin/fleet-models"
  - "docs/per-repo-models.md"
  - "tests/test_provenance_class.py"
  - "plans/0072-a-runner-has-a-provenance-class.md"
depends_on:
  - "path:docs/adr/0011-a-runner-has-a-provenance-class.md"
  - "path:tests/test_vendor_runners.py"
  - "path:tests/test_orchestrator_ci.py"
  - "path:launchd/org.eunomia.fleet-db-snapshot.plist"
---

# A runner declares where its weights came from, and the registry refuses the seats that class may not hold

## 1. Goal

Every entry in `bin/orchestrator`'s `RUNNERS` declares a provenance class,
`bin/fleet-models` refuses to seat a class at a position ADR-0011 §2 forbids,
and `bin/orchestrator` refuses at spawn time to run an open-weights runner that
carries a credential or any environment beyond its own model endpoint.

## 2. Deliverables

ADR-0011 is the decision; this plan is the mechanism. Read on `origin/main` at
eb774fb, `RUNNERS` declares seven fields and none of them says where the weights
came from:

```
Runner = collections.namedtuple(
    "Runner", "name argv local needs extra_env unwired family")

sub-sonnet   local_cli   family claude
sub-opus     local_cli   family claude
sub-fable    local_cli   family fable
api-sonnet   api_key     family claude   extra_env ANTHROPIC_API_KEY
local-qwen   None        family qwen     extra_env OLLAMA_HOST   unwired
```

`family` exists because plan 0065 needed a declared attribute to test the
reviewer rule on. The class is the second such attribute and is added the same
way.

**D1 — `Runner` gains `provenance`, and the closed set lives beside `RUNNERS`.**
One of `us-hosted`, `us-open`, `cn-open`, as a module-level tuple in
`bin/orchestrator` next to the registry, with ADR-0011 named in the comment.
Every existing entry gets its value: `sub-sonnet`, `sub-opus`, `sub-fable` and
`api-sonnet` are `us-hosted`; `local-qwen` is `cn-open`. A test asserts that no
runner lacks a class and that no runner carries a word outside the set, so the
next runner added cannot be added without one. The field is appended to the
namedtuple, so every positional construction in the file names it explicitly.

**D2 — `fleet-models` refuses the forbidden seats, at write and at read.** The
shape is the one plan 0065 built and this extends rather than copies: a
`PROVENANCE_POSITIONS` table mapping each class to the positions it may hold
(`us-hosted`: all seven; `us-open`: `implementer`, `tester`, `mediator`;
`cn-open`: `implementer`), and a `ProvenanceRunnerRefused(UnknownRunner)` so
every caller that already turns a refused runner into a message or a `Stop`
handles this one unchanged. `validate_runner(name, position)` performs both
checks; the reviewer-family check stays exactly as it is and runs first, since
its refusal message is the more specific one for a reviewer seat. The refusal
names ADR-0011 and the class, not the runner's vendor. Read-side enforcement
matters for the same reason it did in 0065: a row written before this lands must
not become live by surviving.

**D3 — the orchestrator refuses an open-weights runner that is not in its box.**
A spawn-time check in the path that already refuses on credentials and zone
(`route_implementer`, where `runner.needs` and the ADR-0006 §7 allowlist are
enforced today): for a runner whose class is `us-open` or `cn-open`,
`runner.needs` must be `None`, and `runner.extra_env` must name at most the one
variable that is that runner's model endpoint. Anything else is a `Stop` whose
message says which field violated ADR-0011 §3 and what its value was. Not a
downgrade, not a fallback to a smaller environment: the registry is wrong and
the run does not start.

**D4 — `docs/per-repo-models.md` documents the classes and the box.** A section
alongside the existing positions table: the three classes with one example each,
the position matrix D2 enforces, and what the box is (no credential, no
environment beyond the endpoint variable, no pull request of its own, output
reviewed by a Fable runner under plan 0065). It cites ADR-0011 as the authority
and states, as ADR-0011 §5 does, that the line between the two open classes is a
judgment about the labs rather than a property of the weights.

**D5 — `local-qwen` gains its class and nothing else.** It stays declared and
unwired for the reason already recorded in its entry (plan 0010 §5: the
agent-bus worker consumes a task file from the bus, not a prompt on stdin). This
plan adds `cn-open` to that entry and adds no wiring, no harness and no second
code path.

## 3. Boundaries

- **Do not test the runner's name.** Plan 0065 D3 settled this: a `fable`
  substring test breaks the day a runner is called `api-fable`, and a `qwen` or
  `glm` substring test breaks the same way and worse, because the failure is
  silent permission rather than a loud refusal. The class is a declared field
  and the policy reads that field only.
- **Do not add a fourth class for "unknown" or "unclassified".** A runner
  without a class is a registry error and D1's test is what makes it one. A
  fourth word would give the next author a legal way to skip the decision, which
  is the whole thing this plan is buying.
- **Do not wire `local-qwen`.** That is plan 0010 §5's boundary and a separate
  decision with its own harness question. Attaching a class to an unwired runner
  is the cheap half and the safe half; wiring it is where the box has to be built
  rather than declared.
- **Do not treat the classes as a ranking of model quality.** The fleet cannot
  rank models on its own evidence at all: ADR-0009's Context records that every
  routed dispatch used `sub-sonnet`, so there has never been a second arm, and
  `docs/feature-plans.md`'s 2026-08-26 bakeoff found the decisive variable was
  context carried between sessions rather than which model ran. A session that
  reads this plan as "US models are better" will write a refusal message that
  says so, and that message is wrong: the classes are about conduct and blast
  radius, not capability.
- **Do not touch ADR-0006 §7's zone rule or the `local` flag it is expressed
  through.** Zone decides whether a plan's text may reach a cloud backend;
  provenance decides which seat a runner may hold and what it may carry. They
  compose, and a plan passes both. Folding one into the other would make a
  `zone: private` plan look like a provenance decision and lose the allowlist
  polarity 0006 §7 exists to protect.
- **Do not remove `SSH_AUTH_SOCK` from `_ENV_ALLOW` as part of "no pull request
  of its own".** The orchestrator's own comment records the measurement
  (2026-09-10, pr-proxy 0002-ci-logs): withholding it broke the one thing an
  implementer exists to do, and bought nothing, because a child holding only the
  allowlist recovers the agent in one line. ADR-0011 §3's "opens no pull request
  itself" is a statement about the harness that spawns an open-weights runner,
  not a change to this allowlist. Narrowing the push identity is a real change
  and needs its own plan.
- **Do not add a column to `repo_model` or a key to `EVENT_DETAIL_KEYS`.** The
  class is a property of the runner, so the row that names the runner already
  carries it transitively; `tests/test_config_durability.py` pins that key set
  exactly and the pin is deliberate (a config key that holds a credential must
  not be added to a path that does not redact).
- **Do not enforce the class in `bin/fleet-watch`.** The watcher forwards plan
  fields without validating them, which ADR-0006 §7 already names as the reason
  its rule is an allowlist enforced downstream. Two enforcement points for one
  rule is the drift the single `RUNNERS` registry exists to avoid.

## 4. Definition of done

- Every entry in `RUNNERS` has a `provenance` in the closed set, and a test
  fails when a runner is added without one, and fails when one is added with a
  word outside the set. Both halves are asserted by constructing a registry with
  the defect, not by reading the shipped one, so the test cannot pass because the
  shipped registry happens to be correct.
- `fleet-models set operator/<any> code_reviewer local-qwen` refuses, and the
  measured output is pasted into the handoff. The refusal names ADR-0011 and the
  class `cn-open`.
- One refusal test per forbidden pair: `cn-open` at `plan_reviewer`,
  `code_reviewer`, `tester`, `mediator`, `impl_supervisor` and `test_supervisor`;
  `us-open` at `plan_reviewer`, `code_reviewer`, `impl_supervisor` and
  `test_supervisor`. Each asserts the exception type and that the message names
  the ADR. The permitted pairs are asserted too — `cn-open` at `implementer`,
  `us-open` at `implementer`, `tester` and `mediator` — so a blanket refusal
  cannot pass this suite.
- The read side refuses as well: a `repo_model` row written directly into a
  fixture database with a forbidden class/position pair is refused when resolved,
  not returned.
- `route_implementer` raises `Stop` for a fixture registry entry that is
  `cn-open` with `needs="local_cli"`, and for one that is `us-open` with
  `extra_env=("OLLAMA_HOST", "ANTHROPIC_API_KEY")`, and the message names the
  offending field. A `us-hosted` runner with a credential and an `extra_env`
  entry still routes, so the check is proven to discriminate rather than to
  refuse everything.
- `tests/test_provenance_class.py` passes under `pytest-randomly`, and
  `python3 -m pytest -q` over the whole suite passes with no change to any
  existing test's expectations. If an existing test has to change, the handoff
  says which and why, because a policy that needs an old assertion relaxed is a
  policy that changed behaviour nobody asked it to change.
- `python3 bin/fleet-plan lint plans/0072-a-runner-has-a-provenance-class.md`
  reports 0 problems.

## 5. Handoff

Record the measured refusal output from D2's `fleet-models set` run verbatim,
and the position matrix as implemented, so a later plan that adds a runner can
see which seat it is asking for rather than inferring it. Record where the
class is enforced (registry, `fleet-models` write, `fleet-models` read,
`route_implementer`) and why it is not enforced in `fleet-watch`. If any part of
ADR-0011 §3's box could not be expressed as a check in this plan's lane, name
that part and what would hold it true, rather than leaving the record reading as
though the whole box is enforced.

## 6. Resources

- lease: branch `feat/0072-…`; the paths above
- `bin/orchestrator` — `Runner`/`RUNNERS`, `route_implementer`,
  `implementer_env`, `_ENV_ALLOW`, `resolve_credential`
- `bin/fleet-models` — `POSITIONS`, `REVIEWER_POSITIONS`, `REVIEWER_FAMILY`,
  `validate_runner`, `UnknownRunner`, `ReviewerRunnerRefused`
- `docs/adr/0011-a-runner-has-a-provenance-class.md` — the decision
- `docs/adr/0009-a-lane-may-have-a-supervisor.md` §3, `docs/adr/0006-blackbox-test-lanes.md` §7
- `plans/0065-a-reviewer-is-configurable-and-always-fable.md` — the pattern D2 extends
- `plans/0048-a-repo-chooses-its-models.md`, `docs/per-repo-models.md` — the table and the CLI
- `operator/epeius` — the box ADR-0011 §3 names as the reference
