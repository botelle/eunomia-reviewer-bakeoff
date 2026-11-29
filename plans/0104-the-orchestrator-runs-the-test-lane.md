---
id: 0104-the-orchestrator-runs-the-test-lane
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "SPEC.md §Event record gains three event types (lane-dispatched, lane-skipped, lane-ended), so both EVENT_TYPES copies (bin/fleet-emit, bin/fleet-events) change with it. No ledger shape changes: a test lane's lease is an ordinary `branch` lease. docs/plan-dispatch.md §Leases, death, and respawn changes from one lease per dispatched plan to one implementation lease plus one lease per test lane."
paths:
  - "bin/fleet-watch"
  - "bin/orchestrator"
  - "bin/fleet-lane"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "docs/plan-dispatch.md"
  - "docs/test-lane.md"
  - "tests/test_lane_dispatch.py"
  - "tests/test_orchestrator_lane_status.py"
  - "tests/test_fleet_watch.py"
  - "tests/test_fleet_lane.py"
  - "plans/0104-the-orchestrator-runs-the-test-lane.md"
depends_on:
  - 0072-a-runner-has-a-provenance-class
  - 0073-the-implementer-reaches-only-what-it-was-told
  - 0075-the-git-base-names-the-key-that-exists
  - 0086-a-closed-marked-pr-can-be-sent-back
  - path:bin/fleet-meet
  - path:bin/fleet-triage
---

# Ignition starts the test lane beside the implementation lane

## 1. Goal

When `fleet-watch` dispatches a `ready` plan, it also starts one test lane per
resolved `tester` row. Each lane runs under its own lease, on its own branch, at
the same `main` commit. The lanes are isolated by how they are built: a lane's
reader store holds no ref to the implementation branch. The implementation PR
says on its face what happened to every lane, so a lane that died or was refused
never reads as a pass. The concurrency cap counts plans, not processes.

## 2. Deliverables

### Where things stand (measured 2026-09-28, eunomia `main` 4e256e2)

- `bin/fleet-lane` (plans 0066, 0070, 0080) runs **one** lane by hand, for one
  plan at one `--sha`. It opens a `WIP:` PR on `agent/tests/<plan>/<runner>`
  carrying `Tests-for: <plan>`. Nothing calls it. `docs/test-lane.md` §"What is
  not built here" names this plan's work: "The orchestrator does not call this
  program."
- `fleet-watch`'s `spawn()` assigns exactly one `branch` lease, on
  `feat/<slug>` with note `plan:<id>`. It starts one supervised job,
  `org.eunomia.fleet-orch.<lease-id>`, and emits `plan-dispatched`.
  `dispatch_leases()` keys leases on `(repo, plan)` from that note.
  `count_live()` counts those leases against `dispatch_cap`.
- `docs/plan-dispatch.md` §"What ignition will do — none of this is built yet"
  says a second, independent test lane is "its own plan and is not on `main`
  yet". This is that plan.
- `fleet-lane` builds its reader worktree with `fleetlib.add_worktree`. That
  attaches to the **shared** per-repo store, and `ensure_store()` runs
  `git fetch --prune origin` there. So once an implementation branch is pushed,
  `refs/remotes/origin/feat/<slug>` is in the same object store the lane's
  reader worktree hangs off. Parked note 0016 found this hole: "every linked
  worktree sees `refs/remotes/origin/*`". The vendor never gets that worktree,
  because it gets only prompt bytes. The wrapper does, though, and so does
  `bin/fleet-bundle`, which runs inside it.
- The owner set `fleet-models set default tester sub-opus` today, and it
  resolves. `sub-codex` is `unwired`. A dry run for plan 0093 at 4e256e2 built
  a 166,447-byte prompt with 19 bundle gaps.
