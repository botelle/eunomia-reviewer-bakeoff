---
id: 0184-recovery-follows-the-stopped-account
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/mopsus", "bin/fleet-quota", "tests/test_mopsus_vendor_recovery.py", "docs/mopsus.md", "plans/0184-recovery-follows-the-stopped-account.md"]
depends_on: []
---

# Mopsus can diagnose, probe and resume a non-Claude stop while Claude is exhausted.

## 1. Goal
Mopsus can diagnose, probe and resume a non-Claude stop while Claude is exhausted.

## 2. Deliverables
Carry vendor, account and seat identity from recorded stops into recovery. Choose the probe for that exact account and resolve the current seat for an authorized retry. Retain observation timestamps per account when applying meter transitions.

No HTTP route or screen changes in this plan.

## 3. Boundaries
Do not reopen one account from another account’s probe or snapshot because their quota windows are independent. Preserve retry deduplication and existing owner authorization because retrying a run spends quota.

## 4. Definition of done
Exercise Codex, Gemini and Muse stops with Claude closed, including unequal timestamps, stale readings, and a re-seated retry. Confirm a probe can clear only its own eligible gate. Record a real non-Claude recovery or the precise live blocker.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff
Record the live pin, model and account, fixture and observed outcome. Identify owner steps or unavailable quota explicitly. Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
