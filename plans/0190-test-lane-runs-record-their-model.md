---
id: 0190-test-lane-runs-record-their-model
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-lane", "bin/fleet-db-migrate", "tests/test_fleet_lane.py", "tests/test_lane_model_attribution.py", "docs/fleet-db.md", "plans/0190-test-lane-runs-record-their-model.md"]
depends_on: ["0183-muse-writes-tests-from-docs"]
---

# Test-lane runs record their model

## 1. Goal
Every new test-lane run records the model known at dispatch or observed from the CLI, with its source distinguishable in fleet.db.

## 2. Deliverables
- Capture the pinned model from the validated launch configuration in lane_run.model when reserving the run. Record whether the value came from launch configuration or trusted CLI result metadata. Prefer the served model when explicitly reported and preserve the launch identity if they differ. Preserve the runner and family columns. Keep requested_model separately from model and model_source so the two identities survive a mismatch.
- Inspect the live lane_run schema and its readers before choosing the additive migration. Use the existing record writer for the transition and keep upgrades idempotent. Keep legacy nulls and unknown attribution readable. Test Codex, Antigravity, Claude and Muse through their normal adapters, including refused launches and quota stops.
- Document the meaning of model and its source in docs/fleet-db.md. No route or screen changes.

## 3. Boundaries
- Do not infer old models from the current seat because seat settings can change after a run.
- Do not claim the configured model was served when the CLI does not report it. Do not infer model identity from free-form output because model text is untrusted.
- Keep usage separate because an absent usage record does not establish zero spend.

## 4. Definition of done
Run fixtures where usage exists but model metadata is absent, a served model differs from the configured model, and a process stops before its first result. Assert attribution and source for each and preserve old records through migration. Reproduce the original Codex and Antigravity null-model result before fixing it. Confirm a live test-lane run records its model and attribution source without expanding the docs-only input scope.

## 5. Handoff
Record the supported event fields and what remains unknown per harness.

## 6. Resources
Claim the listed paths. Read fleet-lane's lane_run recorder, plan 0100 and plan 0183. The dependency serializes the shared lane adapter work.
