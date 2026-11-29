---
id: 0100-a-subscription-lane-has-a-cap-and-a-record
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: no event type, no lease shape, no Principle change. The cap is a fleet-scoped fleet-config key, so it rides the existing fleet-setting-changed event with detail key/old/new as SPEC.md already defines it"
paths:
  - "bin/fleet-lane"
  - "bin/fleet-config"
  - "bin/fleet-db-migrate"
  - "bin/fleet-collect"
  - "tests/test_fleet_lane.py"
  - "tests/test_fleet_config.py"
  - "tests/test_fleet_db_migrate.py"
  - "tests/test_config_durability.py"
  - "docs/test-lane.md"
  - "docs/fleet-db.md"
  - "docs/declared-behaviour.md"
  - "plans/0100-a-subscription-lane-has-a-cap-and-a-record.md"
depends_on:
  - 0096-a-pin-advance-brings-the-schema
---

# A subscription lane has a cap and a record

## 1. Goal

Every `fleet-lane` run leaves one row in `fleet.db` that names its repo, plan,
runner, commit, prompt hash, the usage the CLI reported, and how it ended. A
runner is refused once it reaches a run cap the owner wrote for it. A vendor's
usage-limit refusal ends the run as its own `quota` outcome with its own page,
not as a parse failure. The lanes stay on the owner's subscription logins.

## 2. Deliverables

**The owner decision this plan builds on (2026-09-28).** Test lanes bill the
owner's ChatGPT, Gemini and Claude subscriptions through each CLI's own login.
There are no API keys and no pay-per-token service accounts. Issue #483's
"What adding these would mean" section (service accounts, keys in keyvault,
`model_price` rows) is rejected as the path. The four gaps #483 named still
need closing on subscription logins: no per-run cap, no attribution, quota
exhaustion showing up as a vendor refusal during the owner's own use, and
host-bound logins. This plan closes the first three. The fourth is a
constraint 0104 plans around, not something a cap or a record can fix.

**Measured on opshost, 2026-09-28/29, without spending a run:**

