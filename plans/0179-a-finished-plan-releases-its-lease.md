---
id: 0179-a-finished-plan-releases-its-lease
status: ready
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "SPEC.md: Principle 4 names the sixth exception ADR-0029 decides (its heading's count goes from five to six), with a Revisions entry, and the `fleet-release` line in the CLI table gains `--expect-orphaned` and `--reason`, all in this change. `lease-released` may carry an optional `reason` in its detail. No event type, lease shape, table or config key changes."
paths:
  - "bin/orchestrator"
  - "bin/fleet-watch"
  - "bin/fleet-release"
  - "tests/test_orchestrator_lease_settle.py"
  - "tests/test_lease_release_finished.py"
  - "tests/test_fleet_watch_forge_reads.py"
  - "tests/test_plan_overlap_hold.py"
  - "SPEC.md"
  - "docs/plan-dispatch.md"
  - "docs/plan-dependencies.md"
  - "docs/declared-behaviour.md"
  - "docs/dispatch-dataflow.md"
  - "plans/0179-a-finished-plan-releases-its-lease.md"
depends_on:
  - "path:docs/adr/0029-a-finished-dispatch-releases-its-lease.md"
---

# A finished plan's dispatch lease is released, and a dead run holds no overlapping plan

## 1. Goal

A dispatch lease whose plan reads `done` or `abandoned` on `main` is
released: by its own orchestrator on any exit, and
by `fleet-watch` under ADR-0029 when the orchestrator is dead. A dead run of
any plan stops holding an overlapping plan out of dispatch, and the owner no
longer releases leases by hand.

## 2. Deliverables

### What is true on `main` today (measured on opshost, 2026-11-02)

- `bin/orchestrator` releases its lease in one place: `steward()` (~line 5575),
  when the pull request it watches is merged or closed. `release_lease()` is at
  ~line 5038.
- Every other exit holds the lease: `_stop()` (~line 5987) on every failure,
  including a review stopped on a usage limit, `unverified` or no marked pull
  request, an implementer session that failed or timed out, and a
  `plan-question` that could not be posted. `handle_plan_question()` (~line
  2140) holds it after a posted question. An exception that escapes `main()`
  (~line 6044) holds it too, with no `plan-failed` and no page.
- `fleet-watch` `orphan_sweep()` (~line 4731) skips an orphaned lease whose
  plan reads `done` or `abandoned` (plan 0093 D2) and warns about it every
  cycle. The summary line (~line 5255) said "51 orphaned lease(s) of finished
  plans skipped — release with fleet-release" until the owner released all 51
  by hand on 2026-11-02. All 51 were leases of finished plans.
- `_plan_overlap_block()` (~line 3994) counts any lease as "a running dispatch",
  live or dead, finished plan or not:
  - speakhush 0035 failed on 2026-10-19 and is `done` on main, and its lease
    held speakhush 0072 and 0073 for two weeks;
  - evalrig 0007 (failed 10-29, `done`) held evalrig 0012;
  - intakebot 0009 (still `ready`) held intakebot 0013 and 0023 with nothing running.
- `lane_sweep()` (~line 3273) pages a dead test lane once and never releases
  its lease.
- `bin/fleet-release --force` releases whoever holds the lease, with no
  orphanhood check under the lock, and records only `forced` and `holder_was`.

### What reuses a held lease, and so must keep it

A held lease is the handle for every successor path. A release where one of
them still applies would strand that path, or re-dispatch the plan on every
cycle:

