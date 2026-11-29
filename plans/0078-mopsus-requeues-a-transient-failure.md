---
id: 0078-mopsus-requeues-a-transient-failure
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "Principle 4 gains the second named exception ADR-0012 decides; adds one event type, `plan-requeued`, to SPEC.md's closed set"
paths:
  - "bin/mopsus"
  - "bin/fleet-config"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "config/mopsus.conf"
  - "SPEC.md"
  - "docs/mopsus.md"
  - "tests/test_mopsus.py"
  - "tests/test_mopsus_classify.py"
  - "tests/test_fleet_config.py"
  - "tests/test_event_type_sync.py"
  - "plans/0078-mopsus-requeues-a-transient-failure.md"
depends_on: []
---

# mopsus requeues a failure that happened before any work began, up to a limit

## 1. Goal

A dispatch that failed before any work began (the forge unreachable, say) is
re-dispatched without a person, at most `retry_limit` times per plan, and every
requeue is an event. The limit is a `fleet-config` key that lynceus can read
and set.

## 2. Deliverables

Today mopsus has one built mode, `escalate`: it writes a brief and pages. The
recovery for a transient failure is always the same hand act,
`fleet-release <lease> --force`, which lets the watcher dispatch the plan again
on its next cycle. Measured 2026-09-24: of 30 failed dispatches in `fleet.db`,
six were forge-unreachable (`transport`) failures from the 2026-09-09 ssh
outage. Every one waited for a person, and the fix every time was a retry.
ADR-0012 decides that mopsus may do this, and within what bounds; this plan
builds it.

- **D1. `fleet-config` key `retry_limit`**: an integer from `0` to `5`
  inclusive, default `2` (source `default`), validated like `dispatch_cap`
  (a bool, a non-integer or an out-of-range value is refused before any write).
  `0` means no automated requeue. `fleet-config get retry_limit --json`
  returns the same `{key, value, source, changed_at}` shape as `dispatch_cap`,
  because lynceus plan 0014 reads it through that verb.
- **D2. `RETRYABLE_CLASSES` in `bin/mopsus`**, next to `CLASS_RULES` and
  `CLASS_ACTIONS`, held as data. This plan puts exactly one class in it:
  `transport`. Plan 0079 adds the model-backend class.
- **D3. `mechanical` moves into `BUILT_MODES`.** For each newly failed lease
  under `mechanical`:
  - **Requeue** when the class is in `RETRYABLE_CLASSES`, the lease record
    still shows the failed holder with state `active`, and the count of
    earlier `plan-requeued` events for that `(repo, plan_id)` is below
    `retry_limit`. To requeue, run `bin/fleet-release <lease> --force` as a
    subprocess with `EUNOMIA_SESSION=mopsus`, then emit `plan-requeued`
    through `bin/fleet-emit` with `detail` = `plan`, `lease`, `class`,
    `attempt` (1-based), `limit`. The lease is recorded in the state file,
    so a second sweep does nothing. **No page.** The event is the record,
    and lynceus reads events.
  - **Escalate** otherwise, exactly as `escalate` mode does today. When the
    only reason is that the limit was reached, the brief gets one extra line
    after `reason:`: `requeued:   <n> of <limit> — limit reached`.
  - If `fleet-release` exits non-zero, escalate and put its stderr in the
    brief. Never retry the release.
- **D4. `plan-requeued`** joins SPEC.md's closed event set (`bin/fleet-emit`,
  `bin/fleet-events`, `tests/test_event_type_sync.py`), `repo` set, `lease`
  set to the released lease.
- **D5. `config/mopsus.conf`: `default = mechanical`.** This is the owner's
  decision, made by merging this plan (2026-09-24). Replace the comment block
  that said this plan's predecessor would not make it. `triage` still refuses
  by name.
- **D6. SPEC.md Principle 4** names the second exception in one sentence that
  cites ADR-0012, and a dated Revisions entry says what the principle read
  before. **`docs/mopsus.md`**: the modes table marks `mechanical` built, and
  a short section states the requeue conditions and names `retry_limit`.

## 3. Boundaries

