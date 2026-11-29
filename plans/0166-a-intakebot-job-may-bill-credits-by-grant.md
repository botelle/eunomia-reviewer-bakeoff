---
id: 0166-a-intakebot-job-may-bill-credits-by-grant
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "bin/fleet-credits gains a intakebot-job subject: owner-only grant/revoke subcommands, decide-job and record-job, three fleet.db tables (credit_grant, credit_job_reservation, credit_job_spend), two fleet-config keys (credits_intakebot_job_usd, credits_intakebot_monthly_usd) and three events (credits-grant-given, credits-grant-revoked, credits-job-spent). The review path, its tables and its argv are unchanged."
paths:
  - "bin/fleet-credits"
  - "bin/fleet-config"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "docs/credits-window.md"
  - "tests/test_fleet_credits_intakebot.py"
  - "plans/0166-a-intakebot-job-may-bill-credits-by-grant.md"
depends_on: []
---

# A intakebot job may bill credits by grant

## 1. Goal

The owner can run `fleet-credits grant <principal> --monthly-usd N`. After that,
intakebot's opshost worker can ask `fleet-credits decide-job` for a credits budget for that
principal's job, run it on credits, and `record-job` what it spent. The owner's own
intakebot jobs bill the way a review does. This is ADR-0023 §6, amended 2026-10-26.

## 2. Deliverables

### What is true on `main` today (2026-10-26)

- `bin/fleet-credits` (plan 0146) has one kind of subject, a repo and PR number. The
  `--repo`/`--pr` arguments are required, and `credit_reservation` and `credit_spend`
  have `repo TEXT NOT NULL, pr INTEGER NOT NULL`. `decide` answers `credits` only while
  a window is open **and** the model's gate is closed.
- talos `dispatch-review.py --bill credits` calls `decide` and `record` with that argv,
  and talos's `contracts/eunomia-calls.json` runs it in eunomia's CI.
- operator/intakebot plan 0006 D2 answers `402 meter_unavailable` for any meter other than
  `subscription`, and its worker never bills credits. Plan 0007 (experiments) does the
  same. Changing that is a intakebot plan that depends on this one, and it is not filed here.

### D1. Grants: `fleet-credits grant` and `revoke`

- `grant PRINCIPAL --monthly-usd N [--note TEXT]`: owner only, refusing unless stdin
  is a terminal (the same guard as `on` and `release`). `PRINCIPAL` is intakebot's opaque
  principal id, matched exactly (`^[A-Za-z0-9._:-]{1,128}$`). N is a number from 0 to
  `credits_intakebot_monthly_usd`. A second `grant` for the same principal replaces its cap
  and keeps one row per principal. It emits `credits-grant-given`.
- `revoke PRINCIPAL`: owner only, with the same guard. It sets `revoked_at`, emits
  `credits-grant-revoked`, always succeeds, and asks for nothing. Like `off`, it stops
  new spend, and a job already running finishes within its own budget.
- `status [--json]` gains a `intakebot` section: each live grant with its cap and this
  month's spend and reservations; the intakebot month total against
  `credits_intakebot_monthly_usd`; and the open job reservations.

### D2. `decide-job` and `record-job`

- `decide-job [--peek] --job J --principal P --meter credits|subscription --model M --json`
  prints the same object shape as `decide`
  (`{"bill", "budget_usd", "reason", "window_ends"}`), with one more key,
  `"grant": <bool>`:
  - `--meter credits` (a principal other than the owner): the answer is `credits` when
    P holds a live grant and `min(per-job cap, P's grant remaining, intakebot month
    remaining, overall month remaining)` is at least `MIN_GRANT_USD`. Otherwise it is
    `hold`, and `reason` names `no grant`, `grant cap`, `intakebot monthly cap`, `monthly
    cap` or `per-job cap`. The answer is **never** `subscription`. Window and gate are
    not consulted.
  - `--meter subscription` (the owner): the answer follows `_answer`'s rule for the
    model's gate and the window. In place of the per-PR cap it uses the per-job cap and
    the intakebot month remaining. Grants are not consulted.
  - `--peek` reserves nothing. Without `--peek`, a `credits` answer writes a
    `credit_job_reservation` row inside the same `BEGIN IMMEDIATE` transaction that read
    the remainders, as `decide` does.