| exit | lease | what acts on it next |
|---|---|---|
| the lease would not activate | never touched (not this process's) | owner |
| a failure, plan still `ready`, any pull-request state | held | ADR-0012's requeue (mopsus, `fleet-requeue`), the owner's `respawn`, a resume request (ADR-0016), the sweep's "post `redispatch`" page, or the owner changing the plan's status. Released, a plan with no marked pull request re-dispatches every cycle (`docs/plan-dispatch.md` §"Why a failing wrapper keeps its lease") |
| a posted `plan-question`, unanswered, plan still `ready` | held | an `Answer:` (ADR-0027), which `orphan_sweep` resumes through `_sweep_answered` on this lease |
| the plan reads `done` or `abandoned` | **released** (new), `plan-done` or `plan-abandoned` | nothing can act on it. Every successor path refuses a plan that is not `ready` (`_successor_gates`, the `status != "ready"` refusal at about line 4637). If a question, an `Answer:` or a resume request is pending on the lease, the release pages the owner once, and reopening the plan is how to act on it (ADR-0029 §1a) |
| the steward sees the pull request merged or closed | released (today, unchanged) | nothing |

`redispatch--<lease>--001` is not a lease. It is `_hint_key()`'s one-shot page
marker for the "post `redispatch`" hint, and `_sweep_markers()` deletes it once
its lease is released. A redispatch successor holds an ordinary `plan:<id>`
lease on `feat/<slug>-r<N>`.

### D1. The orchestrator settles its lease on every exit

- Add one function, `settle_lease()`, and call it on every exit after the lease
  activated. It runs in `main()`'s inner `finally`, beside `hb.stop()`, so no
  return path and no exception can skip it.
- It does nothing when the lease record already reads `released`. That is the
  steward's case, and reading the record keeps a flag from going stale.
- Otherwise it reads the plan file on `main` (forge `get_contents`, ref
  `main`), and releases exactly when that file reads `done` or `abandoned`.
- If this exit posted a `plan-question`, or an unconsumed `Answer:` or resume
  request names the lease, the release also pages the owner once, with the
  D2 text.
- It never reads pull requests to decide.
- On release it calls `release_lease(lease_id, reason=...)` with `plan-done` or
  `plan-abandoned`, and logs `lease-settled released=1 reason=...`.
- Otherwise it holds and logs `lease-settled released=0 held=...` with what it
  read:
  - `ready`: the plan is not finished;
  - `unread`: the plan file could not be read.
- The value comes from the reads, never from which return path ran, so a new
  exit added later is settled the same way.
- `release_lease()` gains `reason=None`, passed through as `--reason`. The
  steward's existing call stays exactly as it is.
- An exception that escapes the work inside `main()` goes through `_stop()`
  first, so it emits `plan-failed` and pages like any other failure, and then
  through `settle_lease()`.
- When the release fails, `settle_lease()` pages once ("Orchestrator finished
  but could not release its lease", as the steward does) and returns the exit
  code the run already had.

### D2. The sweeps release a finished plan's lease

- `orphan_sweep()`, for an orphaned implementation lease whose plan reads `done`
  or `abandoned` on `main`:
  - releases it with reason `plan-done` or `plan-abandoned`, in place of plan
    0093's warning;
  - it makes no pull-request read for that lease.
- If an unanswered `plan-question` (`q-<lease>-<n>` in `_question_state()`),
  an unconsumed `Answer:` or an unconsumed resume request names the lease, it
  still releases, and also pages the owner once, keyed on the lease:
  "<repo> <plan>: an answer or question is pending on a finished plan; it cannot resume — set the plan back to ready to act on it".
  - Nothing is resumed and nothing is consumed. The sweep keeps its current
    order, with the finished-plan check before the answer check.
- Why not hold instead: no path can act on that lease (ADR-0029 §1a).
  - `_successor_gates` refuses any plan that is not `ready`, and it is shared
    by `respawn`, `redispatch`, a resume request and an answer.
  - `_pending_resume_request` never expires.
  - So a hold would last forever and block the overlap check while it did.
- Every other orphaned lease, including every lease of a `ready` plan whatever
  its pull requests say, is swept exactly as today: the respawn and redispatch
  pages, `_sweep_redispatch()` and its successor, and no release.
- `lane_sweep()` takes the cycle's token. It releases an orphaned lane lease
  only when:
  - its plan reads `done` or `abandoned` on `main`; and
  - that lease's `lane-ended` with outcome `dead` is recorded
    (`_first_time("lane-dead-<lease>")` has fired).
- Update the comments that say these leases are never released:
  `lane_sweep()`'s docstring and the plan 0093 D2 comment in `orphan_sweep()`.
- Every release goes through one helper:
  - it runs `bin/fleet-release <id> --force --expect-orphaned <holder it read>
    --reason <fact>` with `_child_env()`;
  - on failure it warns and pages once per lease ("Lease would not release");
  - on success it clears the lease's `.watch-notified` and hint markers.
- `--dry-run` releases nothing. It prints `DRY-RUN would release <lease>
  (<reason>)`.
- After the sweep releases anything, `cycle()` reads `all_dispatch_leases()`
  again before its scan.
- The summary line replaces "N orphaned lease(s) of finished plans skipped —
  release with fleet-release" with ", N finished-plan lease(s) released".
  - When any of those releases also paged for a pending question or answer,
    it adds ", K with an answer pending".
  - When a release failed, it adds ", M would not release".

### D3. The overlap hold counts only a live lease

- In `_plan_overlap_block()`, a lease that derives orphaned (`SPEC.md` §Lease
  record, `lib.is_orphaned`) never makes its plan in flight, whatever that
  plan's status. The detail never calls it "a running dispatch".
- A plan whose status on `main` is `done` or `abandoned` is never in flight
  because of a lease, live or not.
- A live lease of an unfinished plan still counts. An open `Plan: <id>` pull
  request still counts for any plan, a re-land included, exactly as plan 0171
  D1 says.
- D3 only reads, and releases nothing. An orphaned lease of a `ready` plan
  stays held, so `respawn`, a resume request, an answer and ADR-0012's requeue
  keep their handle.
- `plan_in_flight()` keeps its meaning for the dispatch scan: a plan with an
  orphaned implementation lease is still not re-dispatched. D3 changes only
  the overlap question, through its own check.

### D4. `fleet-release --expect-orphaned` and `--reason`

- `fleet-release LEASE_ID [--force] [--expect-orphaned HOLDER] [--reason TOKEN]`.
- `--expect-orphaned HOLDER` works under the lease's lock (ADR-0029 §3):
  - it re-reads the record and re-derives orphanhood, the same re-derivation
    `fleet-claim --takeover` makes;
  - it refuses with exit 1, writing nothing, unless the lease is still
    orphaned and its holder is still `HOLDER`.
  - Without the flag, behaviour is as today.
- `TOKEN` must be exactly `plan-done` or `plan-abandoned`, an explicit
  allowlist in `bin/fleet-release`. Otherwise it exits 2 and writes nothing. A
  new reason is added to the list deliberately, in a reviewed change. A
  pattern would admit a token-shaped secret into `events.jsonl` (Principle 6).
- `lease-released`'s detail carries `reason` whenever it is given, beside
  `forced` and `holder_was` on a forced release. With neither `--force` nor
  `--reason`, the detail stays absent, as today.

### D5. Docs

- `SPEC.md`:
  - Principle 4 names the sixth exception, and its heading reads "six narrow,
    named exceptions";
  - a Revisions entry dated 2026-11-02 cites ADR-0029;
  - the `fleet-release` line in the CLI table gains `[--force]
    [--expect-orphaned HOLDER] [--reason TOKEN]`.
- `docs/plan-dispatch.md`:
  - the plan 0093 paragraph under "Leases, death, and respawn" now says a
    finished plan's lease is released, with its reason. When an answer is
    pending, the release pages the owner, and reopening the plan is how to act
    on it.
  - "What the orchestrator owes this watcher" item 2 is restated, not just
    annotated. It now says that, outside the steward's end, the lease is
    released only when the plan reads `done` or `abandoned`. Its reason, no automatic hot retry, stays.
  - The "What it refuses" row "any failure exit" says the same.
  - "Why a failing wrapper keeps its lease" gains the one exit where it does
    not.
- `docs/plan-dependencies.md` "Overlapping plans wait":
  - "in flight" means a live lease or an open marked pull request;
  - an orphaned lease, and any lease of a finished plan, is not in flight;
  - and why a later `respawn` may then meet newer work.
- `docs/declared-behaviour.md`: the `bin/fleet-release`, `bin/fleet-watch` and
  `bin/orchestrator` sections, for D1–D4.
- `docs/dispatch-dataflow.md` rows ⑭ and ⑮: the orchestrator settles on every
  exit, and the sweep releases a finished plan's lease.

## 3. Boundaries

- **Never release a lease of a plan that is not `done` or `abandoned`, on any
  evidence from pull requests or branches.** *Why:* ADR-0029 §2.
  - Which pull request belongs to which run cannot be recovered from a branch
    name or a pull request. `_redispatch_branch()` reuses a deleted
    `feat/<slug>-r<N>`, and an earlier run's merged or closed pull request looks
    like the current run's.
  - Two review rounds on #1262 found releases that would have abandoned a
    redispatched run, spent the owner's `redispatch`, and dropped its page.
  - For a `ready` plan, the existing pages and the owner's `redispatch`,
    `respawn` or status change are the path.
- **Do not release on any failure exit of a `ready` plan.** *Why:* the watcher
  skips a plan only while a dispatch lease is live.
  - A failure with no marked pull request, released, re-dispatches every
    cycle. Three cycles once produced three leases, three spawns and three
    pages (`docs/plan-dispatch.md`).
  - A failure with an open pull request, released, strands `respawn` and the
    resume request, which find the plan only through the dead lease.
  - `tests/test_orchestrator.py` pins the first case
    (`test_it_never_releases_a_lease_without_a_marked_pr`), and those tests
    must still pass unchanged.
- **Do not hold a finished plan's lease for a pending question, answer or
  resume request, and do not widen `_successor_gates` to resume a finished
  plan. Page instead.** *Why:* ADR-0029 §1a.
  - `_successor_gates` refuses any plan that is not `ready`, so nothing can
    resume a finished plan, and a resume request never expires.
  - Round 2 of this plan held the lease, and round 3 of its review showed the
    hold could never clear.
  - ADR-0027 §6's "no question is dropped" is met by the one-time page. A
    correction to a finished plan is acted on by reopening the plan, which is
    a reviewed change to its status. Letting a successor run against a plan a
    human set `done` or `abandoned` is the case `_successor_gates`' own comment
    forbids.
- **Do not release a live lease.** *Why:* ADR-0029 forbids it. A live holder
  releases its own lease. Releasing it from outside is a takeover, and the
  pre-push hook would refuse that process's next push.
  - `orphan_sweep` and `lane_sweep` already `continue` on a lease that is not
    orphaned. Keep that check.
  - `--expect-orphaned` closes the gap between the watcher's read and the
    release, which includes forge reads.
- **Never treat an unreadable read as a fact.** *Why:* ADR-0029 §2.
  - `_plans_for()` returning `None`, a status that cannot be read, or a
    `plan_files()` miss for the plan all mean the lease stays this cycle.
  - That is the same fail-closed rule the dedupe scan follows.
- **Do not touch `service`, `sim`, `budget` or `paths` leases, or a delisted
  repo's leases.** *Why:* ADR-0029 covers dispatch leases only. The sweep never
  reads a repo outside `repos()` (r2 H1).
- **Do not spawn, or consume a `respawn`, `redispatch`, resume request or
  answer, as part of a release.** *Why:* ADR-0029 §4, and ADR-0012 §4 before
  it. Never delete a lease file: `_plan_leases()` reads released leases to bound
  `redispatch`.
- **Do not change `bin/mopsus` or `bin/fleet-requeue`.** *Why:* ADR-0012's
  requeue acts on a `ready` plan, and this plan releases only finished ones,
  so the two never apply to one lease.
- **Do not change the steward's release call or `release_lease`'s positional
  shape.** *Why:* the steward's own release is not a Principle 4 exception and
  needs no reason. It watched its pull request itself, so it infers no run
  identity.
  - Ten test stubs (`lambda lid: (True, "")` in
    `tests/test_orchestrator_freeze.py` and others) pin the one-argument call.
  - Changing them is outside this lease.
- **Do not let `--reason` carry free text.** *Why:* `events.jsonl` is rendered
  by atlas and must never hold secret material (Principle 6). A closed token
  shape is what keeps it out, not care at each call site.
- **In the overlap hold, an orphaned lease never holds another plan. But do
  not release it, and do not change `plan_in_flight()` for the dispatch scan.**
  *Why:* the owner ruled on 2026-11-02 that a dead run must not hold other
  work.
  - intakebot 0009's dead lease held intakebot 0013 and 0023 out of dispatch with
    nothing running.
  - The guard against two branches changing the same files is the overlapping
    plan's own pull request and its review, not a lease nobody is using.
  - The cost is real. If the dead run is later `respawn`ed or resumed, its
    branch predates the newer work on the shared paths and may conflict with
    it. That run then rebases or fails, as any stale branch does, and the
    failure is paged like any other.
  - The lease stays held because releasing it would strand the successor paths
    and re-dispatch the plan in a loop.
  - The dispatch scan still reads the orphaned lease as in flight, so the plan
    itself is not dispatched a second time.
- **Do not cache plan status across cycles.** *Why:* plan 0093 §3. A plan
  flipped to `abandoned` between cycles has to be seen by the next one.
  `_plans_for()` is already memoised per cycle, and that is enough.

## 4. Definition of done

1. `tests/test_orchestrator_lease_settle.py`, with the forge and `release_lease`
   stubbed:
   - a failure, plan `ready`, no marked pull request: no release, `held=ready`;
   - a failure, plan `ready`, its own pull request closed: no release,
     `held=ready`;
   - a review stopped on quota with its pull request open: no release,
     `held=ready`;
   - a failure after the plan was set to `abandoned` on `main`: released with
     `plan-abandoned`;
   - a posted `plan-question` on a plan already `done`: released with
     `plan-done`, and one page with the pending-answer text;
   - an unreadable plan file: no release, `held=unread`;
   - the steward's release: `settle_lease()` sees `released` and makes no
     second call;
   - an exception raised inside the work: `plan-failed` emitted, one page,
     then the settle decision;
   - activation failure: `settle_lease()` never runs.
2. `tests/test_lease_release_finished.py`:
   - finished plans:
     - orphaned implementation leases whose plans are `done` and `abandoned`
       are released with those reasons, with no pull-request read and no page;
     - a `done` plan whose lease is named by an unconsumed corrective
       `Answer:` (intakebot answered, then the owner): **released** with
       `plan-done`, and **one** page saying the answer is pending on a
       finished plan and the plan must be reopened. Nothing resumes, the
       answer row is not consumed, and a second cycle sends no second page;
     - a `done` plan with an unanswered `plan-question` naming the lease, and
       one with an unconsumed resume request: released, with the same single
       page;
   - `ready` plans:
     - a `ready` plan whose only marked pull request is merged, on a branch a
       later redispatched run reuses: not released, and swept as today;
     - a `ready` plan whose marked pull request is closed with no fresh
       `redispatch`: not released, and the hint page fires as today;
   - other cases:
     - unreadable status: no release;
     - a live lease of a `done` plan: not released;
     - an orphaned lane lease of a `done` plan: released only after its
       `lane-ended dead`; one of a `ready` plan is never released;
     - a delisted repo's lease: never read, never released;
     - `--dry-run`: nothing released, and the line is printed;
     - a failed release: one page and the "would not release" count;
   - `fleet-release`:
     - `--reason` is recorded with and without `--force`;
     - a bad token, including a pattern-valid one such as `pr-closed` or a
       token-shaped string, exits 2 and leaves the lease and the event log
       unchanged;
     - `--expect-orphaned` refuses with no write when the lease's heartbeat is
       fresh again, or when another session took it over between the watcher's
       read and the release.
3. `tests/test_fleet_watch_forge_reads.py`: `test_finished_plans_are_skipped`
   now asserts a release with each reason. The no-forge-read property and the
   summary count are unchanged.
4. `tests/test_plan_overlap_hold.py`:
   - Q is `done`, its lease is live, P overlaps: P dispatches;
   - Q is `done` with an open re-land pull request: P is held;
   - Q is `ready` and its lease is orphaned: P dispatches, and Q's lease is
     still `active` afterwards;
   - Q is `ready` and its lease is live: P is held;
   - Q is `ready`, its lease is orphaned and its marked pull request is open:
     P is held.
5. `tests/test_orchestrator.py` passes unchanged.
6. `python3 -m pytest -q tests/` shows no new failures.

## 5. Handoff

- How many leases the first live day released, and how many were held for an
  answer. The owner released 51 by hand on 2026-11-02, so a figure near zero
  after that means the sweep is only catching new ones.
- Whether any lease logged `held=unread` repeatedly, because that is a plan
  read this plan treats as "could not tell".
- Which plans an orphaned lease had been holding, and were dispatched once D3
  shipped. intakebot 0013 and 0023 behind intakebot 0009 on 2026-11-02 are the known
  case. Also record whether any later `respawn` of a dead run then conflicted
  with the newer work on the shared paths.
- The lease of a `ready` plan whose run is dead stays held until a person or
  a successor path acts on it. Releasing that needs the failed-run record in
  ROADMAP row 24, not this plan.

## 6. Resources

- `bin/orchestrator`: `release_lease()` ~5038, `steward()` ~5529, `_stop()`
  ~5987, `handle_plan_question()` ~2140, `main()` ~6044.
- `bin/fleet-watch`:
  - `orphan_sweep()` ~4731, `_sweep_answered()`, `_pending_resume_request()`,
    `_question_state()`, `question_sweep()`;
  - `lane_sweep()` ~3273, `_plan_overlap_block()` ~3994, `plan_in_flight()`
    ~2188;
  - `cycle()` ~5229 and its summary note ~5255, `_sweep_markers()`,
    `_hint_key()`, `_redispatch_branch()` ~1539.
- `bin/fleet-release`, `bin/fleet-claim` (the `--takeover` re-derivation).
- ADR-0029, ADR-0012, ADR-0016, ADR-0027; plans 0086, 0090, 0091, 0093, 0104
  and 0171.
- Supersedes #1264, which carried the dropped pull-request fact.
