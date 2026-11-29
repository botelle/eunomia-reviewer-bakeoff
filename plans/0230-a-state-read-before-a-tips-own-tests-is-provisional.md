---
id: 0230-a-state-read-before-a-tips-own-tests-is-provisional
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-watch"
  - "bin/fleet-merge"
  - "tests/test_main_health.py"
  - "tests/test_main_health_provisional.py"
  - "tests/test_fleet_merge_provisional.py"
  - "docs/plan-dispatch.md"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-watch.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "plans/0230-a-state-read-before-a-tips-own-tests-is-provisional.md"
depends_on:
  - "0227-a-repository-names-its-own-tests-contexts"
  - "path:tests/test_fleet_merge_main_state.py"
repairs: [0144-a-red-main-is-seen-and-does-not-spread:scope]
---

# A test state read before a new tip's own tests exist is provisional: fleet-watch reads it again, and mergebot does not merge on it

## 1. Goal

When `fleet-watch` takes `main`'s test state from an older commit because the
new tip carries no tests status yet, it marks that state provisional and reads
`main` again each cycle until five minutes after it first saw that tip, and
mergebot does not merge on a provisional `green`.

## 2. Deliverables

### What is true on `main` today (checked 2026-11-15 at `3019293`)

- `read_main_health` walks `main`'s first-parent line from the tip to the
  newest commit that carries a tests context. A commit with none is passed
  over (`_tests_state` returns no state). That is how a plan-only merge is
  skipped (plan 0144 D1).
- A code merge also carries no tests status for its first seconds. On
  `operator/eunomia` the first `CI / tests` status appears 3 to 17 seconds
  after the commit lands (median 7, the last 30 code commits on `main`).
