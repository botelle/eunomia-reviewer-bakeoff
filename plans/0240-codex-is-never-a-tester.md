---
id: 0240-codex-is-never-a-tester
status: ready
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "bin/fleet-models"
  - "tests/test_codex_never_tester.py"
  - "docs/per-repo-models.md"
  - "docs/test-lane.md"
  - "docs/declared-behaviour/fleet-models.md"
  - "plans/0240-codex-is-never-a-tester.md"
depends_on: []
---

# A Codex runner can never be the tester

## 1. Goal

`fleet-models` refuses every Codex runner at the `tester` position, at write
and at read, so no repository's test lane is ever handed to Codex. Codex keeps
every other seat it holds today.

## 2. Deliverables

### Why (owner, 2026-11-16)

"let's just make codex ineligible for tester seat. it's not a well behaved
cli."

Codex cannot start as a tester under `config/codex-tester.sb`. Since a recent
release it must create `$CODEX_HOME/tmp/arg0` at start, and the profile
denies that (measured 2026-11-05, plan 0207's review). Allowing the write
would be unsafe, because the owner's unconfined codex runs programs from
that directory. Moving the directory needs a codex control that may not
exist. Plans 0207 and 0239, which tried to fix the profile, are abandoned in
this plan's filing PR.

No repository has a Codex tester seat today (`repo_model`, 2026-11-16). The
tester seats are `sub-antigravity`.

A model-policy deny would also do this, but `tests/lane/test_0155_model_policy.py`
pins the shipped policy's deny list as empty, and a src PR may not edit
`tests/lane/**`. So this is a code rule, beside the reviewer seats' existing
harness rule (`REVIEW_HARNESSES`, plan 0157).

### D1. The refusal

In `bin/fleet-models` `validate_runner`: at the `tester` position, a runner
whose harness is `codex` (`runner_harness(r) == "codex"`, the classification
the reviewer rule already uses) is refused. The message names the runner, and
says Codex is not eligible as a tester (owner, 2026-11-16). Because
`validate_runner` runs at set and at resolve, `set`, `enable`, and resolving
an existing row all refuse it. Covering every Codex runner by harness, not by
name, means `sub-codex`, `sub-codex-sol`, `-terra`, `-luna` and any later one
are all refused.

### D2. Docs

- `docs/per-repo-models.md`: the rule, beside the reviewer harness rule.
- `docs/test-lane.md`: Codex is not a tester runner. The `sub-codex` lane
  adapter and `config/codex-tester.sb` remain for history, and are unused.
- `docs/declared-behaviour/fleet-models.md`: the new refusal.

## 3. Boundaries

- **Refuse by harness, not by runner name**, because a new Codex model is a
  new runner name, and a name list would let it through.
- **Change no other seat**, because Codex works as a reviewer (intakebot's code
  reviewer #1 ran normally on 2026-11-16) and the owner asked only about the
  tester.
- **Do not delete `config/codex-tester.sb` or `bin/fleet-lane`'s `sub-codex`
  adapter**, because they record measured confinement work. A refused seat
  never reaches them, and removing them is a separate decision.
- **Do not edit `config/model-policy.json` or `tests/lane/**`**, because the
  lane test pins the shipped policy empty, and a src PR may not touch it
  (ADR-0014 §1).

## 4. Definition of done

- `tests/test_codex_never_tester.py` (new), against a temporary `fleet.db`:
  - `set <repo> tester sub-codex` is refused, and so are `sub-codex-sol`,
    `-terra` and `-luna`. `set <repo> tester sub-antigravity` succeeds.
  - A `tester` row holding `sub-codex`, inserted directly, is refused at
    resolve.
  - `set <repo> code_reviewer sub-codex` still succeeds.
  - A runner whose harness is `codex` but whose name is new (a test double
    added to `RUNNERS`) is refused at `tester`.
- `python3 -m pytest tests/test_codex_never_tester.py tests/test_repo_models.py -q`
  passes, and so does the full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0240-codex-is-never-a-tester.md` reports
  0 problems.

## 5. Handoff

In the PR body: `fleet-models get` for every repository with a `tester` row,
showing none resolves to a Codex runner.

## 6. Resources

- `bin/fleet-models`: `validate_runner`, `runner_harness`, `REVIEW_HARNESSES`
- Plans 0207 and 0239 (abandoned), and `docs/test-lane.md`'s measurement of
  the `tmp/arg0` denial
