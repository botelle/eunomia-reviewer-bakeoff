---
id: 0191-spec-and-regression-agree-before-merge
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-lane", "bin/fleet-meet", "bin/fleet-triage", "bin/orchestrator", "tests/test_fleet_lane.py", "tests/test_fleet_meet.py", "tests/test_fleet_triage.py", "tests/test_spec_regression_gate.py", "docs/declared-behaviour.md", "docs/spec-regression-flow.md", "plans/0191-spec-and-regression-agree-before-merge.md"]
depends_on: ["path:tests/test_lane_model_attribution.py", "0185-mediator-runs-the-selected-harness", "0187-watcher-logs-explain-failures-and-rotate"]
---

# Spec and regression evidence agree before implementation merges

## 1. Goal
A behavior-changing implementation in an enrolled repository has an owner-visible pre-merge decision showing whether its updated spec and independent regression evidence cover the same implementation head.

## 2. Deliverables
- Reuse the plan's declared API/screen scope and spec lease and the repository's spec_watch mapping. The implementation PR must carry the matching spec update. The code reviewer checks semantic agreement, including changed failure and recovery behavior. Record the exact implementation SHA and hashes of the spec documents supplied to the tester.
- Use the current implementation head's docs-only bundle. Identify the reviewed test artifact and the implementation build actually exercised by the meeting. Existing reviewed lane heads can run against open implementation PRs, so require the independent lane read rather than lane merge. If current tooling cannot generate or refresh that artifact from a PR head, add the bounded path with the same docs-only confinement.
- Run the meeting and use the configured Mediator for mismatches. The Mediator classifies implementation, spec, test or harness defects and records evidence. A classification alone cannot clear a failing test. Require a repaired run or an explicit existing owner-authorized exception scoped to the head and documented reason.
- Publish exact-head meeting and mediation evidence as a PR comment, following ADR-0006’s comment rule. Ordinary code review and CI can proceed while evidence is pending. For enrolled behavior-changing PRs, the owner uses the evidence as a merge checklist and checks its SHA immediately before merging. This plan does not claim server-side merge enforcement. Any automated merge integration is separate work and must enforce the evidence at the merge decision without putting it in reviewer CI. Report a permitted owner waiver distinctly, with the author, reason and exact head.
- Update declared behaviour and the flow spec in docs/spec-regression-flow.md. No HTTP routes or screens change. Cite any cross-repo status or merge contract at its source.

## 3. Boundaries
- Do not give the test author source access because independence is the point of the docs-only lane. The Mediator is the code-aware role.
- Do not require the test PR to merge before running the pre-merge meeting because the existing lane merge can depend on the implementation landing.
- Do not accept a stale SHA, stale spec digest, unreviewed test artifact, empty suite, or unresolved disagreement as passing evidence because each can let stale regression coverage ship.
- Keep implementation evidence out of required CI statuses because the meeting depends on an independently reviewed test artifact and must not block review dispatch. Preserve the existing lane-merge status. Refuse ambiguously scoped work on enrolled repos with an explanation rather than guessing.

## 4. Definition of done
Use an enrolled fixture with a changed screen and retry behavior. Prove code-only and cosmetic spec edits cannot satisfy the complete review flow. Generate a docs-only test from the updated spec, run it against the matching implementation head, and demonstrate failure and Mediator classification for an intentional discrepancy. Repair it and show the new head passes only after fresh evidence. Cover merge ordering, a head advance during the meeting, stale evidence, missing mediator on a failed run, and unchanged behavior for ineligible PRs. Demonstrate on an open implementation PR that code review can start with meeting evidence pending, and that the owner checklist identifies missing, stale, failing, passing and waived evidence distinctly. Document the owner merge procedure and its enforcement limits.

## 5. Handoff
Record the source SHA, spec and artifact digests, meeting outcome, mediator identity when invoked, and the owner merge checklist result. Identify the first enrolled repository and any remaining owner step.

## 6. Resources
Claim the listed paths. Read ADR-0006, ignition draft 0015, plans 0102–0104 and 0145, and the spec_watch work in Eunomia 0177 and SpeakHush 0073. Preserve current dependency and watcher changes. Plan 0187 orders the shared declared-behaviour lease.
