---
id: 0228-mergebot-merges-only-onto-a-green-main
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-merge"
  - "tests/test_fleet_merge.py"
  - "tests/test_fleet_merge_main_state.py"
  - "tests/test_fleet_merge_lane_meeting.py"
  - "docs/fleet-merge.md"
  - "docs/deps-status.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "plans/0228-mergebot-merges-only-onto-a-green-main.md"
depends_on: []
repairs: [0108-mergebot-merges-what-two-reviews-and-the-status-allow:sequencing]
---

# mergebot merges only onto a `main` whose tests are green, and a lane only after its meeting

## 1. Goal

On an autonomous repository, `bin/fleet-merge` (mergebot) merges a pull request
only while `fleet-watch`'s record for `main`'s current tip says its tests are
`green`, or that the repository has no tests context; merges at most one pull
request per repository in a pass; and merges a `tests` pull request only when
the latest `eunomia/meeting` status at its head is `success` and was posted by
the merger account.

## 2. Deliverables

### What is true on `main` today (checked 2026-11-15 at `6d67ff0`)

- `decide_src` runs ten checks and `decide_tests` a shorter list. Neither
  reads `main`'s test state. What they read of `main` is the plan file (check
  2) and the required status contexts (check 8).
- Plan 0108's amendment (pull request #952) added a check that `main`'s test
  state is `green`, and a check of `eunomia/meeting` on a `tests` pull
  request. Plan 0108 was dispatched from the text before that amendment,
  almost three days before the amendment merged, so nothing the amendment
  added is in the code. The pull request that files this plan amends plan
  0108 to say so.
- `fleet-watch` records each repository's test state every cycle (plan 0144
  D1) in `<fleet dir>/main-health/<owner>__<repo>.json`. The record carries
  `state` (`green`, `red`, `running`, `none` or `unknown`), `tip` (`main`'s
  tip when it was read), `sha` (the commit whose tests decided it), `failing`
  and `written_at`. It is rewritten every cycle, whether or not anything
  changed.
- A cycle took a median of 133 seconds over the last 3,141 cycles (2026-11-09
  to 2026-11-15). Eight gaps between cycles were longer than ten minutes, all
  between 11-09 and 11-11.
- Two programs read the record. `fleet-watch` dispatches no plan onto a red
  `main` (plan 0144 D3). `bin/orchestrator` waits out an inherited red (D4),
  and treats a record older than ten minutes as absent. Nothing holds a merge.
- mergebot has merged seven pull requests, all on `operator/eunomia`, none while
  `main` was red. On 2026-11-12 it merged #1464 and, twelve seconds later in
  the same pass, #1450, before the first merge's test run had started.
- Autonomous today: `operator/eunomia` (state `green`), `operator/devicerepo` and
  `operator/intakeapp` (both `none`: their tests contexts are not named
  `CI / tests`, and plan 0227, `ready` and not built yet, is what would give
  them a state).
- `fleet-deps` posts `eunomia/meeting` as the `agent_merger` account on every
  repository the watcher scans (plan 0145). On a lane pull request it is
  `success` only when the lane's tests met the merged implementation at this
  head and all passed, `failure` when the meeting recorded anything else, and
  absent while the lane is unmet. On a pull request with no tests marker it
  is `success`, `not a lane pull request`.
