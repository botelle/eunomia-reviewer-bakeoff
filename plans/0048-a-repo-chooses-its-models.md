---
id: 0048-a-repo-chooses-its-models
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "docs/fleet-db.md"
  - "docs/per-repo-models.md"
  - "tests/test_repo_models.py"
  - "plans/0048-a-repo-chooses-its-models.md"
depends_on:
  - "path:docs/adr/0009-a-lane-may-have-a-supervisor.md"
  - "path:docs/adr/0010-a-document-binds-only-if-something-holds-it-true.md"
---

# A repository's model choices are configuration, and something reads them

## 1. Goal

Which model runs at each agentic position is a **per-repo setting the
orchestrator actually obeys**, and it changes without a pull request — so the
A/B question ADR-0009 poses can be asked one repository at a time instead of one
environment variable at a time.

## 2. Deliverables

### The gap, measured

There is **no per-repo model configuration anywhere**. The whole of `config/` on
2026-09-13 is `impl-bounds.conf`, `mopsus.conf`, `repos.conf`,
`review-bounds.conf`, `secret-patterns.conf` and `services.conf`.

Runner selection is two lines in the orchestrator: `DEFAULT_RUNNER =
"sub-sonnet"`, and an `EUNOMIA_IMPL_RUNNER` environment override read per run.
A repository cannot express a preference at all, and the only way to run a
second arm is to set a variable on one invocation.

**D1 — two tables in `fleet.db`, created by `bin/fleet-models`.** Plain columns,
no JSON, no SQLite-only types, so this survives a move to another SQL engine
without shims. `fleet.db` already holds non-derived tables — `review` and
`model_price`, created and filled by `bin/fleet-reviews` from Forgejo — so this
joins an existing tier rather than breaking a rule. See §3 on the doc that says
otherwise.

```sql
CREATE TABLE IF NOT EXISTS repo_model (
  repo      TEXT    NOT NULL,            -- 'operator/eunomia', or 'default'
  position  TEXT    NOT NULL,
  ordinal   INTEGER NOT NULL DEFAULT 1,  -- 1 for singletons, 1..n for lists
  runner    TEXT    NOT NULL,            -- a key in the orchestrator's RUNNERS
  disabled  INTEGER NOT NULL DEFAULT 0,  -- soft delete; rows are never removed
  PRIMARY KEY (repo, position, ordinal),
  CHECK (position IN ('implementer','plan_reviewer','code_reviewer',
                      'tester','mediator','impl_supervisor','test_supervisor')),
  CHECK (ordinal >= 1),
  CHECK (disabled IN (0,1))
);

CREATE TABLE IF NOT EXISTS repo_model_change (
  id          TEXT    NOT NULL PRIMARY KEY,  -- ULID from the writer, not a sequence
  ts          TEXT    NOT NULL,              -- ISO-8601 UTC
  actor       TEXT    NOT NULL,              -- 'user:forgejo:7' | 'cli:operator'
  source      TEXT    NOT NULL,              -- 'fleet-models' | the control app
  repo        TEXT    NOT NULL,
  position    TEXT    NOT NULL,
  ordinal     INTEGER NOT NULL,
  old_runner  TEXT,                          -- NULL on create
  new_runner  TEXT,                          -- NULL on disable
  old_disabled INTEGER,
  new_disabled INTEGER
);
CREATE INDEX IF NOT EXISTS repo_model_change_repo ON repo_model_change(repo, ts);
```

**Positions and their cardinality**, from ADR-0009 §1's *agentic* rows and
nothing else:

| position | cardinality | default |
|---|---|---|
| `implementer` | exactly 1 | the `default` row |
| `plan_reviewer` | 1..n | 1 |
| `code_reviewer` | 1..n | 1 |
| `tester` | 1..n | 1 (ADR-0006 §3 as amended: one or more) |
| `mediator` | 0 or 1 | none |
| `impl_supervisor` | **0 or 1** | **none** (ADR-0009 §2) |
| `test_supervisor` | **0 or 1** | **none** (ADR-0009 §2) |

