---
id: 0189-forgejo-queues-plan-reviews
status: ready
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
Reject unsigned and unauthorized deliveries. Replay valid duplicate and out-of-order deliveries and prove one current-head job. Lose a delivery and prove reconciliation recovers it. Open a disposable plan PR with pending CI, end the filing session, restart the worker, and after CI observe both actual seat outcomes on that exact head. Confirm push deliveries still work. Show the operator-visible state for quota and HIGH, and record any owner hook or install step required for the live trial. Update both spec documents.

## 5. Handoff
Record deployed receiver, enrollment, installed pin and live trial evidence. Explain where to find queued jobs and how to identify a missed delivery.

**Status note (round 3 review fix):** the webhook handler, the reconciliation sweep, the bounded worker wake, their unit tests, and both spec documents are built and reviewed in this PR. The Definition of done's live trial — opening a disposable plan PR against the real repository, ending the filing session, restarting the resident `fleet-depsd serve` worker, and observing both seat outcomes after CI — is an operational step against production (a real disposable PR, a real dispatched review, the live service on opshost) that an implementer session does not run; it is the same category of owner-only step `docs/depsd.md`'s own "Install order" already defers (advancing the pin, running `fleet-db-migrate`, installing the launchd plist, and the `pull_request` hook enrollment itself, which needs an admin-scoped token this session does not hold). `status` stays `ready` until that trial is actually run and its evidence recorded here, rather than claiming `done` for a step nobody has yet performed.

## 6. Resources
Claim the listed paths. Read plans 0181 and 0188 and the existing webhook installation contract. The receiver and service lease overlap 0181.
