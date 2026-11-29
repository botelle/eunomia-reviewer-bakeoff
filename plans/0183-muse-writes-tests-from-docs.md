---
id: 0183-muse-writes-tests-from-docs
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-lane", "bin/fleet-models", "bin/orchestrator", "config/muse-tester.sb", "tests/test_muse_tester.py", "docs/declared-behaviour.md", "plans/0183-muse-writes-tests-from-docs.md"]
depends_on: []
---

# Muse can generate tests from the docs bundle while its coding seat can implement from a writable checkout.

## 1. Goal
Muse can generate tests from the docs bundle while its coding seat can implement from a writable checkout.

## 2. Deliverables
Add a Muse adapter to fleet-lane using the existing schema validation and publication path. Keep the existing Muse writer path and exercise it through normal dispatch. Measure each subscription CLI against the same docs-only fixture.

No HTTP route or screen changes in this plan.

## 3. Boundaries
A test runner receives only the declared docs bundle and scratch output. Giving it the implementation checkout would invalidate the independent test lane. Preserve credential isolation because model tools must never read the CLI login.

## 4. Definition of done
Run actual confined CLI probes: read a docs nonce, write a valid test artifact, fail to read a source nonce outside the bundle, and refuse malformed output. Confirm a Muse coding dispatch with Claude closed, or record its actual quota refusal. Record CLI version, scope and verdict in the handoff.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff
Record the live pin, model and account, fixture and observed outcome. Identify owner steps or unavailable quota explicitly. Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
