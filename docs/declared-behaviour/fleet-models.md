### bin/fleet-models

declared

**Purpose.** The single writer of per-repository "which runner fills which
agentic role" configuration (implementer, plan reviewer, code reviewer,
tester, and other named roles) in the fleet's shared database, with every
write mirrored to the event ledger for durability, and a reconstruction
routine able to rebuild the table from that ledger alone.

**Exit codes.**
- `0`: `list`, `get`, `set`, `disable`, `enable`, `policy show`,
  `policy denied` all completed — including "no rows", "unchanged", and
  "already disabled/enabled" as normal outcomes; `policy check` and
  `policy diff` when nothing is denied.
- `1`: `set` given a runner name outside the known runner registry, an
  invalid position, or a value failing an internal check; the ledger
  append for a write failing (the whole write is rolled back — see the
  Records section for the durability convention this shares with
  `fleet-config`); `disable`/`enable` given a row that doesn't exist;
  `policy check`/`policy denied`/`policy diff` given an unknown runner or
  an unreadable/malformed `config/model-policy.json` or
  `config/model-catalog.json` (plus its pin).
- `4`: `policy check` names a runner a deny rule refuses at the given
  position (and, for the v2 schema, ordinal and declared paths) for the
  given repository, printing one `denied: ...` line per matching rule;
  `policy diff` names a changed file a `change`-or-`read` deny rule binds.
- argparse's own exit 2 on malformed CLI arguments.

**Writes.**
- Database: a configuration table (one row per repository, position, and
  ordinal — runner name and a disabled flag; rows are never deleted,
  removal is the disabled flag, and a disabled slot's ordinal is never
  reused) and an append-only change-audit table (one row per write: id,
  timestamp, actor, source, repository, position, ordinal, old/new runner,
  old/new disabled flag).
- Event `repo-model-changed` appended per config change, before the
  database transaction commits. `detail` carries the change id, source,
  position, ordinal, and old/new runner and disabled values — documented
  as never carrying a credential.
- Event `seat-access-changed` appended per reviewer-seat access change
  (`access set`), before the transaction commits. `detail` carries the
  change id, source, position, ordinal and old/new access — never a credential.
- Stdout: `list` prints one line per row; `get` prints one line per
  position with the resolved runner and which layer resolved it, or a
  marker if nothing resolves (an unresolvable runner name prints an error
  line to stderr rather than failing the whole command); `set` /
  `disable` / `enable` each print one confirmation line.
- `policy check` prints `allowed` or one `denied: ...` line per matching
  rule; `policy denied --json` prints `{"whole_repo", "read", "change",
  "rules"}` for the runner/position/repository (v1: all empty); `policy
  diff --files-from <file|->` prints `allowed` or `denied: <file>: ...`
  for the first changed file a rule binds (v1: always `allowed`); `policy
  show --json` prints `{"policy": <the parsed config/model-policy.json>,
  "catalog_groups": <the catalog's groups>}` — the catalog half is read and
  reported whatever the policy's own version is, which is what lets `policy
  show` prove the vendored catalog itself loads clean even while the
  shipped policy stays `v: 1`.
- Reads, never writes, `config/model-catalog.json` and its sibling
  `config/model-catalog.pin.json` (a vendored, hash-pinned copy of
  operator/modeltiers's `catalog.json`) whenever the policy is `v: 2` — a
  v2 deny's model group is defined there, not in the policy file — and
  always for `policy show` (above), whichever version the policy is.
- No forge object; no subprocess beyond loading sibling modules in-process
  (not `subprocess`).

`UNDECIDED:` unlike `fleet-ci`, this file does not wrap its database
operations in a caught, dedicated exit path — a locked or corrupt database
would surface as an unhandled exception rather than a documented exit
code.