- Plan 0015 (the ignition gate, `draft`) says in §2b that "a passing gate"
  dispatches parked note 0016. **This plan replaces that pointer, and 0015 is
  not a prerequisite.** 0015 decides *whether* a merged plan ignites. This plan
  decides *what* ignition starts. Today's ignition authority (a protected
  `main` plus a human's reviewed merge, `main_is_protected()`) is what this
  plan dispatches from. It works the same whether or not 0015's gate is ever
  built. Holding the test lane behind a draft that nobody has decided on would
  hold it indefinitely. Parked note 0016 is superseded by this plan together
  with plans 0100–0103.

### D1. The watcher dispatches the lanes as part of the plan's dispatch

In `bin/fleet-watch`, a plan passes every existing check (status, dependencies,
dedupe, cap). Then:

1. **Resolve the dispatch commit once.** Read the sha of `main`'s tip from the
   forge. That one sha goes to every lane of this plan. It is the reason 0102
   can compare lanes by prompt hash, because byte-identical input starts with
   an identical commit. If the plan file at that sha is no longer `ready`, skip
   the plan this cycle. `main` moved under the read.
2. **Spawn the implementation lane first, unchanged.** `spawn()` keeps its
   lease, branch, label and `plan-dispatched` event exactly as they are. If it
   fails, no lane is started. A test lane with no implementation to meet is
   spend with no purpose.
3. **Decide the lanes**, each an allowlist check:
   - `zone` must be exactly `public` (ADR-0006 §7).
   - The repo must have at least one resolved, enabled `tester` row
     (ADR-0013 §2; resolved the way `fleet-lane`'s `resolve_testers` does,
     by importing it, never by a second copy).
   - `bin/fleet-lane` must be executable.

   If any check fails, emit one `lane-skipped` with the reason and spawn
   nothing. **A skipped lane never stops the implementation lane.** The
   implementation PR shows the skip (D3).
4. **One lease and one job per tester row.** Assign a `branch` lease on
   `agent/tests/<plan>/<runner>` with note `lane:<plan-id>/<runner>`, holder
   `lane-<slug>-<runner>-<hex8>`, and the same `--ttl` the implementation lease
   gets. Start a supervised job `org.eunomia.fleet-lane.<lease-id>` through
   `fleetjob.start()` running `fleet-lane <repo> <plan> --sha <dispatch sha>
   --runner <runner> --lease <lease-id>`. Emit `lane-dispatched`. If the assign
   or the spawn fails, release that lane's lease, emit `lane-skipped` with
   reason `spawn-failed`, and page once.
   - A runner that `fleet-lane` will refuse, such as `unwired` or over 0100's
     daily cap, is still dispatched. Its refusal then lands as a
     `lane-ended`. The watcher does not pre-judge `fleet-lane`'s gates, because
     a second copy of them drifts.
5. **`--dry-run`** prints the lanes it would start and writes nothing: no
   lease, no job, no event.

`reap_jobs()` also reaps `org.eunomia.fleet-lane.*` labels. It uses the same
ownership check (`EUNOMIA_FLEET_DIR`) and the same "the lease is the authority
on over" rule.

### D2. The cap counts plans

- `dispatch_leases()` returns both kinds, still keyed so that neither hides the
  other. `count_live()` counts **distinct `(repo, plan)`** that hold at least
  one lease which is not orphaned and is spending.
- A lane lease counts as spending for as long as it is live. `fleet-lane` has
  no waiting-on-human phase, so a lane is spending until it releases.
- An implementation steward that is waiting on a human does not count by
  itself (plan 0067). The plan still counts while any of its lanes is live.
- The `(repo, plan) in inflight` skip covers lane leases too. A plan with a
  live lane lease and no live implementation lease is never re-dispatched as a
  pair. It would start a second set of lanes for the same plan.

### D3. The implementation PR says what happened to every lane

In `bin/orchestrator`, after `verify_marked_pr` succeeds, before each review
round, and on each steward cycle, the orchestrator renders one `Test-lane:` line
per lane. Each line is derived **only from durable state**, in this order:

