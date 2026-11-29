---
id: 0062-one-arena-many-cells
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-arena"
  - "docs/arena.md"
  - "tests/test_fleet_arena.py"
  - "plans/0062-one-arena-many-cells.md"
depends_on:
  - "path:bin/fleet-models"
  - "path:docs/per-repo-models.md"
---

# One arena repository, many cells

## 1. Goal

A plan/implementer/reviewer model comparison runs as N cells against **one**
repository, and every cell's record carries the base commit and the resolved
position→runner map it actually ran with — so a result is attributable from the
record itself rather than by joining a start time against a change log.

## 2. Deliverables

### The gap, measured on `main` @ `e910e18`

**A per-run runner override exists for exactly one of seven positions.**
`bin/orchestrator:71` documents `EUNOMIA_IMPL_RUNNER` as the "per-run runner
override"; `:720` (`resolved_implementer_env`) fills it from `repo_model`; `:790`
reads it; and `:763` already states the intent in so many words — "`EUNOMIA_IMPL_RUNNER`
is what makes a bakeoff arm". The other six positions in `repo_model`'s CHECK
constraint — `plan_reviewer`, `code_reviewer`, `tester`, `mediator`,
`impl_supervisor`, `test_supervisor` — resolve from the per-repo table only, and
`code_reviewer` is a position a bakeoff has to vary.

**Nothing records what a run resolved to.** `dispatch` is a VIEW
(`bin/fleet-collect:117`), derived from `event` and `dispatch_phase`; its columns
carry neither the base commit nor which runner filled which position. Recovering
a cell's assignment means joining its start time against `repo_model_change`.
That is a derived number standing in for a measurement.

**No arena concept exists.** `git grep -iE '\b(bakeoff|arena)\b'` over `bin/`,
`config/` and `tests/` returns nothing.

**D1 — `bin/fleet-arena`, one executable, three verbs.**

- `fleet-arena cell --repo <arena> --plan <repo-relative path> --base <full sha>
  --assign <position>=<runner>[,...] [--round <name>]` — runs exactly one cell:
  resolves and pins the assignment, checks the base, dispatches the orchestrator,
  and writes the record.

**`--base` is an assertion the cell checks, not a selector.** The orchestrator
has no base input: a fresh dispatch calls `lib.add_worktree(repo, lease_id,
"origin/main")` with the ref hardcoded, and `create_branch` branches from that
detached HEAD. Every cell therefore branches from whatever the arena's `main` is
at dispatch time, and nothing outside `bin/orchestrator` can change that
(§3 forbids editing it here). So `fleet-arena` fetches the arena, resolves
`origin/main` itself, and **refuses when it differs from `--base`** — before any
row is written and before the orchestrator starts. `base_sha` is then the commit
`fleet-arena` verified the arena's `main` to be, which is the commit the
orchestrator will branch from. Recording the flag verbatim while the orchestrator
branched from something else would be the derived-number defect §1 names, with a
column that says otherwise. `plan_sha` is read the same way — `git show
<base_sha>:<plan path>` — not from a file the operator handed over.
- `fleet-arena list [--repo] [--round]` — one line per cell.
- `fleet-arena show <cell-id>` — the full record, assignment map included.

**`--assign` accepts only positions the orchestrator actually reads, and the
set is one.** `resolve_repo` is called from a single site in `bin/orchestrator`
— `resolved_implementer_env`, with the literal `"implementer"`. The other six names in `repo_model`'s CHECK
constraint (`bin/fleet-models:93-94`) appear nowhere else in `bin/`: they are a
vocabulary the table admits, not a wiring the orchestrator honours. `--assign
code_reviewer=...` must therefore **exit non-zero naming that fact**, not write a
row. See §3 for why the reviewer in particular is not a gap to close here.

**D2 — an `arena_cell` table in `fleet.db`, created by `bin/fleet-arena`.**
Plain columns, no JSON in the queried fields, per plan 0048's precedent: `fleet.db`
already holds non-derived tables (`review`, `model_price`, `repo_model`), so this
joins an existing tier rather than breaking a rule.

