---
id: 0182-measured-reviewers-can-use-repository-access
status: ready
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the existing reviewer access values and wire shape remain repo/change; no route, screen, event, lease or table changes"
paths:
  - "bin/fleet-models"
  - "tests/test_seat_access.py"
  - "tests/test_review_harness.py"
  - "tests/test_talos_contract_baseline.py"
  - "tests/test_talos_contract_live.py"
  - "docs/per-repo-models.md"
  - "plans/0182-measured-reviewers-can-use-repository-access.md"
depends_on:
  - "path:operator/talos:reviewer-facts/repo-access-evidence.json"
---

# Measured reviewers can use the repository access their seat selects

## 1. Goal

The owner's existing per-seat repository-access setting in lynceus can grant ordinary plan/code reviewers safe checkout access on Codex, Gemini and Muse once talos has proved the corresponding harness capability.

## 2. Deliverables

- Begin by reading talos 0040's merged evidence artifact and implementation. Replace `fleet-models._ceiling`'s blanket `harness != claude` restriction with capability checks for the measured repo-capable harnesses. A model is not less capable merely because its vendor is not Anthropic; an unproven tool path must still refuse repository access with a precise reason.
- Preserve `repo`/`change`, inheritance, ordinals, history and the existing access CLI/API contract. The existing lynceus GUI uses these values already; no new screen, route, table, migration or setting is required. Explicit `change` still withholds tools. For newly supported ordinary review harnesses, use the same repo-access default as Claude when no seat override exists; preserve explicit settings and explain the change in the operator documentation.
- Preserve the dispatcher's ability to withhold tools, and preserve lane-review and style-evidence ceilings. A general repo grant cannot widen a style review past its evidence folder or grant tools to an adversarial test-lane review. Unsupported epeius/tool-less harnesses remain explicit capability refusals, not an automatic fallback for Codex/Gemini/Muse.
- Verify the existing talos v4 seat-access contract against the actual merged implementation; update the existing contract tests/baseline only if the contract changes. Do not introduce an unconsumed contracts file. Beside the capability decision, cite operator/talos, the evidence/wrapper paths and the exact merged commit or PR that proves support; this is the required cross-repo evidence.
- Installed state remains protected by talos's per-spawn root-owned wrapper/profile/broker/payload digest checks and live proof. Allowing a seat setting is not evidence that an old installation can run it. Surface a refusal rather than switching to diff-only mode when deployment is stale.
- Update `docs/per-repo-models.md` to remove the obsolete vendor ceiling and describe defaults, overrides and retained special-review restrictions. The existing declared-behaviour section describes the same event/write/output shapes, which this plan does not change; do not lease that shared file for unrelated prose. No route or screen changes.

## 3. Boundaries

- Use the current `access` setting because lynceus already exposes the owner's decision. Do not add a competing GUI switch, vendor fallback rule or per-repository policy, because two sources of truth would make the chosen grant ambiguous.
- The dependency names an artifact on talos main, not a claim that every host is upgraded. Keep installed-wrapper refusal intact because a merged capability record alone cannot establish what a running process or root-owned binary supports.
- Do not remove all ceilings in one edit. Repo access is desired, but the lane and style restrictions protect different inputs and scopes; unsupported harnesses must not receive tools just to make a configuration setter succeed.
- Do not rewrite ADR-0026 as a vendor allowlist. Any runner may occupy a seat subject to its actual spawn path; this plan replaces an obsolete access-capability restriction and leaves model/position policy with the owner.
- No review-bar or approval-account changes: when the bar is HIGH, zero HIGH findings requires the reviewer's explicit APPROVE, with MEDIUM/LOW tracked as follow-up work.

## 4. Definition of done

- `tests/test_seat_access.py` exercises Codex, Gemini/antigravity and Muse with absent, explicit repo, explicit change, inherited and per-repo overrides. Each measured ordinary harness can request repo access and emits the same existing wire keys; unknown/unproven harnesses cannot claim it.
- Mixed seats resolve independent grants. Lane-reviewer and style-reviewer restrictions remain, and a dispatch that withholds tools cannot be widened by a database row.
- Contract tests prove agreement with talos's merged capability and access semantics, with call-site evidence at the implementation decision. Keep fixture tests offline; use live contract tests for installed compatibility rather than assuming the pin advanced.
- Plant the old non-Claude ceiling: the new parity tests fail. Restore it and pass the relevant seat/harness/contract suites and full suite.
- After the matching talos installation is current, demonstrate one ordinary repo-access review for each supported harness and one explicit change-only seat, with exact-head identity and truthful tools provenance. If a required owner installation step is pending, identify it and retain the runtime refusal; never report an unexecuted live check as passed.

## 5. Handoff

Record the talos capability commit, the default change and how existing explicit choices are preserved. Name the installed/pinned versions and any outstanding owner step. No lynceus rebuild should be required for its existing access setting; if the actual GUI imposes its own vendor ceiling, report that separately with source evidence rather than adding app work outside this lease.

## 6. Resources

Claim a branch and the listed paths. Read eunomia plan 0178, ADR-0026, the current `_ceiling`/`resolve_access` and tests, plus talos 0040 and `contracts/eunomia-calls.json` at the merged revision. The cross-repo path dependency is enforced by the installed watcher. The talos capability work comes first; its context-budget plan can follow the same proof without changing this plan's seat wire shape.