- **The first real lane run** (plan 0093, `sub-opus`, eunomia#653) took 7m15s
  and reported `output_tokens` 51,341 (35,884 of them thinking) and
  `cache_creation_input_tokens` 63,823 on a 166,447-byte prompt. It is
  recorded only in that PR's body, as a Python `repr`, not JSON. Nothing in
  `fleet.db` knows it happened.
- **Nothing bounds how often a runner runs.** `bin/fleet-lane` has no count,
  no cap and no record (`run()`, ~line 663). A second invocation, or a loop
  around it, spends again.
- **A Claude usage-limit refusal is a structured record.** On 2026-09-28 the
  CLI's own transcripts recorded the session limit as a synthetic assistant
  message with `error: rate_limit`, `apiErrorStatus: 429` and the text
  `You've hit your session limit · resets 3:10am (America/New_York)`
  (05:29Z, 05:42Z), and again at 13:37Z with `resets 11:20am`.
  `orchestrator.read_backend_error` (~line 1296) reads the same thing from the
  final `result` record: `is_error: true`, `api_error_status: 429`, `result`
  holding the text. `claude -p --output-format json`, which the lane uses,
  prints that same `result` record.
- **Today, `fleet-lane` reports that refusal as a bad result.** `_claude_parse`
  (~line 262) returns `(None, None)` for any `is_error` record, and `run()`
  then refuses with "the vendor's result did not parse into a document". A
  quota stop and a malformed reply look the same in the log and the page.
- **codex-cli 0.153.4** carries these refusal texts in its binary (`strings`):
  `You've hit your usage limit.` followed by one of four endings (upgrade to
  Plus or Pro, purchase credits, ask an admin). It also carries the error
  kinds `usage_limit_reached`, `workspace_owner_usage_limit_reached`,
  `workspace_member_usage_limit_reached` and the two `*_credits_depleted`
  kinds. Its session rollouts (`~/.codex/sessions/**`) record a `token_count`
  event with `rate_limits` shaped
  `{primary: {used_percent, window_minutes: 300, resets_at},
  secondary: {used_percent, window_minutes: 10080, resets_at},
  credits: {has_credits, unlimited, balance}, plan_type, rate_limit_reached_type}`.
  On opshost `plan_type` is `plus` and `has_credits` is `false`.
- **antigravity 1.2.12** carries `You have exhausted your quota on this
  model.` and the gRPC code `RESOURCE_EXHAUSTED` in its binary. Its changelog,
  in the same binary, says per-minute `429`s are retried in-process, so a
  refusal that reaches the lane has already survived those retries. The
  binary also carries a "Use AI Credits" setting ("Use your AI credits to
  fulfill model requests once you're out of quota") as `enable_ai_credits` /
  `use_ai_credits` fields of the server's user-status protos. opshost's local
  `~/.gemini/antigravity-cli/` has no `settings.json` and no credits entry in
  its state file, so the setting lives with the account, not on this host.
- **Neither existing quota regex matches the measured Claude text.**
  - talos `dispatch-review.py`'s `_QUOTA_RE` (`You've reached your \S+ limit|
    \S+ requires usage credits|(spend|usage) limit`) returns no match on
    `You've hit your session limit · resets 11:20am (America/New_York)`.
    `review_attempt` holds 30 rows, all `other`, and not one `quota`.
  - mopsus's `quota` rule (`bin/mopsus` ~line 270) matches only when the
    orchestrator's wrapper prefix and `API 429` are present. The bare text
    fails it.
- **The lane's run log scrubs its own structured fields.** The 0093 run logged
  `gate-start … sha=[redacted:long-hex]` and `prompt … sha256=[redacted:long-hex]`.
  The log line is plan 0102's to fix. This plan's database row must not repeat
  the mistake.

**D1. The cap is a row the owner writes: `fleet-config`'s `lane_run_cap`.**
- A new fleet-scoped key in `bin/fleet-config`'s `SETTINGS`. Its value is a
  comma-separated list of `<runner>=<n>`, for example
  `sub-opus=4,sub-antigravity=2`:
  - `<runner>` matches `[a-z0-9][a-z0-9-]*`, and each name appears at most
    once;
  - `<n>` is an integer from 0 to 24. `0` pauses that runner.

  Anything else is refused before any write, with the same refusals as the
  other integer keys (no bool, no float string, no sign).
- **No env fallback and no built-in default.** The entry declares neither.
  `fleet-config get lane_run_cap` with no row prints the key as `unset`,
  source `unset` (JSON: `"value": null`), and exits 0. `_env_fallback` and
  `get` must handle a key with neither, and every existing key must behave
  exactly as it does today.
- It is written, logged in `fleet_setting_change`, emitted as
  `fleet-setting-changed` and reconstructed exactly like `dispatch_cap`, by
  the machinery that already exists. Nothing new is added for durability.

**D2. `bin/fleet-lane` owns a `lane_run` table, one row per run.**
- `bin/fleet-lane` gains a top-level `SCHEMA` constant (`CREATE TABLE IF NOT
  EXISTS lane_run …`), so `fleet-db-migrate` and the durability test can load
  it by path like the other owners. Columns:

  | column | type | meaning |
  |---|---|---|
  | `run_id` | TEXT PRIMARY KEY | a ULID, made the way `fleet-config`'s `_ulid()` makes one |
  | `repo` | TEXT NOT NULL | `owner/repo` |
  | `plan` | TEXT NOT NULL | the plan id |
  | `runner` | TEXT NOT NULL | the `RUNNERS` name |
  | `family` | TEXT | `RUNNERS[runner].family` (`claude`, `google`, `openai`) |
  | `model` | TEXT | the model id the CLI reported, when it reported one (Claude: the key of `modelUsage`), else NULL |
  | `sha` | TEXT | the reader worktree's `HEAD`, all 40 hex characters |
  | `prompt_sha256` | TEXT | 64 hex characters, as computed today |
  | `prompt_bytes` | INTEGER | |
  | `started_at` | TEXT NOT NULL | UTC, `YYYY-MM-DDTHH:MM:SSZ` |
  | `ended_at` | TEXT | NULL while `running` |
  | `spawned` | INTEGER NOT NULL | 1 once the cap admitted the run and a vendor process was to be started, else 0 |
  | `outcome` | TEXT NOT NULL | one of D4's outcomes |
  | `rc` | INTEGER | the vendor process's exit code, NULL if never spawned |
  | `usage_json` | TEXT | D5, NULL when the CLI reported none |
  | `detail` | TEXT | a reason or vendor message, through `redact_transcript`, at most 300 characters |
  | `pr` | INTEGER | the pull request number on `pr-opened`, else NULL |

  Add an index on `(runner, started_at)`.
- **Structured fields are written as values, never through redaction.**
  `sha`, `prompt_sha256`, `run_id`, `repo`, `plan`, `runner` and the
  timestamps are fields this program computed. Only `detail`, which is free
  text from a refusal or a vendor, passes through `redact_transcript`.
- The table is created by the write path's own `CREATE TABLE IF NOT EXISTS`
  before its first insert. It is also created ahead of time by
  `fleet-db-migrate`: `bin/fleet-db-migrate`'s `OWNERS` gains
  `("fleet-lane", "fleet-lane")`.
- `lane_run` joins `DURABLE_TABLES` in `bin/fleet-collect`. A lane run is a
  fact no source on this host can re-derive. Its second copy is the daily
  snapshot, which dumps every durable table already. `fleet-collect`'s drop
  sweep never names it.
- `tests/test_config_durability.py`'s `_full_schema` adds `fleet-lane` to the
  owners it loads, so the completeness test sees `lane_run`. Without that
  change the alarm is blind to a new owner.
- The connection sets `journal_mode=WAL` at open, as every other writer does.

**D3. The cap is checked and the run reserved in one transaction, just
before spawn.**
- The check comes after every existing gate and after the prompt is built,
  immediately before the spawn. A run that a gate refuses never counts.
- The cap is read through `fleet-config`'s `resolve_setting("lane_run_cap",
  None, "unset")`. The lane refuses, recording `refused` (exit 1) with a
  reason naming the command that fixes it (`fleet-config set lane_run_cap
  '<runner>=<n>,…'`), when:
  - the value resolves to `None`: no row, an unreadable database, or a row
    that fails validation;
  - the runner is not named in the value;
  - the runner's `<n>` is `0`.
- Otherwise, inside one `BEGIN IMMEDIATE` transaction on `fleet.db`:
  1. count this runner's rows with `spawned = 1` and `started_at` within the
     last 24 hours;
  2. if the count is at least `<n>`, insert a `capped` row (`spawned = 0`)
     whose `detail` says `<count>/<n> runs in the last 24h`, commit, and
     refuse;
  3. otherwise insert a `running` row with `spawned = 1`, commit, and spawn.

  Two lanes started together cannot both take the last slot.
- The window is a rolling 24 hours, not a calendar day. No vendor's limit
  resets at UTC midnight (codex's windows are 300 and 10,080 minutes, and
  Claude's reset time comes in the owner's zone), and a rolling count has no
  time zone to get wrong.
- Every refusal before this point (zone, tester, adapter, unwired, settings
  precondition, bundle gap) inserts one row with `spawned = 0`, outcome
  `refused`, and the reason in `detail`. If `fleet.db` cannot be written, the
  refusal still happens, is logged and paged as today, and the page says the
  record could not be written.
- `--dry-run` reads the cap and prints `cap: <runner> <count>/<n> in the last
  24h`, or `cap: <runner> unset`. It writes no row and does not refuse on the
  cap.

**D4. How a run ends: the outcomes, the recogniser and the exit codes.**
- Outcomes, a closed set held in one constant in `bin/fleet-lane`:
  - `running`, on the reserved row until it is updated;
  - `pr-opened`;
  - `quota`, when the vendor refused on a usage limit;
  - `vendor-error`, when the CLI stopped on an error that is not a quota
    (non-zero exit, or Claude's `is_error`);
  - `timeout`;
  - `bad-result`, when the reply did not parse, failed the schema, or failed
    path confinement;
  - `landing-failed`, for a git or forge step after validation;
  - `refused`, for a gate before the cap, and for a cap that is unset, paused
    (`0`) or unreadable;
  - `capped`, when the runner has reached its `<n>` in the window.

  A row still at `running` after its process is gone is a wrapper that died.
  The row makes that visible, and this plan does not reconcile it.
- **Each adapter entry gains a `quota` function** `(rc, stdout_text,
  out_path) -> message | None`. `run()` calls it before `parse`, and only
  when the run did not succeed. A result that parses into a lane document is
  never a quota, whatever its text says.
  - **`sub-opus`:** the last JSON object in stdout whose `type` is `result`,
    with `is_error` true:
    - `api_error_status == 429` is `quota`;
    - failing that, a `result` text matching `You've hit your \S+ limit`,
      `You've reached your \S+ limit` or `(spend|usage) limit` is `quota`.

    With no such record and a non-zero exit, the same text patterns are tried
    against stdout. The message returned is the record's `result` text.
  - **`sub-codex`:** a non-zero exit, or no `-o` file, and stdout containing
    `You've hit your usage limit` or one of the five error kinds measured
    above. The function is built and tested now. It is unreachable until plan
    0101 wires the runner.
  - **`sub-antigravity`:** no `result` event carrying a `response`, and stdout
    containing `You have exhausted your quota on this model` or
    `RESOURCE_EXHAUSTED`.
- **On `quota`:**
  - the row is updated to `quota`, with the vendor's message (redacted,
    bounded) in `detail`;
  - one page is sent, separate from the refusal page:
    `test lane stopped by vendor quota: <plan> (<runner>)`. Its body carries
    the message, `<count>/<n> runs in the last 24h`, and "the owner's
    subscription is at its limit; nothing will retry";
  - the program exits **75**.