```sql
CREATE TABLE IF NOT EXISTS arena_cell (
  cell_id    TEXT    NOT NULL PRIMARY KEY,  -- ULID from the writer
  ts         TEXT    NOT NULL,              -- ISO-8601 UTC, cell start
  repo       TEXT    NOT NULL,              -- the arena, e.g. 'operator/arenarepo'
  round      TEXT    NOT NULL,              -- 'build' | 'add-feature' | operator's own
  plan_sha   TEXT    NOT NULL,              -- content hash of <base_sha>:<plan path>
  base_sha   TEXT    NOT NULL,              -- origin/main as verified == --base; what the orchestrator branched from
  branch     TEXT    NOT NULL,              -- per cell: cell/<plan-slug>/<cell_id>
  pr         INTEGER,                       -- NULL until one is opened
  lease      TEXT,                          -- joins dispatch/dispatch_phase
  outcome    TEXT    NOT NULL DEFAULT 'running',
  CHECK (outcome IN ('running','opened','failed','abandoned'))
);

CREATE TABLE IF NOT EXISTS arena_cell_assignment (
  cell_id   TEXT    NOT NULL,
  position  TEXT    NOT NULL,
  ordinal   INTEGER NOT NULL DEFAULT 1,
  runner    TEXT    NOT NULL,
  source    TEXT    NOT NULL,   -- how this position got its runner
  effective INTEGER NOT NULL,   -- 1 if the orchestrator reads this position
  PRIMARY KEY (cell_id, position, ordinal),
  CHECK (source IN ('assigned','repo_model','default','pinned')),
  CHECK (effective IN (0,1))
);
```

**All seven positions get a row, every cell** — not only the ones `--assign`
named. A record that lists two positions invites the reader to assume the rest
were neutral, and they were not: they were defaults, or pinned. `source` says
which, and `effective` says whether anything read the value at all. `pinned`
means a runner the fleet fixes by policy and no flag can move (today: every
reviewing position, per §3), and its `runner` is the name that policy fixes.

**D3 — the assignment is written before dispatch, in one short transaction,
and nothing is held across the run.** The `arena_cell` row and its seven
assignment rows go in under a single `BEGIN IMMEDIATE` that lasts milliseconds;
the orchestrator is spawned only after it commits. There is **no lock per arena
and cells do not serialise**: the one position the orchestrator reads is
`implementer`, and it is carried in `EUNOMIA_IMPL_RUNNER` — `resolved_implementer_env`
returns before touching `repo_model` when that variable is set — so two cells on
one arena share no state for a lock to protect. A lock held "for the cell's
duration" would also never release in practice: after the review loop the
orchestrator enters `steward`, whose only exit is the PR reaching a terminal
state, and §3 says cell PRs stay open. The second cell would wait on an operator.

**D4 — the lease and branch are minted by `fleet-arena`, one per cell.** The
orchestrator reads its branch from the lease record and never recomputes it, and
`create_branch` refuses a ref already on `origin` or held by a running worktree.
Both minting paths that exist today (`fleet-watch`'s `feat/<plan-slug>`, or
borrowing its lease) yield one branch name per plan, so the second cell on a plan
would be refused and recorded `failed`. `fleet-arena` therefore writes its own
lease record naming `cell/<plan-slug>/<cell_id>` — the `cell_id` is what makes N
cells on one plan N branches. That is a second minting path, and D5 says so
explicitly so it is kept in step with `fleet-watch`'s.

**D6 — `tests/test_fleet_arena.py`** proves: an unknown position or runner is
refused before anything is written; a `--base` that is not the arena's
`origin/main` is refused before anything is written; the recorded assignment
equals what the orchestrator was launched with (not what the table said
afterwards); two cells on one plan get two distinct branches; and a cell whose
dispatch fails is recorded `failed` with its assignment intact rather than
deleted.

