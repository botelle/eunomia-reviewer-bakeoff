### bin/fleet-quota

declared

**Purpose.** The one writer of the usage-limit gate (plan 0094): one row per
scope (`session`, `weekly`, `model:<bucket>`) saying whether new work may
start. `observe` reads UsageBar's `latest.json`; `close` records a stop;
`open` is the owner's override (`open review-path:<repo> --by owner [--for <hours>]`, default 24, 1–168, also holds the gate open against failing review-path probes for that window); `check` answers a one-off script; `status`
prints the rows. `probe-review-path <repo>` (plan 0095) runs the review
dispatcher's pinned prerequisites for one repo and writes `review-path:<repo>`
from the result; `close` refuses a `review-path` scope, which only that
subcommand closes. `observe`, `close`, `open`, `check` and `status` read one
local file and never contact a network service; `probe-review-path` also reads
the review dispatcher's published call contract (`FLEET_REVIEW_CONTRACT`) and
execs the pinned programs (`FLEET_REVIEW_PINS`) as subprocesses with the
token-helper variables removed from their environment.

**Exit codes.**
- `0`: every subcommand but `check` succeeds, including a write that changed
  nothing; `check` finds the scope (or, with none named, session and weekly)
  open.
- `75` — `check`: a gate is closed. A script stops here and starts no further
  run. `check` with no `--scope` ignores `review-path:*` scopes;
  `check --scope review-path:<repo>` reports that one. `probe-review-path`: a
  pinned call failed, or a pinned program or the pin directory is missing.
- `1` — `check`: no gate is recorded for the scope, so its state is unknown.
  `probe-review-path`: the probe cannot judge (contract missing or unparseable,
  `v` not 1, an unknown rule, or an `argv` that does not render); it changes
  nothing.
- argparse's own exit 2 on an unknown scope, an unparseable `--resets-at` or
  malformed CLI arguments.

**Writes.**
- `fleet.db`: the `quota_gate` table (one row per scope) and the
  `quota_transition` table (one row per close or open), both created on first
  use.
- One `quota-closed` or `quota-opened` event per transition, through
  `fleet-emit`, `detail` carrying scope, by, evidence, `resets_at` and
  `percent` when a meter read one. A write that changes nothing emits nothing.
- For `session` and `weekly` only, one page per transition through
  `bin/orchestrator`'s `notify()`: `fleet held: <scope> limit, until <time|unknown>`
  or `fleet released: <scope> reset (<by>)`.
- `probe-review-path` on exit 75 closes `review-path:<repo>` `by probe`, on 0
  opens it, on 1 writes nothing; the gate's `evidence` is
  `probe:<UTC timestamp>:<entry id>` and never stderr. `open review-path:<repo>
  --by owner --for <hours>` (1–168, default 24) also records an `override`
  transition: for that long a failing probe prints and pages but does not
  close the gate. `--for` is refused for any other scope, and validated before
  the gate opens.
- Stdout: `closed`/`opened`/`unchanged`, one line per gate for `status`, for
  `probe-review-path` the one-line result, and for `check` the line `closed <scope> until <resets_at or unknown>`,
  `open <scopes>` or `unknown <scopes>`.