- **Other endings:**
  - `capped` also exits **75**. Both mean "later, unchanged, this may pass",
    and the row's outcome tells them apart. An orchestrator (plan 0104) needs
    that distinction without parsing text.
  - Every other failure exits 1, as today.
  - `pr-opened` exits 0.
- `ended_at`, `rc` and `outcome` are written on every path out of `run()`
  after the reservation, including an unexpected exception. That write sits in
  the existing `finally`, guarded so that a failing database write never masks
  the original error.

**D5. The usage the CLI reported, as JSON.**
- `sub-opus`: from the `result` record, as it came:
  `{"usage": …, "modelUsage": …, "total_cost_usd": …, "duration_ms": …,
  "num_turns": …}`. Keys the CLI did not send are omitted.
  `model` is the single key of `modelUsage`. With several keys, the one with
  the most `outputTokens`.
- `sub-antigravity`: the `result` event's `usage`, as today.
- `sub-codex`: NULL here. Plan 0101 decides where codex's usage and
  `rate_limits` come from once it confines the run.
- Serialised with `json.dumps(…, sort_keys=True)`, capped at 8 KiB. A larger
  value is stored as `{"truncated": true, "bytes": <n>}`, never cut
  mid-string. The PR body's `usage:` line is left alone (plan 0102 leases
  that code next).

