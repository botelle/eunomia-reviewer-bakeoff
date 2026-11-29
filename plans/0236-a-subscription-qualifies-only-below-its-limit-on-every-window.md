---
id: 0236-a-subscription-qualifies-only-below-its-limit-on-every-window
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-config"
  - "bin/fleet-quota"
  - "tests/test_fleet_quota_qualify.py"
  - "tests/test_fleet_config_subscriptions.py"
  - "docs/auto-quota.md"
  - "docs/quota-gate.md"
  - "docs/declared-behaviour/fleet-quota.md"
  - "docs/declared-behaviour/fleet-config.md"
  - "plans/0236-a-subscription-qualifies-only-below-its-limit-on-every-window.md"
depends_on: []
---

# A subscription qualifies for Auto work only when every window it must have is fresh and below the owner's limit, and each says when it resets next

## 1. Goal

`fleet-quota qualify <repo> <position> <runner> --json` answers whether that
seat's subscription may take new Auto work now, and why not. It also gives the subscription's next
reset time, which plan 0237 uses to pick among the runners that qualify.
Nothing routes on this yet.

## 2. Deliverables

### Why (owner, 2026-11-15; carried from plan 0193)

The owner chose to bring plan 0193's quota layer into the re-land now:
- a per-subscription use limit (default 80%);
- the windows each subscription must report;
- holds that lift only on a fresh reading below the limit;
- reset times from configuration.

0193's four review rounds (eunomia#1287) settled each rule below. This plan
keeps them and changes one thing. The owner now wants Auto to prefer the
subscription that **resets soonest** (use it or lose it), so this plan also
computes the next reset. Plan 0237 decides the order. A reset time still
never decides whether a subscription qualifies.

*(Amended by the owner, 2026-11-17.)* The owner wants a model to leave Auto
earlier than its subscription does: "set fable to roll off at 50%", after
which the seat moves to another member of the tier (plan 0237). Until now a
model's own bucket was held to its subscription's limit. D1 gains
`model_use_limit_percent`, D3 reads it, and section 4 gains its tests.
Nothing else in this plan changes. The same amendment drops
`docs/declared-behaviour.md` from `paths`: plan 0221 deleted that file on
2026-11-16, and the lease on it held this plan behind three unrelated ones.

Measured 2026-11-16 03:39Z, UsageBar `latest.json`:

| account | quotas reported |
|---|---|
| claude | `fable`, `weekly` (no `session`) |
| codex | `session`, `weekly` |
| gemini | `session`, `weekly`, `argon-weekly`, `3p-5h`, `3p-weekly` |
| muse | `session`, `weekly` |

### D1. Subscription settings (`bin/fleet-config`)

A third scope, `SUBSCRIPTION_SETTINGS`, beside `SETTINGS` and
`REPO_SETTINGS`. It is addressed as `--subscription <label>`, where a label
is a UsageBar account (`claude`, `codex`, `gemini`, `muse`), and any other
label is refused. It uses the same change rows, `fleet-setting-changed`
events (with `subscription` in the detail) and ledger rebuild as the repo
keys, through the same code paths.