| source | state shown |
|---|---|
| a implbot PR with head `agent/tests/<plan>/<runner>` and body `Tests-for: <plan>` (forge, authoritative) | `opened #N` |
| 0100's lane-run record for `(repo, plan, runner, dispatch sha)` | that record's outcome, in 0100's own words (refused, quota, failed …) |
| a live lane lease for this plan and runner | `running` |
| an orphaned lane lease (`lib.is_orphaned`) with no end record | `dead — no result` |
| a `lane-skipped` event for this plan | `skipped — <reason>` |
| none of the above | `missing — no lane record` |

The lines go in the PR body, appended with `stamp_marker`'s discipline: append,
never replace, and verify by reading back. They sit under a
`<!-- eunomia:test-lanes -->` anchor and are rewritten **on a change only**.
Each change of a lane into `dead`, `skipped`, `missing` or a refusal outcome
also posts one comment, so the thread shows it and a notification fires.

**Vendor-derived text is fenced, and checked against `_ACK_RE`.** A refusal
reason can carry text a vendor produced (a schema-validation error quoting its
output, for example). Any such text in a `Test-lane:` line or a transition
comment is quoted the way 0103's D4 quotes it: every line prefixed `> ` and
every `<!--` removed. Before posting, the wrapper asserts two things about the
whole body. It has no line matching the orchestrator's own `_ACK_RE`, imported
and never retyped. It has no `<!-- eunomia:` marker other than
`<!-- eunomia:test-lanes -->`. If either fails, the vendor text is dropped and
replaced with `(vendor text withheld)`.

Why the lines are derived and not passed in the spawn environment: a respawned
or `--resume`d orchestrator must render the same lines from nothing. That is
the property the ack ledger already has (plan 0031).

### D4. The meeting and the triage run from the steward, on 0102's and 0103's terms