- **Do not put `work-exists-unverified`, `timeout`, `raced-ci` or
  `branch-collision` in `RETRYABLE_CLASSES`.** *Why it matters:* each one means a session
  ran or a PR exists. A retry either rebuilds work that is already pushed
  (0064's reason `check-branch` comes first) or spends a whole session to hit
  the same wall. ADR-0012 §1 allows only classes whose evidence shows no work
  began.
- **Do not reclassify here.** 0011/0071 on 2026-09-22 were model-backend errors
  that the reason string reports as `no verified marked PR`. Fixing that
  belongs to plan 0079, in the orchestrator. *Why it matters:* 0064's boundary keeps the
  classifier on `failure_reason` alone and off the 0600 transcript. Widening
  what mopsus reads here would cross that boundary to save a rule.
- **Do not spawn, and do not call the watcher.** mopsus releases and the
  watcher dispatches, under the cap. *Why it matters:* ADR-0012 §4. A second spawner
  would bypass `dispatch_cap` and the dedupe scan, which are the only things
  between a release and double spend.
- **Do not write the lease file directly.** Release through `bin/fleet-release`.
  *Why it matters:* it is the one writer of `lease-released`, and its `forced` /
  `holder_was` detail is how the ledger tells a mopsus release from a
  person's.
- **Do not count attempts from the mopsus state file.** Count `plan-requeued`
  events in the ledger. *Why it matters:* the state file is mopsus's private
  idempotence record and is not durable fleet state (SPEC Principle 2). An
  attempt count that resets when the file is lost undoes the bound ADR-0012
  rests on.
- **Do not page on a requeue.** *Why it matters:* the owner asked for these failures to
  stop needing attention. A page per retry would trade one page for three.
  Escalation still pages once, with the attempts in the brief.
- **Do not touch `docs/plan-dispatch.md`.** Plan 0075 holds it. *Why it matters:* a path
  lease is exclusive. Its respawn section should gain a pointer to ADR-0012
  later; say so in §5.
- **Do not make `retry_limit` per repo.** *Why it matters:* one key, fleet-scoped, the
  same reasoning as 0068's. A per-repo limit is a separate decision with its
  own fairness question.

## 4. Definition of done

- `fleet-config set retry_limit 3` writes one setting row, one change row and
  one `fleet-setting-changed` event. `-1`, `6`, `true` and `two` are refused
  with no write. `get retry_limit --json` with no row reports `2` from
  `default`.
- A `transport` failure under `mechanical` with limit 2 and no earlier
  requeues calls `fleet-release` once with `EUNOMIA_SESSION=mopsus`, emits
  one `plan-requeued` with `attempt: 1`, and sends no page (the notify spy is
  empty). A second sweep does nothing.
- With two earlier `plan-requeued` events for the plan, the same failure is
  escalated: one page, and the brief has `requeued:   2 of 2 — limit reached`.
- `retry_limit = 0` escalates every failure, and nothing is released.
- A `work-exists-unverified` failure and a `timeout` failure under
  `mechanical` are escalated, never released. This holds for every class
  outside `RETRYABLE_CLASSES`: loop over `CLASS_ACTIONS` keys.
- A lease whose record shows a different holder, or state `released`, is
  escalated, not released.
- A stubbed `fleet-release` exiting 1 produces an escalation whose brief
  carries its stderr, and no `plan-requeued` event.
- `triage` still refuses by name. `tests/test_event_type_sync.py` passes.
  `python3 -m pytest tests/test_mopsus.py tests/test_mopsus_classify.py tests/test_fleet_config.py -q`
  passes under `pytest-randomly`.

## 5. Handoff

Record the first live requeue on opshost (lease, class, and whether the watcher
re-dispatched it) or say that none happened yet. Note that
`docs/plan-dispatch.md` §"Leases, death, and respawn" needs a one-line pointer
to ADR-0012 once 0075's lease on it clears.

## 6. Resources

- lease: branch `feat/0078-…`; paths above
- `docs/adr/0012-a-transient-failure-may-release-its-own-lease.md`: the decision
- `bin/mopsus` `sweep()`, `CLASS_RULES`, `CLASS_ACTIONS`, `BUILT_MODES`
- `bin/fleet-config` `SETTINGS`, `_validate_dispatch_cap`: the shape to copy
- `bin/fleet-release`: `--force`, `forced`/`holder_was` detail
- lynceus `plans/0014-the-retry-limit-is-a-row-you-can-change.md`: the reader of D1
