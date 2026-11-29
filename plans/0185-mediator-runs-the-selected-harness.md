---
id: 0185-mediator-runs-the-selected-harness
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-triage", "bin/fleet-models", "tests/test_vendor_mediation.py", "docs/declared-behaviour.md", "plans/0185-mediator-runs-the-selected-harness.md"]
depends_on: ["path:tests/test_muse_tester.py"]
---

# The existing Mediator seat can run supported non-Claude subscriptions.

## 1. Goal
The existing Mediator seat can run supported non-Claude subscriptions.

## 2. Deliverables
Replace the Opus-only adapter with measured harness adapters behind the existing mediator seat. Preserve structured findings validation and existing source-access policy. Surface eligible runners to the existing Lynceus Mediator row.

No HTTP route or screen changes in this plan.

## 3. Boundaries
Do not reuse coding permissions because mediation reads evidence and emits findings, and does not implement changes. Do not silently substitute Claude because the owner selects the seat.

## 4. Definition of done
Exercise each supported adapter with valid, invalid and quota-stop outputs. Prove a non-Claude mediation with Claude closed and record the selected model and result.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff
Record the live pin, model and account, fixture and observed outcome. Identify owner steps or unavailable quota explicitly. Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
