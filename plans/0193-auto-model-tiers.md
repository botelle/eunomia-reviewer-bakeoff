---
id: 0193-auto-model-tiers
status: abandoned
repo: operator/eunomia
zone: public
tier: 3
paths:
  - plans/0193-auto-model-tiers.md
  - bin/fleet-models
  - bin/fleet-modeltiers
  - bin/fleetlib.py
  - bin/fleet-watch
  - bin/orchestrator
  - bin/mopsus
  - bin/fleet-quota
  - bin/fleet-config
  - docs/auto-model-tiers.md
  - tests/test_auto_model_tiers.py
depends_on: [0183-muse-writes-tests-from-docs, 0184-recovery-follows-the-stopped-account, 0186-followup-triage-has-its-own-seat, 0192-gemini-writers-handle-headless-command-permissions]
---

*(Abandoned 2026-11-15 by the owner.)* Its implementation, #1480, never got
CI green, and the owner closed it with its lane #1477. It is re-landed as
plans 0234 (tiers from the model catalog), 0235 (seat floors), 0236
(subscription qualification) and 0237 (Auto seats), on the owner's 2026-11-13
tier design and 2026-11-15 ordering rule: prefer the qualifying member whose
subscription resets soonest.

*(Amended by the owner, 2026-11-10.)* The `depends_on` edge on plan 0185 is
dropped: 0185 is abandoned, and the edge only ordered this plan after it on
shared files, not because this plan uses 0185's work.

## 1. Goal

A repo can select an Auto tier for any role and the fleet rotates subscription models while preserving capacity for manual work and bakeoffs.

## 2. Deliverables

