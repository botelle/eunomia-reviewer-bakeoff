---
id: 0193-auto-model-tiers
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths:
  - plans/0193-auto-model-tiers.md
  - bin/fleet-models
  - bin/fleet-modeltiers
  - bin/fleetlib.py
  - bin/fleet-watch
  - bin/orchestrator
  - bin/mopsus
  - bin/fleet-quota
  - docs/auto-model-tiers.md
  - tests/test_auto_model_tiers.py
depends_on: [0183-muse-writes-tests-from-docs, 0184-recovery-follows-the-stopped-account, 0185-mediator-runs-the-selected-harness, 0186-followup-triage-has-its-own-seat, 0192-gemini-writers-handle-headless-command-permissions]
---

## 1. Goal

A repo can select an Auto tier for any role and the fleet rotates subscription models while preserving capacity for manual work and bakeoffs.

## 2. Deliverables

- First inventory real configured runners, subscription identities, access modes, UsageBar windows, freshness and refresh cost. Record gaps and use cached telemetry without triggering inference. Reuse phase-scoped gates and vendor-aware recovery.
- Expose a stable JSON catalog CLI for configured families, model IDs and editable tiers (Complex, General, Focused, Light). Discover a new family from registered CLI runner configuration after both code and test writer roles are provisioned with their respective access. Keep role and access eligibility independent of tier. Support atomic catalog changes.
- Accept auto-complex, auto-general, auto-focused and auto-light in every role supported by fleet-models. Resolve before each phase launch, record concrete model and reason, and preserve existing explicit selections and inheritance.
- Route among eligible subscriptions with known headroom in soonest-reset order, with deterministic ties, then try stale or unknown candidates. An applicable fresh window at 80 percent or higher disqualifies that subscription for new Auto work. Share usage and quota-stop evidence across roles and repos using the same subscription.
- On confirmed quota stop, use existing recovery checkpoints to try another eligible subscription without duplicating effects. If none qualify, persist the hold and notify through Angelia once per hold episode, with repo, role and reason. Reevaluate on scheduler ticks using cached telemetry, reread model configuration, and resume automatically. Use reset hints and bounded backoff for rechecks.
- No HTTP routes or screens change.

## 3. Boundaries

- Keep Auto within the chosen tier and subscription billing because the selection is a capability and spending policy.
- Preserve current hard quota and access gates because stale telemetry and reset timestamps alone do not establish capacity or authorize a runner.
- Do not change explicit picks or bakeoff behavior because the reserve is intended for those workflows.
- Reuse existing notification plumbing because a quota hold must be recoverable even if notification delivery fails. Cite cross-repo calls by repository, path and commit or PR.

## 4. Definition of done

Exercise every role through its normal dispatch entry point. Cover 79 versus 80 percent, multi-window limits, reset order, stale fallback, shared accounts, lost telemetry after a confirmed stop, concurrent claims, persistent holds across restart, one page per hold episode and automatic resume after fresh evidence or a safe bounded retry. Confirm a pending configuration change can unblock a held job. Document the JSON CLI, source freshness and observed polling costs before handing off.

## 5. Handoff

Record the runtime pin and CLI contract for Lynceus. Demonstrate routing and hold recovery before enabling Auto in the app.

## 6. Resources

See docs/quota-gate.md and plans 0183 through 0186 for existing lane behavior.
