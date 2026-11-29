---
id: 0226-a-plan-says-what-it-waits-on
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-plan", "tests/test_plan_ledger_waits_on.py", "tests/fixtures/plan-ledger/**", "tests/test_plan_ledger.py", "docs/plan-ledger.md", "docs/declared-behaviour.md", "docs/declared-behaviour/fleet-plan.md", "plans/0226-a-plan-says-what-it-waits-on.md"]
depends_on: ["path:tests/test_plan_ledger_stage_times.py"]
---

# Every unfinished plan says what it is waiting on

## 1. Goal

Each row of `fleet-plan ledger --format json` carries `waits_on`: `null` for
a plan whose file says `done` or `abandoned`, and for every other plan one
of seven kinds, the stage it is shown under, when that began, a sentence or
two saying why, and the pull request concerned.

## 2. Deliverables

This is step 4 of four. Plan 0223 built the pull-request index, 0224 reads
it for filings, and 0225 gave the stages their times. Lynceus plan 0054
puts a plan on its Active table when `waits_on` is not `null`, and draws
the kind.

### What is true on `main` today (measured on opshost, 2026-11-15)

- 44 of 567 plans are neither `done` nor `abandoned`: 35 `ready` and 9
  `draft`.
- The ledger has no field that says what such a plan waits on. Lynceus
  derives a bucket and a health from stage states, and the same situation
  reads two ways there:
  - eunomia 0207: its marked PR #1378 merged and the plan still says
    `ready`. Lynceus lists it as completed, because the dispatch record
    saw the merge.
  - infra 0010: its marked PR #150 merged and the plan still says
    `ready`. Lynceus lists it as failed, because its dispatch ended
    `failed` and the merge happened later, where `fleet.db` did not see
    it.
- By the rules in D3, run as a prototype over `fleet.db`, the forge's
  pull-request index and the plan files, the 44 are:

  | kind | plans | examples |
  |---|---|---|
  | `held` | 26 | eunomia 0182 (a `dependency_hold` row), eunomia 0222 (an overlap, recorded only as a `plan-blocked` event) |
  | `draft` | 7 | eunomia 0209, lynceus 0018 |
  | `not_closed` | 5 | eunomia 0207 (#1378), infra 0010 (#150), infra 0008 (#160, the newest of three merged), and two drafts: eunomia 0191 (#1476), bakeoff-ongoing 0002 (#13) |
  | `failed` | 3 | eunomia 0220 (#1502 open, review bound used up), eunomia 0193 (#1480 open, "no verified marked PR"), usagebar 0001 (#16 merged, then #29 closed without merge) |
  | `merge` | 2 | intakeapp 0009 (#55), pr-proxy 0008 (#168) |
  | `question` | 1 | lynceus 0045 (a `plan-question` entry naming issue 213, no `answered`) |
  | `running` | 0 | none at that moment |

- 518 plans have a pull request marked `Plan: <id>`, 23 have more than
  one, and 14 ledger rows have `pr: null` although one exists, because no
  dispatch record names it.
- fleet-watch decides the same questions for dispatch: `marked_pr` (an
  open one first), `newest_closed_marked_pr` (the highest number that is
  not open) and `_stuck_form` (merged is `built`, closed without merge is
  `rejected`).
- `blocked.json`, written at 2026-11-15T00:07Z, had no entry for any
  eunomia plan, because that cycle skipped eunomia for a red `main`. It
  never lists a `draft` plan.
- `dependency_hold` holds 38 rows and `fleet-depsd` refreshes them every
  cycle. An overlap hold is not there. It is in the `event` table as a
  `plan-blocked` event (406 so far), written when a hold changes, with
  `dependency`, `form`, `reason`, `detail` and `pr`.
- A `plan-question` phase entry carries `question_id` and `where`, a JSON
  string such as `{"issue": 213}`. The log holds 2 of them and 1
  `answered`.

### D1. The key

Every row gains `waits_on`, in JSON only.

- It is `null` exactly when the plan file's `status` on `main` is `done`
  or `abandoned`.
- For every other plan it is `{"kind", "stage", "since", "detail", "pr"}`:
  - `kind`: one of `merge`, `running`, `question`, `not_closed`, `draft`,
    `failed`, `held`;
  - `stage`: the name of the stage the wait is shown under;
  - `since`: when this state began, or `null` when that time was not
    recorded;
  - `detail`: one or two plain sentences, with no clock time;
  - `pr`: a pull-request number, or `null`.

### D2. The plan's marked pull requests

Every `pull_request` row of this repository whose `plan_marker` is the
plan's id, read on the ledger's one connection (plan 0224 already loads
the repository's rows). Add the dispatch record's `pr` when the index has
no row for it.

- The **open** one is the lowest-numbered row whose state is `open`.
- The **settled** one is the highest-numbered row that is not open,
  fleet-watch's `newest_closed_marked_pr`.

### D3. The kinds, in order: the first that applies wins

"Newest dispatch" is the plan's last dispatch. "Live" is the heartbeat
verdict, `_lease_is_live`.

1. **`merge`**: the newest dispatch logged `review-approved` after its
   last `review-round`, logged no `steward-end`, and its pull request is
   not merged or closed in the index.
   Stage `merged`; `since` is that `review-approved` entry;
   `PR #N is approved and waits for your merge.`
2. **`running`**: the newest dispatch's lease is live, or a lane lease of
   the plan is live (`_lane_leases`). The stage follows the newest phase
   entry:
   - `implementer-start`: `implementation`, `The implementer is working.`,
     or `The implementer is on fix pass K.` from the second session on;
   - `ci-bound`, `ci-waiting`, `ci-slow`: `ci`, `CI is running.`;
   - `review-dispatch`: `review`, `A review round is running.`;
   - only a lane lease is live: `test`, `The test lane is running.`;
   - anything else: `implementation`, `The dispatch is working.`

   `since` is that entry's time.
3. **`question`**: the newest dispatch logged `plan-question` and no
   `answered` after it. Stage `implementation`; `since` is that entry;
   `The implementer asked a question and no answer is recorded.`, followed
   by `It is on issue #N.` when `where` names one.
4. **`not_closed`**: there is no open marked pull request and the settled
   one is merged. It applies to `ready` and to `draft` plans alike.
   Stage `merged`; `since` is its `merged_at`;
   `PR #N merged and the plan file still says ready.` (or `draft`). When
   the plan's newest `plan-blocked` event has form `built` and reason
   `partial`, add `Left to do: <that event's detail>`.
5. **`draft`**: the status is `draft`. Stage `approved`; `since` is the
   landing; `The plan is a draft, so the fleet does not dispatch it.`
6. **`failed`, closed without merge**: there is no open marked pull
   request and the settled one is closed and not merged. Stage `merged`;
   `since` is its `closed_at`;
   `PR #N was closed without merging. The plan dispatches again only after
   a redispatch on that pull request.`
7. **`failed`, a stopped dispatch**: the newest dispatch's outcome is
   `failed`; or it has no terminal record and is not live; or an open
   marked pull request exists and nothing is live.
   - It logged `review-stopped`: stage `review`, `since` that entry. When
     the stop's text begins `review bound B exhausted`:
     `Round R of B ended with K blocking findings.`, R and K from the
     newest reviewer round. Otherwise the stop's own first sentence.
   - Else its newest CI entry is a `ci-timeout` later than its last
     review round: stage `ci`, `since` that entry,
     `CI did not finish within its bound.`
   - Else: stage `implementation`, `since` the dispatch's last phase
     entry, and the dispatch's `failure_reason` up to ` (session`, or
     `The dispatch stopped without a result and nothing is running.`
     when it has none.

   When a pull request is known, one more sentence: `PR #N is open.`
   from an index row, or `No merge or close of PR #N is recorded.`
   without one.
8. **`held`**: everything else. Stage `approved`; `since` is the landing;
   the first of:
   - `Waits on <dep>: <detail>` from the plan's `dependency_hold` rows,
     with ` (and K more)` when there are several;
   - `Last recorded hold: <detail>` from its newest `plan-blocked` event;
   - `No hold is recorded. It may be waiting for a free dispatch slot.`

### D4. When the index cannot answer

With `pull_index.state` (plan 0224) other than `ok`, the kinds are computed
from the dispatch record alone: an outcome of `merged` gives `not_closed`,
`closed` gives the closed-without-merge `failed`, and a marked pull request
that no dispatch names is not seen. No sentence claims a state that was
not read.

### D5. The fixture Lynceus builds against

`tests/fixtures/plan-ledger/rows-v2.json` holds complete ledger rows, in
the shape `ledger()` emits after plans 0224 and 0225, one per case. Each
case is named for the real plan it is modelled on:

| case | modelled on | `waits_on.kind` |
|---|---|---|
| a finished plan | devicerepo 0019 | `null`, status `done` |
| an abandoned plan | any | `null`, status `abandoned` |
| approved, unmerged | intakeapp 0009 | `merge` |
| a live implementer session | invented | `running`, stage `implementation` |
| a live CI wait | invented | `running`, stage `ci` |
| an unanswered question | lynceus 0045 | `question` |
| merged, file still `ready` | eunomia 0207 | `not_closed` |
| merged outside the dispatch record | infra 0010 | `not_closed` |
| merged, file still `draft` | eunomia 0191 | `not_closed` |
| a draft with no pull request | eunomia 0209 | `draft` |
| merged, then a later one closed | usagebar 0001 | `failed`, stage `merged` |
| review bound used up | eunomia 0220 | `failed`, stage `review` |
| no verified marked PR | eunomia 0193 | `failed`, stage `implementation` |
| a dispatch that died | invented | `failed`, stage `implementation` |
| a dependency hold | eunomia 0182 | `held` |
| an overlap hold | eunomia 0222 | `held` |
| nothing recorded | invented | `held` |

The test builds each case's inputs, runs `ledger()` and asserts the rows
it gets equal the fixture's, key for key. A change to the row shape is
therefore a change to this file in the same pull request.

### D6. Specs

- `docs/plan-ledger.md`: a section "What a plan is waiting on" with the
  key, the eight rules in order, the source of every fact, and why
  `blocked.json` is not one of them.
- The `bin/fleet-plan` entry of the declared-behaviour document: the new
  key and its seven kinds.

No HTTP route or screen changes. Lynceus plan 0054 draws this.

## 3. Boundaries

- **`waits_on` is `null` for `done` and `abandoned`, and for nothing
  else**, because Lynceus puts a plan on its Completed table on that
  alone. A plan whose work merged while its file still says `ready` must
  stay in front of the owner.
- **Do not read `blocked.json`**, because it leaves out every plan of a
  repository the dispatcher is skipping (all of eunomia on 2026-11-15) and
  every `draft`, and it is rewritten only by a cycle that scanned plans.
  The same facts are in `fleet.db`: the pull request's state in the index,
  the hold in `dependency_hold` or the newest `plan-blocked` event.
- **Use the newest settled marked pull request, as fleet-watch does**,
  because usagebar 0001 has one that merged and a later one that was
  closed. The dispatcher calls that plan rejected and waits for a
  redispatch; `not_closed` would contradict it.
- **`not_closed` wins over `draft`**, because a merged pull request is a
  fact about the code and `draft` is a word in a file. Work that merged
  under a draft is exactly what the owner would otherwise never see.
- **A dead dispatch is never `running`**, because a lease read as running
  for 14 hours after its orchestrator died (plan 0179). Liveness is the
  heartbeat verdict and nothing else.
- **Say `is open` only from an index row**, because the dispatch record
  does not know whether a pull request was merged or closed by hand. That
  gap is how infra 0010 came to read as failed.
- **Do not put a question's text, a finding's text or a plan's text in
  `detail`**, because they can quote source or a plan, Lynceus is
  published, and hecate must never show a planner the technical plan.
  Point at the issue or the pull request.
- **Do not change `pr`, `pr_state`, `class`, `outcome` or any stage**,
  because Lynceus at its current pin and hecate's `lab/build.py` read those
  fields as they are, and plan 0225's stages are a contract. Lynceus tests
  `pr_state == "open"` to offer a respawn, a value this path never sends;
  Lynceus plan 0055 moves that test onto `waits_on`. This plan adds one
  key.
- **Seven kinds, and no eighth**, because Lynceus switches on the kind. A
  situation none of the rules names is `failed` with a `detail` that says
  what was found.
- **Do not filter marked pull requests by author**, because the
  dispatcher's implementer accounts are configuration the ledger does not
  load, and this field gates nothing. All 546 marked pull requests are
  `implbot`'s today.
- **The ledger offers and performs no action**, because it is a report.
  Respawn, redispatch and merge stay where they are.
- **One read-only connection and no `subprocess` in the ledger span**,
  because `tests/test_plan_ledger.py` pins both.
- **Do not edit `bin/fleet-watch`, `bin/orchestrator` or `bin/fleet-depsd`**,
  because plans 0193 and 0220 lease them, and this plan only reads what
  they already write.
- **If plan 0221 has split the declared-behaviour document, edit
  `docs/declared-behaviour/fleet-plan.md`**, because 0221's reader reports
  a gap when both layouts exist. Never create the layout that is not on
  `main`.

## 4. Definition of done

**Tests** (`tests/test_plan_ledger_waits_on.py`) prove:

- every case in D5, and that the rows equal the fixture's;
- over all cases, `waits_on` is `null` exactly for `done` and `abandoned`;
- the order: an approved pull request with a live steward lease is
  `merge`, not `running`; a question on a dead lease is `question`, not
  `failed`; a merged pull request under a `draft` is `not_closed`; an
  older merged pull request with a newer open one follows the dispatch
  and is never `not_closed`;
- agreement with the dispatcher: load `bin/fleet-watch` by path in the
  test, and for a merged and for a closed pull request check that
  `_stuck_form` says `built` where this says `not_closed`, and `rejected`
  where this says the closed-without-merge `failed`;
- D4: with no index, the eunomia 0207 case is still `not_closed` from the
  dispatch record, the infra 0010 case is `failed`, and its `detail` says
  no merge or close is recorded;
- `since` is `null`, not a guess, when the landing is unknown;
- no `detail` contains a digit pair with a colon between, and none
  contains the question text or the finding text planted in the inputs.

Remove, one at a time, the liveness check, the newest-settled rule and the
status rule in D1, and show a test fails for each.

**Shared suites.** `tests/test_plan_ledger.py`,
`tests/test_plan_ledger_stages.py`, `tests/test_plan_ledger_filings.py`,
`tests/test_plan_ledger_stage_times.py` and
`tests/test_declared_behaviour.py` pass.

**On opshost, against the live `fleet.db` (read-only) and the Lynceus mirror**,
run this worktree's ledger for every repository as Lynceus does, and put in
the handoff:

- the count of plans by kind, beside the table in section 2 (26, 7, 5, 3,
  2, 1, 0 on 2026-11-15). The fleet moves, so the counts will differ:
  explain each plan whose kind is not the one that table gives it;
- the `waits_on` of eunomia 0220, eunomia 0193, lynceus 0045, eunomia
  0207, infra 0010, eunomia 0191, usagebar 0001, eunomia 0182 and eunomia
  0222, or what each became;
- that no plan with a `null` `waits_on` has a status other than `done` or
  `abandoned`, and none with those statuses has a value.

## 5. Handoff

- The live counts and the named rows.
- Any plan the eight rules did not place cleanly, with what was found.
- For Lynceus plan 0054: the fixture's path and commit, and that `since`
  can be `null`.
- Whether any `plan-blocked` event of form `built` carried the reason
  `partial`. None had by 2026-11-15, so the `Left to do` sentence has only
  its test behind it.

## 6. Resources

- `bin/fleet-plan`: `ledger`, `_plan_stages`, `_read_dispatches`,
  `_stage_sources_from_con`, `_lease_is_live`, `_lane_leases`.
- `fleet.db`: `pull_request` and `pull_request_sync` (plan 0223),
  `dispatch_phase`, the `dispatch` view, `dependency_hold`, and
  `plan-blocked` rows of `event`. The live check needs the index the
  pinned collector fills. Plan 0224 checks that it is there before it
  closes, and this plan starts only after 0224 and 0225, so the one edge
  on 0225's test file is enough.
- `bin/fleet-watch`: `marked_pr`, `newest_closed_marked_pr`, `_stuck_form`,
  `partial_remainder`. Read only, and loaded only by the test.
- Lynceus `api/lynceus/plans.py` and `api/lynceus/blocked.py` are the
  consumers. A cross-repo read: no call into Lynceus is added.
- Shared with in-flight plans: `docs/declared-behaviour.md` is leased by
  plan 0220 (PR #1502, open), and plan 0221 will split it. Plans 0224 and
  0225 lease `bin/fleet-plan` and are built first.
