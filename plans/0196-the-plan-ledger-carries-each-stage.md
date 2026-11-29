---
id: 0196-the-plan-ledger-carries-each-stage
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-plan", "tests/test_plan_ledger.py", "tests/test_plan_ledger_stages.py", "docs/plan-ledger.md", "docs/declared-behaviour.md", "plans/0196-the-plan-ledger-carries-each-stage.md"]
depends_on: []
---

# The plan ledger carries each stage of a plan, with its time, its cost and who filed it

## 1. Goal

`fleet-plan ledger --format json` gives every plan a timeline:

- who submitted it (intakeapp or the CLI);
- when each stage started and completed, or that it failed: submitted,
  approved, implementation, review, test, merged;
- each stage's default time budget;
- each finished stage's seconds and tokens.

It also lists plans still in their filing PR. The Lynceus Plans screen can
render all of this without computing its own join.

## 2. Deliverables

### What is true on `main` today (measured on opshost, 2026-11-03)

- A ledger row has `id status runs outcome pr pr_state pr_source pr_as_of
  rounds impl_seconds class reason probe dispatches review_rounds total
  repaired_by`. It has no stage timestamps, no submitter, and nothing for a
  plan whose filing PR is still open. That plan is not on `main`, so it is not
  among the files the ledger reads.
- The facts exist, spread across sources:
  - the filing PR's open time, body and merge come from the forge, plus the
    merge commit that added `plans/<id>.md` on `main`;
  - dispatch start and phases come from `dispatch_phase` and the `dispatch`
    view in `fleet.db`;
  - review rounds come from the `review` and `review_attempt` tables;
  - test lanes come from `lane_run`: `started_at`, `ended_at`, `outcome`,
    `usage_json`;
  - Claude session tokens come from the `session` table, linked by
    `dispatch_session` and `review.session_uuid`.
- intakebot marks every PR it files: `lab/file.py:298` in operator/intakebot opens the
  body with `Filed by intakebot from an accepted business plan`. Intakeapp files
  through intakebot.
- Stage budgets are configured: `config/impl-bounds.conf` (`default = 90`
  minutes) and `config/review-bounds.conf` (`default = 5` rounds). The
  per-round review timeout is `dispatch_review(timeout=2400)` in
  bin/orchestrator.

### D1. `submitted_by`

`intakeapp` when the filing PR's body starts with intakebot's marker, `cli`
otherwise, and `null` when the filing PR cannot be found. Read the PR through
the existing forge seam (`_forge_pr_lookup` / fleetforge), not a new client.

### D2. `stages`

A list in this fixed order: `submitted`, `approved`, `implementation`,
`review`, `test`, `merged`. Each element is
`{name, started_at, completed_at, failed_at, state, reason, attempts,
attempt_started_at, budget_seconds, over_budget, seconds, tokens}`, where `state` is one of `empty | running |
completed | failed | unknown`. `unknown` means the stage's source could not be
read (`reason` says which); it is never shown as `empty`.

**One rule for every stage with more than one attempt** (review of #1290). A
plan can have several dispatches, review rounds and lane runs. Each stage
first collects its attempts, then applies the same rule:

- **State and reason come from the newest attempt.** An earlier failure
  followed by a later success is `completed`; a later failure after an earlier
  success is `failed`. A newest attempt that is live (heartbeat verdict, §3) is
  `running`. Earlier outcomes stay in `attempts`.
- **Times span the attempts.** `started_at` is the first attempt's start.
  `completed_at` or `failed_at` is the newest attempt's end, whichever matches
  `state`; the other is `null`. A running stage has neither.
- **Seconds and tokens are summed across attempts**, so a requeued plan's
  failed first try is counted in its cost. `seconds` is the sum of each
  attempt's own end minus start (not the wall-clock span, which would count
  idle time between attempts). A finished attempt without a recorded end makes
  `seconds` `null`. A live attempt contributes nothing, so a `running` stage's
  `seconds` is the sum of its finished attempts. If it has none (a first
  attempt still running), `seconds` is `null`, never `0`. The same rule
  applies to `tokens`.
- **`attempts`** is the count of attempts the stage collected (`0` for an
  empty stage), so a reader can tell a first-try success from a retried one.