- `auto_use_limit_percent`: an integer from 1 to 100, default 80.
- `expected_windows`: a `|`-separated list of quota keys. It may not be
  empty, and it may not name a `3p-*` quota, because no runner spends one
  (`_vendor_reading`). Nor may it name a **model bucket**, meaning any key in
  `MODEL_BUCKETS` (`fable`) or a model limit's key in `MODEL_LIMITS`
  (`argon-weekly`). A model bucket belongs only to the runners of that model
  (D2), never to the whole subscription. The defaults are each account's own
  quota keys as reported at implementation time, minus `3p-*` and minus model
  buckets, so `claude` defaults to `weekly` and `gemini` to `session|weekly`.
  Record them in the PR body. (The previous round defaulted to the buckets
  too, and that made `fable` hold Opus: review of #1543, round 2, H1.)
  The table above is today's reading. **Claude reports no `session` today.**
  Do not default to a window the account does not report, because then
  Claude would never qualify. Say so in the PR.
- `model_use_limit_percent` *(added 2026-11-17)*: optional, a `|`-separated
  list of `<bucket>=<percent>` items, for example `fable=50`. The default is
  empty.
  - A bucket must be one of **that subscription's own** model buckets: a key
    in `MODEL_BUCKETS` for `claude` (`fable`), or a model limit's key in
    `MODEL_LIMITS` for that account (`argon-weekly` for `gemini`). Any other
    key is refused before any write, including a subscription window such as
    `weekly`, a `3p-*` key, another account's bucket, and a bucket named
    twice.
  - A percent is an integer from 1 to 100.
  - It limits only the runners of that model (D2). It never changes
    `auto_use_limit_percent`, and it may be lower or higher than it.
  - A bucket it does not name is held to `auto_use_limit_percent`, as before.
- `reset_schedule`: optional, per window, as `<window>=<weekday> HH:MM
  <IANA zone>` items separated by `|`. The defaults are the owner's known
  weekly resets (2026-11-03): Claude Tuesday 11:00, Gemini Wednesday 17:37,
  Muse Sunday 18:00, Codex Wednesday 20:47, all America/New_York, each on the
  `weekly` window.

### D2. Which subscription a runner spends, and its windows

- **A seat, not a runner.** Qualification is asked for a (repo, position,
  runner), because the same runner spends different accounts in different
  seats (review of #1543, round 2, H2).
- **Per-use or local** is decided by what the runner needs, the same first
  test `runner_account` makes: `runner.needs` is `None` or `"api_key"`. That
  covers `hosted-glm-5.3`, `hosted-muse-spark-open`, any `api-*`, and the
  epeius runners.
- **Otherwise** use `bin/orchestrator`'s `runner_accounts(runner, repo,
  position)`. The first filing's name-keyed table contradicted it. The first
  item is the subscription:
  - a UsageBar label (`claude`, `codex`, `gemini`, `muse`) is that
    subscription;
  - **`None` for a runner that needs a subscription** is a venture
    implementer, which spends its own subscription (`principal_of(repo)` is
    not the operator). UsageBar does not meter it, so every window is
    unknown and the seat does not qualify. Never read that `None` as
    per-use;
  - `SEAT_UNKNOWN` means it cannot be judged.

  An explicit pick is unaffected in every case.
- **Windows:** a seat's windows are its subscription's `expected_windows`,
  plus its own model's bucket where one exists: `fable` for a Fable model
  (`MODEL_BUCKETS`) and `argon-weekly` for Argon (`MODEL_LIMITS`). The bucket
  is added here and only here.
- **Reported windows that are not the runner's** are handled as
  `_vendor_reading` and `MODEL_LIMITS` already handle them:
  - a `3p-*` window is ignored;
  - another model's own bucket is ignored: `argon-weekly` for a Gemini Flash
    runner, `fable` for an Opus or Sonnet runner;
  - only a window in none of those sets is "unexpected". It is held to the
    limit and logged as an inventory gap.

  So Gemini's `3p-*` or Argon's bucket can never hold the other Gemini
  runners (review of #1543, H1).
- **Gates:** a runner's gate scopes are the ones its account and model map
  to in `bin/fleet-quota`:
  - the Claude account: `session`, `weekly`, and `model:<bucket>` for its own
    bucket;
  - a vendor account: `vendor:<account>`, plus `vendor:gemini-argon` for
    Argon;
  - `credential`, and `credential:<principal>` for a venture.

  A scope with no `quota_gate` row has never been closed, so it counts as
  **open**. That is what `check`'s "unknown" exit actually reports: no row.
  But `gates()` returns `[]` on an SQLite error, which looks the same as "no
  rows". So read the gate rows through a reader that **raises** on an
  unreadable or missing database. Then an unreadable `fleet.db` means "cannot
  judge" (exit `1`), never open (review of #1543, round 2, M1).

### D3. `qualify(repo, position, runner)` and `fleet-quota qualify <repo> <position> <runner> [--json]`

Read-only. Takes the cached UsageBar snapshot only: no inference, no probe.

**A per-window reader.** `read_snapshot` cannot serve this, because it folds
a vendor account's windows into one scope, drops Claude keys it does not
know, and falls back to the snapshot-wide `dataAsOf`. Add
`read_windows(account)`. It returns every quota key of that one account with
its `percent`, its `resetsAt`, and the account's own freshness: the account's
`dataAsOf` when present, else its `lastSuccessAt`. An account with neither
has every window unknown. Do not fall back to the snapshot-wide time.
Today's snapshot carries `lastSuccessAt` per account and `dataAsOf` only at
the top (measured 2026-11-16). `read_snapshot` and the gates are unchanged.

- **No subscription** (per-use or local): `{"qualifies": true, "billing":
  "per-use", "next_reset": null}`. Spending credits remains the existing
  gates' decision. This plan adds none.
- **Otherwise** each of the runner's windows is one of three states: fresh
  and below the limit, fresh and at or above it, or **unknown**. A window is
  unknown when it is absent from the snapshot, older than `FRESH`, or
  unreadable. Freshness comes from `read_windows`, above.
- **The limit is per window** *(amended 2026-11-17)*. A subscription window
  is held to `auto_use_limit_percent`. The runner's own model bucket is held
  to its `model_use_limit_percent` entry when one is set, otherwise to
  `auto_use_limit_percent`. So with `fable=50`, `sub-fable` stops qualifying
  when `fable` reads 50%, while `sub-opus-5-5` on the same subscription is
  judged on `weekly` at 80% and is not affected.
- **Qualifies only when every window is fresh and below its limit, and the
  existing gates (`check` for the runner's scopes) are open.** One window at
  or above the limit disqualifies. So does one unknown window, or a closed
  gate. A reported window outside the expected set is also held to the limit
  and logged as an inventory gap.
- **`next_reset`**: the earliest future reset among the runner's own
  weekly-type windows. A weekly-type window is one whose key is `weekly` or
  ends in `-weekly`, never a `3p-*` key. That is the configured `reset_schedule`'s next
  occurrence when set, otherwise that window's `resetsAt` in the snapshot,
  otherwise `null`. It is an ordering hint and never part of `qualifies`.
- `--json` adds per-window `state`, `percent`, `limit`, `as_of` and the
  reason for any disqualification. Exit `0` when it qualifies, `75` when it
  does not, and `1` when it cannot be judged: an unknown runner,
  `SEAT_UNKNOWN`, an unreadable config, or an unreadable `fleet.db`.

### D4. Docs

- `docs/auto-quota.md` (new): the three window states, the limit, the
  expected-window defaults and why Claude has no `session`, the per-model
  limit and the `fable=50` example, the reset hint,
  and the per-token case.
- `docs/quota-gate.md`: a pointer to it.
- The declared-behaviour entries for `bin/fleet-quota` and `bin/fleet-config`.
  **Edit whichever layout is on `main`.** If plan 0221 has split the
  document, edit the per-program files.

## 3. Boundaries

- **Judge a subscription on its expected windows, never only on the ones a
  snapshot reports**, because a window that vanished from telemetry may be
  the exhausted one (review of #1287, round 4).
- **Never qualify on stale or unknown readings**, because a missing reading
  says nothing about headroom. Routing on one has sent work into a
  subscription that had already stopped (review of #1287).
- **A reset time never decides `qualifies`**, because vendor reset times have
  been wrong by two days (2026-09-27, `bin/fleet-quota` docstring). Here it is
  only `next_reset`, an ordering hint.
- **Keep reset schedules and limits in configuration, not code**, because
  vendors move them and the owner must be able to correct one without a code
  change.
- **Do not change any gate's open or close rules, and do not route anything**,
  because this plan only answers questions. Plan 0237 acts on them.
- **Do not default a window an account does not report**, because a default
  that can never be read would hold that subscription forever.

## 4. Definition of done

- `tests/test_fleet_config_subscriptions.py` (new): set, get and unset each
  key, with change rows and events. An empty `expected_windows`, a `3p-*`
  window, a limit of 0 or 101, a malformed schedule and an unknown label are
  each refused before any write. A ledger rebuild restores the rows.
  `model_use_limit_percent` is set, read and unset the same way. `weekly=50`,
  `fable=0`, `fable=101`, `fable=50|fable=60`, `argon-weekly=50` on `claude`
  and `fable=50` on `gemini` are each refused before any write.
- `tests/test_fleet_quota_qualify.py` (new), against fixture snapshots:
  - 79% qualifies at the default limit and 80% does not. 89% qualifies at a
    limit of 90 and 90% does not.
  - Session at 85% with weekly at 10% does not qualify, and the reverse does
    not either.
  - Weekly fresh with session stale is unknown, so it does not qualify.
    Claude with `weekly` at 10% and no `session` qualifies when
    `expected_windows` is `weekly` only, and does not when it is
    `session|weekly`.
  - An account that reports no windows does not qualify. An unexpected
    reported window at or above the limit disqualifies.
  - A Fable runner is held by `fable` at 100% while `weekly` reads 10%.
  - A closed `vendor:codex` gate disqualifies a Codex runner whose windows
    read low.
  - `hosted-glm-5.3` qualifies as per-token, with `next_reset` null.
  - `next_reset` prefers the configured schedule over `resetsAt`, and rolls
    a past occurrence to the next week. An owner-overridden schedule moves
    `next_reset` and never `qualifies`.
  - Gemini `3p-weekly` at 100% and `argon-weekly` at 100% leave a Gemini Flash
    runner qualifying when its own windows read low. The same `argon-weekly`
    holds the Argon runner.
  - `fable` at 100% does not hold `sub-opus-5-5` at a reviewer seat, and does
    hold `sub-fable`. The default `expected_windows` for `claude` is `weekly`,
    and for `gemini` it is `session|weekly`. Setting `expected_windows` to
    `fable` or `argon-weekly` is refused.
  - With `model_use_limit_percent` `fable=50` on `claude`: `sub-fable`
    qualifies with `fable` at 49% and does not at 50%, while `weekly` reads
    10% both times. `sub-opus-5-5` qualifies with `fable` at 99%. `sub-fable`
    with `fable` at 10% and `weekly` at 80% does not qualify, because the
    subscription limit still applies. `--json` reports limit 50 for the
    `fable` window and 80 for `weekly`.
  - With `argon-weekly=60` on `gemini`: the Argon runner does not qualify at
    60%, and a Gemini Flash runner still does.
  - With no entry, `fable` at 79% qualifies `sub-fable` and 80% does not.
  - `fleet.db` unreadable: exit `1`, not qualify, and never open.
  - An account with only `lastSuccessAt` uses it for freshness. With
    neither, every window is unknown.
  - `sub-sonnet` at `implementer` in a venture repo does not qualify, with
    the reason "unmetered subscription". The same runner at `code_reviewer`
    is judged on `claude`.
  - A gate scope with no `quota_gate` row counts as open.
  - `hosted-muse-spark-open` and a local epeius runner qualify as per-use.
  - A runner whose account is `SEAT_UNKNOWN` exits `1`.
- `python3 -m pytest tests/test_fleet_quota_qualify.py tests/test_fleet_config_subscriptions.py tests/test_fleet_quota.py tests/test_fleet_config.py -q`
  passes, and so does the full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0236-a-subscription-qualifies-only-below-its-limit-on-every-window.md`
  reports 0 problems.

## 5. Handoff

In the PR body: the expected-window defaults, as read from that day's
snapshot, and `fleet-quota qualify --json` for one runner of each
subscription, run on opshost.

## 6. Resources

- `bin/orchestrator`: `runner_account`, `runner_accounts`, `SEAT_UNKNOWN`
- `bin/fleet-quota`: `read_snapshot`, `_vendor_reading`, `MODEL_BUCKETS`,
  `MODEL_LIMITS`, `FRESH`, `check`, `resolve_reset`
- `bin/fleet-config`: `REPO_SETTINGS` and its change, event and rebuild paths
- `plans/0193-auto-model-tiers.md`: the rules this keeps, and eunomia#1287's
  four review rounds
- UsageBar `latest.json`: the shape above