The interface is the one 0102 (#659) and 0103 (#658) fixed. The steward
calls two programs and posts nothing of its own for either.

1. **Meeting.** The steward runs `bin/fleet-meet <repo> <plan> --impl <pr>`
   with no `--lane`, so 0102 chooses the lanes itself.
   - **Exit 75** means no lane has passed 0102's human-read precondition yet.
     That precondition is an `APPROVED` review, not dismissed and not stale,
     by the `merger` role, at the lane PR's current head (0102 D2). The steward
     does nothing and asks again on a later cycle. It keys on the **exit
     code** and never parses the output, and it never evaluates the
     precondition itself.
   - **Exit 0** prints the path of `findings.json`
     (`<work root>/meetings/<plan>/<impl-sha12>/findings.json`).
   - **Exit 1 or 2** is a refusal or a usage error. It pages once for this
     implementation head and is not retried on that head.
   - **Once per sha pair, with no state of its own.** The steward skips the
     call when a `findings.json` already exists for the current implementation
     head and the lane heads it records equal the lane PRs' current heads. A
     new implementation push, or a re-approved lane head, runs it again. This
     is the "0104 records once per sha pair" that 0102 §3 leaves to this plan,
     read from 0102's document and not from a table.
2. **Triage.** After an exit 0, the steward runs
   `bin/fleet-triage <repo> <plan> --impl-sha <impl head>`.
   - **`fleet-triage` posts the triage comment itself.** It keys the comment
     by the findings digest, and a repeated call exits 0 without posting. The
     steward posts **no** second comment and no summary of it, and does not
     quote it anywhere.
   - **Exits 0 and 3** both mean a comment exists (3 is the "not triaged"
     comment). **Exit 1** (refused, for example because `mediator` is unset)
     pages once per digest.
   - **Triage runs as the existing `mediator` position.** It resolves through
     `fleet-models`, and ordinal 1 must be `sub-opus` (0103 D1 gates 3 and 4).
     That needs the owner step `fleet-models set default mediator sub-opus`.
     Until it is done, every triage refuses by name, and the refusal is a page,
     not a silence.

Neither call is ever a commit status or a review, and neither starts a fix
round. A fix round starts only from an owner instruction through the existing
channel (plan 0031).

### D5. `fleet-lane --lease <id>`: the lane holds its lease, and its reader store holds no implementation ref

- **Lease.** With `--lease`, `fleet-lane` activates the lease before its first
  gate, reusing `orchestrator.activate`. It runs `orchestrator.Heartbeat` for
  the run and releases the lease on **every controlled exit**: success,
  refusal, or failure. It emits `lane-ended` with the outcome it recorded
  through 0100's record, the lane PR number if one was opened, and the
  dispatch sha.
  - Unlike the implementation lane, releasing here re-arms nothing. A lane is
    only ever dispatched together with its implementation lane.
  - An uncontrolled death leaves the lease to derive orphaned, and that is the
    `dead` signal in D3.
  - Without `--lease` (the by-hand path), `fleet-lane` behaves as it does
    today.
- **Reader store.** The reader worktree is attached to a **lane-private store**
  (`<work root>/<repo slug>/.lane-store`). That store is fetched with the single
  refspec `+refs/heads/main:refs/remotes/origin/main`, and nothing else. Its
  worktree is checked out at `--sha`, which is on `main` by construction (D1.1).
  No implementation branch, and no other head, is ever fetched into it. The
  vendor still gets only prompt bytes. This makes the wrapper and
  `fleet-bundle` equally unable to read the implementation, so a future
  bundle extractor that reads git cannot leak it by accident.

### D6. The watcher surfaces a dead lane once

- The orphan sweep also reads lane leases. On the first cycle a lane lease is
  orphaned, it pages once (`_notify_once`, keyed on the lease), naming the
  repo, plan, runner and the dispatch sha to re-run by hand. It also emits
  `lane-ended` with outcome `dead` once.
- It **never** releases, respawns or re-dispatches a lane (Principle 4). The
  recovery is a person running `fleet-lane <repo> <plan> --sha <that sha>
  --runner <runner>` by hand and then `fleet-release` on the dead lease.
- A human `respawn` comment (plan 0091) or a `redispatch` (plan 0086) restarts
  only the implementation lane. The lane's result stands for the sha it read,
  and D3's line names that sha, so a lane that went stale after a plan
  amendment is visible.

### D7. SPEC and docs

- **`SPEC.md` §Event record** gains three event types. Their producers and
  `detail` keys are written out the way `plan-requeued`'s are. The same change
  goes into both `EVENT_TYPES` copies (`tests/test_event_type_sync.py` already
  parses SPEC's list and fails on drift).
  - `lane-dispatched` — watcher: `plan`, `runner`, `lease`, `session`,
    `branch`, `sha`, `spawn`.
  - `lane-skipped` — watcher: `plan`, `runner` (null when no row resolved),
    `reason` ∈ {`zone`, `no-tester`, `unavailable`, `spawn-failed`}.
  - `lane-ended` — `fleet-lane`, or the watcher for `dead`: `plan`, `runner`,
    `lease`, `sha`, `outcome`, `pr`.
  - `repo` is set on all three. `lease` is set on `lane-dispatched` and
    `lane-ended`.
- **`docs/plan-dispatch.md`**:
  - §"What ignition will do" moves to the present tense for the lane half.
  - §"Leases, death, and respawn" describes 1 + N leases, the plan-counting
    cap, and the dead-lane page.
  - "The one-sentence model" says "one orchestrator **and its test lanes**".
- **`docs/test-lane.md`** §"What is not built here" loses its first bullet and
  gains a §"Dispatched lanes" section covering `--lease`, the lane-private
  store and the `Test-lane:` lines.

## 3. Boundaries

- **Do not ride the lanes on `plan-dispatched`.** Parked note 0016 proposed "a
  lane discriminator on `plan-dispatched`", and that is now wrong.
  `bin/fleet-collect` builds its `dispatch` rows from every `plan-dispatched`
  keyed by lease (the `WHERE type = 'plan-dispatched'` joins near line 340).
  A lane on that event becomes a phantom dispatch with its own phase, cost and
  stall state. The lanes get their own `lane-*` types, and `fleet-collect`
  does not change here.
- **Do not reuse the `plan:` lease note for a lane.** `dispatch_leases()` keys
  on `(repo, plan)` parsed from that note (the r3 M1 collision comment). A
  second `plan:<id>` lease silently overwrites the first in the dict. That
  hides the implementation lease from both the cap and the orphan sweep, and
  its death would never page.
- **The cap counts plans, not leases and not processes.** With `dispatch_cap`
  at 1 and one plan holding one implementation lease and two lane leases,
  counting leases reads 3 and blocks every other plan. Worse, it counts the
  plan's own lanes against it at the next check. The cap throttles how many
  features are in flight, and the owner sets it in those units (`fleet-config
  set dispatch_cap`).
- **A lane never blocks, delays or fails the implementation lane.** Its
  failure is reported, not propagated. The implementation lane is the plan's
  deliverable. The lane is an independent check on it, and a check that can
  stop the thing it checks becomes a second way for a vendor outage to halt
  the fleet.
- **Silence about a lane is never a pass.** `missing` is a rendered state, not
  an absent line. ADR-0006 Consequences: "a missing suite never reads as clean."
  Parked note 0016: "A PR that silently lost its independent tests is a false
  green, and false green is the failure mode every other control here is shaped
  against." A PR whose body has no `Test-lane:` lines at all is itself a defect
  D3's tests must catch.
- **By comment and body line, never by commit status.** A failing status
  blocks review dispatch (ADR-0002 §2). Meeting failures are expected to
  include false divergences (ADR-0006 Consequences), so a status would stall
  reviews of PRs that are fine.
- **The lane PR is still not auto-reviewed or CI-run before a human reads it**
  (plan 0070 D1 step 6, ADR-0014 §6):
  - Nothing here dispatches a review on `agent/tests/**`.
  - Nothing adds that branch shape to any workflow's `on.push`.
  - The steward never adopts, pushes to, comments instructions on or stewards
    the lane PR. Its only interest is whether the PR exists (D3).

  The fleet's reviewer holds `Bash` and runs probes at the PR head.
  Dispatching it would execute vendor-authored files on opshost before a person
  read them. D4 inherits 0102's human-read precondition by calling
  `fleet-meet` and keying on its exit 75, and must not relax it
  or add a second one.
- **Neither prompt names the other.**
  - The implementer's prompt (`build_implementer_prompt`, the fix and
    instruction prompts) carries no lane branch, runner, lease, `Tests-for`
    line or lane PR number.
  - The lane prompt carries no `feat/` branch, implementation session or
    lease.
  - The `Test-lane:` lines are written by wrapper code into the PR body, not
    into any prompt.
- **Lane tests live under `tests/lane/` (0102, ADR-0014 §1–2).** `fleet-meet`
  refuses a lane that changes anything else. Nothing here writes, moves or
  reads lane files. The steward's only lane reads are the PR's existence and
  head (D3) and `fleet-meet`'s exit code (D4), so the confinement root has one
  owner.
- **Do not post the meeting or the triage result from the steward.**
  `fleet-triage` posts once per findings digest and checks its own body
  against `_ACK_RE`. A second steward comment summarising the same result
  would be a second implbot comment carrying vendor text. 0103 found that a
  implbot comment is exactly what `acked_ids()` reads, so an `Ack: #n` line
  in it consumes an owner instruction. The comments this plan does post (D3)
  fence vendor text and run the same check.
- **Do not claim the implementer cannot see the tests.** It holds a implbot
  token and can list pull requests, and plan 0073 narrows its network but
  leaves the forge reachable. What this plan guarantees is the direction
  ADR-0006 requires: the **tester** never sees the implementation, because its
  input is fixed at the dispatch sha, and its store cannot hold the
  implementation (D5). Writing the stronger claim in docs would teach the next
  plan to rely on a property that does not exist.
- **The lane reads the dispatch sha, not the implementation head, and that is
  deliberate. Do not "fix" it.**
  - ADR-0006 §4 calls the generated contract "the one implementer-authored
    input". ADR-0014 §3 runs `tests` and `src` **in parallel** after the
    plan. At the dispatch sha, the contract describes the surface *before*
    this feature, so the plan-versus-contract gaps §4 makes mandatory will
    name every new flag. That is expected output, not a defect.
  - Pointing the lane at the implementation head would put the implementation
    ref into the lane's store. It would also serialise the lane behind the
    implementation, and make the lane's input differ from one fix round to the
    next, so no prompt hash would repeat.
  - Divergence between the plan and what was built is caught at the meeting
    (0102) and classified at triage (0103).
- **Do not use `fleetlib.add_worktree` for the lane reader.** Its store is the
  shared one the implementation lane pushes through, and `ensure_store()`'s
  `fetch --prune origin` pulls every head into it. Measured property, not a
  hypothetical: parked note 0016 records that `git show origin/agent/<plan>-impl`
  works from any linked worktree. A lane-private store with a single `main`
  refspec is the construction. A prompt line asking the tester not to look is
  not.
- **Do not re-dispatch or respawn a lane automatically.** Principle 4 names
  three exceptions to "nothing automated acts on staleness", and a lane is not
  one of them. A lane spends the owner's personal subscription. The owner
  decided on 2026-09-28 that it runs on CLI logins, with no API keys, and 0100's
  daily cap counts each run. A retry loop on a quota refusal is exactly the
  "exhausted during the owner's own use" failure issue #483 names.
- **The watcher does not pre-check `fleet-lane`'s gates**, apart from the three
  in D1.3 whose failure means no lane can exist. Zone, tester, adapter, wired,
  settings precondition, contract completeness and 0100's cap live in
  `fleet-lane`. A copy in the watcher drifts, and when it drifts toward
  permissive it sends a plan to a vendor that `fleet-lane` would have refused.
  The zone check in D1.3 is the one duplicate, and it is **stricter** than or
  equal to `fleet-lane`'s: the literal string `public`.
- **Release the lane lease on a controlled exit, and keep the implementation
  rule as it is.** "A failing wrapper keeps its lease"
  (`docs/plan-dispatch.md`) exists because releasing an implementation lease
  re-arms dispatch. A lane lease re-arms nothing, because a lane is only ever
  dispatched with its implementation lane. So holding it would only make every
  finished lane read `dead` a TTL later. Do not generalise either rule to the
  other.
- **The PR body is appended to and read back. It is never replaced.** The body
  is the implementer's report (`stamp_marker`'s docstring), and replacing it to
  refresh a status line would destroy the more valuable text.

