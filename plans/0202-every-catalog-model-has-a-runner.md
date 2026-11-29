---
id: 0202-every-catalog-model-has-a-runner
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/orchestrator", "config/implementer-sandbox.json", "tests/test_catalog_runners.py", "tests/test_vendor_runners.py", "tests/test_writer_runners.py", "tests/test_reviewer_runner.py", "tests/test_implementer_credential.py", "docs/per-repo-models.md", "plans/0202-every-catalog-model-has-a-runner.md"]
depends_on: []
---

# Every catalog model the owner tiered has a runner a seat can select

## 1. Goal

The owner can seat `gpt-6.1-sol`, `gpt-6.1-terra`, `gpt-6-luna`,
`gemini-3.8-flash-high` and `claude-haiku-5-5` at any reviewer position or as
implementer with `fleet-models set`. Each one runs on the subscription that
already carries its vendor and stops on that subscription's quota gate.

## 2. Deliverables

### What is true on `main` today (measured 2026-11-04)

- `RUNNERS` in `bin/orchestrator` carries one runner per subscription CLI, and
  each one pins one model. `sub-codex` pins `gpt-6-astra`, `sub-antigravity` pins
  `gemini-4-argon-high`, and the Claude runners pin Fable, Opus and the two
  Sonnets. Haiku has no runner.
- `fleet-models validate_runner` refuses any name `RUNNERS` does not carry. So
  the General, Focused and Light tiers the owner set on 2026-11-04 (recorded in
  operator/modeltiers plan 0004) name models that no seat can select.
- The reviewer spawn is talos's, and it already takes the model from the seat.
  operator/talos `reviewer-uid/review-as-revbot` at commit 2db65f5 checks
  `job["model"]` against a plain-id pattern and passes it to codex as `-m`, to
  antigravity as `--model`, and to claude as `--model`. A Claude seat must also
  match `claude-[a-z0-9-]+`. There is no list of allowed models there.
- The ids exist on the owner's subscriptions. `~/.codex/models_cache.json` lists
  `gpt-6.1-sol`, `gpt-6.1-terra` and `gpt-6-luna`. `antigravity models` lists
  `gemini-3.8-flash-high`. All of them, and `claude-haiku-5-5`, match
  `fleet-models`' `FULL_MODEL`.

### D1. Five runners

Add these to `RUNNERS`:

| runner | model | built like |
|---|---|---|
| `sub-codex-sol` | `gpt-6.1-sol` | `sub-codex` |
| `sub-codex-terra` | `gpt-6.1-terra` | `sub-codex` |
| `sub-codex-luna` | `gpt-6-luna` | `sub-codex` |
| `sub-antigravity-flash` | `gemini-3.8-flash-high` | `sub-antigravity` |
| `sub-haiku` | `claude-haiku-5-5` | `sub-sonnet-5`, through `_claude_argv` |

Build each Codex and antigravity runner with a helper. The helper takes the
name and model and returns a copy of the base runner with **every field the
same** except `name`, `model`, and the model id inside `argv` and `writer_argv`.
That includes `local`, `needs`, `extra_env`, `unwired`, `harness` and
`settings_must_not_grant`. So `sub-antigravity-flash` carries
`("~/.gemini/antigravity-cli/settings.json",)` and goes through the same
antigravity settings check before it spawns. `sub-codex` and `sub-antigravity` are
rebuilt through the same helpers, and their `argv`, `writer_argv`, `model`,
`family`, `needs` and `provenance` must be unchanged.

`family` is `openai` for the three Codex runners, `google` for Flash and
`claude` for Haiku, the same as the runner each is built like. `provenance` is
`us-hosted` for all five.

A comment beside the new runners names the cross-repo call they depend on:
operator/talos `reviewer-uid/review-as-revbot` at 2db65f5, which reads the
model from the seat.

### D1b. The tests that name today's runners

Four existing tests pin facts about the runner list that D1 changes on
purpose. These are all of them: on 2026-11-04 the five runners were added to a
scratch copy of `main` and the whole suite run file by file. These four were
the only new failures. Update each to the rule it stands for, not to a longer list of names:

- `tests/test_writer_runners.py` `WRITERS` (line 21) and
  `test_every_other_runner_has_no_writer_argv`: the writer set becomes the base
  three plus the four Codex and antigravity variants. `sub-haiku`, like every
  Claude runner, has no `writer_argv`.
- `tests/test_reviewer_runner.py` `test_every_runner_declares_a_full_version`
  picks `-m` by the name `sub-codex`. Pick it by harness instead (`CODEX_BIN` in
  the argv), so it holds for every Codex runner.
- `tests/test_vendor_runners.py`
  `test_only_sub_antigravity_declares_settings_must_not_grant`: every antigravity
  runner declares the antigravity settings path, and every other runner declares
  none.
- `tests/test_implementer_credential.py`
  `test_the_operator_resolves_to_oauth_token_and_every_claude_runner_needs_it`
  pins the exact set of Claude subscription runners. It becomes: every
  `claude`-harness runner except `api-sonnet` needs `oauth_token`, which
  includes `sub-haiku`.

### D2. Haiku's sandbox overlay

Add `sub-haiku` to `config/implementer-sandbox.json` `runners`, copying
`sub-sonnet-5`'s overlay exactly. `_claude_argv` reads that overlay while the
module is imported (`sandbox_settings`). Without it, importing `bin/orchestrator`
raises, and every fleet program that loads it stops.

