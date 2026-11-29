---
id: 0169-a-reopened-gate-drains-the-held-reviews
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none here: ADR-0028 §3 changes SPEC Principle 4's 'one at a time', through its own docs pull request (ADR-0014). This plan adds one fleet-config key (review_drain_concurrency) and one mopsus subcommand; no event type, lease or table change."
paths:
  - "bin/mopsus"
  - "bin/fleet-config"
  - "tests/test_mopsus_review_drain.py"
  - "tests/test_fleet_config.py"
  - "tests/test_mopsus_review_retry.py"
  - "docs/mopsus.md"
  - "docs/quota-gate.md"
  - "plans/0169-a-reopened-gate-drains-the-held-reviews.md"
depends_on:
  - "path:docs/adr/0028-a-reopened-usage-limit-drains-the-reviews-it-stopped.md"
  - "path:tests/test_mopsus_quota_settle.py"
  - "path:tests/test_pr_hold.py"
---

# When a usage limit reopens, mopsus drains the reviews it stopped, a few at a time, and pages once

## 1. Goal

When `fleet-quota` reopens a `model:<bucket>` gate while neither the `session`
nor the `weekly` gate is closed, mopsus retries every review that gate stopped
and that can still lead to a merge, once per head, with at most
`review_drain_concurrency` running at once. Plan-document PRs go first. It stops
starting retries if any of those gates closes again, and sends the owner one
summary.

## 2. Deliverables

### What is true today (measured 2026-10-27 on opshost)

- `quota_transition` id 10 reopened `model:fable` at 16:03:01Z, `by meter`.
  `quota-opened` is evented. Nothing pages for a `model:` transition.
- `review_retry_sweep` acts on **one** row per 5-minute cycle. It starts it
  only after a fresh `run_probe` is due (`review_probe_minutes`, default 60) and
  answers `reset`, all under `review-retry.lock`. So the best case is one retry
  an hour, and it ignores a gate that the meter has already reopened.
- `_dispatch_session_retry` runs `dispatch-review.py <repo> <pr> --post` and
  discards the exit code.
- Plan 0168 makes the held queue non-empty. On its own it gives about one
  retry an hour.

### D1. `review_drain_sweep`, run from `main()` every cycle

For each `model:<bucket>` gate that is **open**, take its newest `quota_transition`
with `to_state = 'open'`. It starts a drain only while neither the `session` nor
the `weekly` gate is closed (`fquota.gate`; a scope with no row has never
closed). The bucket's meter cannot see an account-wide limit, so a `model:`
reopen while `session` is closed is not a reset (ADR-0028 §2). The candidates are the held rows with outcome
**`quota` only**: `held_review_queue(…, outcomes=("quota",))`, with plan
0168's rule and `_review_path_open` applied. They must be for a model in that
bucket (`fquota.model_scope`) and must have stopped before the transition's
`at`. A `no-verdict` or `budget` row was not stopped by the gate. It stays on
its existing path, with its own limit (`_row_limit`).

