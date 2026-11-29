---
id: 0153-every-runner-names-a-full-version
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "tests/test_reviewer_runner.py"
  - "tests/test_provenance_class.py"
  - "tests/test_vendor_runners.py"
  - "tests/test_codex_confinement.py"
  - "tests/test_repo_models.py"
  - "docs/per-repo-models.md"
  - "plans/0153-every-runner-names-a-full-version.md"
depends_on: []
---

# Every runner names a full model version, and no class or locality keeps a runner out of a position

## 1. Goal

`bin/fleet-models` stops refusing a runner at a position because of its
provenance class or because it is local, accepts a full model version from any
family, and refuses a runner with no full version at every position. Every
runner in `bin/orchestrator`'s `RUNNERS` names its full version, so the lynceus
Repos grid offers every Claude runner at every position. This is ADR-0026's
first two Consequences, as amended 2026-10-24 (§1, §4, §5).

## 2. Deliverables

### Why, verified 2026-10-24

On the live pin, lynceus offers only `sub-fable`, `sub-opus-5-5` and
`sub-sonnet-5` at `plan_reviewer` and `code_reviewer`, because `fleet-models`:

- refuses `sub-sonnet`, `sub-opus` and `api-sonnet` at reviewer positions:
  their `--model` is an alias (`sonnet`, `opus`), which fails `PINNED_MODEL`;
- refuses `sub-codex` and `sub-antigravity` there: they have no `--model`;
- refuses `local-qwen` for being local, and for its class, `cn-open`, which
  `PROVENANCE_POSITIONS` limits to `implementer`;
- accepts only `claude-<family>-<digits>` ids (`PINNED_MODEL`), so no other
  family's model could ever review.

ADR-0026 §1 makes every class and locality rule a defect. §5 now requires a
full version of every runner, at every position, and says an alias runner is
fixed, not refused.

### D1. A runner declares its model id

Give `Runner` (`bin/orchestrator`) an explicit model id, and have
`fleet-models`' `runner_model()` return it rather than parsing `--model` out of
argv. Each CLI then carries the id in its own flag: `claude --model`, codex
`-m`, and Antigravity's own flag (measure it). `local-qwen` has empty argv and
stays unwired, but still declares its Ollama model id.

### D2. Pin every runner to a full version, measured, not guessed

- `sub-sonnet`, `sub-opus`, `api-sonnet`: pin each to the full id its alias
  resolves to **today**. Measure it with one `claude -p --model <alias>
  --output-format json` call and read the model id the result reports. Keep the
  runner names: `DEFAULT_RUNNER` and existing `repo_model` rows refer to them.
- `sub-codex`, `sub-antigravity`: pin the model each CLI uses today when given
  none (measure it from the CLI's own output), and add it to the argv tuple.
  The argv stays a pinned literal tuple, asserted by equality
  (`tests/test_vendor_runners.py`, `tests/test_codex_confinement.py`).
- `local-qwen`: record `qwen3.6:35b-a3b-q8_0`, the model agent-bus's `poll.sh`
  names (`MODEL_CODE`).

Record each measurement (command, date, id returned) in
`docs/per-repo-models.md`.

### D3. `fleet-models` checks a full version, from any family, at every position

- Replace `PINNED_MODEL` with a rule any family's versioned id passes and a bare
  alias fails. Examples that pass: `claude-opus-5-5`, `claude-fable-5-1`, a
  versioned OpenAI or Google id, `qwen3.6:35b-a3b-q8_0`. Examples that fail:
  `sonnet`, `opus`, `None`, an empty string.
- Refuse a runner with no full version at **every** position, not only reviewer
  positions. The message names the runner, the position and the id it found.
- Delete `PROVENANCE_POSITIONS`, `_check_provenance` and the local refusal in
  `_check_reviewer`. Runners keep declaring `provenance` as a record
  (ADR-0026 §3).
- `unwired` is still refused at reviewer positions, with its reason, and still
  stops a spawn. This is ADR-0026 §4, a spawn path, not a restriction.

### D4. A reviewer position names what can actually run there

Reviews launch only through `claude -p` (`operator/talos` `dispatch-review.py`).
So at `plan_reviewer` and `code_reviewer`, refuse a runner whose CLI is not
`claude`. The message must say "no review spawn path yet (talos
dispatch-review.py launches `claude -p`; ADR-0026 §4)", not a class or a
family. Put a call-site comment on the check naming `operator/talos`,
`dispatch-review.py` and the talos commit you read. This is the one
cross-repository fact the plan relies on.