**D2 — removal is `disabled = 1`, and a row is never deleted.** *An ordinal is
never reused.* Adding a reviewer after disabling #2 of 3 gives #4, not #2. The
change log and, later, review records name ordinals; renumbering would silently
rewrite what an existing record meant.

**D3 — resolution, stated and tested**: `EUNOMIA_IMPL_RUNNER`, then the
`(repo, position, ordinal)` rows where `disabled = 0`, then the `('default',
position, …)` rows, then `Stop`. No built-in constant at the end of that chain —
`impl-bounds.conf`'s rule, and the reason is money: a setting that silently
reverts to a code default is an unattended process spending more than the
operator set.

**D4 — every write appends to `repo_model_change`.** ADR-0006 §1 (amended
2026-09-13) makes a configuration change the audit trail that *replaces* a
merged pull request for this class of setting. A change with no record is the
worse half of that trade.

**D5 — `bin/fleet-models`**: `list`, `get <repo>`, `set <repo> <position>
[<ordinal>] <runner>`, `disable`, `enable`. It is the one writer — a human and
the control app's API both go through it, so D4's record has a single producer.

**D6 — the orchestrator obeys it**, replacing `DEFAULT_RUNNER` as the first
choice while leaving `EUNOMIA_IMPL_RUNNER` above everything: a bakeoff arm stays
a one-liner, which the orchestrator's own docstring calls the point.

**D7 — `docs/per-repo-models.md`** and **D8 — `tests/test_repo_models.py`**.

## 3. Boundaries

**Only ADR-0009 §1's agentic positions get a row.** *Why it matters:* the first
attempt at this screen listed seven roles and three of them have no model —
`fleet-watch` never talks to one, `fleet-bundle`'s only "claude" string is a
directory it skips, and the implementation *lane* is the deterministic wrapper.
A dropdown that changes nothing is worse than a missing one: it is a control the
operator will believe.

**The fleet watcher does not appear.** *Why it matters:* it is fleet-scoped, and
a per-repo row for it would imply the fleet can have more than one dispatcher.

**`repo_model` and `repo_model_change` must never enter `fleet-collect`'s drop
list.** *Why it matters:* on a schema-version bump the collector drops an
explicit tuple — `session`, `turn`, `tool_use`, `ingest`, `event`,
`dispatch_phase` — and rebuilds them from transcripts. Config is derivable from
nothing, so a table that joins that tuple is erased on the next version bump
with no error. It is a hand-maintained tuple, which is exactly why the test in
§4 asserts the absence rather than trusting the current value.

**`docs/fleet-db.md` is corrected here, under ADR-0010 §3.** *Why it matters:*
it opens with *"a read-only view over history — nothing writes back"*, and that
stopped being true when `bin/fleet-reviews` began writing `review` and
`model_price` from Forgejo. A session reading that line concludes configuration
cannot live here and designs around a constraint that does not exist — which is
what happened while this plan was being written, with the contradicting schema
on screen.

ADR-0010 §3 says a document that constrains design **carries a test or is marked
as description**. This is that rule's first application, so the correction is
not prose alone: the doc must describe **two tiers** — derived tables
`fleet-collect` drops on a schema bump, and durable tables it must not — and §4
asserts the tiers against the source rather than against the sentence.

**A runner name is validated against `RUNNERS` at write time, and again at
read.** *Why it matters:* the registry holds an entry (`local-qwen`) that is
declared and deliberately unwired, and reaching it is a hard stop. A config that
accepts any string converts that hard stop into a dispatch-time failure on a
repository nobody was watching. Refuse the write.

