---
id: 0188-plan-reviews-survive-the-filing-session
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-plan-review", "bin/fleet-db-migrate", "tests/test_plan_review_queue.py", "docs/plan-review-dispatch.md", "plans/0188-plan-reviews-survive-the-filing-session.md"]
depends_on: ["path:tests/test_dependency_attestation.py"]
---

# Plan reviews survive the filing session

## 1. Goal
A plan filing queued while CI is pending receives a review on its current commit even after the filing session or worker exits.

## 2. Deliverables
- Add a durable queue and a bounded worker entry point. Key jobs by repo, PR number and head SHA. Resolve eligibility from fresh Forgejo metadata and a complete change list, using the same filing classification as Talos. Accept only enrolled, open plan filing PRs. Cite the exact Talos classifier and dispatcher source and commit beside their use. Prove agreement on plan-only, mixed, renamed and unreadable file lists.
- Store current state with non-null REAL Unix created_at and updated_at, stamped through one transition helper. Store transitions with actor and change in a linked history table. Introspect the deployed schema before adding an idempotent migration. Expose queue status through the local CLI with the failing check or stop category where known.
- Hold pending CI, recheck failed CI on later observations, and supersede a job if its head changes. Claim atomically, recover abandoned claims, and re-read the head and review records immediately before invoking the existing dispatcher with --post. Use the fleet identity and existing reviewer isolation. Honor the current plan reviewer seats and review bar.
- Prove coordination with Mopsus's retry lock and standing review checks. Reconcile posted reviews and recorded attempts before re-running a recovered claim. If the existing contracts cannot prevent two live launches, identify the exact missing Talos coordination contract and stop before enabling automatic dispatch.
- Record per-seat Forgejo outcomes. A HIGH is terminal for this head. Recorded quota and other stops belong to existing retry policy where supported. Report unsupported stops with actionable status. No HTTP route or screen changes.

## 3. Boundaries
- Do not turn webhook data into authorization because it can be stale. The forge's current head, eligibility and CI determine whether a review can run.
- Do not trust process exit as a verdict because a run can exit after posting only a note. Never synthesize approvals or change severity.
- Do not add a second retry policy for stops already handled by Mopsus because two owners can spend twice. Reconcile uncertain external outcomes before retrying because a crash can occur after a successful post.
- Do not run reviewer jobs as the operator with expanded permissions because the isolated reviewer path is an existing boundary.

## 4. Definition of done
With a fake forge and dispatcher, enqueue twice during CI pending, exit the caller, restart the worker, then finish CI and observe one launch. Exercise two concurrent workers, head changes, closed PRs, missing CI, failed CI and later recovery, HIGH, quota and missing verdict. Crash after posting but before recording completion, then show the existing reviews are recovered without another paid round. Plant removal of the uniqueness or reconciliation check and observe the regression fail. Verify the CLI reports state and the migration preserves existing data.

## 5. Handoff
Record exact Talos and Mopsus contracts, status meanings and any remaining launch coordination blocker. Provide the queue entry point for the receiver plan.

## 6. Resources
Claim the listed paths. Read Talos dispatch-review.py, Eunomia mopsus and plan 0180. Its migration work shares bin/fleet-db-migrate.
