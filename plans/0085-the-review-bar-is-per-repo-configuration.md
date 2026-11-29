---
id: 0085-the-review-bar-is-per-repo-configuration
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "fleet-setting-changed gains an optional `repo` for a repo-scoped key; no new event type"
paths:
  - "bin/fleet-config"
  - "bin/fleet-emit"
  - "bin/fleet-collect"
  - "SPEC.md"
  - "docs/fleet-db.md"
  - "docs/review-bar.md"
  - "tests/test_fleet_config.py"
  - "tests/test_event_type_sync.py"
  - "plans/0085-the-review-bar-is-per-repo-configuration.md"
depends_on: []
---

# Which severities block a merge is set per repo

## 1. Goal

Each repo has a `review_bar`: the lowest severity that still blocks an
approval.

| value | blocks | deferred to the follow-up issue |
|---|---|---|
| `high` (default) | HIGH | MEDIUM, LOW |
| `medium` | HIGH, MEDIUM | LOW |
| `low` | HIGH, MEDIUM, LOW | nothing |

`fleet-config` holds it with a `default` layer and per-repo overrides, and it
answers the reviewer (talos plan 0010) and lynceus (plan 0015).

## 2. Deliverables

Today the bar is one sentence in the reviewer's prompt
(`dispatch-review.py`'s verdict rubric: "APPROVE — no HIGH findings remain"),
the same for every repo. It was lowered twice by the owner, for throughput. The
owner's rule, 2026-09-25: the bar is chosen per repo from lynceus, with three
choices, HIGH only, HIGH and MEDIUM, and all.

- **D1. `review_bar`, a repo-scoped key.**
  - `fleet-config set review_bar <high|medium|low> --repo <owner/repo|default>`
    and `get review_bar --repo <owner/repo> --json`.
  - `get` returns `{key, repo, value, layer, source, changed_at}`. `layer` is
    `repo` or `default`, the way `fleet-models` reports it.
  - With no rows at all, it resolves to `high` from `source: "builtin"`, which
    is today's behaviour. `builtin` means the tables were read and hold
    nothing for this repo or `default`. It never means "could not read".
  - **A read failure is an error, not a default**: `fleet.db` missing,
    locked past the timeout, or a table absent. `get` exits non-zero with
    the reason, and never answers `builtin`. A loosened bar is the one
    outcome this key exists to prevent, and talos 0010 refuses a review on a
    non-zero exit.
  - `--repo` is **required** for this key and **refused** for fleet-scoped
    keys (`dispatch_cap`, `retry_limit`), and the reverse holds too.
- **D2. Storage** is two new tables beside `fleet_setting`:
  - `repo_setting (repo, key, value, changed_at)`, written only by `set` and
    `unset`;
  - `repo_setting_change (repo, key, old, new, changed_at, actor)`, append
    only, where `new` is **nullable** and `NULL` means unset.

  Each change writes one change row and one `fleet-setting-changed` event
  whose detail carries `repo`, and `new: null` for an unset.

  **Reconstruction is from the event ledger**, not from either table. Both
  tables live in `fleet.db`, and the ledger is what survives losing it.
  - A repo-scoped replay reads `fleet-setting-changed` events that carry
    `repo`, in order, and treats `new: null` as a delete.
  - `fleet_setting`'s existing replay (`reconstruct_fleet_setting`) must
    **skip** any event that carries `repo`. Otherwise a rebuild gains a bogus
    fleet-scoped `review_bar` row, and every `fleet-collect` tick reports the
    disagreement.
  - `fleet_setting`'s replay also skips null new values, so it cannot be
    reused for this: an unset override would come back from a rebuild.
- **D2b. SPEC.md and `docs/fleet-db.md`** state the `repo` field and `new:
  null` on `fleet-setting-changed`, and name `repo_setting` and
  `repo_setting_change` as durable tables (0063's `DURABLE_TABLES`).
  `bin/fleet-emit` accepts the detail shape, and `bin/fleet-collect` runs the
  repo-scoped rebuild beside the existing one.
- **D3. `unset review_bar --repo <r>`** removes a repo override, so the repo
  follows `default` again. This is the one delete, and it is recorded as a
  change like any other. `default` cannot be unset.
- **D4. `docs/review-bar.md`**, a short page: the three values, the table
  above, and that talos plan 0010 is the reader. Not a section of
  `docs/per-repo-models.md`, because plan 0081 (open, #566) leases that file.

## 3. Boundaries

- **Do not reconstruct from `repo_setting_change`.** *Why it matters:* it
  is in the same file as the table it would rebuild, so losing `fleet.db`
  loses both. The ledger is the durable copy (SPEC Principle 2), and the DoD
  deletes `fleet.db` to prove it.
- **Do not change the reviewer here.** *Why it matters:* the bar is applied
  in talos (`dispatch-review.py`, leased by talos plan 0008 until it lands).
  This plan makes the answer exist, the same split plan 0081 made for the
  reviewer runner.
- **Do not put this in `fleet-models`.** *Why it matters:* `fleet-models` maps
  a position to a runner, and its validation is runner validation. A policy
  value in that table would need a second validator and would show up as a
  model position in lynceus's 0013 screen, which it is not.
- **Do not allow a fourth value, or `none`.** *Why it matters:* a bar that
  blocks nothing would make APPROVE unconditional. The owner named three
  choices, and HIGH always blocks.
- **Keep `high` as the resolved default with no rows.** *Why it matters:*
  every repo behaves exactly as today until someone sets a value, so merging
  this changes nothing by itself.
- **Do not make `dispatch_cap` or `retry_limit` per repo on the way.** *Why it
  matters:* the key set is closed, a decision per key. D1's refusal keeps the
  scopes from mixing.

## 4. Definition of done

- `set review_bar medium --repo operator/lynceus` then `get … --repo
  operator/lynceus --json` returns `medium` from layer `repo`, and `get …
  --repo operator/eunomia` returns `high` from `builtin`. After `set
  review_bar low --repo default`, eunomia returns `low` from layer `default`.
- `set review_bar none`, `set review_bar high` with no `--repo`, and `set
  dispatch_cap 2 --repo operator/x` are refused with no write.
- With `fleet.db` unreadable (a path to a directory, or a locked stub),
  `get review_bar --repo operator/x` exits non-zero and prints no value.
- `unset` on a repo override returns it to the default layer. `unset --repo
  default` is refused.
- Every write produces one `repo_setting_change` row (naming the repo) and
  one event with `repo` in its detail.
- With **`fleet.db` deleted entirely**, a `fleet-collect` run rebuilds
  `repo_setting` from `events.jsonl` alone: the overrides come back, and one
  that was `set` and then `unset` stays absent.
- With a repo-scoped event in the ledger, the fleet-scoped rebuild adds no
  `fleet_setting` row and reports no disagreement.
- `tests/test_event_type_sync.py` passes.
- `python3 -m pytest tests/test_fleet_config.py -q` passes under
  `pytest-randomly`.

## 5. Handoff

Give talos 0010 and lynceus 0015 the exact `get --json` shape.

## 6. Resources

- lease: branch `feat/0085-…`; paths above
- `bin/fleet-config` (0068's shape; `resolve_setting`, reconstruction)
- `bin/fleet-models` `get` output (the `layer` precedent)
- talos `dispatch-review.py` verdict rubric (~line 1199): the sentence this
  replaces
