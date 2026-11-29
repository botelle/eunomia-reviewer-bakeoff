---
id: 0178-a-reviewer-seat-sets-its-repo-access
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/fleet-collect"
  - "bin/fleet-emit"
  - "bin/fleet-events"
  - "SPEC.md"
  - "docs/declared-behaviour.md"
  - "tests/test_seat_access.py"
  - "tests/test_reviewer_runner.py"
  - "docs/per-repo-models.md"
  - "plans/0178-a-reviewer-seat-sets-its-repo-access.md"
depends_on: []
---

# A reviewer seat says whether it reads the repository or only the change

## 1. Goal

Each reviewer seat (repo, position, ordinal) carries an access setting, `repo`
or `change`, that the owner can set and `fleet-models` reports. A repo seat
inherits the default row's setting for that position, as runners already do.
With nothing set, every seat resolves to what it gets today on a non-lane pull
request, so merging this changes no review.

## 2. Deliverables

### Why, measured 2026-10-31

- The review replay (talos `replay-review.py`, corpus `2026-10-29-open-models-4`,
  talos `a8f2e1a`) ran Opus 5.5 on eunomia #951, a status deadlock, four times
  with read access to the repository and four times with the change only. With
  access it rated the bug HIGH 4 of 4 times. With the change only it rated it
  lower 4 of 4 times and approved. Access mattered as much as the model.
- Today access is not a seat property. talos `dispatch-review.py` decides it per
  dispatch: `has_tools = not args.no_tools and not args.via_api`, then forces it
  off for a lane PR (talos plan 0028) and for a style review (talos plan 0031).
  Only the `claude` harness has a tool-using review path. Codex, antigravity and
  muse reviews run tool-less in their sandbox profiles (talos plan 0033), and an
  epeius reviewer gets the prompt only.
- The owner wants the setting where the seat is chosen: a "Repo access / Change
  only" choice on each reviewer cell in lynceus, defaulted per position.

### D1. Storage: `seat_access`, with its own history

A new table in the fleet DB, created by `fleet-models` the way `repo_model` is:

```sql
CREATE TABLE IF NOT EXISTS seat_access (
  repo       TEXT    NOT NULL,   -- 'operator/eunomia', or 'default'
  position   TEXT    NOT NULL CHECK (position IN ('plan_reviewer','code_reviewer',
                                                   'style_reviewer','lane_reviewer')),
  ordinal    INTEGER NOT NULL CHECK (ordinal >= 1),
  access     TEXT    NOT NULL CHECK (access IN ('repo','change','inherit')),
  created_at REAL    NOT NULL,   -- unix seconds
  updated_at REAL    NOT NULL,
  PRIMARY KEY (repo, position, ordinal)
);
CREATE TABLE IF NOT EXISTS seat_access_change (
  id         TEXT NOT NULL PRIMARY KEY,  -- ULID, as repo_model_change
  ts         TEXT NOT NULL,              -- ISO-8601 UTC, as repo_model_change
  actor      TEXT NOT NULL,
  source     TEXT NOT NULL,
  repo       TEXT NOT NULL,
  position   TEXT NOT NULL,
  ordinal    INTEGER NOT NULL,
  old_access TEXT,                       -- NULL when the row is created
  new_access TEXT NOT NULL               -- 'repo' | 'change' | 'inherit'
);
```

No row, or a row with `inherit`, means "inherit". Rows are never deleted:
clearing a setting writes `inherit`, the way `repo_model` disables rather
than deletes. So an empty table can only mean the table was lost, which the
rebuild in D1b depends on. The history holds every change. One helper in
`fleet-models` writes both tables, in one transaction, and is the only
writer.

### D1b. Durable, like `repo_model` (plan 0063)

An owner's `change` setting is a decision no other source can re-derive, so it
gets the same three protections `repo_model` has:

- **Classified.** Add `seat_access` and `seat_access_change` to `DURABLE_TABLES`
  in `bin/fleet-collect`. The completeness test fails until every table is
  classified.
- **On the ledger.** Every write appends a `seat-access-changed` event, through
  the same path `_log_change` uses for `repo-model-changed`. Its `detail`
  carries `change_id`, `source`, `position`, `ordinal`, `old_access` and
  `new_access` only. Add the type to the closed event sets in `bin/fleet-emit`
  and `bin/fleet-events`, and describe it in `SPEC.md` beside
  `fleet-setting-changed`. A write the ledger can't record is not made, as for
  `repo_model`.
- **Rebuildable.** `reconstruct_seat_access` replays those events in order
  into an absent or empty `seat_access`, never into a table that survived,
  matching `reconstruct_repo_model`. Each event upserts its row to
  `new_access`, `inherit` included, so a cleared setting replays as cleared.
  `bin/fleet-collect` calls it beside `_reconstruct_repo_model`, with the same
  ledger-complete guard and report.
- **Documented.** `docs/declared-behaviour.md` gains `seat-access-changed`
  wherever it lists event types. `test_event_types_match_spec_and_fleet_emit`
  compares that doc with `SPEC.md` and `bin/fleet-emit`.

### D2. Resolution

`resolve_access(con, repo, position, ordinal)` returns `(access, layer, reason)`:

1. the repo's own `seat_access` row, layer `repo`;
2. else the `default` row for that position and ordinal, layer `default`;
3. else the harness default, layer `harness`: `repo` for a `claude` runner and
   `change` for every other harness.

"The runner" is the one `resolve()` gives that seat at that moment: the repo's
own `repo_model` row, else the default row's. For a `set` on the default row,
it's the default row's runner. A seat whose runner can't be resolved resolves
to `change`, with `settable: false` and a reason: `"no runner at this seat"`,
or the refusal text when `resolve()` raises `UnknownRunner` or a policy
refusal. One bad seat never fails `access show --all` as a whole.

