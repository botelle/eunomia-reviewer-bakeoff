---
id: 0197-tokens-cost-and-findings-are-recorded
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-collect"
  - "bin/fleet-reviews"
  - "config/model-prices.json"
  - "tests/test_fleet_collect.py"
  - "tests/test_fleet_reviews.py"
  - "tests/test_model_prices.py"
  - "docs/fleet-history.md"
  - "docs/fleet-db.md"
  - "docs/declared-behaviour.md"
  - "plans/0197-tokens-cost-and-findings-are-recorded.md"
depends_on: []
---

# Every model's tokens, API-equivalent cost and review findings are recorded

## 1. Goal

For every model the fleet runs, writer and reviewer alike, `fleet.db` holds
the tokens it used and each review's HIGH, MEDIUM and LOW counts. `fleet-reviews
--report` shows per model and per PR: reviews, approvals, findings by
severity, tokens, seconds, and the API-equivalent cost at official list
prices, for subscription runs too.

## 2. Deliverables

### What is true on `main` today (measured 2026-11-03)

- `fleet-collect` reads Claude transcripts only, from `~/.claude/projects`
  and `/Users/Shared/dispatch-review/transcripts`. Codex, Gemini/antigravity
  and Muse runs are almost absent from `session`: 16 sessions, against 64
  Codex and 106 Muse reviews last week.
- Writer transcripts in `~/dev/.orchestrator-transcripts/` already hold each
  non-Claude run's usage (Codex `"usage":{"input_tokens":…}` and `token_count`,
  antigravity `result.usage`). Nothing reads them.
- `review` stores the verdict only. Severities live in review bodies; talos
  `file-followups.py` already parses them (its `_MARKER`).
- `model_price` exists (`bin/fleet-reviews` ~line 121) and is **empty**.
  `fleet-reviews` reports tokens, not dollars, and says so in its docstring.
- `lane_run.usage_json` is set on 94 of 97 runs. Plan 0190 adds the model.

### D1. Writer tokens for every family

`fleet-collect` also ingests `~/dev/.orchestrator-transcripts/*.log`. Take
the runner and model from the run log's `routed` and `writer-start` lines,
and the usage from the family's final usage record: Codex `turn.completed` /
`token_count`, antigravity `result.usage`, Muse's result. Write `session`
rows with `kind` naming the writer, keyed by the lease, idempotent like the
existing ingest. A Claude writer is already counted, so skip it rather than
count it twice.

### D2. Reviewer tokens from the review itself

`fleet-reviews --backfill` parses talos plan 0042's
`Review-provenance-usage:` line from each review body and stores in, cached,
cache-write, out and seconds on the review. Before 0042 ships, or for a key
written `unknown`, the value is null.

### D3. Findings by severity

The same backfill counts each review's HIGH, MEDIUM and LOW findings with the
rules `file-followups.py` uses (its `findings` fenced block and `_MARKER`
headings), and stores the three counts on the review. A review that states no
findings stores zeros. A body the parser cannot read stores nulls, never
zeros.

### D4. Official prices and API-equivalent cost

- `config/model-prices.json`, owner-maintained. Each entry gives a model; its
  `effective_from` date (`null` means "from the start of the records"); the
  `checked_on` date; the `source` URL of the vendor's official pricing page;
  and per-million-token prices for `input`, `cached_input`,
  `cache_write_short`, `cache_write_long` and `output`. A price the page does
  not give is `null`. An optional `long_context` block gives the threshold in
  input tokens and its own prices. A test validates the shape.
- Ship it with exactly these owner-approved entries, checked on the vendors'
  own pages on 2026-11-03. Copy the values; never fetch or derive them.

| model | effective_from | input | cached_input | cache_write_short | cache_write_long | output | source |
|---|---|---|---|---|---|---|---|
| claude-fable-5-1 | null | 10.00 | 0.25 | 12.50 (5 min) | 20.00 (1 h) | 50.00 | platform.claude.com/docs/en/about-claude/pricing |
| claude-opus-5-5 | null | 4.00 | 0.20 | 5.00 (5 min) | 8.00 (1 h) | 20.00 | same |
| claude-sonnet-5-5 | null | 2.00 | 0.10 | 2.50 (5 min) | 4.00 (1 h) | 10.00 | same |
| claude-sonnet-5 | null | 2.00 | 0.20 | 2.50 (5 min) | 4.00 (1 h) | 10.00 | same |
| gpt-6-astra | null | 10.00 | 1.00 | 12.50 (30 min) | 25.00 (12 h) | 50.00 | developers.openai.com/api/docs/pricing |
| gemini-4-argon-high | null | 2.00 | 0.10 | null | null | 10.00 | aistudio.google.com/docs/pricing |
| gemini-4-argon-high | 2026-12-01 | 4.00 | 0.20 | null | null | 20.00 | same |

  - gpt-6-astra has a `long_context` block over 272,000 input tokens: input
    20.00, cached 2.00, cache writes 25.00 (30 min) and 50.00 (12 h), output
    75.00.
  - gemini-4-argon-medium uses the same two rows as -high. The page prices
    the model, not the effort level, and counts thinking tokens as output.
  - **No entry for muse-wonder-1.0.** Meta publishes no per-token price for it
    on its own pages, and third-party figures are not official, so it shows
    `—` until the owner adds Meta's price.
  - Hosted OpenRouter models and local Ollama models get no entry in this
    plan.
- `fleet-reviews --report` computes the API-equivalent cost at read time. For
  each run it uses the entry with the latest `effective_from` on or before the
  run's date, where a `null` `effective_from` covers every earlier date. It
  computes this for every run, subscription included, labelled
  "API-equivalent". A model with no price shows `—`, and the totals say how
  many runs they exclude.

### D5. Report

`fleet-reviews --report` (and `--report --repo R`) gains, per model:

- reviews, approvals, and HIGH, MEDIUM and LOW counts;
- tokens and seconds;
- API-equivalent cost.

Per PR it gains rounds, findings by severity and total cost. Keep the existing
columns.

### D6. Specs

Document the new columns, the price file and the report in
`docs/fleet-db.md`, `docs/fleet-history.md` and `docs/declared-behaviour.md`.

No HTTP route or screen changes in this plan. eunomia plan 0196's ledger can
read the stored tokens per stage.

## 3. Boundaries

- **Cheap: no new service, timer or network call**, because the owner asked
  for this to be cheap (2026-11-03). Both jobs already run, and every number
  is already on disk or in the forge's review bodies.
- **Prices are never fetched**, because they are a dated, sourced owner
  decision. Rates change, and were misapplied twice on 2026-09-02 (see
  `fleet-reviews`' docstring). A price lives in a reviewed file with its date
  and its URL.
- **Store tokens; compute dollars on read**, because a price correction must
  not rewrite history, and must not need a migration.
- **Absent is null, never zero**, because a zero understates cost in every
  total it joins. That covers an unreadable body, a missing usage line, a
  model with no price, and an `unknown` count.
- **Keep each vendor's precision**, because UsageBar reports Gemini in
  fractions and the others in whole percents. Round nothing on the way in.
- **Follow the fleet's table conventions** (the `design-a-table` skill) for
  any column or table added, because these rows will be joined and kept for
  years.
- **Don't double-count Claude writers**, because `~/.claude/projects` already
  holds them.

## 4. Definition of done

- `tests/test_fleet_collect.py`: a redacted Codex writer transcript and an
  antigravity one each ingest with the right model and counts. Re-running the
  ingest changes nothing. A Claude writer is not counted twice.
- `tests/test_fleet_reviews.py`:
  - a body with a usage line stores it, and one without stores nulls;
  - severity counts are right for a `findings`-block body, a heading-style
    body and a no-findings body, and an unreadable body stores nulls;
  - the report applies the price dated on or before the run;
  - a model with no price shows `—`, with the exclusion count.
- `tests/test_model_prices.py` rejects a missing `checked_on` or `source`, a
  negative price, and two entries for one model with the same
  `effective_from`. It checks that the shipped file equals D4's table, and
  that a run on 2026-11-30 prices gemini-4-argon-high at 2.00/10.00 and a run
  on 2026-12-01 at 4.00/20.00.
- Run `fleet-reviews --backfill` then `--report` on opshost. Paste per-model rows
  for the last 7 days in the handoff.

## 5. Handoff

Name each model with no price, so the owner can add them. Record how many
reviews had no usage line, because those come from before talos 0042.

**Measured on opshost, 2026-11-08**, `fleet-reviews --backfill` then `--report`
against `operator/eunomia`'s real review history (1264 reviews backfilled;
819 pull requests, 1788 reviews total). Per-model rows for the last 7 days
(`submitted_at >= 2026-11-01`), `model | reviews | approvals | findings
H/M/L (summed, NULLs excluded) | with a usage line`:

| model | reviews | appr | H | M | L | usage line |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | 162 | 113 | 1 | 1 | 5 | 0 |
| gpt-6-astra | 55 | 24 | 30 | 37 | 1 | 0 |
| z-ai/glm-5.3-20260816 | 52 | 32 | 9 | 66 | 179 | 0 |
| claude-fable-5-1 | 31 | 21 | 4 | 56 | 93 | 0 |
| muse-wonder-1.0 | 30 | 16 | 11 | 62 | 20 | 0 |
| gemini-4-argon-high | 15 | 13 | 0 | 0 | 0 | 0 |
| gemini-3.8-flash-high | 9 | 1 | 9 | 11 | 14 | 0 |
| claude-sonnet-5-5 | 1 | 0 | — | — | — | 0 |

**0 of these 355 reviews carry a usage line** — talos plan 0042 has not
shipped as of this measurement, so every `usage_*` column is `NULL` across
the whole table, not only the last 7 days (1788 of 1788, repo-wide). Nothing
is priced yet for the same reason: `--report`'s API-equivalent total is `—`
on every row.

**Models seen with no price row**, so the owner can add them:
- `muse-wonder-1.0` — already excluded by D4 (no official Meta per-token price).
- `z-ai/glm-5.3-20260816` — a hosted OpenRouter model, out of this plan's scope per D4.
- `gemini-3.8-flash-high` — not in the owner's table above; only the two
  `gemini-4-argon-*` rows are priced.
- Also seen repo-wide, outside the last 7 days: `claude-opus-5` and
  `claude-sonnet-5` (bare, undashed ids — an older naming generation, distinct
  from the priced `claude-opus-5-5`/`claude-sonnet-5`), and `claude-fable-5`
  (likewise, distinct from the priced `claude-fable-5-1`). Whether these name
  the same served model under an old id, or something the owner wants priced
  separately, is the owner's call.
- A handful of `model` values are parser artefacts from `_PROV`, pre-existing
  and outside this plan (e.g. a quoted fragment picked up as `model=`
  mid-sentence) — not real model names, and not a regression from this plan.

## 6. Resources

- `bin/fleet-collect` (ingest loop ~line 1100), `bin/fleet-reviews`
  (`backfill`, `report`, `model_price`).
- talos `file-followups.py` (`_MARKER`, the `findings` block) and talos plan
  0042 (the usage line). Both are cross-repo reads, so add call-site comments
  naming the repo, path and commit.
- UsageBar's `latest.json` for the precision note.
