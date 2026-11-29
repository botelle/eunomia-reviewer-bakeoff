---
id: 0081-the-reviewer-is-per-repo-configuration
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "tests/test_reviewer_runner.py"
  - "tests/test_repo_models.py"
  - "docs/per-repo-models.md"
  - "plans/0081-the-reviewer-is-per-repo-configuration.md"
depends_on:
  - "path:docs/adr/0013-every-repo-is-tested-and-its-reviewer-is-configuration.md"
---

# The reviewer is per-repo configuration, and Fable is only the default

## 1. Goal

`bin/fleet-models` accepts any hosted, pinned runner at `plan_reviewer` and
`code_reviewer`, and answers "which reviewers does this repository have, and
which exact model is each?" in a form `dispatch-review.py` can read.

## 2. Deliverables

ADR-0013 §§3-6. Measured on `main` 2026-09-25: `validate_runner` refuses any
reviewer whose `family` is not `"fable"` (plan 0065), and nothing outside
`fleet-models` reads the reviewer rows — `~/agent/dispatch-review.py`
(operator/talos) pins `MODEL = "claude-fable-5-1"`. The talos half is its own plan;
this one makes the answer exist.

- **D1. The Fable-only refusal goes.** `REVIEWER_FAMILY`, `REVIEWER_POLICY`,
  `ReviewerRunnerRefused`'s family branch and the docstring paragraph citing plan
  0065 are removed. In their place, at the reviewer positions only, three
  refusals, each at write and at read as today:
  - a runner with `local=True` (ADR-0011 §2: no open-weights runner reviews);
  - a runner that is `unwired`;
  - a runner whose `--model` value is not a pinned id (ADR-0013 §3), where pinned
    means it matches `claude-<family>-<digits>(-<digits>)*`.
- **D2. Two pinned runners in `RUNNERS`**, so an A/B arm exists without editing
  code: `sub-opus-5-5` (`--model claude-opus-5-5`, family `"claude"`) and
  `sub-sonnet-5` (`--model claude-sonnet-5`, family `"claude"`). Built from
  `_CLAUDE` like `sub-fable`. The existing `sub-sonnet` and `sub-opus` keep their
  aliases; they serve the implementer, where following the alias is the intent.
- **D3. `fleet-models reviewers <repo> <position> --json`.** Prints one object per
  enabled ordinal, in order: `{"ordinal", "runner", "model", "family", "layer"}`,
  `model` read from the runner's argv. Exit 3 when ordinal 1 does not resolve,
  with a message naming the fix (`fleet-models set default code_reviewer
  sub-fable`). `position` is limited to the two reviewer positions.
- **D4. `docs/per-repo-models.md`**: the reviewer section rewritten to ADR-0013,
  including the A/B recipe — `fleet-models set <repo> code_reviewer sub-opus-5-5`
  adds ordinal 2, which annotates, beside Fable's verdict at ordinal 1.

## 3. Boundaries

- **Don't write the `'default'` reviewer rows in code or in a migration.** They
  are owner configuration (`fleet-models set default code_reviewer sub-fable`,
  the same for `plan_reviewer`), recorded as `repo_model_change` rows, because a
  default that exists only in code is a setting no one wrote (plan 0048 D3).
- **Don't infer the model from the runner's name.** `sub-fable` means nothing to
  a parser; its argv says `claude-fable-5-1`. Plan 0065's lesson stands even
  though its rule does not: a policy tests a declared attribute, never a
  substring. D1's pin check and D3's `model` both read the argv.
- **Don't accept an alias at a reviewer position**, because an A/B comparison
  records which model wrote each review. `--model opus` moves when the catalog does, so
  two reviews a week apart could be two models under one label.
- **Don't add a same-family refusal.** ADR-0013 §6. Sonnet may review Sonnet; the
  review's provenance line says so, and that is what the A/B evidence reads.
- **Don't route reviews through `bin/orchestrator`.** Plan reviews are dispatched
  by the author session, not the orchestrator, so a resolution that lived in the
  orchestrator would govern code reviews and silently not plan reviews. The one
  place both paths pass through is `dispatch-review.py`, which asks D3.
- **Don't implement ADR-0011's full class check here.** Plan 0072 owns it and
  leases these same files. D1's `local=True` refusal is the part ADR-0011 §2 needs
  once the Fable lock is gone, and nothing more; when 0072 lands, its class check
  subsumes it.
- **Don't let a non-Claude runner pass as a reviewer yet**, because
  `dispatch-review.py` spawns `claude`. D1's pin pattern only admits Claude ids, and that is honest
  until the reviewer can drive another CLI.

## 4. Definition of done

1. `fleet-models set <repo> code_reviewer sub-opus-5-5` succeeds; `local-qwen`,
   `sub-sonnet` (alias) and `sub-antigravity` are each refused with a message
   naming the reason.
2. A row written before this change that names a now-refused runner is refused
   at read, as plan 0065 established.
3. `fleet-models reviewers <repo> code_reviewer --json` with default ordinal 1
   `sub-fable` and repo ordinal 2 `sub-opus-5-5` prints both, with models
   `claude-fable-5-1` and `claude-opus-5-5`. With no ordinal 1 it exits 3.
4. `grep -n "REVIEWER_FAMILY\|0065" bin/fleet-models` returns nothing.
5. The full suite passes.

## 5. Handoff

Record the owner steps: the two `'default'` reviewer rows. Record that plan 0072's
lease overlaps this plan's and that D1's `local` refusal is the interim it
replaces. Name the talos plan that consumes D3.

## 6. Resources

The `paths` lease above. Plan 0072 leases `bin/orchestrator`, `bin/fleet-models`
and `docs/per-repo-models.md` too; it is `ready` but cannot dispatch today (its
`depends_on` names `launchd/org.eunomia.fleet-snapshot.plist`, which is not on
`main`). If it becomes dispatchable first, this plan waits for its lease.
