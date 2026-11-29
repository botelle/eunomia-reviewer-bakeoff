### bin/fleet-merge

declared

**Purpose.** Merges, as the agent merger account, the pull requests ADR-0019 §4
allows on an autonomous repository: a `src` pull request under a live plan, or
that plan's `tests` pull request. Every other pull request is left alone and
the deciding check is logged. It is mechanical: no model is called. Subcommand:
`once` (one pass).

**Exit codes.**
- `0`: a pass completed, including one where some pull requests were
  undecidable (those page) or the repository list could not be read (paged,
  nothing checked).
- `2`: a refused run (no token from the configured helper, or the token's
  account is not the agent merger; nothing is merged and it pages), or a
  missing or unknown subcommand.

**Writes.**
- A merge of a pull request that passed every check, with the checked head
  commit as the expected head so a later push makes the forge refuse it. Never
  schedules an auto-merge, never rebases, never pushes, never retries a failed
  merge in the same pass.
- One log line per merge and per refusal past the autonomy check, naming the
  pull request, the head commit and the deciding check; a pull request blocked
  on the same check at the same head is logged once. A `src` pull request
  touching a protected path (check 4) does not stop there: every later check
  still runs, and the refusal logged is whichever one of those fails, or check
  4 again if none do.
- A push notification for an undecidable read or an identity failure, through
  the same channel as the other watchers, and marker files recording which
  episodes have been paged. The same channel also carries, once per pull
  request head, a page for a `src` pull request refused only at check 4 with
  every later check holding: title "Ready for your merge", body naming the
  repository, pull request number, plan, head and protected path, and the
  pull request's web URL. A pull request refused at any other check, or at
  check 4 together with a later one, never pages.
- Never touches a critical repository, not even to comment.
- Stdout: the log lines.

