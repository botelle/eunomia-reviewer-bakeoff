---
id: 0146-a-review-may-bill-credits-inside-an-owner-window
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "adds bin/fleet-credits, five fleet.db tables (credit_window, credit_reservation, credit_spend, credit_notice, credit_release), two fleet-config keys (credits_per_pr_usd, credits_monthly_usd) and six events (credits-reservation-expired, credits-window-opened, credits-window-closed, credits-spent, credits-cap-reached, credits-refused). mopsus may retry a quota-held review at once, billed to credits, instead of waiting for the reset."
paths:
  - "bin/fleet-credits"
  - "bin/mopsus"
  - "bin/fleet-config"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "docs/credits-window.md"
  - "docs/adr/0023-a-fable-review-may-bill-api-credits-inside-an-owner-window.md"
  - "tests/test_fleet_credits.py"
  - "tests/test_mopsus_credits.py"
  - "tests/test_talos_contract_live.py"
  - "plans/0146-a-review-may-bill-credits-inside-an-owner-window.md"
depends_on: []
---

# A review may bill credits inside an owner window

## 1. Goal

The owner can run `fleet-credits on --days N` (N at most 7). Until that window ends or
the owner runs `fleet-credits off`, a Fable review that the spent subscription limit
would otherwise hold runs straight away on API credits, within $50 per pull request and
$100 per calendar month (ADR-0023).

## 2. Deliverables

### What is true on `main` today (2026-10-17)

- A review that hits the Fable limit records a `review_attempt` row with
  `outcome='quota'`. `mopsus review_stop_sweep` closes `model:fable`, and
  `review_retry_sweep` probes until the model answers, then retries
  (`dispatch-review.py <repo> <pr> --post`, ADR-0016).
- Plan 0130 (`bin/fleet-cloud-review`) bills a different credit, the cloud-session
  credit. It is a manual, owner-sent review, and its result is a file that is never
  posted. This plan does not touch it.
- Nothing else in eunomia knows about API credits. The `api_key` credential kind is declared
  in `bin/orchestrator`, but nothing resolves to it, and this plan does not change that.
- The reviewer is `~/agent/dispatch-review.py` (operator/talos). Talos plan 0029 adds its
  `--bill credits` mode, which calls `fleet-credits decide` and `fleet-credits record`
  from the eunomia pin. This plan builds those two calls. talos's
  `contracts/eunomia-calls.json` gains them in that plan, not this one.

### D1. `bin/fleet-credits`

A CLI in the shape of `bin/fleet-quota`, the only writer of its five tables:

- `on --days N [--note TEXT]`: N is an integer from 1 to 7. Opens a window ending N×24h
  from now. If a window is already open, its end moves to the new time, capped at seven
  days after **that window's `opened_at`**, so repeated `on` can never stretch one
  window past seven days. To go longer, run `off` and then a new `on`, which is a
  separate decision with its own page. Owner only: `on` refuses unless stdin is a terminal,
  so launchd, mopsus, the watcher, the orchestrator and an agent harness (which runs
  commands on a pipe) cannot open a window. This is a cooperative guard, like the tty
  guard in the `~/bin/fetch-*` helpers, not a security boundary. `fleet-quota`'s
  `--by owner` is only a label and is not a model for this.
- `off`: closes any open window now, so no **new** credits spend starts. It always
  succeeds, with or without an open window, and needs no confirmation. A credits review
  already running keeps going until it finishes or hits its own `--max-budget-usd`.
  `off` prints how many reservations are still open, and their total, so the owner knows
  what may still be spent. The only way to stop in-flight spend at once is to revoke the
  key in the Console, and `docs/credits-window.md` says so.
- `status [--json]`: the open window, if any, and when it ends; the month's spend
  against `credits_monthly_usd`; and the per-PR spend for each PR that spent this month.
