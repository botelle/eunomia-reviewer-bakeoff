---
id: 0186-followup-triage-has-its-own-seat
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-followups", "bin/fleet-models", "bin/fleet-db-migrate", "tests/test_followup_triage_seat.py", "docs/followups.md", "docs/declared-behaviour.md", "plans/0186-followup-triage-has-its-own-seat.md"]
depends_on: ["path:tests/test_vendor_mediation.py"]
---

# Follow-up triage resolves an independently configurable seat that Lynceus can expose.

## 1. Goal
Follow-up triage resolves an independently configurable seat that Lynceus can expose.

## 2. Deliverables
Add a singleton followup_triage seat with the existing model configuration history and migration conventions. Resolve it in fleet-followups and use measured read-only adapters. Preserve the current default for existing installations and document the exact seat contract for the separate Lynceus UI plan.

No HTTP route or screen changes in this plan.

## 3. Boundaries
Keep the mediator separate because it handles test disputes and may need different evidence. Avoid granting coding or publication tools to a triage model because follow-up writes belong to the controller.

## 4. Definition of done
Prove an existing database upgrades safely, seat inheritance and audit history survive, and selecting a non-Claude model produces a schema-valid triage with Claude closed. Demonstrate independent mediator and triage selections.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff
Record the live pin, model and account, fixture and observed outcome. Identify owner steps or unavailable quota explicitly. Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