- `record-job [--dry-run] --job J --principal P --model M --usd X --session S` writes
  one `credit_job_spend` row, settles that job's open reservation, emits
  `credits-job-spent`, and runs the cap-reached notice for the grant, the intakebot month
  and the overall month. A record that finds no reservation still writes its row.
- **One month, one total.** The overall monthly remaining (`credits_monthly_usd`)
  becomes review spend plus review reservations plus job spend plus job reservations.
  `decide` uses that, so a intakebot job and a review can never be granted the same money.
  The review argv and its answers are otherwise unchanged.
- Job reservations expire after 4 hours, as review reservations do. Expiry books the
  full amount and pages, and `release` accepts a job spend id as well.

Tables, created idempotently by the helper that writes them (`design-a-table`):

- `credit_grant(id INTEGER PRIMARY KEY, principal TEXT NOT NULL UNIQUE, monthly_usd REAL NOT NULL CHECK (monthly_usd >= 0), note TEXT, revoked_at REAL, created_at REAL NOT NULL, updated_at REAL NOT NULL)`
- `credit_job_reservation(id INTEGER PRIMARY KEY, grant_id INTEGER REFERENCES credit_grant(id), window_id INTEGER REFERENCES credit_window(id), job TEXT NOT NULL, principal TEXT NOT NULL, model TEXT NOT NULL, usd REAL NOT NULL CHECK (usd > 0), settled_at REAL, settled_by TEXT CHECK (settled_by IN ('record','expiry')), created_at REAL NOT NULL, updated_at REAL NOT NULL, CHECK ((grant_id IS NULL) <> (window_id IS NULL)))`
- `credit_job_spend(id INTEGER PRIMARY KEY, grant_id INTEGER REFERENCES credit_grant(id), window_id INTEGER REFERENCES credit_window(id), job TEXT NOT NULL, principal TEXT NOT NULL, model TEXT NOT NULL, usd REAL NOT NULL CHECK (usd >= 0), session_id TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL)`

All writes go through the existing stamping helper.

### D3. Config keys

`credits_intakebot_job_usd` (built-in 5) and `credits_intakebot_monthly_usd` (built-in 25),
each a number from 0 to 200, validated and evented the way `credits_monthly_usd` is.
`credits_intakebot_monthly_usd` at 0 makes every `decide-job` answer `hold`. That is the
kill switch for all intakebot credits spend, granted or not.

### D4. Events

Register `credits-grant-given` (`principal`, `monthly_usd`), `credits-grant-revoked`
(`principal`) and `credits-job-spent` (`job`, `principal`, `model`, `usd`, `billing`:
`grant`|`window`) in `bin/fleet-emit` and `bin/fleet-events`, with `detail` keys pinned
by test. `credits-cap-reached` gains the keys `grant:<principal>` and `intakebot-month` in
`credit_notice`. A grant has no window, so those notices use the cap's month as the
de-duplication period. The overall-month notice stays keyed as it is today.

### D5. Docs

