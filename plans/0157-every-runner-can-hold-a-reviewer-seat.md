---
id: 0157-every-runner-can-hold-a-reviewer-seat
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"   # only if a hosted runner needs an `endpoint` field (D3)
  - "tests/test_reviewer_runner.py"
  - "tests/test_review_harness.py"
  - "tests/test_provenance_class.py"
  - "docs/per-repo-models.md"
  - "plans/0157-every-runner-can-hold-a-reviewer-seat.md"
depends_on: ["path:tests/test_epeius_runners.py"]
---

# A reviewer seat takes any runner talos can launch (claude and epeius), and `fleet-models reviewers` says how to launch it

## 1. Goal

`bin/fleet-models` stops refusing a reviewer whose argv is not `claude`.
`fleet-models reviewers <repo> <position> --json` carries, for each
reviewer, the harness and the spawn details talos's `dispatch-review.py`
needs to launch it (talos plan 0032). After this, the lynceus Repos grid can
set every local and every hosted epeius runner at every reviewer position, on
every repository. `sub-codex` and `sub-antigravity` stay refused
there until talos can launch them tool-less (a reviewer-uid plan, not filed
yet), because both CLIs keep a shell (talos plan 0032 §2).

## 2. Deliverables

### Why, verified 2026-10-25

- `validate_runner()` (`bin/fleet-models:265`) refuses a reviewer when
  `os.path.basename(r.argv[0]) != "claude"`, citing talos's `claude -p`-only
  spawn. ADR-0026 §4: a missing spawn path is work, not a restriction. talos
  plan 0032 is that work, and it reads optional keys this plan adds. When the
  keys are absent the reviewer is `claude`, so talos can ship first.
- `sub-codex`'s argv starts with `/usr/bin/sandbox-exec`, so `argv[0]` does
  not name its harness, and an epeius runner's argv starts with
  `EPEIUS_BIN`. The harness has to be declared or derived. It cannot be read
  off `argv[0]`.

### D1. `runner_harness(runner)`

Returns `"claude"`, `"codex"`, `"antigravity"` or `"epeius"`. It uses the
runner's `harness` field if the namedtuple has one and it is set, and a
registry-wide test asserts that a declared value agrees with the derived one.
Otherwise it derives the harness from the declared binaries, first match wins,
in this order: `argv[0] == EPEIUS_BIN`; `argv[0] == ANTIGRAVITY_BIN`;
`argv[0]` basename `claude`; `CODEX_BIN` anywhere in argv. An empty argv
(an `unwired` runner) and anything else return `None`. Derivation, not a new required
field, so that runners added by plans 0154 and 0156, whichever lands first, are
covered without editing them.

### D2. The refusal becomes "talos can launch it"

Replace the `argv[0] != "claude"` check with: at a reviewer position, refuse
when `runner_harness(r)` is not in `REVIEW_HARNESSES = ("claude", "epeius")`,
naming the runner and saying that no review spawn path exists for its harness.
`codex` and `antigravity` are derived harnesses that are deliberately not in
the set. Adding one is the talos change that launches it, and then a one-word
change here. The `unwired` and full-version checks are
unchanged. The policy check (plan 0155) is unchanged too: whatever rule the
owner writes there still applies at resolve. This plan writes no rule.

### D3. `cmd_reviewers` emits the keys talos 0032 reads

For every reviewer object add `harness`. For an `epeius` runner also add the
keys below. A key that does not apply to the runner's kind is present with
value `null`, never omitted (talos 0032 D1):

- `backend`: `"ollama:<model>"` for a local runner, `"openai:<model>"` for a
  hosted one;
- `endpoint`: `"cihost-loopback"` for a local runner (talos opens its own
  forward), the vendor URL for a hosted one;
- `vendor_key`: the hosted runner's fetch-helper name, otherwise `null`;
- `digest`, `num_ctx`, `reply_reserve` (local; `null` for hosted), and
  `max_output_tokens`, `max_input_tokens` (hosted; `null` for local).