**D6. Docs.**
- `docs/test-lane.md` gains a "Cap and record" section. It covers D1–D5, the
  exit codes, the two queries below, and the owner decision above in one
  paragraph, with #483 named as rejected.
- `docs/fleet-db.md` adds `lane_run` to the durable row of the tiers table
  and to the second-copy table (snapshot only), and names `fleet-lane` as a
  schema owner in the "Schema" section plan 0096 writes.
- `docs/declared-behaviour.md`:
  - `bin/fleet-lane` gains exit 75, the `lane_run` write and the quota page;
  - `bin/fleet-config` gains `lane_run_cap` and the `unset` answer.
- The two queries, written into `docs/test-lane.md` and run in a test:

  ```sql
  -- runs per runner in the last 24h, as the cap counts them
  SELECT runner, COUNT(*) FROM lane_run
   WHERE spawned = 1 AND started_at >= strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 day')
   GROUP BY runner;
  -- what a plan's lanes produced
  SELECT runner, outcome, pr, prompt_sha256, json_extract(usage_json,'$.usage.output_tokens')
    FROM lane_run WHERE plan = ? ORDER BY started_at;
  ```

## 3. Boundaries

- **Subscription logins only. No API key, no service account, no
  `model_price` row.** *Why it matters:* this is the owner's decision of
  2026-09-28, and it overrides #483's "What adding these would mean". A
  session reading #483, or `api-sonnet`'s `extra_env=("ANTHROPIC_API_KEY",)`,
  would reasonably conclude that a keyed runner is the fix for the cap. It
  is not the fix here. `total_cost_usd` from a subscription run is a notional
  number. It is stored as the CLI reported it and never priced, summed into
  dollars, or joined to `model_price`.