- `decide --repo R --pr N --model M --json`: prints one object,
  `{"bill": "subscription"|"credits"|"hold", "budget_usd": <float|null>, "reason": <str>, "window_ends": <iso|null>}`:
  - `subscription` when `M` has no model bucket, or its `model:<bucket>` gate is not
    closed;
  - `credits` when the gate is closed, a window is open, and
    `min(per-PR remaining, month remaining)` is at least $1.00. `budget_usd` is that
    minimum. Before it answers, `decide` **reserves** that amount: it writes a
    `credit_reservation` row inside the same `BEGIN IMMEDIATE` transaction that read the
    remainders. "Remaining" is cap − recorded spend − every reservation not settled by
    `record`. An expired reservation stays counted: it is booked, not freed (below), so concurrent
    `decide` calls (a held queue retried at once, or both reviewer slots) can never be
    granted the same money;
  - `hold` otherwise. `reason` names which: no window, window ended, per-PR cap, or
    monthly cap.
  It exits 0 for any answer it could make and 1 when it cannot read the database or the
  gate. Callers treat 1 as `hold`.
- `decide --peek ...`: the same answer, computed the same way, but it **reserves
  nothing** and emits nothing. mopsus uses only `--peek` (D3). The dispatcher's
  per-slot `decide`, immediately before its own spawn, is the **only** call that
  reserves. One run therefore holds exactly one reservation per credits slot.
- `record [--dry-run] --repo R --pr N --model M --usd X --session S`: appends one
  `credit_spend` row and settles the **newest** open reservation for that repo, PR and
  model, in one transaction. The dispatcher records right after its own run, and mopsus's
  lock allows one run per PR at a time, so the newest open reservation is that run's own.
  An older one belongs to a crashed run and is left to expire. The row takes the settled
  reservation's `window_id`, so a record that lands after the window closed is still
  booked to the window that granted it. Then it emits `credits-spent`. If that row takes the PR or the month
  to its cap, it also emits `credits-cap-reached` and pages once per cap per window.
  `--dry-run` validates the arguments, prints the row it would write, and writes, emits
  and pages nothing. It is for the owner. talos's contract runs the production `record`
  argv in eunomia's CI against the job's fresh temporary `FLEET_DB`, so
  `fleet-credits` must use `FLEET_DB` (via `lib.db_path()`) like every other writer and
  never a hard-coded path. `record` with no matching reservation (the contract's run
  on a fresh DB) still writes the row, with `window_id` NULL, because spend that happened must never be dropped. NULL there has
  one meaning, "no window was open", and the column comment says so.
