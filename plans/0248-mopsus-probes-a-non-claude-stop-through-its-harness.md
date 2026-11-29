---
id: 0248-mopsus-probes-a-non-claude-stop-through-its-harness
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/mopsus", "tests/test_mopsus_probe_harness.py", "docs/mopsus.md", "docs/quota-gate.md", "plans/0248-mopsus-probes-a-non-claude-stop-through-its-harness.md"]
depends_on: ["path:operator/talos:tests/test_probe_limit_harness.py"]
---

# mopsus probes a Codex, Gemini or Muse review stop through that model's own harness and reviewer account, so the stop can be retried

## 1. Goal

When a review stops on a usage limit with a codex, antigravity or muse model, mopsus's reset probe reaches that model through talos's `--probe-limit --probe-harness`, as the stopped ordinal's account. An answer then counts as the reset ADR-0016 §3 asks for, and mopsus retries the review instead of recording `error` forever.

## 2. Deliverables

### Why, measured 2026-11-18 on opshost (eunomia `main` `b79e9db`, talos `main` `1076965`)

- `fleet.db` `review_probe` holds 158 `gpt-6-astra` rows from 2026-11-03T19:19Z to 2026-11-18T05:19Z, and every one is `error`. Each of them is `run_probe()` (`bin/mopsus:2270`) running `~/agent/dispatch-review.py --probe-limit --model gpt-6-astra`. talos refuses that with `FATAL: --model 'gpt-6-astra' is not a pinned model id` (exit 1), because its probe only knows the Claude path.
- So a Codex review that stopped on a limit is never retried. [lynceus#235](https://minospr.app/pr/operator/lynceus/235)'s plan review has been `held` since 2026-11-17T04:41Z (`review_attempt` rowid 315, `gpt-6-astra`, ordinal 1). It stays held although `vendor:codex` reopened by meter at 05:16Z. The drain (plan 0169) reads only `model:%` transitions (`_open_transitions`), so the one-row sweep's probe is the only way such a stop is ever retried.
- Since every attempt of that row's probe errors, the one-row sweep (`review_retry_sweep`) acts on it at most once per `review_probe_minutes` and `return`s. A Codex row at the head of the held queue therefore also holds back every row behind it.
- `review_attempt.position` is NULL in all 323 rows. A probe cannot resolve the stopped seat, so the harness has to come from the runner catalog by model id.

### D1. The harness of a stopped model

Add `_probe_harness(model)`. It returns the harness for `model`, or None, using the same lookup `_scope_for_model` already does. Take every `orch.RUNNERS` entry whose `model == model` and whose `needs == "local_cli"`, and read `fleet-models`' `runner_harness(runner)` for each. Load `fleet-models` the way mopsus loads its other siblings (`_load`). The answer is the single distinct harness among `codex`, `antigravity` and `muse`. Return None when no runner declares the model, when the only declarers are hosted runners (those spend an API key and have no subscription limit), or when the declarers disagree.

### D2. `run_probe` passes it, with the ordinal

`run_probe(model, db=None, ordinal=None)`:

- If `_probe_harness(model)` is not None, it appends `--probe-harness <h>`, and `--ordinal <n>` when `ordinal` is given. Put a call-site comment on that line naming operator/talos `dispatch-review.py` `--probe-limit`/`--probe-harness` and talos plan 0061. Once 0061 merges, update the comment to name its merge commit.
- Otherwise the argv is exactly today's. A Claude model and the gate sweep's `QUOTA_PROBE_MODEL` are unchanged.
- `_retry_payload` adds `"ordinal": row["ordinal"]`. `_cmd_review_lock_run` passes `payload.get("ordinal")` to `run_probe`. The gate sweep (`quota_probe_sweep`) passes none.

### D3. A non-Claude reset opens no vendor gate

In `_cmd_review_lock_run`, the reset branch opens `payload.get("gate") or fquota.model_scope(model)`. That is None for a non-Claude model today, so a Codex reset opens nothing and only retries. Keep it that way, and pin it with a test: a reviewer-uid probe must never open `vendor:<account>` (plan 0184 Boundaries). That gate stays the meter's.

### D4. Docs

In `docs/mopsus.md` ("The reset probe" and "Probing (D4)") and `docs/quota-gate.md` D4, replace "Claude-only end to end" with the new rule. A review-stop probe reaches a non-Claude model through its harness as the stopped ordinal's account. A `vendor:<account>` *gate* is still never probed, and still opens by the meter alone. Update `_gate_probe_model`'s docstring the same way: its reason now concerns the account, not the path.

## 3. Boundaries

- **Do not start probing `vendor:<account>` gates.** The gate is the operator's metered account, and the probe runs as a reviewer uid's login. Plan 0184 forbids reopening one account from another's probe. `_gate_probe_model` keeps returning None for a vendor scope.
- **Do not treat a reopened `vendor:<account>` gate as a reset for a review stop.** That widens ADR-0028 §2, which names `model:<bucket>` only, so it needs its own decision record. This plan stays inside ADR-0016 §3 as written: one request to *the stopped attempt's model*.
- **Do not infer the harness from the model string** (for example `gpt-` means codex). The catalog is the identity (ADR-0026 §5), and `_scope_for_model` already reads it that way.
- **Do not pass `--probe-harness` for a model with no single subscription harness.** An ambiguous or hosted model keeps today's argv, so it fails the same way it does now (recorded `error`, never a reset). A guessed harness could produce a false reset.
- **Never default a known ordinal away**, because the ordinal is the account. Codex logins exist per reviewer uid (talos plan 0033), and a probe run as the other account answers for a window the stop never hit.
- **Do not change the retry policy** (`review_probe_minutes`, `review_retry_limit`, the one-at-a-time lock, the head-of-queue rule), because each is a bounded spend the owner set under ADR-0016, and a working probe alone unsticks the queue.

## 4. Definition of done

`tests/test_mopsus_probe_harness.py`, with `subprocess.run` captured and the RUNNERS catalog as built, proves each of these:

- `run_probe("gpt-6-astra", ordinal=1)` runs argv ending `--probe-limit --model gpt-6-astra --probe-harness codex --ordinal 1`. Exit 0 records `reset`, exit 75 records `held`, exit 2 records `error`.
- `run_probe("claude-sonnet-5")` and `run_probe("claude-fable-5-1", ordinal=2)` run exactly today's argv, with no `--probe-harness`.
- A model declared only by a hosted runner, an undeclared model, and a model two runners declare under different harnesses all get no `--probe-harness`.
- `_cmd_review_lock_run` with a `gpt-6-astra` payload carrying `ordinal: 2` passes `ordinal=2`. On `reset` it retries and leaves a closed `vendor:codex` gate closed.
- Prove the alarm: on `main`'s `bin/mopsus` the first test fails, because no `--probe-harness` is present. Record it in the PR body.

Then run `tests/test_mopsus_review_retry.py`, `tests/test_mopsus_vendor_recovery.py`, `tests/test_fleet_quota.py` and the new file (with `LC_ALL=en_US.UTF-8`), and report the results.

## 5. Handoff

Record the first live `review_probe` row for `gpt-6-astra` after the pin advances, its outcome and its time. If [lynceus#235](https://minospr.app/pr/operator/lynceus/235) is still held at that head, record whether it was retried. Say whether talos 0061 was on `~/agent` main at that point. Until it is, the new argv makes talos exit 2, which is recorded as `error`, the same as today.

## 6. Resources

- lease: `bin/mopsus`, `tests/test_mopsus_probe_harness.py`, `docs/mopsus.md`, `docs/quota-gate.md`, this plan file.
- Read: `bin/mopsus` `run_probe` (2270), `_retry_payload` (2665), `_cmd_review_lock_run` (2445), `_scope_for_model` (1525), `_gate_probe_model` (1653), `review_retry_sweep`; `bin/fleet-models` `runner_harness`; ADR-0016 §3, ADR-0028 §2, plan 0184.
- Paired plan: operator/talos `plans/0061-probe-limit-reaches-a-subscription-harness.md` (the callee; this plan's `depends_on` waits for its test file).
