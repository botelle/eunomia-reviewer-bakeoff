---
id: 0186-followup-triage-has-its-own-seat
status: done
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-followups", "bin/fleet-models", "bin/fleet-db-migrate", "tests/test_followup_triage_seat.py", "docs/followups.md", "docs/declared-behaviour.md", "plans/0186-followup-triage-has-its-own-seat.md"]
depends_on: []
---

# Follow-up triage resolves an independently configurable seat that Lynceus can expose.

*(Amended by the owner, 2026-11-10.)* This plan waited on
`tests/test_vendor_mediation.py`, which only plan 0185 would create, and 0185
is abandoned. The edge is dropped: this seat is separate from the mediator.
A non-Claude triage runner needs the same confined-reader sandbox 0185 lacked;
if it is still missing, the seat must refuse a non-Claude runner with a clear
reason rather than run it unconfined, and the handoff says so.

## 1. Goal
Follow-up triage resolves an independently configurable seat that Lynceus can expose.

## 2. Deliverables
Add a singleton followup_triage seat with the existing model configuration history and migration conventions. Resolve it in fleet-followups and use measured read-only adapters. Preserve the current default for existing installations and document the exact seat contract for the separate Lynceus UI plan.

No HTTP route or screen changes in this plan.

## 3. Boundaries
Keep the mediator separate because it handles test disputes and may need different evidence. Avoid granting coding or publication tools to a triage model because follow-up writes belong to the controller.

## 4. Definition of done
Prove an existing database upgrades safely, seat inheritance and audit history survive, and selecting a non-Claude model is refused with a reason naming the missing confined-reader sandbox, while the Claude default still triages. *(Amended by the owner, 2026-11-10: a working non-Claude triage needs that sandbox, which does not exist yet; it returns to this Definition of done when it does.)* Demonstrate independent mediator and triage selections.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff
Record the live pin, model and account, fixture and observed outcome. Identify owner steps or unavailable quota explicitly. Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
