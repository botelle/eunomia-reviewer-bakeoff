---
id: 0090-mopsus-retries-a-review-stopped-by-a-usage-limit
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/mopsus"
  - "bin/fleet-watch"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "bin/fleet-config"
  - "SPEC.md"
  - "docs/declared-behaviour.md"
  - "docs/mopsus.md"
  - "tests/test_mopsus_review_retry.py"
  - "plans/0090-mopsus-retries-a-review-stopped-by-a-usage-limit.md"
depends_on:
  - "path:docs/adr/0016-a-review-stopped-by-a-usage-limit-may-be-retried-by-mopsus.md"
  - 0091-a-respawn-of-a-plan-with-a-pr-resumes-it
---

# mopsus retries a review that stopped at a usage limit, once the limit has reset

## 1. Goal

Under `mechanical` mode, `bin/mopsus` does what ADR-0016 permits. It finds
verdict reviews that talos's `dispatch-review.py` recorded as stopped by a usage
limit. It waits until a probe through that same dispatcher shows the limit has
reset. Then it retries them one at a time at the same head. Every retry is
recorded before it starts, and mopsus never holds a Claude credential.

## 2. Deliverables

Decided in ADR-0016. Measured on `main` 2026-09-27:
- mopsus's `quota` class (`bin/mopsus:265`) matches only the implementer's
  wording. A stopped review reaches it as `round N: review dispatch failed:
  FATAL: …` and is left unclassified.
- `classify()` reads `failure_reason` only, and `tests/test_mopsus_classify.py`
  asserts that it opens nothing.
- `orphan_sweep` (`bin/fleet-watch:2467`) spawns a successor only on the
  owner's `respawn`. Plan 0091 makes that spawn `--resume`.
- `tests/test_event_type_sync.py` and `tests/test_declared_behaviour.py` require
  `SPEC.md`'s event list, `docs/declared-behaviour.md`, `bin/fleet-emit` and
  `bin/fleet-events` to change together.

Talos plan 0012 supplies:
- the `review_attempt` table: `repo`, `pr`, `head_sha`, `model`, `outcome`,
  `session_uuid`, `started_at`, `stopped_at`, `ordinal`, `position`;
- `dispatch-review.py --probe-limit --model <id>`, which exits 0 (answered),
  75 (quota) or 1 (anything else).

**D1. The held queue.** A function returns every `review_attempt` row where
`outcome = 'quota'` and `ordinal` is 1 or `NULL`, for which all of these hold:
- no later `review` row or `review_attempt` row exists for the same repo, PR and
  head;
- the PR is open and not a draft, and its current head equals `head_sha`;
- it carries no verdict at that head by `FLEET_REVIEWER_ACCOUNT`.

Rows come back oldest first, with a PR carrying a `Plan:` marker ahead of one
without. A forge that cannot be read drops the row from this cycle; it never
admits it.

**D2. The reset probe.** When the queue is non-empty and the oldest row's model
has not been probed within `review_probe_minutes`, mopsus runs
`~/agent/dispatch-review.py --probe-limit --model <that model>`. It records the
probe as a row in a `review_probe` table: `model`, `at`, `outcome`.
- Exit 0 means `reset`.
- Exit 75 means `held`.
- Anything else is `error`. It leaves every queued row untouched and ends the
  cycle.

**D3. One retry, recorded first.** Only after a `reset` does mopsus act, and only
on the oldest row. Before acting, it emits `review-requeued` with detail
`kind` (`session` or `plan`), `repo`, `pr`, `head`, `plan` (or null), `lease`
(or null), `attempt` and `limit`. If the emit fails, it does not act. That is
ADR-0012's order, and the reason `plan-requeued` is emitted before its release.
- **`kind = session`.** Under a lock file, mopsus runs
  `~/agent/dispatch-review.py <repo> <pr> --post` detached. It passes no token
  and no secret. The dispatcher fetches its own credential, as it does for the
  orchestrator.
- **`kind = plan`.** mopsus writes a `resume_request` row: `plan`, `lease`,
  `pr`, `head`, `requested_at`, and `consumed_at` set to `NULL`.

**D4. `fleet-watch` consumes a resume request.** `orphan_sweep` treats an
unconsumed `resume_request` as a `respawn` for its plan, under two conditions:
the lease record still names the failed holder, and `requested_at` is newer than
that lease's dispatch. It dispatches through plan 0091's `spawn(…, resume=True)`,
under the dispatch cap, and sets `consumed_at` only when the spawn succeeds. The
owner's comment path is unchanged.

**D5. `review-quota` is a second stage, and `classify()` stays pure.** `sweep`
calls `classify()` exactly as now. When the result is unclassified and the reason
starts `round N: review dispatch failed:`, a separate function checks D1 for the
plan's marked PR. If a row is eligible, the failure's class becomes
`review-quota`, with the shortlist `wait-for-reset`, then `retry`.

**D6. Bounded, counted and paged.**
- **The keys.** `review_retry_limit` is 0–5, default 2, and `0` turns retries
  off. `review_probe_minutes` is 15–1440, default 60.
- **The count.** Attempts are counted per repo, PR and head, from
  `review-requeued` events.
- **At the limit.** mopsus pages a handle keyed by repo, PR and head. Its brief
  lists that head's `review_attempt` rows and `review-requeued` events, and names
  the PR, because a session PR has no lease or dispatch row to compose from.
