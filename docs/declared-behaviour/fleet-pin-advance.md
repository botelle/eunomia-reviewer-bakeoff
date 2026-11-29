### bin/fleet-pin-advance

declared

**Purpose.** Fast-forwards a stale, detached-HEAD "pin" worktree — the kind
every scheduled or background unit reads instead of a session's own
checkout — onto its configured upstream, but only once a check confirms
the target repository's default branch is protected, i.e. reaching that
commit already required a reviewed merge. Never restarts any process that
reads the pin.

**Exit codes.** `0` always on a normal run, including "nothing configured
to advance" and "another instance is already running" (a non-blocking
single-instance lock, so a second run exits cleanly rather than racing).
`2` on malformed flags. Per-pin failures are collected and reported, never
turned into a nonzero process exit.

**What it refuses** (reported per pin, process still exits 0): a pin that
isn't cleanly stale (dirty tree, attached branch, missing worktree, not a
repository, unreachable upstream); a stale pin whose current head isn't an
ancestor of the target; uncommitted local changes immediately before the
checkout; a repository the protection check can't resolve or won't vouch
for.

**Writes.**
- Its own non-blocking lock file.
- On advance: moves the pin worktree's detached head to the new commit —
  nothing else in that worktree changes.
- Event `pin-drift` (reused, not a new event type), `detail` recording the
  path, ref, the transition from stale to current, and the action taken
  with old and new commits.
- A push notification stating a restart is due and that this tool never
  performs one itself, recorded to the fleet's shared page log the same
  way `fleet-leak-watch` records its own.
- Stdout: one line per advanced pin, plus a summary count of advanced
  versus refused.