- First inventory real configured runners, subscription identities, access modes, UsageBar windows, freshness and refresh cost. Record gaps and use cached telemetry without triggering inference. Reuse phase-scoped gates and vendor-aware recovery.
- Expose a stable JSON catalog CLI for configured families, model IDs and editable tiers (Complex, General, Focused, Light). Discover a new family from registered CLI runner configuration after both code and test writer roles are provisioned with their respective access. Keep role and access eligibility independent of tier. Support atomic catalog changes.
- Accept auto-complex, auto-general, auto-focused and auto-light in every role supported by fleet-models. Resolve before each phase launch, record concrete model and reason, and preserve existing explicit selections and inheritance.
- **Tier membership is the owner's.** Each Auto tier holds an ordered list of concrete runners/models that the owner sets (`fleet-config`, atomic, with change history). A model is a member only if the owner put it there. The catalog's tier label is a suggestion the owner sees, never an implicit membership. An Auto tier with no members cannot be selected for a role. Example the owner asked for (2026-11-03): Auto-complex without Fable, keeping the other vendors' top models for reviews.
- **Each subscription declares the windows it must have.** Each subscription identity carries an `expected_windows` list, set and overridden through `fleet-config` with change history like `auto_use_limit_percent`. It may not be empty. The shipped defaults are the UsageBar quota keys each account reports today (`latest.json`, 2026-11-03), and the inventory deliverable re-confirms them: Claude `session` and `weekly`, plus `fable` for a Fable member only (the `model:fable` bucket `bin/fleet-quota` reads, `MODEL_BUCKETS` near line 101); Codex `session` and `weekly`; Gemini `session`, `weekly` and `argon-weekly`; Muse `session` and `weekly`. Gemini's `3p-*` quotas are not expected, because no runner spends them (`_vendor_reading` near line 486 skips them for the same reason). The `session` window is the 5-hour window `bin/fleet-quota` gates as `session` (`METER_SCOPES = ("session", "weekly")` near line 83). The expected set comes from configuration, never from whatever a snapshot happens to contain: the 2026-11-03 snapshot reported Claude with `fable` and `weekly` and no `session` at all.
- **Each subscription has an owner-set use limit, applied to every expected window** (review of #1287, fourth round). `auto_use_limit_percent` is set per subscription identity, defaulting to 80. Qualification iterates the subscription's **expected** windows, not the windows the snapshot reports. Each expected window is in one of three states: fresh and below the limit, fresh and at or above it, or unknown. A window is unknown when it is absent from the snapshot, its reading is stale, or its value is unreadable. A subscription qualifies only when **every** expected window is fresh and below the limit. One window at or above the limit, or one unknown window, disqualifies the subscription for new Auto work. A snapshot that reports no windows for an account leaves every expected window unknown. A window the snapshot reports outside the expected set is also held to the limit, since it can only disqualify, and it is logged as an inventory gap. There are no per-window limit fields in this plan.
- **Route in the owner's order.** For each phase, walk the tier's members from the first. Take the first member whose subscription qualifies (above) and passes the hard quota and access gates. If a member does not qualify, move to the next one. Each new phase starts again from the first member: there is no rotation state. Share usage and quota-stop evidence across roles and repos on the same subscription.
- **Stale or unknown never qualifies** (review of #1287, twice). A subscription with any expected window stale, absent or unreadable is skipped, exactly as one over its limit is. If no member qualifies, the phase holds (next bullet). There is no fallback that routes on stale or unknown evidence.
- On confirmed quota stop, use existing recovery checkpoints to try another eligible subscription without duplicating effects. If none qualify, persist the hold and notify through Angelia once per hold episode, with repo, role and reason.
- **A reset time decides when to look, never whether to resume** (review of #1287, third round). While a phase is held, each held subscription has a next re-check time: the earliest of a vendor reset hint (`resetsAt`, or the `resets <time> (<zone>)` text `fleet-quota.resolve_reset` parses), a bounded backoff, and the subscription's known reset schedule (next bullet). When that time passes, the fleet re-reads the cached meter (no inference, no probe launch) and rereads model configuration. The held phase resumes **only** when a reading taken after the re-check time is fresh and every expected window is below the limit, and the hard quota and access gates pass. An expired hint, backoff or schedule with no such reading leaves the phase held and sets the next re-check; it never launches. Every next re-check time is strictly later than the check that set it: a hint already in the past is consumed and drops out, a schedule rolls to its next future occurrence, and the bounded backoff always applies, so an expired `resetsAt` the vendor never replaces cannot make the fleet re-check in a loop. This is the rule `bin/fleet-quota` already keeps for its own gates ("Never text, never the clock: `resetsAt` was wrong by two days on 2026-09-27", docstring near line 27).
- **Known reset schedules are per-subscription configuration, used only as re-check hints.** Each subscription identity carries an optional `reset_schedule` per window (weekday, local time, IANA zone), set and overridden through `fleet-config` like `auto_use_limit_percent`, with change history. The code holds no vendor schedule. The shipped defaults are the owner's known weekly resets (2026-11-03): Claude Tuesday 11:00, Gemini Wednesday 17:37, Muse Sunday 18:00, Codex Wednesday 20:47, all America/New_York. A schedule never counts as evidence: reaching it only schedules a meter re-read. A subscription with no schedule for a window falls back to the reset hint and bounded backoff.
- No HTTP routes or screens change.

## 3. Boundaries

- Keep Auto within the owner's tier membership and subscription billing because the selection is a capability and spending policy the owner sets. Auto never adds a model to a tier, and never routes to a model outside it.
- Judge a subscription on its expected windows, never only on the windows a snapshot reports, because a window that vanished from telemetry may be the one that is exhausted (review of #1287, fourth round).
- Never route on stale or unknown usage because a missing reading says nothing about headroom. The last two review rounds found that routing on it can send work into a subscription that has already stopped. Holding is the safe failure, and its page tells the owner.
- Preserve current hard quota and access gates because stale telemetry and reset timestamps alone do not establish capacity or authorize a runner.
- Never resume a held phase on a timer because a reset hint, a backoff or a known schedule only says when headroom might exist; vendor reset times have been wrong by days. Only a fresh reading below the limit on every expected window resumes work.
- Keep reset schedules in configuration, not code, because vendors move them and the owner must be able to correct one without a code change.
- Do not change explicit picks or bakeoff behavior because the reserve is intended for those workflows.
- Reuse existing notification plumbing because a quota hold must be recoverable even if notification delivery fails. Cite cross-repo calls by repository, path and commit or PR.

## 4. Definition of done

Exercise every role through its normal dispatch entry point. Cover an owner-set membership that excludes a model (an excluded model is never chosen, even when every member is held), a per-subscription limit other than 80 (79 versus 80 at the default, and 89 versus 90 at a limit of 90), owner order beating reset order, a qualifying second member chosen only after the first fails and the next phase starting again from the first member, a stale-only and an unknown-only member set holding rather than routing, the same sets still held after their reset hint, backoff and configured `reset_schedule` all expire with no new fresh reading, a subscription disqualified by its session window at 85% while its weekly window reads 10% (and the reverse), a subscription whose weekly window is fresh but whose session window is stale held as unknown, a Claude subscription whose weekly window is fresh at 10% and whose session window is absent from the snapshot not qualified (and held when it is the only member), an account whose snapshot reports no windows not qualified, an empty `expected_windows` rejected by `fleet-config`, an unexpected reported window at or above the limit disqualifying, a held phase whose expired `resetsAt` is never replaced re-checking at the backoff cadence rather than in a loop, an owner-overridden `reset_schedule` moving the re-check time without changing eligibility, shared accounts, lost telemetry after a confirmed stop, concurrent claims, persistent holds across restart, one page per hold episode, and automatic resume only after a fresh reading below the limit on every expected window. Confirm a pending configuration change can unblock a held job. Document the JSON CLI, source freshness and observed polling costs before handing off.

## 5. Handoff

Record the runtime pin and CLI contract for Lynceus. Demonstrate routing and hold recovery before enabling Auto in the app.

## 6. Resources

See docs/quota-gate.md and plans 0183 through 0186 for existing lane behavior.
