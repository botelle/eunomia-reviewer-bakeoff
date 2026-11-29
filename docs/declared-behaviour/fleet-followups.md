### bin/fleet-followups

declared

**Purpose.** Meant to run hourly, on a per-repository timer
(`config/followups.conf`, hours; `-1`, the default for every repository,
is off): re-checks the open `Follow-ups from review of #N` issues
(implementer-authored, in enrolled repositories whose timer is due)
against `main`, at most `followup_triage_batch` per run, with one
read-only model session per issue, under the repo's `followup_triage`
seat (`bin/fleet-models`, plan 0186 — independent of `mediator`; falls
back to `sub-sonnet` when unset). It posts one wrapper-written triage
comment per issue and acts only on the owner's `close`, `keep` and `fix`
verbs. See `docs/followups.md`.

**Exit codes.** `0` on a run (including a paused one, one with every
repository off or none due, which reads nothing from the forge, and one
that lost the lock), `2` on a refused runner, a bad timeout or no token.

**Writes.** Issue comments; on the owner's `close`, ticks the `gone`
items and closes the issue. `followup-triaged` and `followup-closed`
events, and one page per run that triaged anything. After a completed
run, the time of that run for each repository it covered, in a small
state file under the fleet directory (a refused run records nothing, so
the timer stays due). It opens no pull request and edits nothing without
the owner's verb.