## 4. Definition of done

Each property is asserted by a test that fails when the property is removed
(prove the alarm: break it, watch it fail).

- **Pair dispatch.** A `ready`, `zone: public` plan with two resolved tester
  rows produces:
  - one `plan:` lease and two `lane:` leases;
  - three supervised jobs (`fleet-orch.*` ×1, `fleet-lane.*` ×2);
  - one `plan-dispatched` and two `lane-dispatched`;
  - the **same** `--sha` in both lane argvs, equal to the forge's `main` tip
    at dispatch.
- **Allowlists.** `zone` absent, `Private`, `private` and malformed each
  produce `lane-skipped` with reason `zone`, no lane lease, and an
  implementation dispatch that happens anyway. These are four separate cases.
- **Implementation first.** When the implementation spawn fails, no lane lease
  exists afterwards and no `lane-dispatched` is emitted.
- **Cap by plan** (`test_lane_dispatch.py`):
  - With `dispatch_cap` 1, a plan with 1 implementation lease and 2 lane leases
    counts 1, and a second `ready` plan is not dispatched. With cap 2 it is.
  - A plan whose implementation steward is waiting on a human but has one live
    lane still counts 1.
  - A plan whose only lease is an orphaned lane counts 0.
  - A plan with a live lane lease and no implementation lease is not
    re-dispatched.