### D5. Tests

In the leased test files:
- every runner in `RUNNERS` declares a full version;
- an alias and a missing model are refused at a non-reviewer position as well;
- no position refuses by provenance class or locality;
- `local-qwen` is refused at reviewer positions for being unwired, not for
  being local or `cn-open`;
- `sub-codex` and `sub-antigravity` are refused at reviewer positions with the
  spawn-path message, and accepted at `tester`.

Delete the assertions that encode the removed class table. Do not weaken them
into a different rule.

## 3. Boundaries

- **Do not add `style_reviewer` or touch its routing.** *Why it matters:* plan 0150 owns
  that position and leases `bin/fleet-models` too. The two plans run one after
  the other; whichever lands second rebases onto the first.
- **Do not build the policy file (ROADMAP row 22).** *Why it matters:* the owner put it
  on the roadmap with no plan (2026-10-24). With no policy, ADR-0026 §1 means
  everything is allowed. A half-built policy would be a restriction nobody
  wrote.
- **Do not rename or remove a runner.** *Why it matters:* `repo_model` rows, the default
  row and `DEFAULT_RUNNER` refer to runners by name. A rename silently changes
  what a stored row resolves to.
- **Do not change which model a runner actually runs.** *Why it matters:* the pins must
  be what the alias or CLI default resolves to today, measured. Pinning
  `sub-sonnet` to a different version would change every repo's implementer on
  its next dispatch, and that is the owner's choice in lynceus, not a side
  effect of this plan.
- **Do not wire `local-qwen` or give any non-Claude runner a review spawn
  path.** *Why it matters:* those are their own plans (ADR-0026 §4 Consequences). Here
  they stay refused at review, with an accurate reason.
- **Do not touch lynceus.** *Why it matters:* lynceus reads `validate_runner` per
  position (lynceus#143) and picks this up through the pin bump alone.

## 4. Definition of done

- `python3 -m pytest -q` passes in the repo.
- `bin/fleet-models get <a dispatch repo>` still resolves every position
  without error.
- Probing `validate_runner` for each runner at each position gives the
  expected answers. Every Claude runner, the three alias runners included, is
  accepted everywhere. `sub-codex` and `sub-antigravity` are accepted at
  `tester` and refused at the reviewer positions with the spawn-path message.
  `local-qwen` is refused with its `unwired` reason. Paste the probe output
  into the PR body.
- `docs/per-repo-models.md` records each measured id.

## 5. Handoff

In the PR body, list each runner with the full id it now declares and how it
was measured. Name any runner whose CLI would not report its model, and say
what was done instead.

## 6. Resources

- ADR-0026 (as amended 2026-10-24) §1, §3, §4, §5 and Consequences.
- `bin/fleet-models`: `PINNED_MODEL`, `PROVENANCE_POSITIONS`,
  `validate_runner`, `_check_provenance`, `_check_reviewer`, `runner_model`.
- `bin/orchestrator`: `Runner`, `RUNNERS`, `_claude_argv`, `DEFAULT_RUNNER`.
- `operator/lynceus` `api/lynceus/models.py`, which asks `validate_runner` per
  reviewer position (lynceus#143), so this plan's result reaches the app.
- `~/.claude/skills/drive-a-coding-cli/SKILL.md`, for measuring codex's and
  Antigravity's output and model flags.