**A row whose runner is not in `RUNNERS` stops the run.** *Why it matters:*
`impl-bounds.conf` established this and the reason is money — a bound that
silently reverts to a built-in default is an unattended process spending more
than the operator set. A model that silently reverts costs the same way and is
harder to notice, because the run still succeeds. The `CHECK` constraints cover
the position and the ordinal; the runner name cannot be a `CHECK` because
`RUNNERS` is a Python registry, so it is validated at write **and** at read.

**No model is inferred for a repo that has not chosen one.** *Why it matters:*
the `default` line applies, and that is the whole mechanism. Guessing per repo
— by tier, by language, by size — makes a configuration screen unable to explain
its own behaviour.

**This plan does not serve HTTP.** *Why it matters:* the control app's read and
write routes are the next plan, and building them here would put an endpoint in
front of a setting nothing obeys yet. The order is deliberate — the orchestrator
obeying the file is the risk; the screen is not.

## 4. Definition of done

- `fleet-models set operator/eunomia implementer sub-opus` writes the row and one
  `repo_model_change`; `fleet-models get operator/eunomia` reports `sub-opus`
  **and which layer it came from** (repo row vs `default` row).
- A repo with no row resolves to the `default` row. Deleting the `default` row
  for a position makes a dispatch **stop**, not fall back to `sub-sonnet`.
- `EUNOMIA_IMPL_RUNNER` still wins over both, asserted.
- `fleet-models disable operator/eunomia code_reviewer 2` sets `disabled = 1`,
  **leaves the row present**, and a subsequent `set` of a new code reviewer
  allocates ordinal **3**, not 2 — asserted by reading the table back.
- A `set` naming a runner absent from `RUNNERS` is refused at write time with
  the known names in the message; a row whose runner has since left `RUNNERS`
  is refused at **read** time too.
- Two `set` calls produce two change rows; a `set` to the value already in force
  produces none.
- **`repo_model` and `repo_model_change` survive a forced schema-version bump**
  — the test writes rows, stamps `user_version` backwards, runs the collector,
  and asserts the rows are still there. It also asserts neither name appears in
  `fleet-collect`'s drop tuple, read from the source.
- The DDL uses no `AUTOINCREMENT`, no `SERIAL`, no `BOOLEAN`, and no
  SQLite-only function — asserted by parsing the schema text, so a later
  convenience cannot quietly cost portability.
- `docs/fleet-db.md` describes both tiers and names the drop list.
- `python3 -m pytest tests/test_repo_models.py -q` passes.

## 5. Handoff

Record whether the two-table split survived contact with the control app's write
route — in particular whether `repo_model_change` carried enough to answer "who
changed this and when" without the app keeping its own log. ADR-0006 §1 makes
that record the audit trail; if the app ends up needing a second one, the record
is under-specified, not the app.

Record what the first repository to set a non-default model actually changed,
and whether churn moved. ADR-0009's baseline is 34 dispatches, all `sub-sonnet`,
mean 0.83 review rounds, 29% failure. This plan makes a second arm possible; it
is not itself evidence that one is worth running.

## 6. Resources

- [ADR-0009](../docs/adr/0009-a-lane-may-have-a-supervisor.md) §1 — the
  mechanical/agentic table these rows come from; §2's optional supervisors
- `config/impl-bounds.conf` and `plans/0042-*` — why a setting that silently
  reverts to a code default is a defect
- `bin/fleet-reviews` — the precedent: non-derived tables in `fleet.db`
- `bin/fleet-collect` — `SCHEMA_VERSION`, and the drop tuple §3 guards
- `bin/orchestrator` — `RUNNERS`, `DEFAULT_RUNNER`, `resolve_runner`
- [ADR-0006](../docs/adr/0006-blackbox-test-lanes.md) §1 as amended — a
  configuration change replacing a reviewed merge, and the record owed with it
- [ADR-0010](../docs/adr/0010-a-document-binds-only-if-something-holds-it-true.md)
  §3 — the rule this plan first applies, and §1 on why `docs/fleet-db.md` never
  bound anything in the first place