- **`dispatch_leases()`** returns both kinds for one plan without either hiding
  the other. This is asserted by reproducing the overwrite with the old keying,
  and the test fails on that code.
- **Reader isolation (D5), discriminating.** Against a local origin with
  `main` and a pushed `feat/<slug>` carrying a sentinel file and sentinel
  string:
  - the lane store's `git for-each-ref` shows only `origin/main`;
  - `git cat-file -e <feat sha>` fails in the lane store;
  - `prompt.txt` does not contain the sentinel;
  - the prompt's sha256 equals the one built before `feat/<slug>` existed.

  **Control:** the same probe against `fleetlib.ensure_store()`'s shared store
  finds the `feat` ref. Without the control, the test proves nothing about the
  construction.
- **Prompt independence.** `build_implementer_prompt` output contains no
  `agent/tests/`, `Tests-for`, `lane:`, lane runner name or lane lease id. The
  lane prompt contains no `feat/`, no implementation session id and no
  implementation lease id.
- **Lane lease lifecycle.** With `--lease`, the lease is `active` during the
  run and `released` after each of success, a gate refusal, a vendor failure
  and a timeout. Each case emits one `lane-ended` whose `outcome` equals 0100's
  recorded outcome. A SIGKILLed lane leaves the lease `active`, and it derives
  orphaned after its TTL.