- `decide_tests` never reads `eunomia/meeting` by name (issue #1249). Where
  `main` requires that context (`operator/eunomia`, `operator/devicerepo`), check 8
  asks for `success` from any account. Where it does not
  (`operator/intakeapp`), nothing asks for it. Six of mergebot's seven merges
  were lane pull requests, and each carried `eunomia/meeting` `success` from
  the merger account.

### D1. The main-state check, last before the merge

Each pass, for each autonomous repository, mergebot reads that repository's
record once, before it looks at the repository's pull requests. The path is
the one `bin/fleet-watch`'s `main_health_path` gives; `bin/fleet-merge`
already loads that module read-only. The record is **usable** when it parses
as an object and its `written_at` is at most ten minutes old.

A pull request that has passed every other check, and that mergebot would
therefore merge, is merged only if all of these hold:

- the record is usable;
- the record's `tip` equals `main`'s tip. The tip comes from a branch read
  made for this check (`commit.id`, the field `fleet-watch` reads for the
  same value), after every other check has passed. Check 8's earlier read of
  the same branch is not reused, and neither is a tip read for another pull
  request or another pass;
- the record's `state` is `green` or `none`.

Otherwise it does not merge, and reports check `11 main state` with the
reason:

| record | reason reported | pages |
|---|---|---|
| `red` | `main is red at <sha8>: <failing contexts>` | no |
| `running` | `main's tests are still running at <sha8>` | no |
| `unknown` | `main's test state is unknown` | no |
| `tip` is not `main`'s tip | `main moved to <tip8>; its state is not read yet` | no |
| not usable | `main's test state is not readable (<which>)` | D3 |

`none` is not held: plan 0144 D1 defines it as a repository whose CI has no
tests context, which "pages nothing and holds nothing". Check 8 still requires
that repository's required contexts at the head.

The check applies to both kinds of pull request. In `decide_src` it comes
after `mergeable` and after the owner's-merge decision of plan 0214, so a pull
request that touches a protected path is refused and paged exactly as today,
whatever `main`'s state is. If plan 0201's critical-path check is on `main`
when this is built, the same holds for it.

A refusal here is logged like any other, with one difference. Today a pull
request blocked on the same check at the same head is logged once. For this
check the kind of reason (red, running, unknown, moved, not readable) is part
of what "the same" means, so a pull request first held by a moved tip and then
by a red `main` logs both.

A failed forge read of the tip is an undecidable read and pages as the branch
read in check 8 does today.

One window stays open. `merge_pull` pins the head and nothing pins the base,
so a merge by someone else between this check's branch read and the merge call
is not seen. Making the branch read the last forge read before the call keeps
that window to one request.

### D2. One merge per repository per pass

After a merge succeeds in a repository, mergebot merges nothing else in that
repository in the same pass. Every remaining pull request is still evaluated
as today, so its log line, its markers and the owner's page behave as before.
One that passes every other check is refused at check `11 main state` with the
`main moved` reason.

The next pass reads the record again. `fleet-watch` will have written
`running` for the new tip, then `green` once the merge's own test run passes,
and the next pull request merges then.

### D3. A record that is not usable pages once per repository

When the per-repository read finds no usable record, `fleet-watch` is not
recording that repository. Every pull request that reaches check
`11 main state` in that pass is refused there, and mergebot pages through
`_page_once`, as it does for an unreadable `autonomy`:

- **Title:** `fleet-merge cannot decide`
- **Body:** `<owner/repo>: main's test state is not readable (<no record |
  unparseable record | record <N> minutes old>)`

The rules:

- The page is sent when a pull request is held this way, not because the
  record is unusable. mergebot is not `fleet-watch`'s watchdog.
- One page per repository per episode, however many pull requests are held
  and however many passes it lasts.
- The marker is removed by the first pass whose per-repository read finds a
  usable record, whether or not a pull request reaches the check in that
  pass. A later unusable record is then a new episode.
- While the record stays unusable the marker stays, including through passes
  in which no pull request reaches the check. `once()` removes every marker
  that was not added to `keep` in that pass (`_clear_stale`). Plan 0214's
  marker survives by being added there, and this one needs the same.
- A failed delivery removes the marker, as `_page_once` does today, so the
  next pass retries.

### D4. A `tests` pull request needs its meeting, posted by the merger account

In `decide_tests`, after the reviews check and before check 8, mergebot applies
to `eunomia/meeting` the rule check 7 applies to `eunomia/deps`: the latest
status in that context on the head, whoever posted it, must be `success` and
must have been created by the `agent_merger` account. Otherwise it does not
merge, and reports check `t5 meeting`:

| on the head | reason reported |
|---|---|
| no `eunomia/meeting` status | `no eunomia/meeting status on the head` |
| latest is not `success` | `eunomia/meeting is <state>` |
| latest was created by another account | `eunomia/meeting was created by <login>` |

None of these pages. An absent status is the normal state of a lane that has
not met its implementation yet (plan 0145 D1).

It reads the statuses `decide_tests` already reads for check 8; no forge read
is added. Check 8 itself is unchanged, so where `main` requires
`eunomia/meeting` both checks read it. `decide_src` does not gain this check.

This is the `eunomia/meeting` condition of plan 0108 D1b, and what issue #1249
asks for.

### D5. Docs

- `docs/fleet-merge.md`: check `11 main state` in the `src` list and in the
  `tests` paragraph, with D1's table; one merge per repository per pass; the
  page of D3 under "What it reports"; check `t5 meeting` in the `tests`
  paragraph; and a sentence that while `main` is red the pull request that
  fixes it is the owner's merge. Update the count of `src` checks wherever the
  doc and the module's docstrings state one.
- `docs/deps-status.md`, in the `eunomia/meeting` section: that mergebot's
  `t5 meeting` check is its reader, and the limit issue #1249 records. The
  forge and Minos show the latest status from any account; mergebot accepts
  only the merger account's; and `fleet-deps` compares against its own last
  status, so it does not post over a later one from another account, and such
  a head stays refused until it moves.
- The `bin/fleet-merge` entry of the declared-behavior document: that it reads
  `fleet-watch`'s record of `main`'s test state, read-only; the two refusals
  and their reasons; at most one merge per repository per pass; and the D3
  page.

No HTTP route or screen changes.

## 3. Boundaries

- **Fail closed on `unknown`, a stale record, a missing record and one that
  does not parse. This is the opposite of what `bin/orchestrator` does with
  the same file.** The orchestrator's wait treats all four as "carry on as
  today", because a fix round started by mistake costs a round. A merge cannot
  be taken back. A session that copies `read_main_health` and
  `_main_health_fresh` along with their callers' handling will merge exactly
  when nothing is known.
- **Do not treat a record written for another tip as an answer, however fresh
  it is.** The record is written once per `fleet-watch` cycle. Between a merge
  and the next cycle it still says `green` for the old tip, which is the
  twelve seconds in which #1450 followed #1464.
- **Do not read `main`'s own commit statuses to decide. Read the record.** A
  plan-only merge carries no tests context, so the tip's status is not
  `main`'s health (plan 0144 §3); that is how a red `main` looked green on
  2026-10-16. `fleet-watch`'s walk is the one reading of it, and a second
  reader would disagree with it about re-runs (#1523) and, after plan 0227,
  about cancelled runs and which contexts count.
- **Do not bring back plan 0108's check 11 (the head contains `main`'s tip),
  and do not push to, rebase or update a branch.** ADR-0002 rejected requiring
  a branch to be current with `main`: the only way to make it current is to
  push to it, and a push dismisses both approvals. Six of mergebot's seven
  merges were lane pull requests 13 to 100 commits behind `main`, and nothing
  updates a lane branch. The owner withdrew that check on 2026-11-15.
- **Do not hold a `none` repository.** Plan 0144 says `none` holds nothing,
  and `operator/devicerepo` and `operator/intakeapp` read `none` today. Holding them
  would stop mergebot there until another plan gives them a state. When that
  happens their state becomes `green` or `red` and this check applies with no
  change here. The owner chose this on 2026-11-15.
- **Do not page for `red`, `running`, `unknown` or a moved tip, or for any
  `t5 meeting` refusal.** `fleet-watch` already pages once when `main` turns
  red, once when it turns green, and once when its state has been unknown for
  six hours, and a lane without its meeting is waiting, not broken. A page per
  held pull request would bury the pages that matter (review 3844 on plan
  0108).
- **Do not stop evaluating a repository's remaining pull requests after a
  merge.** `_clear_stale` removes every marker that was not re-added in this
  pass. Skipping the rest would drop their `Ready for your merge` markers, and
  the owner would be paged for the same head again on the next pass.
- **Do not change when the owner's page is sent.** Plan 0214's page tells the
  owner that a protected pull request passes checks 5 to 10, and the owner's
  merge is not bound by `main`'s state. The main-state check is reached only
  by a pull request mergebot would otherwise merge. The owner chose this on
  2026-11-15.
- **Do not add a way to merge onto a red `main`: no flag, environment
  variable or comment token.** While `main` is red the pull request that fixes
  it is the owner's merge, as every unplanned pull request already is
  (ADR-0019 §2), and `fleet-watch` dispatches no plan there (plan 0144 D3). An
  override would be a production surface nobody asked for.
- **Take the ten-minute bound as a constant in `bin/fleet-merge`. Do not load
  `bin/orchestrator` for `INHERITED_RED_MAX_AGE_SECS`.** The orchestrator is
  the module that starts model sessions, and the merger imports nothing that
  calls a model (ADR-0019 §4, plan 0108 §3). Say in a comment that the two
  constants are meant to be equal.
- **Read no record for a critical repository.** mergebot does not touch one at
  all (plan 0108 §3), and the per-repository read comes after the autonomy
  check for that reason.
- **Do not write the record, and do not change `bin/fleet-watch`,
  `bin/fleet-deps`, `bin/orchestrator` or the record's fields.** `fleet-watch`
  is the record's one writer and `fleet-deps` the one poster of
  `eunomia/meeting`. Plan 0227 (`ready`) leases `bin/fleet-watch` and changes
  how the state is derived; it adds one field and renames none, and this plan
  reads only `state`, `tip`, `sha`, `failing` and `written_at`.
- **For `eunomia/meeting`, use check 7's rule, not a second copy of it.** Any
  account with write access can post any context (plan 0108 §3), so a
  `success` from the author's account certifies nothing, and a later status
  from another account has to block as it does for `eunomia/deps`. Two
  hand-written versions of that rule would drift.
- **Do not add the meeting check to `decide_src`, and do not take
  `eunomia/meeting` out of check 8.** On a `src` head the status is
  `fleet-deps`'s "not a lane pull request" `success`, posted so that the
  context can be required on `main` (plan 0145 D2); check 9 is what proves a
  `src` pull request's integration tests. Check 8 keeps reading whatever
  `main` requires, from whichever account, as today.
- **Do not renumber or reword checks 1 to 10 or `t1` to `t4`.** Log readers
  and plan 0214's tests match on the existing names. Removing the `WIP:`
  prefix (issue #995) is not part of this plan: it needs a forge write
  `fleetforge` deliberately does not have.
- **Put the new tests in `tests/test_fleet_merge_main_state.py` and
  `tests/test_fleet_merge_lane_meeting.py`. In `tests/test_fleet_merge.py`
  change only the shared doubles and the data its existing cases need to keep
  passing.** Plans 0201 and 0214 keep their tests in files of their own so
  that plans on the merger can run one after another without a test-file
  conflict. Other test files import the `env` fixture, so the defaults they
  need belong there and in the fake forge: a fresh `green` record for `main`'s
  tip, a tip on the fake branch read, and the merger account's
  `eunomia/meeting` `success` on the existing `tests` pull request cases.
- **No test may read the real fleet directory, the real forge or the real
  token helper.** The suite runs on opshost, where
  `~/dev/.fleet/main-health/operator__eunomia.json` exists and answers. The
  `env` fixture already points `EUNOMIA_FLEET_DIR` at a temporary directory;
  every record a test reads is one it wrote there.
- **If plan 0221 has split the declared-behavior document, edit
  `docs/declared-behaviour/fleet-merge.md`**, because 0221's reader reports a
  gap when both layouts exist. Never create the layout that is not on `main`.

## 4. Definition of done

- `python3 -m pytest tests/test_fleet_merge_main_state.py tests/test_fleet_merge_lane_meeting.py tests/test_fleet_merge.py tests/test_fleet_merge_owner_ready.py -q`
  passes with `pytest-randomly`. Both new files use the fake forge and the
  doubles in `tests/test_fleet_merge.py`.
- `tests/test_fleet_merge_main_state.py` covers each of these:
  - a fresh `green` record for `main`'s tip: a `src` pull request merges, and
    so does a `tests` pull request;
  - `red`, `running` and `unknown`, each fresh and for `main`'s tip: neither
    kind merges, the report names check `11 main state` and the reason, and
    nothing pages;
  - a fresh `green` record whose `tip` is not `main`'s tip: no merge, the
    `main moved` reason, no page;
  - a fresh `none` record for `main`'s tip: the pull request merges;
  - no record, an unparseable record, and a `green` record eleven minutes
    old: no merge, and one page with the D3 title and body;
  - that page is sent once across two passes and across two pull requests
    held in the same repository;
  - with the record still unusable, a pass in which no pull request reaches
    the check keeps the marker: when one reaches it again, nothing more is
    sent;
  - a pass that reads a usable record clears the marker even when no pull
    request reaches the check, so a later unusable record pages again;
  - a failed delivery leaves no marker, and the next pass pages;
  - two pull requests that each pass every other check, in one pass: exactly
    one merge; the other reports check `11 main state` with `main moved`.
    After the record is rewritten `green` for the new tip, the next pass
    merges it;
  - the branch read that supplies the tip is made after the other checks: a
    fake forge whose `main` moves between check 8's read and this check's
    read does not merge;
  - a pull request held first by a moved tip and then, at the same head, by a
    `red` record logs two lines; a third pass with the record still `red` logs
    nothing more;
  - a pull request with a review missing while `main` is `red` reports check
    `6 reviews`, not this check;
  - a pull request touching a protected path, with every other check holding
    and `main` `red`: not merged, reported at check `4 protected paths`, and
    the `Ready for your merge` page is sent as today;
  - a critical repository: no record is read.
- `tests/test_fleet_merge_lane_meeting.py` covers each of these:
  - a `tests` pull request whose latest `eunomia/meeting` status is `success`
    from the merger account merges;
  - with no `eunomia/meeting` status, with a latest `failure`, with a latest
    `pending`, and with a latest `success` from the author's account: no
    merge, check `t5 meeting` with the matching reason, and nothing pages;
  - the merger account's `success` followed by a later `success` from another
    account: no merge;
  - a `main` that does not require `eunomia/meeting`: a `tests` pull request
    without the status still does not merge;
  - a `src` pull request with no `eunomia/meeting` status, on a `main` that
    does not require it, merges: `decide_src` does not ask for it.
- **Prove the alarm.** In a scratch copy, make each change in turn and show
  the named tests failing; record the runs in the handoff:
  - remove the tip comparison: the moved-tip test and the two-in-one-pass
    test fail;
  - make an unusable record pass the check: the no-record test fails;
  - drop the creator comparison from the meeting check: the author's-account
    test fails.
- `python3 bin/fleet-plan lint plans/0228-mergebot-merges-only-onto-a-green-main.md`
  passes.

## 5. Handoff

- Where the branch read that supplies `main`'s tip sits, and what keeps it
  from being reused.
- The marker key of the D3 page and where it is added to `keep`.
- How the meeting check shares check 7's rule.
- Whether plan 0201's check was on `main`, and where check `11 main state`
  sits relative to it.
- Whether plan 0221 had split the declared-behavior document, and which file
  was edited.
- The three prove-the-alarm runs.
- That issue #1249 can be closed once this merges, and that the `WIP:` prefix
  of plan 0108 D1b is still not built (issue #995).
- For the owner, repeated in the pull request body: once the eunomia pin has
  this, mergebot merges nothing in a repository while its `main` is red, while
  its tests are running, or until `fleet-watch` has read `main`'s state after
  another merge there. The pull request that fixes a red `main` is his merge.
  A lane pull request with no `eunomia/meeting` from the merger account is
  never merged, on any repository. Give the first `11 main state` and
  `t5 meeting` lines from `merge.log` once they appear.

## 6. Resources

- lease: branch `feat/0228-…`; the paths above.
- `bin/fleet-merge`: `decide_src`, `decide_tests`, `_handle`, `once`,
  `_first_report`, `_page_once`, `_clear_stale`, `_check_ci`,
  `_check_deps_status`, `_latest`.
- `bin/fleet-watch`, read-only: `main_health_path`, and `main_health` and
  `_write_main_health` for the record's fields.
- `bin/orchestrator`, read-only and not loaded: `read_main_health`,
  `_main_health_fresh`, `INHERITED_RED_MAX_AGE_SECS` (600).
- `bin/fleet-deps`, read-only: `MEETING_CONTEXT`, `_post`, `_own_latest_read`.
- `tests/test_fleet_merge.py` (the doubles and the `env` fixture),
  `tests/test_fleet_merge_owner_ready.py` (imports that fixture).
- Plan 0108 D1a and D1b as amended on 2026-11-15, plan 0144 D1 to D4, plan
  0145 D1 and D2, plan 0214, ADR-0002 "Alternatives considered", ADR-0019 §2
  and §4, the reviews of pull request #952 (5002, 5116, 5117), issues #995,
  #1182 and #1249.
- No call into another repository is added. The token helper call already
  carries its call-site comment.
- Shared with other plans: plan 0201 (`ready`, waiting on its own edges)
  leases `bin/fleet-merge`, `docs/fleet-merge.md` and the merger's
  declared-behavior entry; plans 0220 (pull request #1502, open) and 0227
  (`ready`) lease `docs/declared-behaviour.md`, which plan 0221 will split.
  fleet-watch's overlap hold (plan 0171) orders these. No edge is declared
  for them.
- No services, no simulator slots.