### D3. The runner table in `docs/per-repo-models.md`

Add one row per new runner to the table that already lists `sub-codex`,
`sub-antigravity` and `sub-muse`. Each row names the model id and the evidence
for it from §2: the Codex models cache, `antigravity models`, or the Claude id.
Say that these runners are not testers (§3).

## 3. Boundaries

- **Seat nothing.** No `repo_model` row and no `fleet-models set` call. Which
  model holds a seat is the owner's decision, made in deskapp or with
  `fleet-models`, and an implementer that seated a runner it had just written
  would be approving its own work.
- **Do not change `sub-codex` or `sub-antigravity`.** Every seat on the fleet
  that holds them today has to run exactly as before. The helper refactor is
  safe only because §4 checks that the rebuilt runners equal literal copies of
  today's, on every `Runner` field.
- **A variant inherits its base runner's guards,** because a confinement or
  settings check that exists for a CLI must not depend on which model the seat
  picked. That is why D1's helper copies every field, `settings_must_not_grant`
  included.
- **The family decides the quota gate, so it must match the vendor.** mopsus
  closes a whole subscription through `_VENDOR_ACCOUNT[runner.family]`
  (`openai` → `codex`, `google` → `gemini`). Sol on any other family would keep
  spending into a Codex account mopsus has already marked as out of quota, and
  each of those reviews would end as a quota stop instead of being held. That is
  the 42 Astra quota stops of 2026-10-29 to 11-04, repeated.
- **No tester adapters.** `bin/fleet-lane`'s adapter table is keyed by runner
  name and is outside this lease. A tester seat on a new runner stops at
  `check_runner` with "no entry in this program's adapter table", which is loud.
  Adding adapters means measuring each CLI's confinement under the lane profile,
  as plan 0101 did for `sub-codex`. That is its own plan.
- **No tier membership and no prices.** Tiers live in operator/modeltiers
  (plans 0003 and 0004). Prices are eunomia plan 0197's `config/model-prices.json`.
  Writing either one here would make a second copy that drifts from the first.
- **No talos change.** §2 shows talos already passes the seat's model through.
  If a review on a new runner fails at talos's model check, the plan's premise
  is wrong. Stop and report it; do not widen talos.
- **Use exact ids only.** No `gpt-6-sol`, no `-medium`, no alias. ADR-0026 §5:
  an alias moves when the catalog does, and `validate_runner` refuses one.

## 4. Definition of done

- `tests/test_catalog_runners.py` (new) asserts, for each D1 runner:
  - the runner exists in `RUNNERS`;
  - its `model` is the exact id;
  - its `family` and `provenance` match D1;
  - `fleet-models runner_harness` returns `codex`, `antigravity` or `claude`;
  - `validate_runner(name, position)` passes at `plan_reviewer`,
    `code_reviewer`, `style_reviewer`, `lane_reviewer` and `implementer`;
  - `_VENDOR_ACCOUNT[family]` is `codex` for the three Codex runners and
    `gemini` for Flash, and `runner_account` gives the same account for an
    implementer seat on each.
- The same file asserts:
  - each Codex and antigravity variant equals its base runner on every `Runner`
    field except `name`, `model` and the model id inside `argv`/`writer_argv`;
  - `sub-codex` and `sub-antigravity` equal literal copies of today's
    `Runner` values on **every** field;
  - `sub-antigravity-flash.settings_must_not_grant` is the antigravity path.
- Prove the alarm: change one non-model element of `sub-codex-sol`'s argv by
  hand, confirm the argv test fails, and record both runs in the PR body.
- The three D1b tests pass in their rule form, and each still fails if a new
  runner breaks that rule. Prove it once by hand: drop
  `settings_must_not_grant` from the Flash runner and watch the vendor test
  fail. Record the run in the PR body.
- `python3 -c 'import runpy; runpy.run_path("bin/orchestrator", run_name="x")'`
  imports cleanly, which shows D2's overlay is there.
- No test fails that does not also fail on `main`. On 2026-11-04, 11 tests in
  `tests/test_fleet_watch.py` (broker and paging) fail on unmodified `main`.
  List whatever fails on both in the PR body, by name; do not fix them here.

## 5. Handoff

- This needs the eunomia pin to advance before a seat can use any of it.
  `fleet-models` loads `RUNNERS` from the pin, not from `~/dev/eunomia`.
- The owner's first use: seat one runner on one repo, for example
  `fleet-models set --actor operator operator/eunomia code_reviewer 1 sub-codex-sol`.
  Read the first review it posts: its `Review-provenance` line must name
  `gpt-6.1-sol`. That review is the evidence the wiring works. A unit test cannot
  show the subscription accepts the id from this account.
- Record in the PR body that tester seats stay refused (§3), so nobody seats one
  and reads the Stop as a regression.

## 6. Resources

- `bin/orchestrator` `RUNNERS`, `_claude_argv`, `sandbox_settings`, `_VENDOR_ACCOUNT`, `runner_account`
- `bin/fleet-models` `validate_runner`, `runner_harness`, `FULL_MODEL`
- `bin/mopsus` `_account_for_lease` (read only)
- `bin/fleet-lane` `check_runner` (read only)
- operator/talos `reviewer-uid/review-as-revbot` at 2db65f5 (read only)
- docs/adr/0026-any-runner-may-hold-any-position.md §4, §5
- operator/modeltiers plan 0004, the owner's tier membership
