---
id: 0189-forgejo-queues-plan-reviews
status: done
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-depsd", "launchd/org.eunomia.fleet-depsd.plist", "tests/test_plan_review_webhook.py", "docs/plan-review-dispatch.md", "docs/depsd.md", "docs/declared-behaviour.md", "plans/0189-forgejo-queues-plan-reviews.md"]
depends_on: ["path:bin/fleet-plan-review", "0181-a-dependency-service-hears-every-merge"]
---

# Forgejo queues plan reviews

## 1. Goal
Opening, reopening or updating an eligible plan PR starts review automatically after CI, even when a delivery is missed or the filing session closes.

## 2. Deliverables
- Extend the existing authenticated Forgejo receiver to accept PR lifecycle deliveries. Capture sanitized fixtures from the deployed Forgejo and prove the actual action names and head semantics before enabling enrollment. Preserve its push handling. Verify signatures before parsing and persist the review job before returning success. Reuse the worker entry point from plan 0188 and keep model calls outside the HTTP request.
- Integrate a bounded worker wake and periodic reconciliation with the resident service. Recover missed deliveries by listing eligible open plan PRs with a resumable cursor and bounded requests. Exclude completed current heads and avoid flooding the queue on initial enrollment. Document the operator CLI for waiting, reviewing, blocked and stopped jobs.
- Describe the changed POST /webhook/forgejo route in declared behaviour and the delivery-to-review flow in docs/plan-review-dispatch.md. No screen changes. Document enrollment through the existing Forgejo hook management workflow, including how the owner verifies a delivery. If hook tooling needs a new capability, identify the exact Hosttools change and dependency before rollout.

## 3. Boundaries
- Authenticate and allowlist deliveries because a forged request must not spend subscriptions. Use the existing secret helper, keep raw payloads and credentials out of logs, and cite the source for any changed cross-repo call.
- Do not replace dependency recomputation with review work because a waiting or slow reviewer must not delay push processing. Preserve the existing service installation and pin checks.
- Reconcile from Forgejo before acting because events can arrive twice, late or out of order. Keep existing manual and Mopsus review paths interoperable because the rollout cannot assume they are idle.

## 4. Definition of done
Reject unsigned and unauthorized deliveries. Replay valid duplicate and out-of-order deliveries and prove one current-head job. Lose a delivery and prove reconciliation recovers it. Prove the disposable-PR flow against a fake forge and a fake reviewer in tests: a plan PR with pending CI, the filing session ended, the worker restarted, and both seat outcomes on that exact head after CI. Confirm push deliveries still work. Show the operator-visible state for quota and HIGH. Update both spec documents. When these hold, set `status: done`.

*(Amended by the owner, 2026-11-09.)* The live trial on the real repository is not part of this Definition of done. It needs this plan's code running in the installed `fleet-depsd`, which only happens after the merge and a pin advance, so an implementer session cannot run it, and asking for it held #1451 at `ready` and refused every respawn. The live trial is the owner's post-merge step in §5.

## 5. Handoff
Record the receiver's routes, the enrollment and install steps the owner runs, and where to find queued jobs and how to identify a missed delivery. In the PR body, write the owner's post-merge live trial as numbered steps: advance the pin, restart `fleet-depsd`, enroll the `pull_request` hook, open a disposable plan PR with pending CI, end the filing session, restart the worker, and after CI record both seat outcomes on that head. The owner records that evidence on the merged PR.

*(Status set to `done` at the owner's direction, 2026-11-10.)* The round 3 note held this plan at `ready` until the live trial ran. #1458 moved the live trial out of the Definition of done and into the owner's post-merge steps above, so that note no longer applies. Whether the amended §4 is met, including the fake-forge proof of the disposable-PR flow, is for this PR's review to judge.

## 6. Resources
Claim the listed paths. Read plans 0181 and 0188 and the existing webhook installation contract. The receiver and service lease overlap 0181.