- **Dead lane, once.** An orphaned lane lease produces exactly one page and one
  `lane-ended outcome=dead` across three cycles, no release and no new lease.
- **`Test-lane:` lines (`test_orchestrator_lane_status.py`).** One test for
  each row of D3's table renders that state:
  - `opened #N` comes from a forge PR, and **not** from a `lane-ended` event
    alone;
  - `missing` renders when there is no record at all;
  - a successor orchestrator with an empty process state renders
    byte-identical lines;
  - the body keeps the implementer's original text, and the lines are
    rewritten only on a change (two refreshes with no change make zero edits);
  - a change into `dead` posts exactly one comment.
- **No review, no CI, no status on the lane PR.**
  - No code path in `bin/orchestrator` or `bin/fleet-watch` dispatches a review
    or posts a commit status for a head matching `agent/tests/**`.
  - `ci.yml` and `plans.yml` still ignore `agent/tests/**`.

  Asserted by reading the code and the workflow files. There is no live dispatch.
- **D4 follows the fixed interface.** `fleet-meet` exiting 75 leads to no
  `fleet-triage` call and no comment, and the steward asks again next cycle.
  Exit 0 with a `findings.json` whose recorded lane heads equal the current
  heads leads to no second `fleet-meet` call on the next cycle. After
  `fleet-triage` exits 0 or 3, the steward has posted zero comments of its own
  (counted on a stub forge). Exit 1 from either program pages exactly once.
- **Ack injection.** A refusal reason carrying `Ack: #12` on its own line, a
  `<!-- eunomia:ack -->` marker and a `Plan: <id>` line produces a
  `Test-lane:` line and a transition comment that contain none of them
  unfenced. `acked_ids()` run over the resulting thread returns no id.
- **D4 is gated on 0102's precondition.** With the precondition false, the
  meeting entry point is never called. With it true, it is called once per sha
  pair across two steward cycles. The triage result is posted as a comment, and
  no fix round starts.
- **Reaping.** `reap_jobs` removes a finished `fleet-lane.*` record that this
  fleet dir minted, and leaves one it did not mint (the r1 H1 case, for the new
  prefix).
- The full suite passes on the CI runner (cihost), not only on opshost.

## 5. Handoff

Record:

- **the first dispatched pair's timing**: when the lane opened its PR against
  when the implementation PR was approved. The owner merges on approval, so a
  lane that routinely finishes after the merge shows `running` on every merged
  PR. That answers whether the meeting (D4) ever runs before a merge in
  practice, or whether the lane has to become a precondition of the approval.
  This plan deliberately does not decide that.
- **the first `dead` or `missing` line seen on a real PR**, and whether the
  owner could act on it without opening a log.
- **how many plan-versus-contract gaps** the first dispatched lane raised
  purely because the contract predates the feature (the dispatch-sha decision in
  §3), so the next plan can judge whether that noise buries the real gaps.