Then two ceilings apply, each with a `reason`, and neither can be lifted by a
row:

- the seat's runner has no harness that can read a repository (anything but
  `claude`): `change`, reason `"<harness> reviews without tools"`;
- the position is `lane_reviewer` or `style_reviewer`: `change`, reason naming
  talos plan 0028 or 0031.

So with no rows at all, every seat resolves to today's behaviour for that
position. One case stays outside what this table can express: talos withholds
tools from a lane pull request by the pull request, not the position, so a
`code_reviewer` seat set to `repo` still reviews a lane pull request without
tools. `access show` says so in each `code_reviewer` and `plan_reviewer` seat's
`note`: "lane pull requests are always reviewed without tools (talos plan
0028)". That way the screen never claims more than talos grants.

### D3. The CLI

```
fleet-models access show <repo>|--all --json
fleet-models access set <repo> <position> <ordinal> repo|change|inherit [--actor] [--source]
```

- `show` prints one object per reviewer seat: `repo`, `position`, `ordinal`,
  `access`, `layer`, `reason` (null unless a ceiling or a missing runner fixed
  the value), and `settable`, which says whether `repo` can be set. It is
  false exactly when `reason` is set. `change` and `inherit` are always
  accepted, because narrowing access is never refused and `note` (null unless D2's lane note applies).
  `--all` prints every repo in `repos.conf` plus `default`, in one call, so the
  grid can load in one call rather than one per repo. Lynceus reads this. It does not parse `fleet-models get`,
  whose text shape lynceus already parses (`api/lynceus/models.py`
  `_parse_get`) and which this plan must not change.
- `set … repo` refuses, naming the ceiling, when D2's ceiling would override
  it. `set … change` and `set … inherit` are accepted at every seat.
  A refusal writes nothing.
- `set` on a seat with no `repo_model` row of its own is allowed. Access inherits
  separately from the runner.

### D4. `reviewers --json` carries `access`

`tests/test_reviewer_runner.py`'s
`test_reviewers_prints_the_default_and_the_repo_ab_arm` asserts the exact
reviewer objects, so it is updated to include `access`.

Every object `cmd_reviewers` prints gains `"access": "repo" | "change"`, the
resolved value. Consumer: operator/talos `dispatch-review.py`
`resolve_reviewers`, which reads it under talos plan 0038. The key is additive,
and talos ignores it until then, so this ships first. State in the code comment
beside it that talos's `contracts/eunomia-calls.json` lists it as optional under
talos 0038.

### D5. `docs/per-repo-models.md`

A section on seat access: the two values, the inheritance order, the two
ceilings and why each exists, and the Opus measurement above as the reason the
setting exists.

## 3. Boundaries

- **Unset means today.** With no `seat_access` rows, `reviewers --json` reports
  for every seat the access that `dispatch-review.py` grants today, because a
  default that silently grants a different access to live reviews would change the fleet
  without a decision.
- **The ceilings can't be overridden by a row,** because a lane PR carries
  vendor-written tests nobody has read, and a style review reads only its
  evidence folder. talos enforces both regardless of its flags. A setting that
  appeared to lift them would be a lie in the UI, and if talos ever trusted it,
  an escape.
- **Access is not a provenance decision,** because whether a model may see a repository
  at all is the model policy's job (plan 0155). This plan adds no policy rule and
  doesn't consult one beyond what `validate_runner` already does.
- **`fleet-models get`'s output is unchanged,** because lynceus parses its text. New
  data goes out through `access show --json`.
- **No actor column on `seat_access`,** because who changed it lives in
  `seat_access_change`, one entry per change. A `last_updated_by` on the row
  would overwrite the only copy.

## 4. Definition of done

- `tests/test_seat_access.py`, against a temp DB:
  - no rows: a `plan_reviewer` or `code_reviewer` seat resolves to its
    harness default (`claude` to `repo`, everything else to `change`), and
    every `lane_reviewer` and `style_reviewer` seat to `change` by ceiling;
  - inheritance: a repo row wins, then the default row;
  - each ceiling forces `change`, sets `reason`, and makes `set … repo` refuse
    with nothing written;
  - `inherit` keeps the row with `access = 'inherit'`, resolves like no row,
    and logs `new_access = 'inherit'`;
  - every successful `set` writes one `seat_access_change` row with old and new
    values, and `updated_at` moves;
  - `reviewers --json` carries `access` and stays otherwise byte-identical to
    today for an existing DB;
  - durability: every write appends one `seat-access-changed` event; after
    dropping `seat_access`, `fleet-collect` restores every row's `access` from
    the ledger, including a seat that was set and then cleared to `inherit`.
    `created_at` and `updated_at` come from the first and last event's `ts`, so
    they match the originals only to the ledger's timestamp precision;
  - one seat whose runner raises `UnknownRunner` shows `settable: false` with
    the refusal in `reason`, and `access show --all` still prints every other
    seat; and the completeness test passes with both tables in
    `DURABLE_TABLES`;
  - a seat whose runner can't be resolved is `settable: false`.
- The full suite passes.

## 5. Handoff

Record which seats on the live fleet DB resolve to `repo` today, as the
`access show` output for the default row and one repo, so talos 0038 can check
it changes nothing.

## 6. Resources

- talos `dispatch-review.py`: `has_tools` and the lane and style overrides.
- talos plans 0028 (lane PRs without tools), 0031 (style review), 0033
  (subscription reviewers tool-less).
- `~/dev/.fleet/replay/p37-opus-r*` (with repository) and
  `p37-opus-diffonly-r*` (change only), the measurement.
- lynceus `api/lynceus/models.py` `_parse_get`, the parser that must not break.