- **No built-in cap and no env fallback.** *Why it matters:* plan 0080 §3
  refused a built-in tester default because a constant is a setting nobody
  wrote. Plan 0048 D3 refused the same shape: an unattended process spending
  what the operator never set. Every other `fleet-config` key has an
  `env`/`default` pair, so the local pattern says "add one". Here the absent
  row refuses, and the refusal names the command that writes it.
- **The cap fails closed. Other `fleet-config` readers fail open, and this
  one must not copy them.** *Why it matters:* `resolve_setting`'s docstring
  says "a throttle's failure mode is the old value, not a stop", which is
  right for `dispatch_cap`. For a spend cap on the owner's subscription, an
  unreadable database, an unvalidated row, or a runner the value does not
  name must stop the run. A mistyped runner name in the value therefore
  refuses that runner. It never leaves the runner uncapped.
- **Don't reuse talos's `_QUOTA_RE` or mopsus's `quota` rule.** *Why it
  matters:* measured above, neither matches the text the Claude CLI printed
  at the 2026-09-28 limit. talos's has never recorded a `quota` row. Copying
  a neighbour's regex is the failure `docs/feature-plans.md` opens with. The
  Claude check is structural (`api_error_status == 429` on an `is_error`
  result), and the text patterns are only a fallback. Fixing talos's regex
  belongs in talos, not here.
- **A successful reply is never a quota, whatever it says.** *Why it
  matters:* a lane writing tests for this very plan, or for 0094, will put
  `You've hit your session limit` in a test file. A text match over the whole
  stream would mark a good run `quota` and drop its PR. The recogniser runs
  only on the failure path, and the Claude check reads the error record, not
  the reply.
- **`sha` and `prompt_sha256` are stored as values, never passed through
  `redact_transcript`.** *Why it matters:* the run log already scrubs both
  (`sha=[redacted:long-hex]`). The prompt hash is the proof plan 0102 needs
  that two lanes saw byte-identical input. `detail` is the only free-text
  column, so it is the only one redacted. The run-log fix is plan 0102's, and
  this plan does not touch `RunLog`.
- **Count spawns, not attempts, and reserve inside the same transaction as
  the count.** *Why it matters:* a gate refusal spends nothing, so counting it
  would let a misconfigured repo burn the cap. A count followed by a separate
  insert lets two concurrent lanes both take the last slot, and plan 0104
  will start lanes concurrently.
