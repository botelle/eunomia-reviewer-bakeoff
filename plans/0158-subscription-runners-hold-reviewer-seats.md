---
id: 0158-subscription-runners-hold-reviewer-seats
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "tests/test_review_harness.py"
  - "tests/test_reviewer_runner.py"
  - "docs/per-repo-models.md"
  - "plans/0158-subscription-runners-hold-reviewer-seats.md"
depends_on: ["path:tests/test_review_harness.py"]
---

# sub-codex and sub-antigravity can hold every reviewer seat

## 1. Goal

`REVIEW_HARNESSES` in `bin/fleet-models` becomes `("claude", "epeius",
"codex", "antigravity")`, so `sub-codex` and `sub-antigravity` are
selectable at every reviewer position on every repository. That completes
the owner's rule (2026-10-25): "Every runner should be selectable in every
position in every repo unless the provenance/policy (based on groups of
models / families and groups of repos) restricts it." No refusal remains for
these runners except a policy rule the owner writes in `config/model-policy.json`
(plan 0155), and none ships.

## 2. Deliverables

### Why, verified 2026-10-25

- eunomia plan 0157 sets `REVIEW_HARNESSES = ("claude", "epeius")`, refusing
  `codex` and `antigravity` because talos 0032 cannot launch them safely: both
  CLIs keep a shell, and under the operator uid a shell can publish the
  operator's files in a review body. ADR-0026 §4 accepts that refusal only as
  a temporary state with the spawn-path work filed.
- That work is talos plan 0033 (operator/talos#190). It launches codex and
  antigravity through the root-owned `review-as-revbot` wrapper as uid
  502, on logins made as that uid, with the diff as the only input and no
  fallback to uid 501.

### D1. Two words

Add `"codex"` and `"antigravity"` to `REVIEW_HARNESSES`. `runner_harness()`
(plan 0157 D1) already derives both. `cmd_reviewers` already emits `harness`,
and codex and antigravity need none of the epeius keys: the wrapper builds
their argv from constants, and the model id is the reviewer object's existing
`model`.

### D2. Tests and docs follow

The 0157 tests that assert `sub-codex` and `sub-antigravity` are refused at
reviewer positions now assert that they are accepted at `plan_reviewer`,
`code_reviewer` and `style_reviewer`, and that `fleet-models reviewers --json`
emits `harness: "codex"` / `"antigravity"` for them, with no epeius keys.
A stub runner whose harness derives to `None` is still refused.
`docs/per-repo-models.md`'s reviewer section names all four harnesses as
launchable and links talos 0033.

## 3. Boundaries

- **Merge only after talos 0033 is built, `~/agent` carries it, and the owner
  has reinstalled the wrapper and logged both CLIs in as `revbot`**,
  because before that, a seat set to `sub-codex` resolves, and the dispatcher then
  refuses it at review time on a live pull request, which is the failure that
  ordering 0157 after talos 0032 already avoided.
- **No new refusal of any kind.** If antigravity's login as uid 502 turns out
  impossible (talos 0033 D3 step 3), this plan still adds `"antigravity"`
  only if talos 0033 shipped its antigravity half. Otherwise it adds `"codex"`
  alone and says so in the PR. That is the same spawn-path rule, applied to
  what exists, not a restriction.
- **No policy rule.** Restrictions by model group and repository group belong
  to the owner's `config/model-policy.json` (plan 0155, ADR-0026 §2), and this
  plan writes none.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_review_harness.py`: `sub-codex` and `sub-antigravity` are
  accepted at all three reviewer positions; their `reviewers --json` objects
  carry `harness` and no epeius keys; the `None`-harness stub is still
  refused; and `REVIEW_HARNESSES` equals the four-tuple exactly.
- Manual: talos's `tests/test_eunomia_contract_live.py` passes against this
  branch.

## 5. Handoff

Record which harnesses were added and why: the talos 0033 state, and the
antigravity login outcome. State that no reviewer seat is now refused for a
missing spawn path.

## 6. Resources

- talos 0033 (operator/talos#190): the spawn path. A call-site comment beside
  `REVIEW_HARNESSES` names operator/talos, `dispatch-review.py`, and the talos
  commit that built 0033.
- Plan 0157 (`runner_harness`, `REVIEW_HARNESSES`, the reviewer JSON keys),
  declared as a `path:` edge on its test file.
