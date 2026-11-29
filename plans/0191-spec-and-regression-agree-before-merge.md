---
id: 0191-spec-and-regression-agree-before-merge
status: draft
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-lane", "bin/fleet-meet", "bin/fleet-triage", "bin/orchestrator", "tests/test_fleet_lane.py", "tests/test_fleet_meet.py", "tests/test_fleet_triage.py", "tests/test_spec_regression_gate.py", "docs/declared-behaviour.md", "docs/spec-regression-flow.md", "plans/0191-spec-and-regression-agree-before-merge.md"]
depends_on: ["path:tests/test_lane_model_attribution.py", "0187-watcher-logs-explain-failures-and-rotate"]
---

# Spec and regression evidence agree before implementation merges

*(Amended by the owner, 2026-11-10.)* The `depends_on` edge on plan 0185 is
dropped: 0185 is abandoned, and the edge only ordered this plan after it on
shared files, not because this plan uses 0185's work.

*(Parked by the owner, 2026-11-11.)* Status is `draft`, so fleet-watch does not
dispatch this plan. Its implementation is on main (#1476). What is left, listed
in the round 3 note under §5, needs a repository enrolled with a
`governance.yaml`, and none exists, so a dispatch could not finish it.

The status is `draft`, not `ready` behind an edge, because part of the
remainder's scope is undecided. The remainder adds an owner merge checklist,
and the roadmap (v0.3, 2026-11-11) sets that aside while the fleet works toward
the owner approving plans and ADRs only. *(Corrected 2026-11-11, after review of
#1488.)* Un-parking needs all of these:

- a repository is enrolled with a `governance.yaml`;
- the owner has decided whether the remainder keeps the merge checklist. If it
  does not, §2, §4 and §5 are amended to match before the status changes.
- *(added 2026-11-12)* the `paths` entry `docs/declared-behaviour.md` is
  replaced by the files this plan declares in `docs/declared-behaviour/`, and
  the plan gains the edge `path:docs/declared-behaviour/README.md`. Plan 0221
  splits that document into one file per program.

Then set `ready`.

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

**Round 3: two HIGH defects fixed; status reverted to `ready`, not left `done`.**
Review of #1476 found `spec_gate_checklist` computing `passing` from
per-test outcomes alone, so a meeting with every lane refused, timed out, or
left in `not_run` — or an empty suite — read as "Every test passed" even
though `fleet-meet`'s own `all_passed` was `false` (plan §3's own Boundary
forbids exactly this). Fixed: `passing` now requires `doc["all_passed"] is
True`; the `failing`/`waived` detail now itemizes a non-passing test, a
lane that never ran, a lane fleet-meet never read, or an empty suite alike
(`spec_gate_nonpass`). Review also found the per-(plan, head, state) dedupe
keyed on "was this state ever posted at this head", so a state that
recurred (stale → passing → stale again, after a lane repair) went
unreported after its first appearance, leaving the thread's newest comment
stale or failing while reading as `passing`. Fixed: dedupe now compares
against the newest gate comment's own state for this head
(`spec_gate_last_posted_state`), so a recurring state reposts. Both are
covered at the unit level in `tests/test_spec_regression_gate.py`
(refused/timeout/not_run/empty-suite lanes, and a stale→failing→stale
sequence that must post three times).

The same review found `status: done` itself wrong, independent of those two
bugs: no repository in this checkout carries a `governance.yaml`, so
nothing is enrolled anywhere and §5's "identify the first enrolled
repository" is still open; there is no docs-only test-generation path
(§2 deliverable 2's "if current tooling cannot … add the bounded path");
and §4's live demonstration — an intentional discrepancy caught by a
Mediator classification, then repaired, with the new head passing only
after fresh evidence, on an actual enrolled fixture with a changed screen
and retry behavior — exists only as synthetic unit tests against a `Forge`
double, not as that demonstration. Flipping to `done` would have taken the
plan out of dispatch with that work untracked (the same mistake corrected
on plan 0185, commit `e6e0312`). Status stays `ready`. *(Superseded
2026-11-11: the plan is parked at `draft`; see the note under the title.)*

One item the review raised under "missing" was already covered before this
round: `test_checklist_is_failing_on_an_unresolved_nonpass_test` has no
`triage.json` on disk, asserts `failing`, and `build_spec_gate_body` omits
the `Mediator:` line when none exists — "missing mediator on a failed run"
is handled, just untitled as its own test. Still open for the next round:
the enrolled-fixture demonstration itself (no `governance.yaml` exists
anywhere to enroll against), the docs-only test-generation path, the
stale-spec-digest check (the digest is read fresh at the implementation
head on every poll, with nothing recorded about what the lane's own tester
actually read), and the author-writable-eligibility-copy exposure a
reviewer also raised (MEDIUM, not fixed here either).

## 6. Resources
Claim the listed paths. Read ADR-0006, ignition draft 0015, plans 0102–0104 and 0145, and the spec_watch work in Eunomia 0177 and SpeakHush 0073. Preserve current dependency and watcher changes. Plan 0187 orders the shared declared-behaviour lease.