- **Don't write 0094's `quota_gate`, and don't read UsageBar.** *Why it
  matters:* 0094 makes `fleet-quota` the gate's only writer, and its evidence
  ids are leases and `review_attempt` rows. A `sub-opus` `quota` row is the
  same account's limit. Feeding it to 0094 is a follow-up once 0094 is built.
  The lane records the stop and pages. It does not hold anything else in the
  fleet.
- **Don't add an event type.** *Why it matters:* `lane-*` events are plan
  0104's SPEC change. `SPEC.md`, `bin/fleet-emit` and `bin/fleet-events` are
  leased by 0094 now. The cap rides the existing `fleet-setting-changed`,
  whose `detail` stays exactly `key`, `old`, `new`. `lane_run`'s second copy
  is the snapshot, and it says so in `docs/fleet-db.md`.
- **No retry, no loop and no hold after a `quota`.** *Why it matters:* plan
  0070's boundary stands. A person runs a lane. The cap bounds what a person
  or a future loop can spend. Deciding when an unattended lane waits is plan
  0104's work, using this table and 0094's gate.
- **Don't enable antigravity's "Use AI Credits" or buy codex credits, and
  don't pretend a local check proves either off.** *Why it matters:* both turn
  a subscription limit into pay-per-use, which the owner decision rules out.
  Measured above, antigravity keeps the setting with the account, not in a
  file on opshost, so a check of `~/.gemini/antigravity-cli/` would pass while
  proving nothing. It stays an owner step (§5). codex's `credits.has_credits`
  is visible in its rollout, and plan 0101 decides whether the confined run
  can see it.
- **Don't widen what the lane sends or spawns.** *Why it matters:* the argv
  literals, environment allowlist, scratch working directory and gates are
  ADR-0006 §6's measured isolation. This plan adds a database write in the
  wrapper and a function over the vendor's stdout. It changes nothing the
  vendor process receives.

## 4. Definition of done

- **The cap, from a row:**
  - with no `lane_run_cap` row, a real run refuses before spawn, records
    `refused` with `spawned = 0`, names `fleet-config set lane_run_cap`, and
    exits 1. The fake vendor is never started;
  - with `sub-opus=2`, two runs of the fake vendor spawn and a third records
    `capped`, exits 75 and does not spawn;
  - a row whose `started_at` is 25 hours old does not count;
  - `sub-opus=0` refuses;
  - a value naming only `sub-antigravity` refuses `sub-opus`;
  - an unreadable `fleet.db` refuses.
- **The cap under concurrency:** with `sub-opus=1`, two `run()` calls released
  by one barrier produce exactly one `running`/`pr-opened` row and one
  `capped` row.
- **`fleet-config`:**
  - `set lane_run_cap 'sub-opus=4,sub-antigravity=2'` writes one row, one
    change-log row and one `fleet-setting-changed` event;
  - `sub-opus=25`, `sub-opus=-1`, `sub-opus=1.0`, `sub-opus=2,sub-opus=3`
    and `Sub Opus=2` are each refused with no write;
  - `get lane_run_cap` with no row prints `unset` and exits 0;
  - `reconstruct_fleet_setting` restores the key from the ledger into an
    empty `fleet_setting`;
  - every existing key's `get` output is unchanged.
- **The Claude recogniser, discriminating:**
  - a fixture `result` record with `is_error: true`, `api_error_status: 429`
    and `result: "You've hit your session limit · resets 3:10am
    (America/New_York)"` ends `quota`, exits 75, and sends the quota page,
    not the refusal page;
  - the same record with `api_error_status: 500` and other text ends
    `vendor-error`;
  - a successful record whose lane document contains a test file quoting
    that exact sentence ends `pr-opened`;
  - with the `quota` function removed from the `sub-opus` entry, the first
    fixture ends `bad-result`. That shows the test depends on the recogniser
    (record the check in the PR body).
- **codex and antigravity recognisers:**
  - a codex fixture of exit 1 with `You've hit your usage limit. Visit
    https://chatgpt.com/codex/settings/usage to purchase more credits` is
    `quota`;
  - an antigravity fixture with no `result` event and `You have exhausted
    your quota on this model.` is `quota`;
  - each vendor's unrelated error text is `vendor-error`.
