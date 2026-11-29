---
id: 0227-a-repository-names-its-own-tests-contexts
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-config", "bin/fleet-watch", "tests/test_fleet_config.py", "tests/test_main_health.py", "docs/plan-dispatch.md", "docs/declared-behaviour.md", "docs/declared-behaviour/fleet-config.md", "docs/declared-behaviour/fleet-watch.md", "plans/0227-a-repository-names-its-own-tests-contexts.md"]
depends_on: []
---

# A repository names its own tests contexts, and a cancelled run is not a red

## 1. Goal

`fleet-watch` reads `main`'s test state in a repository whose tests run under
contexts that do not start with `CI / tests`, once the owner has named those
contexts for it with `fleet-config`, and a cancelled run is no longer read as
a red `main` in any repository.

## 2. Deliverables

The owner chose a per-repository setting (2026-11-15), over renaming CI jobs
in eight repositories or leaving the gap. Removing the fleet-wide key
`main_tests_context_prefix` was offered with it and was not approved, so this
plan removes nothing: that key keeps its name, its meaning and its default.
The owner's answer covered that choice only. The cancelled-run rule (D4) and
the next-cycle rule (D3) were put to the owner with it and are this plan's
proposal. The every-prefix rule (D2) and the page for a state that does not
settle (D5) came from the review of this plan.

### What is true on `main` today (measured on opshost, 2026-11-15)

- A context is a tests context when its name starts with
  `main_tests_context_prefix` (`main_tests_prefix()`, default `CI / tests`).
  The key is fleet-wide and has never been set. `fleet-watch` reads no
  repo-scoped key.
- Of the 44 repositories with a `dispatch` line in `config/repos.conf`, 5
  have a state file that reads `green` and 39 read `none`, which pages
  nothing and holds nothing.
- 8 of the 39 run tests or build checks on every push to `main`, under other
  names. None of the workflows that post them has a `paths` filter.

  | repository | contexts on `main` |
  |---|---|
  | ares | `CI / eternalcore (push)`, `CI / app-compiles (push)` |
  | bakeoff-ongoing | `sbx-lint / skill-lint (push)` |
  | intakeapp | `CI / mac-tests (push)`, `CI / core-ios (push)`, `CI / ios-app (push)` |
  | devicerepo | `ci / scenarios (native) (push)`, `ci / firmware (all envs) (push)`, `ios-ci / ios (compile, unsigned) (push)` |
  | deployplane | `CI / kit (push)` |
  | requests-intake | `CI / unit (push)`, `CI / integration (push)` |
  | swim-time | `App Tests / test (push)` |
  | techne | `skills / skills (push)` |

- Of the other 31, 7 run their tests on pull requests only, so `main` carries
  no test result, and 24 have no test run to watch. This plan changes nothing
  for them.
- What the gap has cost since the gate went live on 2026-10-29: techne's
  `skills / skills` was red on `main` from 2026-10-29T11:11Z to
  2026-10-30T04:00Z. Nothing paged and nothing was held.
- A cancelled run posts the status `failure` with the description
  `Has been cancelled`. Walking each of the 44 as the watcher does (`main`'s
  first-parent line, at most 50 commits), 50 commits carried a failing
  status. On 16 of them every failing status was a cancelled run: 13 on
  devicerepo, 2 on swim-time, 1 on ares. None was in the five repositories the
  gate reads today.
- On 9 commits in ares, intakeapp, devicerepo and requests-intake, the forge
  posted every context of the push as `pending` within two seconds of the
  first one, across separate workflows as well as within one, and the first
  success came at least eight seconds after that.