- **The event.** `review-requeued` joins `EVENT_TYPES` in `bin/fleet-emit` and
  `bin/fleet-events`, the event list in `SPEC.md`, and
  `docs/declared-behaviour.md`, together, as the sync tests require.

**D7. `mopsus review-probe` returns at once.** Under the lock, it starts one D2
probe detached, and after it whatever a reset makes D3 do. It ignores
`review_probe_minutes`. It prints `started`, `busy` (the lock is held) or
`nothing-held` within two seconds and exits 0. The result is read from
`review_probe`. Lynceus plan 0023 calls it.

**D8. `docs/mopsus.md`.** A section, "Retrying a review", states D1 to D7 and
cites ADR-0016. The "classify reads `failure_reason` only" statement is amended
to name D5's second stage.

## 3. Boundaries

- **Don't retry on the text of a failure.** The orchestrator's reason is a
  200-character excerpt of the CLI's output, and the limit message's wording is
  the backend's to change. A `review_attempt` row is the dispatcher's own
  classification, so D5 requires one. Text alone never qualifies.
- **Don't hold, fetch or pass a Claude credential.** The dispatcher fetches its
  own token (`dispatch-review.py` does it at spawn). A token in mopsus would
  cross `sudo -n`, which strips the environment and leaves argv, visible in `ps`.
  mopsus's output also goes to `~/dev/.fleet/mopsus.log`, which atlas renders
  (SPEC Principle 6). The probe goes through the dispatcher for the same reason.
- **Don't read an error as a reset.** A probe that fails for any reason but the
  limit says nothing about the limit. Acting on it would retry into the same
  fault and spend the PR's attempt on it. `error` ends the cycle and touches no
  row.
- **Don't act before the record exists.** A retry that dies before
  `dispatch-review.py` writes anything leaves the queue unchanged. Only the
  `review-requeued` emitted first lets that attempt be counted and the limit be
  reached. Without it, a failure to start would repeat every interval, uncounted
  and unpaged.
- **Don't have `fleet-watch` act on the event log.** SPEC Principle 3 says
  nothing gates on the log where ground truth is available. The resume request
  is state that the watcher reads and consumes once. The event is its record.
- **Don't post a comment as the owner.** `respawn` is bound to the owner's
  Forgejo id because it is the owner's instruction. D4 adds a separately
  recorded trigger. It does not forge the first.
- **Don't run two retries at once, or continue past a new stop.** ADR-0016 §4.
  Reviews share one subscription with every interactive session.
- **Don't change the model, or retry an annotation.** ADR-0016 §§1 and 5.
- **Don't hold the sweep open for a review or a probe.** mopsus runs every
  5 minutes, a review takes 5 to 30, and lynceus's subprocess timeout is 20
  seconds. Both run detached under the lock, and the next cycle reads what they
  recorded.
- **`SPEC.md` is leased for its event list only.** ADR-0014 §1 puts a spec
  change in its own `docs` pull request, and ADR-0016's `Spec-impact` names
  Principle 4 and `docs/plan-dispatch.md` for that follow-up. The event list is
  the exception, because `tests/test_event_type_sync.py` forces it into the same
  change as the CLIs. Change nothing else in `SPEC.md`.

## 4. Definition of done

1. With a seeded `quota` row at ordinal 1 and the forge stubbed to show that
   head open with no verdict, D1 returns the row. It returns nothing in any of
   these cases: ordinal 2; the head moved; approved; draft; a later `review`
   row; an unreadable forge.
2. With `--probe-limit` stubbed to exit 75, no retry runs. With it exiting 1, no
   retry runs, no row changes, and `review_probe` records `error`. With it
   exiting 0, exactly one retry runs, on the oldest row.
3. `review-requeued` is emitted before the retry. With the emit stubbed to fail,
   nothing runs.
4. A session retry whose child exits at once still counts one attempt. After
   `review_retry_limit` such attempts, a handle is paged and no further retry
   runs.
5. A plan retry writes one `resume_request` row and spawns nothing from mopsus.
   `orphan_sweep`, given that row and the failed lease, calls
   `spawn(…, resume=True)` once and sets `consumed_at`. It calls nothing in any
   of these cases: the lease is held by someone else; the request is older than
   the dispatch; the request is already consumed.
6. `tests/test_mopsus_classify.py` passes unchanged.
7. `fleet-config set review_probe_minutes 5` is refused.
8. `mopsus review-probe` prints each of its three words under the matching
   condition, within two seconds.
9. No argv that mopsus builds contains a token, and no line that mopsus prints
   does.
10. The full suite passes, with `SPEC.md` changed only in its event list.

## 5. Handoff

Record the first real retry: repo, PR, head, how many probes it waited through,
and whether it posted a verdict. Record whether the backlog of unreviewed PRs
from 2026-09-27 was swept by hand first.

## 6. Resources

The `paths` lease above. `bin/fleet-watch` is also leased by plan 0091, which
this depends on, and by several `draft` plans. Talos plan 0012 must be deployed
to `~/agent` before this merges, because D1 and D2 read what it adds. The pull
request title carries that cross-repo hold.

v2, a re-land of #594 (review 3428). It folds in ADR-0016 v2's resume request,
plan 0091, lynceus's detached-probe finding, and all four MEDIUMs.
