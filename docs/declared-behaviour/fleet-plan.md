### bin/fleet-plan

declared

**Purpose.** Subcommands over feature plan files: `lint`, `list`, `show`,
`audit`, `graph`, `ledger`.

**Exit codes.**
- `0`: `list`; `show` (id found); `ledger` (repository scope resolved,
  regardless of database state); `lint` with zero errors; `audit` with no
  refusal (a finding of "not built" is itself a normal, non-failing
  result); `graph` with no dependency cycle.
- `1`, grouped: `lint` — at least one plan fails validation (missing or
  invalid required front-matter, a missing required section, an id not
  matching its filename, an id claimed twice, an unresolvable or cyclical
  dependency, or an unfilled required section); `show` — no plan resolves
  under the given id; `audit` — refused outright because the checkout is a
  shallow clone (or shallowness couldn't be confirmed) or the target
  ref's tree couldn't be read; `graph` — the dependency graph contains a
  cycle (the graph is still emitted; the exit code is the only failure
  signal).
- `2`: `ledger` — the repository couldn't be determined and none was
  given explicitly; argparse's own exit 2 on a missing or unknown
  subcommand or an invalid choice value.

**Writes.**
- Nothing on disk by default — every subcommand except `graph --out` is
  read-only over the plan files, the pointed-at database (opened
  read-only for `ledger`), and, for `ledger --verdict` or
  `ledger --with-filings`, the forge.
- `graph --out PATH` writes the chosen format (a graph document, a diagram
  description, or an image) to that path; with no `--out`, the same text
  goes to stdout.
- No event, no forge object created or modified, no database table
  written — the whole program is a reader and reporter.

**Shape.** `lint` errors and dependency warnings are one string per
finding. `audit`'s per-plan result names its state (not built, touched
after filing, undecidable, error) plus supporting evidence, scoped to
draft-status plans only. `graph` emits a node/edge/cycle structure, each
edge carrying its form (a plan dependency, a path dependency, or an
external one) and whether it is satisfied. `ledger` emits per-plan rows
(status, run count, outcome, pull-request state, review rounds, a
classification of claimed/stalled) alongside a fixed set of caveat notes
explaining what that classification does and doesn't mean. In
`--format json` only (plan 0196), every row also carries `submitted_by`
(`"intakeapp"`, `"cli"`, or `null`) and `stages` — a fixed-order object
keyed `submitted`/`approved`/`implementation`/`review`/`test`/`merged`,
each naming its own state (`empty`/`running`/`completed`/`failed`/
`unknown`), timestamps, attempt count, budget and token usage; see
`docs/plan-ledger.md` for the full shape. `--with-filings` additionally
reads the forge for each row's filing pull request (same effect on
`submitted`/`submitted_by` as `--verdict`) and appends rows, `status:
"in-review"`, for plan files added by an open pull request not yet on
`main`.

