### bin/fleet-deps

declared

**Purpose.** Keeps up to three commit statuses on the head of every open pull
request targeting `main` in each repository the watcher scans. `eunomia/deps`:
`failure` when the pull request names a plan (`Plan: <id>`) that is not on
`main` at `ready` or `done`, or whose dependencies are unmet; `success` for
everything else, including a pull request naming no plan; `pending` when it
cannot decide. `eunomia/plan-lint` (plan 0177): `failure` when `bin/fleet-plan`'s
own `lint()`, run read-only against that repository's `plans/` directory and
`governance.yaml` at the pull request's head, finds a problem in a plan file
the pull request adds or modifies; `success` at 0 problems; `pending` when the
files cannot be read; no status at all when the pull request changes no file
under `plans/`. Subcommand: `once` (one pass).

**Exit codes.**
- `0`: a pass completed, including one where some pull requests were
  undecidable (those post `pending` and page) or the repository list could
  not be read (paged, nothing checked).
- `2`: a refused run (no token from the configured helper, or the token's
  account is not the agent merger; nothing is posted and it pages), or a
  missing or unknown subcommand.

**Writes.**
- A commit status in the context `eunomia/deps`, and one in `eunomia/plan-lint`
  when the pull request touches `plans/`, on each pull request head — each
  posted only when its state or description differs from the latest status
  in that context created by the agent merger account itself; another
  account's status in the same context never suppresses a post.
- A push notification once per episode for a refusal, an unreadable list,
  or a `pending` pull request (either context), through the same channel as
  the other watchers, and marker files recording which episodes have been
  paged.
- Never uses any other account's token and never falls back to one. Reads
  the watcher's dependency check and `fleet-plan`'s lint without modifying
  either. Nothing is executed from a pull request's checkout: only its
  `plans/*.md` and `governance.yaml`, read through the forge into a
  temporary directory removed at the end of each check, are ever passed to
  `lint()`.
- Stdout: nothing. Stderr: one line per status posted or refusal.