- **which boundary was hardest to hold**, with its reason, so it moves into the
  next plan's §3 rather than being rediscovered.

## 6. Resources

- **Lease:** the `paths` above. Generated from the front matter of every plan
  on `main` and every open plan branch on 2026-09-28, not hand-listed:

  | file | also leased by |
  |---|---|
  | `bin/orchestrator` | 0072, 0073 (both `ready`, unbuilt) |
  | `bin/fleet-watch` | 0086 (`ready`), 0094, 0095 (open plan PRs #634, #639), 0013, 0015 (`draft`) |
  | `docs/plan-dispatch.md` | 0075, 0086 (`ready`), 0013, 0015 (`draft`) |
  | `SPEC.md`, `bin/fleet-emit`, `bin/fleet-events` | 0094 (open plan PR #634) |
  | `bin/orchestrator` (again) | 0101 (#654) |
  | `bin/fleet-lane`, `docs/test-lane.md`, `tests/test_fleet_lane.py` | 0100 (#657), 0101 (#654), 0102 (#659), read from their branches |

  Every overlap with a plan already on `main` at `ready` is in `depends_on`,
  so the watcher sequences it. The rest cannot be written there yet, because
  `fleet-plan lint` refuses a `depends_on` id that is not a plan in this repo,
  and 0094, 0095 and 0100–0103 are not on `main` yet. **For those, the merge
  is the hold** (`docs/feature-plans.md` §Lifecycle): this plan's PR is titled
  HOLD and stays unmerged until 0100, 0101, 0102 and 0103 are `done` on
  `main`, and 0094 and 0095 are either `done` or closed. The `path:` edges on
  `bin/fleet-meet` (0102) and `bin/fleet-triage` (0103) add a mechanical hold
  behind the merge hold: even merged early, the watcher will not dispatch this
  plan until both programs exist on `main`.
- **Owner step:** `fleet-models set default mediator sub-opus`. Without it,
  D4's triage refuses every time (0103 D1 gate 3). It is not a merge
  prerequisite, because the refusal pages, but the meeting half is inert
  until it is done. By then every one of
  them is either finished or gone, so no edge is needed after the merge. 0013
  and 0015 are `draft` and never dispatch. If either is flipped `ready` later,
  it must depend on this plan.
- **On 0101 (codex confinement).** Integration should not wait on codex, *unless
  the leases force it*, and they do. D5 edits `bin/fleet-lane`: the `--lease`
  mode and the lane-private store. 0101 edits the same file's adapter table,
  and the watcher does not check path leases (it assigns only a `branch`
  lease). So the only thing that stops two orchestrators editing
  `bin/fleet-lane` at once is the merge hold on 0101. If 0101 is abandoned
  because codex confinement cannot be built, the owner decides whether to
  merge this plan without it. That is the right place for the decision to
  ship lane integration without a second vendor.
- **0094 and 0095 are open plan PRs (#634, #639), not yet on `main`.** They
  share `bin/fleet-watch` and, for 0094, `SPEC.md` and both `EVENT_TYPES`
  copies. 0094 adds `quota-closed`/`quota-opened` to the same closed event
  set, so whichever lands second rebases its SPEC list onto the other's.
- **One PR, two kinds.** The implementation PR changes `SPEC.md` (`docs`) and
  code (`src`). ADR-0014 §3 would make that a chain. Its enforcement starts in
  warn mode (§5), and plan 0094 leases the same mix. If the kind check is in
  block mode when this dispatches, the SPEC change goes first as its own
  `docs` PR and the `src` PR follows.
- **Branches:** `feat/0104-the-orchestrator-runs-the-test-lane` (the
  implementation lane). No test lane runs for this plan's own implementation
  unless it is dispatched after this plan's code is on the pinned watcher,
  which by construction it is not.
- **Spend:** one implementation session (the repo's implementer runner) plus
  its review rounds. Tests use fake vendors and a local origin. No real lane
  runs in CI, which holds no vendor login.