**D5 — `docs/arena.md`**: the two tables, the base check and why `--base` is an
assertion, the per-cell branch and lease minting (and that it is a second path
beside `fleet-watch`'s), and the operator recipe for a round.

## 3. Boundaries

- **Do not edit `bin/orchestrator` here.** It is leased by the open branch
  `plans/0037-two-reviews-that-never-met`. Everything this plan needs from it —
  the branch it reads from the lease record, the `EUNOMIA_IMPL_RUNNER` override,
  the hardcoded `origin/main` base — is consumed as it is. Only `implementer`
  has a per-run override; the other six positions resolve from `repo_model`
  with no run dimension, and making them variable per cell needs an override in
  `bin/orchestrator`. That is the follow-on, once the lease clears.

- **Do not add an event type.** `EVENT_TYPES` is a closed set pinned across
  `bin/fleet-emit`, `bin/fleet-events` and `SPEC.md` by
  `tests/test_event_type_sync.py`. A cell record is experiment data, not fleet
  history — the ledger answers "what did the fleet do", and an arena answers "what
  did this comparison measure". Widening a closed set to carry the second is how
  the first stops meaning anything.

- **Document the tables in `docs/arena.md`, not `docs/fleet-db.md`**, even though
  `fleet-db.md` is where tables are normally described. This plan's paths are
  deliberately all-new so it leases nothing anyone else is editing, and the
  tables are experiment data that belong beside the operator recipe that fills
  them. The one-line pointer from `docs/fleet-db.md` to `docs/arena.md` is for
  the next PR that touches `fleet-db.md`, not this one.

- **`fleet-arena` does not score a cell and must not learn how.** The outcome
  metric is an independently authored test suite that never sees any cell's code;
  a harness that both runs the arm and grades it is the same model marking its own
  work one level up. `outcome` records what happened to the *dispatch*, not
  whether the code was any good.

- **`fleet-arena` never merges a cell branch and never flips a plan's status.**
  Cells are branches and pull requests that stay open or get closed. A merged cell
  would move the arena's `main` out from under every later cell in the round, which
  is exactly the comparability the whole plan exists to protect.

- **`--base` is required, must be a full SHA, and is checked, not obeyed.** The
  orchestrator branches from the arena's `origin/main` and nothing here changes
  that; the flag exists so a round cannot silently drift — eunomia's own `main`
  moved from PR #95 to #461 inside ten days. A cell whose `--base` is not the
  arena's `origin/main` is refused with both SHAs in the message, and the operator
  either resets the arena or states a new base for the round. Refuse a short SHA
  too — it is ambiguous in a repo's future, and the record outlives the run.

- **The arena repository must NOT be enrolled in `FLEET_WATCH_REPOS`.**
  `fleet-arena` spawns the orchestrator itself, with the assignment pinned. A
  watcher scanning the arena would dispatch its own arm off any `ready` plan that
  reached the arena's `main` — a run with no cell record, no pinned base and no
  assignment, indistinguishable in the tree from a measured one. Enrolment is not
  a prerequisite here; it is the failure. The repo is still created by the
  standing new-repo checklist, as an operator step outside this plan.

- **The reviewing positions are pinned by policy, and this plan does not unpin
  them.** `~/agent/dispatch-review.py` fixes its model in a module constant and
  refuses a `--model` flag deliberately: it posts `Review-provenance: model=...`,
  and that line has to be true, so no fallback is configured and a refusal fails
  loud. Varying the reviewer would make the provenance line a claim about
  something else. That is a decision with a written rationale, not an oversight to
  patch in passing — it needs an ADR that says what an approval means when the
  approver varies. Record such positions as `source='pinned', effective=0` and
  let the record say so.

## 4. Definition of done

Runnable by the implementing session, against a scratch `fleet.db`:

1. `python3 -m pytest tests/test_fleet_arena.py -q` passes.
2. `bin/fleet-arena cell --repo operator/<scratch> --plan <repo-relative path>
   --base <full-sha> --assign implementer=sub-sonnet --round smoke`, with
   `<full-sha>` equal to the arena's `origin/main`, writes exactly
   one `arena_cell` row and **seven** `arena_cell_assignment` rows — one per
   position in the CHECK set — of which exactly one has `source='assigned'` and
   `effective=1`. `fleet-arena show` reproduces all seven.
3. `--assign implementer=no-such-runner` and `--assign code_reviewer=sub-opus`
   each exit non-zero and write **no** row — verified by row count before and
   after, not by reading the message. The second names the reason: the only
   `resolve_repo` call site in `bin/orchestrator` is `resolved_implementer_env`,
   with the literal `"implementer"` (name the function, not a line number —
   plan 0037 edits that file and a number drifts on its first merge).
4. `--base main` and `--base <7-char>` are both refused, and so is a full SHA
   that is not the arena's `origin/main` — all three before any row is written.
5. Two `cell` invocations against one arena and one plan, started together,
   produce two records with two distinct branches, whose assignments are each
   internally consistent; neither carries the other's runner. Neither waits on
   the other: both reach `running` before either orchestrator exits.
6. `python3 bin/fleet-plan lint plans/0062-one-arena-many-cells.md` is clean.

## 5. Handoff

Record in the PR body: the ULID source used for `cell_id`; whether
`resolved_implementer_env` could be reused as-is or had to be called differently
from outside `bin/orchestrator`; and what the lease record `fleet-arena` writes
looks like next to `fleet-watch`'s — the fields it copied and the ones it had to
invent for a per-cell branch — because a second minting path is a second thing
to keep in step, and the diff between the two is what the follow-on will read.

Also record, for the follow-on: the full list of positions that turned out to be
`effective=0`. That list is the real scope of "make the other positions
variable", and it is longer than this plan needed to assume.

## 6. Resources

- `bin/fleet-models` — `repo_model`, the position CHECK set, the runner validator
- `bin/orchestrator:699` `RUNNERS`; `:717` `DEFAULT_RUNNER`; `:720`
  `resolved_implementer_env`; `:763` the bakeoff-arm comment
- `bin/fleet-collect:104` `dispatch_phase`; `:117` why `dispatch` is a view
- `docs/per-repo-models.md`, `docs/fleet-db.md`, `docs/plan-dispatch.md`
- plan 0048 (`repo_model` precedent for a non-derived table in `fleet.db`)