- **The record:**
  - a successful fake run leaves one row with every D2 column filled;
  - `sha` is 40 hex and `prompt_sha256` is 64 hex, both equal to the values
    computed in the run, with no `[redacted` anywhere in the row except
    possibly `detail`;
  - `usage_json` round-trips through `json.loads`;
  - a gate refusal leaves one `refused` row with `spawned = 0`;
  - an exception raised after the reservation leaves the row with `ended_at`
    set and not `running`.
- **Schema:**
  - `fleet-db-migrate` on an empty `FLEET_DB` creates `lane_run`;
  - `test_every_table_is_classified_and_the_sets_are_disjoint` passes with
    `fleet-lane` in `_full_schema`, and fails when `lane_run` is removed from
    `DURABLE_TABLES`.
- **`--dry-run`** prints the cap line and leaves `lane_run` unchanged.
- Both §D6 queries run against a test database and return the expected rows.
- `python3 -m pytest tests/` passes.

## 5. Handoff

- **Owner steps this plan does not perform.** It writes no production
  configuration:
  - `fleet-config set lane_run_cap 'sub-opus=<n>'`, and a `sub-antigravity`
    entry if that tester is added. Until then every lane refuses with
    `capped`, including by-hand runs. For sizing, one `sub-opus` run of a
    166 KB prompt produced about 51k output tokens in 7 minutes.
  - Keep antigravity's "Use AI Credits" off and buy no codex credits.
    Neither is visible to a check on opshost, and either turns a limit into
    pay-per-use.
- **Record the first real rows:** the first `pr-opened` row, its `usage_json`
  and `model`. Record the first real `quota` row per vendor with the exact
  message it carried. codex's and antigravity's refusal texts are
  binary-measured, not run-observed, so the first real one either confirms
  the recogniser or amends it.
- **Name for the siblings:**
  - talos's `_QUOTA_RE` misses the measured Claude text (a talos issue);
  - 0094 could take a `sub-opus` `quota` row as gate evidence;
  - 0101 decides codex's usage and credits source;
  - 0102 fixes the run log's scrubbed `sha` and `sha256` and the PR body's
    `repr` usage line.

## 6. Resources

- The `paths` lease above:
  - `bin/fleet-db-migrate` and `docs/fleet-db.md` are also leased by 0096,
    which this plan depends on (`bin/fleet-db-migrate` does not exist on
    `main` until 0096's implementation, eunomia#652, merges);
  - `bin/fleet-collect` is also leased by 0092 (`ready`);
  - `docs/declared-behaviour.md` is also leased by 0094 (eunomia#634, open).

  The path lease serialises them. Plans 0101 and 0102 lease `bin/fleet-lane`
  after this one and depend on it.
- `bin/fleet-lane`:
  - `build_adapters` ~line 227, `_claude_parse` ~line 262;
  - `RunLog` ~line 413, `run()` ~line 663, `build_pr_body` ~line 636.
- `bin/fleet-config`:
  - `SETTINGS` ~line 174, `resolve_setting` ~line 494;
  - `_env_fallback` ~line 528, `_ulid` ~line 294.
- `bin/fleet-collect`: `DURABLE_TABLES` ~line 84.
- `tests/test_config_durability.py`: `_full_schema` ~line 878.
- `bin/orchestrator`:
  - `read_backend_error` ~line 1296, `RUNNERS` ~line 800;
  - `notify` ~line 544, `redact_transcript` ~line 190.
- Plans 0066, 0070, 0080 (§3 on built-in defaults), 0048 D3, 0094, 0096.
- `docs/adr/0006-blackbox-test-lanes.md` (§5–7) and
  `docs/adr/0013-every-repo-is-tested-and-its-reviewer-is-configuration.md`.
- Issue #483, with its keyed path rejected by the owner decision above.