- **`attempt_started_at`** is the newest attempt's own start (for a stage
  with lanes, the newest start among the lanes' newest runs). It is `null`
  for an empty or point stage.

What counts as an attempt, per stage:

- `submitted`: each filing PR that adds `plans/<id>.md` is an attempt, from
  its open time. One closed unmerged is a failed attempt; one merged
  completes the stage. A refiled plan (a re-land that closed an earlier
  filing PR) therefore has `attempts` 2 or more, with `started_at` from the
  first filing PR, and the general rule applies unchanged. Find them with the
  same forge lookup as D1, matching PRs whose changed files include
  `plans/<id>.md`.
- `approved`: a point stage. `started_at` and `completed_at` are both the time
  the plan file reached `main`, and `seconds` is `null` (not `0`): it has no
  duration.
- `implementation`: each dispatch of the plan (each `dispatch` view row), from
  its earliest `dispatch_phase` start to its marked PR's open time, or to its
  stop. A dispatch that stopped before a marked PR is a failed attempt with its
  `failure_reason`.
- `review`: each review round on the marked PR (each `review_attempt` row).
  The stage completes when the newest round's verdict made the PR mergeable;
  it fails when the newest round is `review-stopped` or the configured bound
  is exhausted with no approval. A stop followed by a later approval is
  `completed`.
- `test`: each `lane_run` row of the plan is an attempt, and the
  newest-attempt rule is applied **per lane**, then combined. A plan with one
  lane is the general rule. With several lanes:
  - `failed` when any lane's newest run failed, with `reason` naming that
    lane (the first failing lane in lane order, if several);
  - else `running` when any lane's newest run is live;
  - else `completed` when every lane's newest run passed.
  
  `started_at` is the earliest run's start across all lanes. `completed_at`
  or `failed_at` is the latest end among the lanes' newest runs. `seconds`,
  `tokens` and `attempts` sum over every run of every lane. A failed lane
  later rerun and passing is `completed`, provided every other lane's newest
  run also passed.
- `merged`: a point stage, like `approved`, at the marked PR's merge time,
  `completed` only.

`budget_seconds` is the bound **one attempt** gets, from configuration,
never from the work done:

- implementation: `impl-bounds.conf`, per dispatch;
- review: the per-round timeout (`dispatch_review(timeout=2400)`), per round;
- test: `MEET_TIMEOUT_SECONDS` (900, a constant in bin/fleet-meet near
  line 86), per lane run.

It is never a stage total, because a retried stage would otherwise read as
over budget for time spent by attempts that already ended. Use `null` where no
bound exists, and never invent one. `over_budget` is computed by the ledger,
so no reader has to choose a basis: `true` when the stage is `running` and now
minus `attempt_started_at` exceeds `budget_seconds`; `false` when it is
`running` within budget; `null` otherwise, including when there is no budget.
Review's round limit stays where it is today, as the plan's
`review_rounds` against `review-bounds.conf`; it is not folded into
`budget_seconds`.

### D3. Tokens and seconds per stage

`seconds` and `tokens` follow the attempt rule in D2: summed over every
attempt of the stage. `tokens` is always an object
`{input, output, cache_read, source}`. `source` is exactly one of four
values:

- `"session"`: Claude sessions linked by `dispatch_session` for
  implementation, and by each review round's session for review;
- `"lane"`: `lane_run.usage_json`, for test;
- `"partial"`: some attempts recorded usage and others did not, and the
  fields sum what was recorded;
- `"not recorded"`: no attempt recorded usage, for example a non-Claude
  session before plan 0190, so the three numeric fields are `null`, never
  `0`.

### D4. Plans still in their filing PR

With `--with-filings`, the ledger also returns rows for plan files added by
open, unmarked PRs on the repo. Those rows have `status: "in-review"`,
`submitted` running, and the other stages empty. The default output is
unchanged, so existing readers see no new rows.

### D5. Specs

Document the new fields and their sources in `docs/plan-ledger.md`, and the
CLI change in the `bin/fleet-plan` section of `docs/declared-behaviour.md`.

No HTTP route or screen changes in this plan. Lynceus plan 0048 consumes it.

## 3. Boundaries

- **Add fields; rename and remove none**, because Lynceus `api/lynceus/plans.py`
  already serves this JSON to the iOS app. A renamed field breaks a shipped
  build that nobody is rebuilding today.
