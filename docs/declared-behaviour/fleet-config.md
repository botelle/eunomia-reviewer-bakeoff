### bin/fleet-config

declared

**Purpose.** The single writer for a small, closed set of fleet-scoped
settings (the dispatch concurrency cap, and the per-runner test-lane run
cap `lane_run_cap`, which has no default) held in the fleet's
shared database, with every change also appended as a durable event so the
setting can be rebuilt from the event ledger alone if the database is
lost. Subcommands: `get`, `set`, `list`.

**Exit codes.**
- `0`: success for `get`, `list`, and `set` (including a no-op `set` to an
  already-current value).
- `1`: `get` given a key outside the closed settings set; `set` given an
  unknown key or a value that fails that key's own validation, or the
  durability write to the event ledger failing — in which case the whole
  database write is rolled back, so a change is never made unless the
  ledger accepted it too.
- argparse's own exit 2 on malformed CLI arguments.

**Writes.**
- Database: a settings table (one row per key: current value, last-changed
  timestamp) and an append-only change-audit table (one row per write: an
  id, timestamp, an actor string, a source label, the key, and its old and
  new value).
- Event emitted on every value-changing `set`: `fleet-setting-changed`,
  appended before the database transaction commits. `detail` carries
  exactly the key and its old and new value — documented as never to carry
  a credential.
- Stdout: `get` prints the key, its value, source, and last-changed time
  (or the same as JSON). A key with neither an environment fallback nor a
  default (`lane_run_cap`) with no row prints `unset`, source `unset`
  (JSON `"value": null`) and exits 0; `list` prints one line per row; `set` prints a
  confirmation or "unchanged" line.
- No forge object; no filesystem writes beyond the database file and its
  own journal sidecars.