- `main_health` does not walk again while the tip is unchanged and its state
  is `green`, `red` or `none` (`_MAIN_SETTLED`). A `red` tip gets one status
  read of its red commit (pull request #1523).
- So a read that lands in those seconds records the older commit's state for
  the new tip and keeps it until `main` moves again. The record shows it only
  as a `sha` that is not the `tip`, which is also what a plan-only tip looks
  like. With a cycle of about 133 seconds, that is roughly one code merge in
  twenty. `_service_wakes` also calls `main_health` outside the cycle when a
  merge wakes a plan.
- What follows from it: a red `main` is not paged and does not hold dispatch
  until something else merges (issue #1182, open since 2026-10-28); a fix
  that lands on a red `main` and is read too early leaves the hold in place
  after it passes; and, once plan 0228 is built, mergebot's check
  `11 main state` passes on a `green` that says nothing about the tip (review
  8591 on pull request #1532).
- Issue #1524 records the same gap from the other side: the per-cycle
  re-read of a red tip checks only the recorded red commit, so a newer commit
  that gains a passing tests context while the tip is unchanged does not lift
  the hold.
- The three red runs paged since 2026-10-29 were each paged two to five
  minutes after the failure, so the early read is not the usual case. A
  missed one leaves no trace: the record keeps no history.
- The owner's hint on pull request #1532 has plan 0228 cover mergebot's own
  merges: after one, `green` passes only when the record's `sha` is that merge
  commit. A merge by anyone else is not covered.

### D1. fleet-watch marks an inherited state on a young tip, and reads it again

Two fields join the main-health record:

- `tip_seen_at`: when `fleet-watch` first recorded this `tip`, in epoch
  seconds like `written_at`. It is set when a read records a tip other than
  the one in the record, and kept while the tip is unchanged. An `unknown`
  read changes it only if it read a different tip; one that could not read
  the tip at all leaves it alone.
- `provisional`: `true` or `false`, written on every write.

A walk's result is **inherited** when its state is `green` or `red` and its
`sha` is not its `tip`. An inherited result from a walk made less than five
minutes after `tip_seen_at` is written with `provisional: true`. Every other
result is written with `provisional: false`: a state decided at the tip
itself, `running`, `none`, `unknown`, and an inherited result from a walk made
five minutes or more after `tip_seen_at`.

A record with `provisional: true` is not settled. The next read walks `main`
again even though the tip is unchanged. For a `red` record that walk takes
the place of the one status read of the red commit that pull request #1523
added. So:

- a code tip read too early is walked again next cycle, reads `running` at
  the tip once its status exists, and then `green` or `red` as today, with the
  pages and the hold that follow from those;
- a plan-only tip is walked again until one walk is made five minutes or more
  after it was first seen. That walk still finds no tests context on it, the
  record becomes `provisional: false`, and later cycles read nothing, as
  today.

The five minutes are measured from `tip_seen_at`, not from the commit's date,
and are a constant in `bin/fleet-watch` with the measurement above in its
comment.

Nothing else reads the flag in `fleet-watch`. The dispatch hold, the pages,
`completed` and `red_since` are computed from `state` exactly as before.

A record written before this plan has neither field. On the first cycle that
reads it, it gains `tip_seen_at` as of that cycle, and an inherited `green` or
`red` in it is written `provisional: true`, so it is walked again until five
minutes have passed. A `none` record and one decided at its tip only gain the
two fields.

### D2. mergebot does not merge on a provisional `green`

In check `11 main state` (plan 0228), a usable record for `main`'s current tip
whose `state` is `green` and whose `provisional` is `true` does not pass. It
reports:

`main's state is provisional: fleet-watch has not read the new tip's own tests yet`

It is one more kind of reason for that check's once-per-kind logging, and it
does not page. `red`, `running` and `unknown` keep their own reasons whatever
the flag says, and `none` passes as before.

A record with no `provisional` field is read as not provisional.

### D3. Docs

- `docs/plan-dispatch.md`, in the section on `main`'s test state: what an
  inherited state is, why a young tip makes it provisional, the five minutes
  and what they are measured from, the two fields, and that the flag changes
  no page and no hold.
- `docs/fleet-merge.md`: the new row in check `11 main state`'s table.
- The declared-behavior entries of `bin/fleet-watch` (the two fields and the
  extra walks) and `bin/fleet-merge` (the refusal and its reason).

No HTTP route or screen changes.

## 3. Boundaries

- **Do not record a young tip as `running` instead of adding the flag.** It
  would need no change in mergebot, but `bin/orchestrator` starts its
  inherited-red wait only when the record's `state` is `red`. For five
  minutes after every merge onto a red `main` it would read `running`, take
  the red for the pull request's own, and run the fix round plan 0144 D4
  exists to prevent. It would also report tests as running on a plan-only
  commit that has none.
- **Do not let `provisional` hold dispatch or change a page.** A provisional
  `green` after `green` is the state of every repository for the minutes
  after every merge. Holding on it would stop dispatch after each one, and
  plan 0227 §3 already says not to hold on a state that has not settled.
- **Do not measure a tip's age from its commit date.** A rebase or
  fast-forward merge puts commits on `main` whose dates are older than their
  arrival, and a young tip would look old. `tip_seen_at` is never earlier
  than the arrival.
- **Do not ask the forge whether a workflow run exists for the tip to shorten
  the wait.** The run is created by the same event that posts the status, so
  it is late in the same seconds, and it would add a forge read per
  repository per cycle.
- **Do not add a `fleet-config` key for the five minutes.** The owner chose
  the number on 2026-11-15. It is about seventeen times the slowest status
  seen, and nobody has asked to tune it. A key is a production surface, and `bin/fleet-config`
  is leased by two other plans.
- **Do not walk an old tip again.** Once a walk made five minutes or more
  after `tip_seen_at` has found no tests context on the tip, the record is
  settled as it is today. Re-reading every unchanged tip every cycle is the
  cost the cache by tip exists to avoid (pull request #1523), and a status
  that first appears later than that is issue #1524's to decide.
- **Do not walk a `none` record again for this.** Nothing in it is inherited,
  38 of the 44 watched repositories read `none`, and a walk there is up to 50
  status reads.
- **Do not change `bin/orchestrator`.** Its wait fails open by design and
  reads `state`, `failing`, `red_since` and `written_at`, none of which this
  plan changes. A provisional `green` can start its merge of `main` a cycle
  early; the pull request's own CI then decides, as it does today.
- **In mergebot, read the flag only for `green`, and read a missing flag as
  `false`.** `bin/fleet-merge` starts fresh every minute and has the new code
  as soon as the pin advances. The resident `fleet-watch` restarts itself
  only once nothing it launched is running (plan 0040), which can be hours,
  and until then its records carry no flag. Refusing on a missing flag would
  stop every merge for that long. The owner chose this on 2026-11-15.
- **Do not remove the own-merge condition the owner's hint added to check
  `11 main state`.** It is what covers mergebot's own merges during that
  restart window, and it costs nothing afterwards.
- **Do not change what a tests context is, the every-prefix rule, the
  cancelled rule or the settled comparison of `prefixes`.** Those are plan
  0227's, built just before this plan. The provisional rule is one more
  condition on "settled" and one flag on a walk's result.
- **Put the new tests in `tests/test_main_health_provisional.py` and
  `tests/test_fleet_merge_provisional.py`. In `tests/test_main_health.py`
  change only the cases the new rule changes**, such as the one that expects
  an unchanged tip with an inherited state to read nothing on the next cycle.
  Plans on the same program keep their tests in files of their own so that
  they can run one after another without a test-file conflict.
- **No test may read the real fleet directory, the real forge or the real
  token helper, and none may sleep for the five minutes.** The suite runs on
  opshost, where the real record exists and answers. Move the clock the tests
  read instead.
- **Do not split the change to keep it out of the owner's hands.** Both
  programs are on mergebot's `ENFORCING` list, so the pull request is the
  owner's merge (ADR-0019 §4).
- **If plan 0221 has split the declared-behavior document, edit
  `docs/declared-behaviour/fleet-watch.md` and
  `docs/declared-behaviour/fleet-merge.md`**, because 0221's reader reports a
  gap when both layouts exist. Never create the layout that is not on `main`.

## 4. Definition of done

- `python3 -m pytest tests/test_main_health_provisional.py tests/test_fleet_merge_provisional.py tests/test_main_health.py tests/test_fleet_merge_main_state.py tests/test_fleet_merge.py -q`
  passes with `pytest-randomly`.
- `tests/test_main_health_provisional.py`, with the forge stubbed as
  `tests/test_main_health.py` stubs it, covers each of these:
  - a code tip with no status at the first read: the record reads `green`
    from the older commit with `provisional: true`. The next cycle walks
    again with the tip unchanged. Once the tip carries a pending tests
    context the record reads `running` at the tip, `provisional: false`.
    When that context fails it reads `red` and the red page is sent once,
    with no push to `main` in between;
  - a plan-only tip: `provisional: true` at the first read; a walk made five
    minutes or more after `tip_seen_at` writes `provisional: false`; the
    cycle after that reads no status;
  - a walk made less than five minutes after `tip_seen_at`, as a wake can
    cause, leaves `provisional: true`;
  - on a red `main`, a fix read too early: `red` from the older commit,
    `provisional: true`, the hold kept. After the fix's run passes the record
    reads `green` at the tip, the hold lifts and the green page is sent once;
  - a state decided at the tip, `running`, `none` and `unknown` are written
    `provisional: false`, and a `none` record is not walked again;
  - `tip_seen_at` is set when the tip changes, and kept across cycles and
    across an `unknown` read while it does not;
  - a provisional `green` after `green` sends no page and holds no dispatch;
  - a record with neither field: an inherited `green` gains both and is
    walked again; a `none` record gains both and is not.
- `tests/test_fleet_merge_provisional.py`, with the doubles in
  `tests/test_fleet_merge.py`, covers each of these:
  - a fresh `green` record for `main`'s tip with `provisional: true`: neither
    a `src` nor a `tests` pull request merges, the report names check
    `11 main state` and the provisional reason, and nothing pages;
  - the same record with `provisional: false`, and with no `provisional`
    field: the pull request merges;
  - `red`, `running` and `unknown` with `provisional: true` report their own
    reasons;
  - a pull request held first as provisional and then, at the same head, by
    a `running` record logs two lines.
- **Prove the alarm.** In a scratch copy, make each change in turn and show
  the named test failing; record the runs in the handoff:
  - drop `provisional` from the settled condition: the code-tip test fails;
  - measure the five minutes from the commit date: the plan-only test and
    the wake test fail;
  - have mergebot ignore the flag: its first test fails.
- `python3 bin/fleet-plan lint plans/0230-a-state-read-before-a-tips-own-tests-is-provisional.md`
  passes.

## 5. Handoff

- The name and value of the constant, and where the five minutes are
  compared.
- Whether the own-merge condition from the owner's hint was in check
  `11 main state`, and that it is still there.
- Whether plan 0221 had split the declared-behavior document, and which files
  were edited.
- The three prove-the-alarm runs.
- That this closes the MEDIUM of issue #1182 about a tip read before its
  status is posted, and the MEDIUM of review 8591 on pull request #1532. Of
  issue #1524's first LOW it covers a tests context that appears within five
  minutes of the tip being seen; one that appears later is still missed
  until `main` moves.
- For the owner, repeated in the pull request body: `fleet-merge` has the
  new check as soon as the eunomia pin advances. `fleet-watch` writes the two
  fields only after it has restarted itself onto that pin, which waits for
  the orchestrators it launched. Say when
  `~/dev/.fleet/main-health/operator__eunomia.json` first carried
  `tip_seen_at`. After that, mergebot waits up to five minutes and one cycle
  after any merge to a repository with a tests context before it merges
  there.

## 6. Resources

- lease: branch `feat/0230-…`; the paths above.
- `bin/fleet-watch`: `read_main_health`, `_tests_state`, `main_health`,
  `_MAIN_SETTLED`, `_red_commit_still_red`, `_write_main_health`,
  `_service_wakes`, `main_hold`.
- `bin/fleet-merge`: check `11 main state` as plan 0228 builds it.
- `bin/orchestrator`, read-only: `read_main_health`,
  `wait_out_inherited_red`.
- `tests/test_main_health.py` (its forge stub and clock),
  `tests/test_fleet_merge.py` (the doubles and the `env` fixture),
  `tests/test_fleet_merge_main_state.py` (plan 0228's cases).
- Plan 0144 D1 to D4, plan 0227, plan 0228 with the owner's hint on pull
  request #1532, plan 0040 (the watcher's self-restart), pull request #1523,
  issues #1182 and #1524, review 8591.
- No call into another repository is added.
- Shared with other plans: plan 0227 is built first (the edge above). Plan
  0193 (pull request #1480, open) leases `bin/fleet-watch`; plans 0201 and
  0229 (both `ready`) lease `bin/fleet-merge` and `docs/fleet-merge.md`;
  plans 0220 (pull request #1502, open) and others lease
  `docs/declared-behaviour.md`, which plan 0221 will split. fleet-watch's
  overlap hold (plan 0171) orders those. No edge is declared for them. Plan
  0229 puts a title edit before check `11 main state`; this plan adds one
  reason to that check and moves nothing.
- No services, no simulator slots.