- A cancelled commit decides `main`'s state only when nothing newer carries a
  tests context: when the tip is read in those first seconds (issue #1182),
  or when the newest run is cancelled and nothing is pushed after it. Today's
  rule then reads it `red`: at 13 of devicerepo's 47 commits, taking each as the
  newest one with a status, where no test failed.
- Replayed over those walks with the contexts above and D2's rule, all eight
  repositories read `green` at their tip.
- `none` is a settled state: a tip recorded `none` is not read again until
  `main` moves. ares's tip is from 2026-10-07.

### D1. `main_tests_contexts`, a repo-scoped key (`bin/fleet-config`)

`REPO_SETTINGS` gains `main_tests_contexts`.

- **Value.** One or more context-name prefixes separated by `|`, for example
  `ci / scenarios|ci / firmware|ios-ci / ios`. The validator splits on `|`,
  strips each piece, and returns the pieces joined by `|` in the order given.
  That string is what is stored. Before any write it refuses: a value that is
  not a string; an empty piece; a carriage return or a newline; the same
  piece twice; more than 8 pieces; a piece longer than 100 characters. The
  largest value needed today is three prefixes of at most 21 characters.
- **`parse_main_tests_contexts(value)`** returns the list of prefixes from a
  stored value, as `parse_lane_run_cap` does for its key.
- **One layer.** The repository's own row. The `default` layer is refused for
  this key, because `main_tests_context_prefix` is the fleet-wide setting.
  `default_values` is the empty tuple, and `_check_layer_value` refuses every
  value for the `default` layer of a key whose `default_values` is present
  and empty. Today an empty tuple skips that check, so the check itself
  changes. The refusal names `main_tests_context_prefix`. It applies in the
  places `_check_layer_value` already guards for `autonomy` and
  `intakebot_filing`: `set ... --repo default` exits 1 before any write, a
  `default` row found in the table makes `resolve_repo_setting` raise
  `ReadFailed`, and a replayed event that would write one is skipped.
- **No built-in value.** `builtin` is `None`. With no row,
  `resolve_repo_setting` returns `(None, "builtin", "builtin", None)`, `get`
  prints `main_tests_contexts = unset  [builtin]` and exits 0, and
  `get --json` carries `"value": null`. For that, the repo branch of
  `cmd_show` prints `unset` for a `None` value, as its fleet-key branch
  already does. No other repo key resolves to `None`.
- `set`, `unset`, the change row, the `fleet-setting-changed` event with
  `repo` in its detail, and the rebuild from the ledger work as they do for
  the other repo keys, through the code paths those keys already use.
- The module docstring's repo-key section names the key.

### D2. The watcher reads it (`bin/fleet-watch`)

- **A repository's prefixes** for a cycle are the parsed
  `main_tests_contexts` value of its own row. With no row they are the one
  prefix `main_tests_prefix()` returns today. A repository's own value
  replaces the fleet-wide prefix for that repository. It is not added to it.
- `_tests_state`, `read_main_health` and `_red_commit_still_red` take the
  list. A tests context is a context whose name starts with any prefix in it.
  The walk itself does not change: the newest commit that carries any tests
  context decides, and `red_since` is found as it is today.
- **Green needs every prefix.** That commit reads `green` only when every
  prefix matches at least one context on it and every tests context on it
  succeeded. When it carries a tests context but none for some prefix, and
  no failure, it reads `running`: it is read again each cycle and is never
  settled as green. With one prefix this is today's rule. The rule is for
  the deciding commit only: the walk back for `red_since` still stops at the
  first older commit whose tests contexts all succeeded, so a commit from
  before a job existed ends a red run as it does now.
- **When the settings read fails** (`resolve_repo_setting` raises
  `ReadFailed`), the watcher uses the `prefixes` recorded in the
  repository's state file (D3) when the record has them, and the fleet-wide
  prefix when it does not. If the database file exists, the failure is
  reported on stderr once per cycle, not once per repository. If the file
  does not exist, nothing is reported.

### D3. A changed value is read on the next cycle

- The state file gains `prefixes`: the list the record's `state`, `sha`,
  `failing` and `red_since` were read with. Its value changes only with a
  walk that completed: a walk that reads `unknown` keeps the earlier record
  and its earlier `prefixes`, so the walk is tried again.
- An unchanged tip is settled only when, besides today's conditions, the
  repository's prefixes for this cycle equal the record's `prefixes`. The
  comparison is made before the re-read of a red commit. When they differ the
  walk runs, as it does for a moved tip, and the paging and hold rules apply
  to its result as they are.
- When the walk ran only because the prefixes changed and it reads
  `unknown`, the record is left exactly as it was and the walk is tried again
  on the next cycle. A `red` record so stays `red` and held while the forge
  cannot be read.
- A record with no `prefixes` field was written before this plan. It is read
  as recorded with the fleet-wide prefix, so the first cycle after this lands
  walks nothing it would not have walked before. The field is added, holding
  that prefix, the next time the record is written.
- No other field changes its name. `failing` changes only as D4 says: it no
  longer names a cancelled context.

### D4. A cancelled run is not a failure

- A tests context is *cancelled* when its status is `failure` or `error` and
  its description, stripped and compared without regard to case, is exactly
  `Has been cancelled`. The text is one named constant in `bin/fleet-watch`.
- `_tests_state` counts a cancelled context neither as failing nor as a
  success. A commit whose tests contexts are successes and cancellations
  reads `running`. A commit with a cancelled context and a real failure reads
  `red`, and `failing` names only the real failure.
- This holds in every repository, under the fleet-wide prefix as well.
- A cancelled run never finishes by itself, so its commit stays `running`
  until `main` moves or the run is re-run. D5 is what gets that noticed.

### D5. A state that does not settle is noticed

- When a repository has read `running` at the same tip for more than six
  hours, `fleet-watch` pages once: `Main tests not finished`, with the
  repository, the commit, and what is unfinished there (the contexts that
  are pending or cancelled, and the prefixes with no context), read from the
  commit at that moment.
- A repository that has a value of its own and has read `none` at the same
  tip for more than six hours gets the same page once, saying that no
  context on `main` matches its prefixes. A repository with no value of its
  own never does: 31 would otherwise page.
- The bound is the one the `unknown` page already uses
  (`MAIN_UNKNOWN_PAGE_SECS`). There is no new setting. The clock starts when
  the state is first read at that tip, and is cleared when the tip moves or
  the state is anything else. A page that did not deliver is tried again on
  the next cycle, as the other pages are.
- It holds nothing: `main_hold` does not change.

### D6. Specs

- `docs/plan-dispatch.md`, section "A red main is seen, and does not spread":
  what a tests context is (the repository's own prefixes, else the fleet-wide
  one), the every-prefix rule, the cancelled rule, D5's page, the settled
  rule with `prefixes`, the new field of the state file, and
  `main_tests_contexts` in the "Keys" paragraph with one example and the
  fact that it has no `default` layer. It also states the key's limit: with
  several prefixes the newest commit that carries any of them decides for
  all of them, and it reads `green` only with all of them. So a repository
  lists only contexts that run on every push to `main` that runs any of
  them.
- The `bin/fleet-config` entry of the declared-behaviour document: the
  repo-scoped form as this key uses it (`--repo <owner/repo>` on `get` and
  `set`, `unset`, the refusal of `--repo default`, what `get` prints with no
  row, and the exit codes).
- The `bin/fleet-watch` entry of the declared-behaviour document: that it
  reads the per-repository setting read-only and what it does when that read
  fails, D5's page beside the pages it already sends, and the main-health
  state file with its fields, `prefixes` among them.

No HTTP route or screen changes.

## 3. Boundaries

- **Do not remove, rename or re-default `main_tests_context_prefix`**,
  because the owner was asked whether to remove it and has not said yes. It
  stays the prefix of every repository that has no value of its own, and its
  existing tests stay as they are.
- **A repository's own value replaces the fleet-wide prefix; do not join the
  two**, because the owner must be able to stop counting a context in one
  repository, and joined with the fleet-wide prefix that prefix could never
  be dropped there.
- **Refuse the `default` layer for this key; do not leave `default_values`
  unset**, because a `default` row would take the place of
  `main_tests_context_prefix` for every repository without a row of its own
  while `fleet-config get main_tests_context_prefix` still showed its own
  value as if it were in force: two fleet-wide sources that can disagree.
  An empty `default_values` tuple does not refuse anything today
  (`_check_layer_value` tests it for truth), so D1 changes that test.
- **Count a cancelled context as not finished; do not skip its commit**,
  because skipping makes a red commit whose re-run was cancelled read as the
  older green commit below it: the hold would lift and `Main is green` would
  page with nothing fixed. Counted as not finished, that commit reads
  `running` after `red` and the hold stays. A tip read before its own
  statuses are posted, on top of a commit whose run the new push cancelled,
  also reads `running` and is read again on the next cycle. Today's rule
  records that tip `red` and afterwards re-reads only the cancelled commit,
  so it stays `red` until `main` moves or that run is re-run. One case is
  given up, knowingly: a tip whose run was cancelled, on top of a real red
  that no cycle had recorded, reads `running` and not `red` until `main`
  moves or D5 pages. Today's rule sees it only because it reads every
  cancellation as a failure.
- **Match the cancelled description exactly, from one constant**, because a
  looser match (`cancel` anywhere in the text) would let a real failure
  whose text mentions a cancellation read as no failure. If the forge words
  it differently one day, cancelled runs read `red` again, which pages and
  holds: the safe direction, and the page names the context.
- **Do not settle a commit green on part of the prefixes, and do not fill
  the missing part from an older commit**, because a workflow that never
  started, a renamed job or a status posted late would then read as a pass
  (review round 2), and an older commit's green says nothing about a context
  that has stopped running.
- **Do not track each prefix's own newest result**, because every push to
  `main` in the eight repositories runs all of that repository's contexts
  (none of their test workflows has a `paths` filter), and tracking them
  apart rewrites the walk, `red_since` and the red re-read that pull request
  #1523 changed, whose follow-ups are still open in issue #1524. D6 records
  the limit instead.
- **When the settings read fails, never fall back to the fleet-wide prefix
  for a repository whose record names other prefixes**, because one failed
  read would then read devicerepo with `CI / tests`, find `none`, and drop a
  red hold for that cycle. That is the fail-open pull request #1523 closed
  for status reads.
- **Do not loosen `resolve_repo_setting`**, because `review_bar` and
  `autonomy` rely on a failed read being an error (plan 0085 D1). The
  fallback in D2 is the watcher's, for this key only.
- **Do not walk every repository on the first cycle after this lands**,
  because 39 repositories read `none` and a `none` walk reads the status of
  every commit it visits: 1,071 status reads in one cycle, as measured. D3's
  rule for a record with no `prefixes` field is what prevents it.
- **Set the key for no repository: not in code, not in a migration, not
  against the live `fleet.db`**, because which contexts count is the owner's
  choice for each repository (the handoff lists the commands), and the tests
  use a temporary `FLEET_DB`.
- **Add one field to the state file, rename none, and do not edit
  `bin/orchestrator`**, because the orchestrator reads `state`, `failing`,
  `red_since` and `written_at` from that file for the inherited-red wait.
  The one change it sees is D4's: `failing` no longer names a cancelled
  context, so a pull request that fails a context which is only cancelled on
  `main` gets the fix round instead of the wait. Its comparison of context
  names is a separate change (handoff).
- **Match a prefix from the start of the context name, as today; do not
  strip or match the trailing `(push)` or `(pull_request)`**, because on
  `main`'s first-parent line the contexts are the push ones, and the suffix
  matters only to the orchestrator's comparison, which this plan leaves
  alone.
- **Do not take the context list from branch protection**, because only 5 of
  the 44 repositories require any status context, and eunomia's own rule
  requires only `eunomia/deps` and `eunomia/meeting`.
- **Do not count every context except a deny-list**, because uploads and
  deploys post statuses too: pr-proxy's `TestFlight / testflight` failed 13
  of the 24 runs in its walk and would hold dispatch there.
- **No environment variable for the new key**, because no repo-scoped key
  has one, and a second source would let a plist disagree with the table the
  owner sets.
- **Add D5's page and change no other page; leave the hold rules and
  `MAIN_WALK` as they are**, because this plan changes which contexts are
  read and when a commit counts as green, not what a settled state does.
- **Do not hold dispatch on a state that has not settled**, because
  `running` is the normal state for minutes after every merge, and holding
  on it would stop dispatch after every push. D5 pages instead.
- **If plan 0221 has split the declared-behaviour document, edit
  `docs/declared-behaviour/fleet-config.md` and
  `docs/declared-behaviour/fleet-watch.md`**, because 0221's reader reports a
  gap when both layouts exist. Never create the layout that is not on
  `main`.

## 4. Definition of done

**Tests in `tests/test_fleet_config.py`** (a temporary `FLEET_DB`) prove:

- `set main_tests_contexts ' ci / scenarios | ci / firmware ' --repo
  operator/x` stores `ci / scenarios|ci / firmware`, `get --json` returns it
  with layer `repo`, and `parse_main_tests_contexts` gives the two prefixes;
- each refusal in D1 exits 1 and writes nothing, and a refused first `set`
  creates no database file;
- with no row, `get` prints `unset` and exits 0 and `get --json` carries
  `"value": null`, and `unset` returns a repository to that;
- `set main_tests_contexts X --repo default` exits 1, names
  `main_tests_context_prefix` and creates no database file; a `default` row
  written behind the CLI makes `get` exit 1 for a repository with no row of
  its own; `autonomy` and `intakebot_filing` still accept their one allowed
  `default` value, and `review_bar` any valid one;
- a change emits one `fleet-setting-changed` event with
  `REPO_EVENT_DETAIL_KEYS`, and the row is rebuilt from the ledger when
  `fleet.db` is deleted;
- a stored value that no longer validates makes `get` exit 1;
- `main_tests_context_prefix` still gets, sets and defaults as before.

**Tests in `tests/test_main_health.py`** (the `MainForge` stub gains an
optional description for each status; the setting is written to a temporary
`FLEET_DB` through `bin/fleet-config`'s own functions) prove:

- with `ci / scenarios|ci / firmware` set for the repository: a failing
  `ci / firmware (all envs) (push)` reads `red`, `failing` names it, one
  page is sent and dispatch is held; both succeeding reads `green`; a
  failing `CI / tests (push)` on the same commit is not counted;
- with the same value: a tip that carries only a successful
  `ci / scenarios (native) (push)` reads `running` and is read again; when
  `ci / firmware (all envs) (push)` then fails on that unchanged tip, the
  next cycle reads `red`, pages and holds; when it succeeds instead, the
  next cycle reads `green`. After a `red`, such a tip keeps the hold;
- a repository with no value reads as today, and every existing case in the
  file passes unchanged;
- a tip settled `none`, then a value set: the next cycle walks and records
  the new state and `prefixes`, and the cycle after it reads no status;
- a record with no `prefixes` field and no value set reads no status on an
  unchanged settled tip, and gains the field;
- a `red` record under one value, then a different value: the walk runs
  without the red commit being re-read first;
- the same change of value with the walk reading `unknown`: the record is
  unchanged, the hold stays, and the next cycle walks again;
- a failed settings read (a `fleet.db` that is not a database) with a `red`
  record whose `prefixes` are the repository's own: the record stays `red`,
  the hold stays, and two repositories in one cycle produce one stderr line;
  the same failure with no record reads under the fleet-wide prefix; with no
  database file nothing is written to stderr;
- cancelled: `failure` with `Has been cancelled` and no other failure reads
  `running`, sends no page and holds nothing on a `main` that was green; the
  same beside a real failure reads `red` and `failing` leaves the cancelled
  context out; ` has been CANCELLED ` is cancelled; `Failing after 3s
  (cancelled upstream)` is a failure; a `red` tip whose re-run is cancelled
  stays held; a tip with no status yet on top of a cancelled commit reads
  `running`, then the tip's own result on the next cycle;
- one cancelled case under the fleet-wide prefix, with no value set;
- D5: `running` at one tip for more than six hours pages once, naming the
  prefix with no context, and not again; a moved tip starts the clock again;
  a repository with a value of its own that reads `none` for six hours pages
  once, and one with no value of its own never does; a page that did not
  deliver is tried again on the next cycle;
- a walk shaped like devicerepo's on 2026-11-15, newest first: a commit with
  all three contexts successful, on a commit with `ci / scenarios (native)
  (push)` successful and `ci / firmware (all envs) (push)` cancelled, reads
  `green` at the tip.

Remove, one at a time, the every-prefix rule, the cancelled rule, the
`prefixes` comparison in the settled check, and the recorded-prefixes
fallback on a failed read, and show a test fails for each.

**Shared suites.** `tests/test_fleet_config.py`, `tests/test_main_health.py`,
`tests/test_fleet_watch.py`, `tests/test_declared_behaviour.py` and
`tests/lane/test_0144_cli_contract.py` pass.

## 5. Handoff

- The stored form of a value and what `get` prints with no row, for anyone
  who scripts the key.
- Whether plan 0221 had split the declared-behaviour document, and which
  files were edited.
- Any cancelled-run description other than `Has been cancelled` met in a
  fixture or a log while building this.
- For the owner, repeated in the pull request body. Once the eunomia pin has
  the commit that builds this plan, these turn the gate on for the eight
  repositories.
  Each value is the owner's to change: they count compile-only checks, and
  they leave out TestFlight uploads, deploys and `Plans / lint`.

  ```
  fleet-config set main_tests_contexts 'CI / eternalcore|CI / app-compiles' --repo operator/ares
  fleet-config set main_tests_contexts 'sbx-lint / skill-lint' --repo operator/bakeoff-ongoing
  fleet-config set main_tests_contexts 'CI / mac-tests|CI / core-ios|CI / ios-app' --repo operator/intakeapp
  fleet-config set main_tests_contexts 'ci / scenarios|ci / firmware|ios-ci / ios' --repo operator/devicerepo
  fleet-config set main_tests_contexts 'CI / kit' --repo operator/deployplane
  fleet-config set main_tests_contexts 'CI / unit|CI / integration' --repo operator/requests-intake
  fleet-config set main_tests_contexts 'App Tests / test' --repo operator/swim-time
  fleet-config set main_tests_contexts 'skills / skills' --repo operator/techne
  ```

  Within one watcher cycle each repository's state file carries `prefixes`
  and reads `green`, `red` or `running`, where it read `none`. Name a
  context only once it has run on `main`'s tip: until every named context
  is there the repository reads `running`, and D5 pages after six hours.
- Not built here, each a possible follow-up:
  - the orchestrator's inherited-red wait compares context names exactly. In
    ares, bakeoff-ongoing, requests-intake, swim-time and devicerepo's `ci`
    workflow a pull request's checks carry `(pull_request)` names, which
    `main` never has, so the wait does not start there and the fix round
    runs, as it does today. After D4, a context that is only cancelled on
    `main` is no longer in `failing` either, which that comparison reads;
  - each prefix's own newest result (section 3);
  - the seven repositories that run tests on pull requests only need their
    workflow to run on a push to `main` as well. intakebot's job is already
    named `CI / tests`.

## 6. Resources

- `bin/fleet-watch`: `main_tests_prefix`, `_tests_state`,
  `read_main_health`, `_red_commit_still_red`, `main_health`,
  `_MAIN_SETTLED`, `_write_main_health`.
- `bin/fleet-config`: `REPO_SETTINGS`, `_validate_lane_run_cap` and
  `parse_lane_run_cap` (the precedent for a delimited value),
  `resolve_repo_setting`, `ReadFailed`, `cmd_show`.
- Plan 0144 and `docs/plan-dispatch.md`'s section for it. Pull request #1523
  (the re-read of a red commit) and issue #1524 (its follow-ups). Issue
  #1182 (plan 0144's follow-ups, among them a tip read before its status is
  posted).
- Shared with in-flight plans: plan 0193 (pull request #1480, open) leases
  `bin/fleet-watch` and `bin/fleet-config`, and plan 0220 (pull request
  #1502, open) leases `docs/declared-behaviour.md`, which plan 0221 will
  split. fleet-watch's overlap hold (plan 0171) keeps this plan behind them.
  No edge is declared for it.
- No services, no simulator slots.