`docs/credits-window.md` gets a "intakebot jobs" section: the `decide-job` JSON exactly as
built (intakebot's worker plan writes its call against this page), the grant commands, the
kill switches, and the fact that `off` does not touch grants.

## 3. Boundaries

- **Do not change `decide`, `record` or their tables, argv or JSON**, other than
  counting job spend in the overall month. talos's contract runs that argv in this
  repo's CI, and a review must behave exactly as plan 0146 built it. That is also why
  jobs get their own tables rather than a rebuilt `credit_reservation`. SQLite cannot
  drop a `NOT NULL` without a table rebuild, and a rebuild on the live ledger risks the
  review spend history for no gain.
- **A `--meter credits` answer is never `subscription`, and never consults the gate or
  window**, because the owner's rule is that other users' jobs never spend the owner's
  subscription. A stale or open gate must not route a partner's job onto it.
- **eunomia does not decide who the owner is.** intakebot owns its principals and their
  meters, and passes `--meter`. Do not add an owner principal id to fleet-config. That
  would be a second source of truth that drifts from intakebot's user table.
- **Only the owner's terminal grants, revokes or releases.** Test it through a
  pseudo-terminal, as `on` is tested. Do not add an environment variable or flag that
  skips the guard: an override would be the first thing an automated caller learns to
  set. A grant is standing (ADR-0023 §6), so the guard and the cap are its only fences.
- **A grant's cap cannot exceed `credits_intakebot_monthly_usd`, and the intakebot month cannot
  spend past `credits_monthly_usd`.** Partner spend comes out of the same key and month
  as reviews (owner, 2026-10-26), so the intakebot share is what keeps a partner from
  starving the reviews.
- **`off` stays the window switch and does not revoke grants.** ADR-0023 §6 says a grant
  needs no window. Overloading `off` would make the owner's review kill switch silently
  cut off partners too. The intakebot kill switch is `credits_intakebot_monthly_usd 0` (D3), and
  the docs say so.
- **Do not read, hold or pass the API key.** eunomia decides and records, and never
  authenticates (plan 0146). The intakebot worker fetches the key into its subprocess
  environment only.
- **Do not estimate spend.** `record-job` stores what the run reports, and the budget is
  enforced by the CLI's `--max-budget-usd` on the intakebot side.
- **Do not build anything in operator/intakebot.** Accepting meter `credits`, calling
  `decide-job`/`record-job` from the worker, and its call-site comments are a intakebot plan
  that depends on this one. This plan's only cross-repo fact is the `decide-job`
  contract in `docs/credits-window.md`, which is in this repo.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_credits_intakebot.py tests/test_fleet_credits.py tests/test_mopsus_credits.py tests/test_fleet_config*.py`
   passes with `pytest-randomly`. The new file covers: no grant → `hold`; grant →
   `credits` with the smallest cap as budget; `--meter credits` with an open window and
   an open gate still `credits` by grant, and with no grant `hold`, never
   `subscription`; `--meter subscription` matching `decide`'s gate rule; a review
   `decide` and a job `decide-job` racing for the last dollars of the month, only one
   granted; expiry booking a job reservation; `grant`/`revoke` refusing without a tty
   (pty test); `credits_intakebot_monthly_usd 0` → `hold`.
2. `bin/fleet-credits status --json` on a fresh temporary DB prints no window, no
   grants, $0 spent, and the four caps.
3. The existing talos contract test (`tests/test_talos_contract_live.py`) passes
   unchanged.
4. `python3 bin/fleet-plan lint plans/0166-a-intakebot-job-may-bill-credits-by-grant.md`
   reports no problems.

## 5. Handoff

Record in `docs/credits-window.md` and the PR body:

- why a granted job ignores the gate and the window (ADR-0023 §6), and why it can never
  answer `subscription`;
- the two kill switches: `off` for reviews and the owner's intakebot jobs, and
  `credits_intakebot_monthly_usd 0` for all intakebot jobs. `revoke` stops one principal;
- the owner steps, which nothing in this plan can do:
  1. Check the Console workspace limit on the key at `kv/revbot/anthropic`. Intakebot
     spend now draws from it too, so that limit is the backstop if the ledger is wrong.
  2. Once the intakebot worker's credits plan is built, run `fleet-credits grant <principal>
     --monthly-usd N` for the first partner.

## 6. Resources

The `paths` lease above. No service lease: `fleet-credits` is a CLI.