A row whose own retry was started by an earlier drain (its head is in that
drain's recorded results as dispatched) and which stopped at the limit again is
**not** a candidate: only an answered probe on the existing sweep resets it
(ADR-0028 §2). That bounds what a limit the meter cannot see costs: one attempt
per stop.

Candidates are grouped by (repo, PR, head). With both ordinals stopped at one
head there is one candidate, and its retry reruns the whole round, which
settles both rows (ADR-0028 §3).

- **Candidates, and no `paged` entry in `mopsus.state.json`'s
  `review_drains[<id>]`:** start one **detached** drain child under its **own**
  lock, `review-drain.lock`, using `_try_start_locked`'s pattern with that lock
  file. Write `review_drains[<id>] = started` first. If the lock is held, do
  nothing; the next cycle tries again.
- **An entry at `started`, the drain lock free, and no candidates left:** the
  child died after its last dispatch, or before it could page. Send D6's page
  directly from the recorded results, without starting a child. "No candidates
  left" must come from a complete read: if `held_review_queue` or any forge read
  failed this cycle, do nothing and try again next cycle. Revisit every
  `started` entry each cycle, **whatever the gate's state now**, so an entry
  whose gate closed before the next cycle is still paged.

The drain does **not** hold `review-retry.lock`, so `quota_probe_sweep`'s probes
of `session` and `weekly` gates, `no-verdict` retries, and retries for other
buckets carry on while it runs. ADR-0016 §4's one slot is not taken by the
drain, and still admits one retry of another kind (ADR-0028 §3). The only
exclusion: while a drain entry is at `started`, neither `review_retry_sweep` nor
`mopsus review-probe` (`cmd_review_probe`) acts on `quota` rows of that bucket.

**The existing sweep uses the same skips.** `review_retry_sweep` and
`cmd_review_probe` apply D2's `in base`, `red`, `held` and `unreadable` checks,
through the same function, before they retry a row. Without that, the sweep
would retry the drain's skipped rows as soon as the drain pages, spend
`review_retry_limit` on them and page per PR. A plan-kind row whose
`resume_request` is still unconsumed is also not retried again by either path.

### D2. Classify every candidate, with a reason

The drain reads each candidate once and gives it exactly one outcome. The
rows are tried **in table order, and the first match wins**:

| outcome | when |
|---|---|
| `skip: closed` / `merged` / `draft` / `head moved` / `reviewed` | the existing `held_review_queue` checks. Report the reason instead of dropping the row silently |
| `skip: in base` | the PR's `merge_base` equals its head SHA, so the head is already contained in the base branch |
| `skip: in flight` | a `resume_request` for this plan is still unconsumed, or a `review-requeued` for this repo, PR and head is newer than `DRAIN_INFLIGHT_MINUTES` (60: longer than the dispatcher's 2700 s timeout), and no `review_attempt` or own-reviewer review has landed since. This covers a dispatcher orphaned by a killed drain child, which is still reviewing. The existing sweep's `_no_verdict_retry_in_flight` is the pattern |
| `skip: red` | a context other than `eunomia/deps` is `failure` or `error`, or `eunomia/deps` is a `failure` that `pr_hold` does not call held, read as the **latest status per context** (the combined endpoint's de-duplicated `statuses`), never raw `list_statuses`. A lane re-run green is not red |
| `skip: held` | `bin/fleet-deps`'s `pr_hold(forge, repo, head)` (plan 0170) returns held. That is an implementation PR whose latest `eunomia/deps` from `agent_merger` is a `failure` naming an unmet dependency. A plan PR is never held: its edges gate dispatch, not review (plan 0159). The page names the status's description. `pr_hold`'s `unreadable` is this table's `unreadable` |
| `skip: spent` | the row's limit is already reached, from `_row_limit` and `_review_requeue_count` with its `reason` |
| `skip: unreadable` | any of the reads above failed. Never dispatched on a guess |
| `dispatch` | everything else |

A skip writes no `review-requeued` and does not count against
`review_retry_limit` (ADR-0028 §4).

### D3. Order

Among the `dispatch` rows: first the PRs whose changed files are all under
`plans/` (from `list_pull_files`). Then today's order: a `Plan: ` marker
first, then oldest `started_at`.

### D4. Bounded concurrency: `review_drain_concurrency`

A new `bin/fleet-config` key with `_validate_` and `KEYS` entries like
`review_retry_limit`. It is an integer from 1 to 4, default 2, with env
fallback `FLEET_REVIEW_DRAIN_CONCURRENCY`. The drain child runs at most that
many retries at once, each through the existing `_attempt_retry` path, so
`review-requeued` is recorded first:

- a `session` row runs `_dispatch_session_retry`, which now **returns the
  dispatcher's exit code**. `_attempt_retry` returns it too, and returns a
  distinct value (not an exit code) for each of its paths that never reached the
  dispatcher, so the page can say "not dispatched: <why>" rather than an exit
  code;
- a `plan` row writes a `resume_request` (the watcher dispatches it under the
  cap), which takes no slot.

Every payload is built by `_retry_payload(row, *_row_limit(row, limit))`, so
the limit and the reason are the existing sweep's. A drain is always billed
to the subscription: `bill` is `None` for every drain retry.

### D5. Stopping cleanly

Before **each** new retry starts, check three things. If any of them holds,
start nothing more, and mark each remaining row `not started` with that
cause's own label:

- `gate closed`: the bucket's gate, or the `session` or `weekly` gate
  (`fquota.gate`), is closed. The label names which;
- `retry hit the limit`: a retry so far exited 75;
- `new quota stop`: a new `quota` `review_attempt` row for that bucket was
  inserted after the drain started.

Exit 75 on a `--post` run is evidence-backed: `~/agent/dispatch-review.py`
(operator/talos, at 77494b4) documents its round's exit code as "0, 75 if any
ordinal stopped on a usage limit, else 1".

Retries already running finish. Closing the gate stays `review_stop_sweep`'s
job on the next cycle: the drain writes no gate transition.

### D6. One page, keyed to the transition

When the drain ends, send one `orch.notify`. Set `review_drains[<id>] = paged`
only when the notify succeeded. A failed notify leaves the entry at `started`,
so D1's direct page retries it next cycle.

- The title: `mopsus: <n> reviews retried after <scope> reopened`.
- The body lists:
  - each dispatched PR, as `repo#pr` with its result: exit 0, 75, or other;
  - the skips, grouped by reason, each with its PRs;
  - the rows not started.

A drain child that dies leaves the entry at `started`. Each result is written
to that entry as it happens, so a re-run or D1's direct page has the full
list. The next cycle runs the drain again over whatever is still a candidate,
and the `in flight` skip keeps it from reviewing a head twice. The page is
sent once per transition id.

### D7. `mopsus review-drain --dry-run`

Prints D2's classification and D3's order for the newest open transition. It
dispatches nothing, writes no state and pages nobody, and returns within the
forge reads' time.

### D8. Docs

`docs/mopsus.md` gets the drain, its table and its page. `docs/quota-gate.md`
says that a reopened `model:` gate starts a drain (ADR-0028 §2–§3).

### D9. `tests/test_mopsus_review_drain.py`

With a temporary `fleet.db`, a stubbed forge, and a stubbed dispatcher that
records its calls and returns a chosen exit code:

- an open transition with `session` closed → no drain, no dispatch; `weekly`
  closed → the same; neither row present → drains;
- a drained retry that stopped at the limit again, then a newer meter reopen →
  that row is not a candidate; the existing sweep still retries it after an
  answered probe;
- both ordinals with `quota` rows at one head → one dispatch, and both rows are
  settled afterwards;
- after the drain pages, `review_retry_sweep` and `cmd_review_probe` skip a row
  the drain skipped as `red`, `held` or `in base`, and write no
  `review-requeued`;
- a notify that fails → the entry stays `started`, and the next cycle pages once;
- a `started` entry whose gate closed before the next cycle → paged once;
- a forge read failure on a cycle with a `started` entry → no page that cycle;
- an open transition and 5 held rows, concurrency 2: never more than 2
  dispatcher calls in flight; all 5 dispatched; plan-doc PRs first; one page;
  a second cycle sends no second page;
- each D2 skip case, with its reason, and none writes `review-requeued`;
- `pr_hold` stubbed to held → `held` with its reason. A red context other
  than `eunomia/deps` → `red`, even when also held. A context that failed and
  was re-run green → not red. A plan PR → never `held`;
- a `no-verdict` row and a `budget` row in the bucket → not drain candidates,
  and `review_retry_sweep` still pages a spent `no-verdict` row during a drain;
- while a drain runs, `quota_probe_sweep` still starts a `session` gate probe;
- a `review-requeued` 10 minutes old with no attempt since → `in flight`, not
  dispatched;
- the gate closes after the first retry → the rest are `not started`; one exit
  75 → the same;
- a row that stopped **after** the transition is not drained;
- a forge read error → `unreadable`, and the PR is not dispatched;
- a drain child killed mid-run → the next cycle finishes and pages once;
- a drain child killed after its last dispatch, with every row since settled →
  the next cycle pages once from the recorded results, and starts no child;
- each D5 cause → its own `not started` label, and a closed `session` gate
  mid-drain → `gate closed (session)`;
- `review_drain_concurrency`: 0, 5 and `true` are refused; the default is 2;
- `review-drain --dry-run`: no dispatch, no state write, no page.

## 3. Boundaries

- **Never bill a drain to credits.** *Why it matters:* a credits review reserves the rest
  of the month's cap, and the owner's rule is one credits review at a time,
  fleet-wide. A drain runs only because the subscription has reopened. Plan
  0146's single-row credits path is unchanged.
- **Drain only `quota` stops.** *Why it matters:* the gate reopening is evidence
  only about what the gate stopped. A `no-verdict` stop has ADR-0021's limit of
  one, and draining it under `review_retry_limit` would retry it twice.
- **Never block the probes.** *Why it matters:* while `review-retry.lock` is held, no
  probe of a closed `session` or `weekly` gate can run, and those gates hold
  all implementer dispatch. A drain lasts hours, so it takes its own lock.
- **Never dispatch on an unreadable read.** *Why it matters:* a red, held or superseded PR
  reviewed by mistake spends Fable for nothing, and a skip is free: the next
  reopening, or the owner, retries it.
- **Never drain while `session` or `weekly` is closed.** *Why it matters:* the
  `model:` gate's meter reads one bucket. A review stopped by the 5-hour session
  limit closes only `model:fable`, and the next fresh snapshot reopens it while
  the session limit still binds. Draining then would spend every held stop's
  `review_retry_limit` within a few cycles and page for each (rev2bot's HIGH on
  eunomia#1144).
- **One retry per head.** *Why it matters:* a retry reruns the whole round, so
  two retries of one head review it twice at once and spend two attempts.
- **Don't re-probe when the gate has reopened.** *Why it matters:* ADR-0028 §2 makes the
  transition the reset, and a probe per row is what made the existing sweep take
  an hour per review.
- **Don't open or close a gate from the drain.** *Why it matters:* plan 0094 gives gate
  writes to `fleet-quota` and `review_stop_sweep`. A second writer would race
  them and produce transitions with no evidence.
- **Don't treat a prose `HOLD` in a title as held.** *Why it matters:* plan 0152 was
  abandoned because prose cannot be checked without false READYs. Only
  `eunomia/deps` and a declared `depends_on` count.
- **Keep the existing one-row sweep for stops after the reopening.** *Why it matters:*
  ADR-0016 §3's probe still decides while a gate is closed. The drain is only
  for the backlog that a reopening releases.
- **Never skip a plan PR as held.** *Why it matters:* a plan PR is merged once approved,
  and its edges hold only dispatch (plan 0159). The first version of this plan
  skipped plan PRs with unmet edges, which are the PRs D3 drains first. Both
  reviewers of eunomia#1140 flagged it.
- **Cross-repo call evidence:** `_dispatch_session_retry` calls
  `~/agent/dispatch-review.py` in `operator/talos` and reads its exit code (75 =
  usage limit). Its call-site comment must name that repo, the script and the
  talos commit that defines exit 75 (77494b4 or later). Do not lease or create a `contracts/`
  file. eunomia is not a contract repository.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_mopsus_review_drain.py tests/test_fleet_config.py tests/test_mopsus_review_retry.py tests/test_mopsus_quota_settle.py`
   passes with `pytest-randomly`.
2. A full `pytest` run shows no new failures.
3. `python3 bin/mopsus review-drain --dry-run`, run against the live
   `~/dev/.fleet/fleet.db`, prints a classification and dispatches nothing. Paste
   it in the PR body.

## 5. Handoff

- Paste the D7 dry-run output in the PR body.
- Say which `tests/test_mopsus_review_retry.py` cases changed and why, if any.
  The file is in this plan's lease and in 0168's. 0169 depends on 0168, so the
  two lanes run one after the other.
- The `SPEC.md` Principle 4 wording follows in ADR-0028's `docs` pull request.
  It is not this plan's.

## 6. Resources

- `bin/mopsus`: `review_retry_sweep`, `held_review_queue`, `_try_start_locked`,
  `_cmd_review_lock_run`, `_attempt_retry`, `_dispatch_session_retry`,
  `_review_requeue_count`, state file helpers.
- `bin/fleet-quota`: `gate`, `model_scope`, `open_gate`, the `quota_transition`
  table.
- `bin/fleet-deps` `pr_hold` (plan 0170), loaded with SourceFileLoader as `fleet-deps` loads `fleet-watch`; `bin/fleet-config`
  (`review_retry_limit`'s entry as the pattern); `bin/fleetforge.py`
  (`list_pull_files`, `list_statuses`, `get_commit_status` — the combined,
  de-duplicated-per-context endpoint D2's `red`/`held` reading needs; it
  already exists at `bin/fleetforge.py:715`, verified during round 2 review
  (revbot/rev2bot MEDIUM, "a fleetforge method nothing attests")).
- ADR-0016, ADR-0028; plans 0090, 0094, 0146, 0168, 0170.