- **Read-only, as the ledger is now**, because a report that can write is a second control plane. `fleet.db` opens `mode=ro` and nothing
  writes the forge.
- **Absent is not zero**, because the Completed screen will total these and a
  silent zero understates what a plan cost. A stage whose source cannot be read reports `null`
  with a reason. Never report `0` seconds or `0` tokens.
- **A dead dispatch is not running**, because the 0179 lease read as "a running
  dispatch" for 14 hours after its orchestrator died on 2026-11-03. Use the heartbeat liveness verdict, not
  a lease's `state` field, to call a stage `running`.
- **Do not classify submitters beyond the marker**, because a guess from the
  branch name or the author account would mislabel implbot's CLI filings,
  which use the same account. `intakeapp` is the intakebot
  body marker and nothing else.
- **The forge read is optional and bounded**, because a slow forge must not
  stall a screen. Either `--verdict` or `--with-filings` enables the filing-PR
  lookup that fills `submitted_by` and the `submitted` stage. Without either
  flag the ledger must still answer from git and `fleet.db` alone, leaving
  `submitted_by` `null` and `submitted` `unknown` with reason `forge not read`.

## 4. Definition of done

- A new `tests/test_plan_ledger_stages.py` (Lynceus plan 0048 waits on this
  file existing on `main`), with a fake forge and a temporary `fleet.db`,
  covers:
  - one plan through all six stages completed;
  - a plan failed at implementation (no PR), with `reason`;
  - a plan failed at review;
  - a plan whose test lane failed;
  - a retried plan: a first dispatch that failed at implementation, a second
    that opened the marked PR, a `review-stopped` round followed by an
    approving round, and a lane that failed then passed on rerun. Its
    implementation, review and test stages are each `completed`, with
    `attempts` 2, `started_at` from the first attempt, and `seconds` and
    `tokens` equal to the sum of both attempts;
  - the reverse: a lane that passed, then failed on its newest run, reads
    `failed`;
  - two lanes that disagree: lane A's newest run passed and lane B's failed
    reads `failed`, with `reason` naming lane B. Lane A passed and lane B
    still running reads `running`;
  - a refiled plan: a first filing PR closed unmerged, then a second merged.
    `submitted` is `completed` with `attempts` 2 and `started_at` from the
    first PR;
  - a first implementation attempt still running: `seconds` and `tokens`
    are `null`, not `0`. `over_budget` is `true` once its own elapsed time
    passes `budget_seconds`, and `false` before that. For a retried stage,
    only the newest attempt's elapsed time counts;
  - a intakebot-filed plan (`intakeapp`) and a CLI-filed one;
  - an in-review filing with `--with-filings`, absent without it;
  - a dead lease reported as not running;
  - a non-Claude stage with null token fields and `not recorded`;
  - a ledger run without forge flags: `submitted` is `unknown`, not `empty`.
- Remove the liveness check, the `null`-not-zero rule and the newest-attempt
  rule once each, and show a test fails.
- Run `fleet-plan ledger --format json --with-filings --verdict` against the
  live pin on opshost for `operator/lynceus` and `operator/eunomia`. Paste one row
  of each into the handoff: eunomia 0179 (failed at implementation, then
  requeued) and a merged lynceus plan.

## 5. Handoff

Record the two live rows, the run time with and without the forge, and which
stages had `null` tokens and why. Tell the owner that Lynceus plan 0048
colours a stage amber from `budget_seconds`. Lynceus should read
`over_budget` instead, so that its basis is the ledger's, and that change is
a Lynceus follow-up.

## 6. Resources

- `bin/fleet-plan`: `ledger()`, `_ledger_row()`, `_read_dispatches()`,
  `_forge_pr_lookup()`, `LEDGER_COLUMNS`.
- `fleet.db` tables `dispatch_phase`, `review`, `review_attempt`,
  `lane_run`, `session`, and views `dispatch`, `dispatch_session`.
- `config/impl-bounds.conf`, `config/review-bounds.conf`, bin/orchestrator
  `dispatch_review()`.
- operator/intakebot `lab/file.py:298` for the marker. That is a cross-repo read,
  so add a call-site comment naming the repo, path and commit.
- Lynceus `api/lynceus/plans.py` is the consumer. Keep its current fields
  stable.