Each value is read from the runner's declaration (plans 0154 and 0156), never
parsed back out of a filled argv. If a hosted runner's endpoint exists only
inside its argv tuple, give it an `endpoint` field and use that field in both
places, so the two cannot drift. Key names and types are exactly talos plan
0032 D1's. talos's `contracts/eunomia-calls.json` (`v: 3`) is the shared
statement of them.

## 3. Boundaries

- **Merge only after talos 0032 is built and `~/agent` carries it.** A seat
  that configuration can set and the dispatcher cannot launch fails at review
  time, on a live pull request, instead of at `fleet-models set`. That failure
  is the one this ordering prevents.
- **No runner becomes allowed by this plan that the policy denies, and this
  plan adds no policy rule.** D2 removes a spawn-path refusal. Which
  repositories may seat a hosted runner is the owner's provenance decision
  (2026-10-25), made, if ever, in plan 0155's policy file (ADR-0026 §2).
- **codex and antigravity stay out of `REVIEW_HARNESSES`**, because talos 0032
  refuses them: a shell under the operator uid can publish the operator's
  files in a review body.
- **The keys are additive.** No existing key changes name, type or meaning,
  because talos's resolver and its contract test read the current ones, and the
  live contract test (`tests/test_eunomia_contract_live.py` in talos) runs
  against this pin.
- **No harness gets tools here.** Whether a reviewer holds tools is the
  dispatcher's decision, and talos 0032 runs every non-`claude` review
  tool-less.
- **`REVIEW_HARNESSES` is a reviewed constant**, not configuration, because
  each entry claims talos can launch that harness. That claim is true only
  when talos's code says so.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_review_harness.py`:
  - `runner_harness` returns the right value for every runner in `RUNNERS`
    (asserted over the whole registry, so a runner added later with an
    underivable harness fails the test, not a review);
  - `local-gemma4-31b` and `local-qwen` (wired by 0154) are accepted at
    `plan_reviewer`, `code_reviewer` and `style_reviewer`, and `sub-codex` and
    `sub-antigravity` are refused there with the no-spawn-path message;
  - a stub runner whose harness derives to `None` is refused at a reviewer
    position and accepted at `implementer`;
  - `fleet-models reviewers <repo> code_reviewer --json` for a repo
    configured with `local-gemma4-31b` emits `harness: "epeius"`, `backend:
    "ollama:gemma4:31b"`, `endpoint: "cihost-loopback"`, `vendor_key: null`,
    the declared `digest` and `num_ctx`, and `max_output_tokens: null`. A
    `claude` reviewer emits `harness: "claude"` and none of the epeius keys.
  - if the hosted runners exist: a hosted reviewer emits its vendor URL,
    `vendor_key`, `max_output_tokens` and `max_input_tokens`, and `digest`,
    `num_ctx` and `reply_reserve` as `null`.
- `tests/test_reviewer_runner.py` and `tests/test_provenance_class.py`:
  the tests that asserted the claude-only refusal assert the new rule instead.
- **Manual:** talos's `tests/test_eunomia_contract_live.py` passes against a
  checkout of this branch. One live review by `local-gemma4-31b`, seated on a
  bakeoff repository's `code_reviewer`, is posted on a throwaway pull request
  there, and its verdict and provenance trailer are recorded in
  `docs/per-repo-models.md`. This is the first live epeius review, and talos
  0032 defers it to here.
- `docs/per-repo-models.md`: the reviewer section names the four derived
  harnesses, says which two are launchable, and links talos plan 0032.

## 5. Handoff

Record: the derivation rule and why it is not a required field; the order
(talos first) and why. Name the follow-up: a bakeoff that seats local and
hosted reviewers against a Claude control (operator/bakeoff-ongoing).

## 6. Resources

- talos plan 0032 (operator/talos#188): the consumer of D3's keys. Call-site
  comment at `cmd_reviewers` naming operator/talos, `dispatch-review.py`
  `resolve_reviewers`, and the talos commit that built 0032.
- Plans 0154 (local runners), 0155 (policy), 0156 (hosted runners).