- **Reservation expiry.** A reservation not settled by `record` within 4 hours (longer
  than the reviewer's own timeout) is marked `settled_by='expiry'` by the next `decide`,
  `status` or `record`. In the same transaction a `credit_spend` row is written for its
  full amount (`session_id` `expired:<reservation id>`), and `credits-reservation-expired`
  is emitted and paged. A run that crashed or never spawned is therefore booked at its
  worst case, not $0, and the owner is told. A late `record` for an expired reservation
  finds no open reservation, writes its own row, and replaces nothing. The owner sees
  both rows in `status` and can free the phantom one.
- `release ID`: owner only (tty-guarded, like `on`). Marks an expired reservation's
  booked row as released (`usd` set to 0, with a `credit_release` row recording who,
  when and the old amount), after the owner has checked the Console. Nothing automatic
  frees a reservation.
- **Window expiry.** The first `decide`, `status` or `on` that runs after an open
  window's `ends_at` sets its `closed_at`, emits `credits-window-closed` with
  `by: expiry`, and pages once. A mopsus sweep calls `status` every cycle while a window
  is open, so expiry is noticed within one cycle even when no review is held.
- **The per-PR cap is per pull request per UTC month**, like the monthly cap, so a PR still open next
  month starts from $0.
- `decide` is asked once per reviewer slot (revbot is ordinal 1, rev2bot is ordinal
  2), with that slot's own model (talos 0029). On eunomia and talos today, rev2bot's
  `claude-opus-5-5` gets `subscription`, because a closed `model:fable` gate does not
  cover it.

Tables, created idempotently by the helper that writes them (`design-a-table`):

- `credit_window(id INTEGER PRIMARY KEY, opened_at REAL NOT NULL, ends_at REAL NOT NULL, closed_at REAL, note TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL)`
- `credit_reservation(id INTEGER PRIMARY KEY, window_id INTEGER NOT NULL REFERENCES credit_window(id), repo TEXT NOT NULL, pr INTEGER NOT NULL, model TEXT NOT NULL, usd REAL NOT NULL CHECK (usd > 0), settled_at REAL, settled_by TEXT CHECK (settled_by IN ('record','expiry')), created_at REAL NOT NULL, updated_at REAL NOT NULL)`
- `credit_notice(id INTEGER PRIMARY KEY, window_id INTEGER NOT NULL REFERENCES credit_window(id), kind TEXT NOT NULL, key TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL, UNIQUE (window_id, kind, key))`: the de-duplication store for once-per-window events and pages (`credits-refused` keyed `repo#pr:reason`, `credits-cap-reached` keyed `pr:repo#pr` or `month`)
- `credit_release(id INTEGER PRIMARY KEY, spend_id INTEGER NOT NULL REFERENCES credit_spend(id), old_usd REAL NOT NULL, note TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL)`
- `credit_spend(id INTEGER PRIMARY KEY, window_id INTEGER REFERENCES credit_window(id), repo TEXT NOT NULL, pr INTEGER NOT NULL, model TEXT NOT NULL, usd REAL NOT NULL CHECK (usd >= 0), session_id TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL)`

All inserts and updates go through one stamping helper. The month is the UTC calendar
month, the same period the Anthropic Console resets on.

### D2. The caps are fleet-config keys

`credits_per_pr_usd` (built-in 50) and `credits_monthly_usd` (built-in 100), each a
number from 0 to 200, validated and evented the way `review_retry_limit` is. Either one
at 0 makes `decide` answer `hold`. So turning off credits for longer than a window is a
config change, as easy as `off`.

### D3. mopsus retries a quota-held review on credits

In `review_retry_sweep`, for a held row whose reason is a usage limit (not no-verdict),
before the probe:

- call `fleet-credits decide --peek` for the row's repo, PR and model, which reserves
  nothing (the dispatcher reserves for itself);
- on `credits`, start the retry under the existing lock now, without probing, as
  `dispatch-review.py <repo> <pr> --post --bill credits`. It counts against
  `review_retry_limit` like any retry, and the requeue event records `billing: credits`;
- on `subscription` or `hold`, do exactly what happens today.

A `review_attempt` row with `outcome='budget'` (talos 0029: a credits run stopped by
its `--max-budget-usd`) closes no gate in `review_stop_sweep`. In `review_retry_sweep`
it is retried on credits when `decide` answers `credits`. When `decide` answers
`subscription` (the Fable gate has reopened), it is retried on the subscription like
any other held row. When `decide` answers `hold` (the window ended or a cap was hit), it
waits for the gate to reopen like a quota row, and the page that `review_retry_limit`
already sends covers a PR that is never reviewed. It counts against `review_retry_limit` like
any retry.

The first attempt on a PR is never on credits. It always tries the subscription, so a
stale gate can never send work to credits while quota is left.

### D4. Events and pages

Register in `bin/fleet-emit` and `bin/fleet-events`, with `detail` keys pinned by test:

- `credits-window-opened` (`window_id`, `ends_at`, `days`)
- `credits-window-closed` (`window_id`, `by`: `owner`|`expiry`)
- `credits-spent` (`window_id`, `repo`, `pr`, `model`, `usd`, `pr_total`, `month_total`)
- `credits-cap-reached` (`window_id`, `cap`: `pr`|`month`, `repo`, `pr`, `total`, `limit`)
- `credits-reservation-expired` (`window_id`, `reservation_id`, `repo`, `pr`, `model`, `usd`)
- `credits-refused` (`repo`, `pr`, `reason`), emitted by `decide` only when it answers
  `hold` for a gate-closed review while a window is open, at most once per repo, PR and
  reason per window (`credit_notice`), so a held queue does not flood `events.jsonl`.
  `--peek` never emits it.

Pages go through the same notify path `fleet-quota` uses: one when a window opens, one
when it closes, and one per cap reached.

### D4a. eunomia's reader of the talos contract

talos plan 0029 moves `contracts/eunomia-calls.json` to `v: 2`, with the named
placeholders `{pr}`, `{model}`, `{usd}` and `{session}`, and a rule
`json-credits-decision`. That rule accepts a JSON object whose `bill` is
`subscription`, `credits` or `hold`, and whose `budget_usd` is a number in (0, 200] for
`credits` and null otherwise. `tests/test_talos_contract_live.py` accepts both v1 and
v2, fills the placeholders with fixed values, and implements the rule. Every v1 entry
behaves as it does today.

### D5. Docs

`docs/credits-window.md`: what the window does, the owner's commands, the order
(subscription first, then credits within the caps), how to stop it (`off`, a cap set
to 0, or revoking the key in the Console), and the owner steps under §5. SPEC.md gets a
dated entry naming the tables, keys and events.

### D6. Tests

`tests/test_fleet_credits.py` and `tests/test_mopsus_credits.py`, against a temporary
fleet.db:

- `decide` answers each of `subscription` / `credits` / `hold`, with each `hold`
  reason, across gate × window × spend;
- `budget_usd` is the smaller of the PR and month remainders, and below $1.00 it is
  `hold`;
- `on --days 0`, `--days 8` and a non-integer are refused; a second `on` never sets an
  end past seven days from now; `off` with no window exits 0;
- a non-owner caller of `on` is refused;
- five concurrent `decide` calls against $30 of month remaining grant at most $30 in
  total (run them in parallel processes against one DB file); a `record` settles its
  reservation and frees the difference; a reservation older than 4 hours is booked at
  its full amount;
- `record` with no reservation and no window writes a row with `window_id` NULL;
- a repeated `on` never moves `ends_at` past `opened_at` + 7 days;
- `status` after `ends_at` closes the window with `by: expiry` and pages once;
- `credits-refused` is emitted once per repo, PR and reason per window;
- a `budget` row is retried on credits on `credits`, on the subscription on
  `subscription`, and waits on `hold`;
- `record --dry-run` exits 0 and leaves both tables and `events.jsonl` unchanged;
- `tests/test_talos_contract_live.py` passes a v1 file unchanged, and a v2 file with the
  two `fleet-credits` entries;
- a `budget` row closes no gate;
- `decide --peek` returns the same answer as `decide` and leaves `credit_reservation`
  and `events.jsonl` unchanged; a mopsus credits retry followed by the dispatcher's
  `decide` for its Fable slot gets `credits`, not `hold`, and leaves exactly one
  reservation;
- an expired reservation writes one full-amount `credit_spend` row, emits
  `credits-reservation-expired`, and stays counted in "remaining"; a later `record`
  for that repo, PR and model does not settle it; `release` (through a pty) zeroes it
  and writes a `credit_release` row;
- `record` settles the newest open reservation, not the oldest, and takes its
  `window_id` even after the window closed;
- `record` past a cap emits `credits-cap-reached` once, and a second record past the
  same cap does not page again;
- spend in a previous UTC month does not count against this month;
- mopsus, with a quota-held row, a closed `model:fable` and an open window, starts the
  retry with `--bill credits` and does not probe; with no window it probes as before;
  it never adds `--bill credits` to a no-verdict retry;
- the live schema, read by `PRAGMA table_info`, has `created_at` and `updated_at` on
  all five tables.

## 3. Boundaries

- **Do not let any path but an open window reach credits**, because ADR-0023 §5 keeps
  the `RUNNERS` rule ("never a fallback") everywhere else. A credential mismatch in an
  implementer still stops the run. Do not resolve the `api_key` kind in
  `_INITIATOR_CREDENTIALS`: implementers are out of scope, and wiring them would spend
  the speakhush share on implementation work the owner did not include.
- **Do not bill credits while the Fable gate is open, even inside a window**, because the
  owner asked for credits to be spent last (ADR-0023 §2). A window is permission, not a
  preference. That is also why mopsus only switches on a quota-held row, never on a
  first attempt.
- **Do not open a window from anything but the owner's own command, and do not let a
  window outlive seven days**, because the credits are shared with speakhush users. A
  window nobody remembers opening is how a shared budget disappears. No config key,
  event or probe opens one, and nothing renews one at expiry.
- **Do not make `off` ask for confirmation or fail on "nothing to close"**, because it is
  the kill switch. A switch that can refuse is one the owner cannot trust in a hurry.
- **Do not estimate spend; record what the reviewer reports.** `decide` hands out a
  budget, the CLI enforces it with `--max-budget-usd` (talos 0029), and `record` stores
  the actual figure. A ledger made from estimates drifts from the Console bill, and
  nothing would notice.
- **Do not read or hold the API key in eunomia.** The key is fetched by the reviewer's
  dispatcher in talos and goes into the reviewer's environment only, the way the OAuth
  token does today (`dispatch-review.py` `REVIEWER_ENV_ALLOW`). eunomia decides and
  records; it never authenticates.
- **Do not open the window from UsageBar's meter or from `resetsAt`**, for the reason
  `fleet-quota` gives: `resetsAt` was wrong by two days on 2026-09-27. The window is a
  human decision with an end time, not something inferred from a meter.
- **Do not pass `--bill credits` to a dispatcher that does not accept it.** Talos plan
  0029 may land after this one. Before mopsus starts a credits retry, it runs the
  deployed `dispatch-review.py --bill credits --help` and requires exit 0. argparse
  rejects an unknown flag or choice with exit 2 before it reaches `--help`, so this
  depends on no help-text rendering. If it fails, `fleet-credits
  on` warns, and mopsus treats the row as `hold` and emits `credits-refused` with reason
  `dispatcher`. Otherwise every credits retry would fail on argparse and use up
  `review_retry_limit`.
- **Every call into talos carries a call-site comment.** mopsus's exec of
  `dispatch-review.py --bill credits --help` and `--bill credits`, and the same probe
  run by `fleet-credits on`, are calls into operator/talos. Each comment names
  `dispatch-review.py`, talos plan 0029, and operator/talos#173, the approved PR that
  carries it. A commit id is not required, because 0029 may land after this plan.
- **Test `on` through a pseudo-terminal** (`pty.fork`/`os.openpty` in the test). Do not
  add an environment variable or flag that skips the tty check: an override would be the
  first thing an automated caller learns to set.
- **Do not change ADR-0016's retry counts or probe cadence for non-credits retries.** A
  credits retry is one more retry under the same `review_retry_limit`, so a review that
  fails on credits as well still pages at the same limit.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_credits.py tests/test_mopsus_credits.py tests/test_mopsus*.py tests/test_fleet_config*.py`
   passes with `pytest-randomly`.
2. `bin/fleet-credits status --json` on a fresh temporary DB prints no window, $0 spent,
   and the two built-in caps.
3. `python3 bin/fleet-plan lint plans/0146-a-review-may-bill-credits-inside-an-owner-window.md`
   reports no problems.
4. `decide`'s JSON shape is documented in `docs/credits-window.md` exactly as built,
   because talos plan 0029 writes its contract entry from that page.

## 5. Handoff

Record in `docs/credits-window.md` and the PR body:

- why the first attempt is never on credits (a stale gate cannot send work to credits);
- why `off` cannot fail, and why there is no renew;
- the owner steps, which nothing in this plan can do:
  1. In the Anthropic Console, find the workspace that holds the key at
     `kv/revbot/anthropic` (`~/bin/fetch-anthropic-key.sh`, operator/hosttools).
     Credits are organisation-wide, so that once-unfunded key now spends the $200.
     Give that workspace a **monthly spend limit of $100**. That limit is Anthropic's
     and holds even if this ledger is wrong.
  2. Confirm the key in keyvault is still valid, or replace it with
     `seed-secret.sh revbot/anthropic`.
  3. Once talos plan 0029 is merged and the wrapper reinstalled, run
     `fleet-credits on --days 1` while Fable is closed to watch one review bill credits.

## 6. Resources

The `paths` lease above. No service lease: `fleet-credits` is a CLI, and mopsus is
restarted by its existing launchd unit when the pin advances.
