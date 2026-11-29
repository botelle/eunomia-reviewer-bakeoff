---
id: 0219-a-followup-triage-spends-the-vault-token
status: done
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "bin/fleet-followups"
  - "tests/test_followups_claude_token.py"
  - "tests/test_fleet_followups.py"
  - "docs/followups.md"
  - "plans/0219-a-followup-triage-spends-the-vault-token.md"
depends_on: []
---

# A follow-up triage spends the vault's Claude token and says why a session failed

## 1. Goal

`fleet-followups triage` authenticates its sessions with the same vault-held
Claude token the orchestrator uses, so triage comments are posted again, and a
session that fails is logged with its reason instead of "no output".

## 2. Deliverables

### What is true on `main` today (measured 2026-11-10 on opshost)

- `followups.log` has 95 `triage failed` lines. 94 say `the session produced no
  output`, including every one of the last twelve (eunomia #803 to #833). The
  last triages that posted were around eunomia #599 to #609.
- `spawn_session` builds a `claude -p … --output-format json` command whose
  environment is only `_ENV_ALLOW` (`PATH`, `HOME`, `USER`, `LOGNAME`,
  `TMPDIR`, `LANG`, `LC_ALL`). So the CLI can only use the operator's own
  Claude login.
- On opshost that login does not exist: `claude auth status` reports
  `"loggedIn": false`. The orchestrator's own docstring records that the
  Keychain login "lapsed unnoticed on 2026-10-05", and plan 0116 moved the
  orchestrator to the vault's `claude setup-token` value through
  `claude_token()` / `FLEET_CLAUDE_TOKEN_CMD`. `fleet-followups` was never
  moved.
- Running the exact command the triage builds, in an empty directory, returns
  JSON with `"is_error": true` and `"result": "Failed to authenticate: OAuth
  session expired and could not be refreshed"`, and exits non-zero.
  `spawn_session` turns every non-zero exit into `(None, None)`, which
  `triage_issue` reports as `the session produced no output`. The reason is
  dropped.

### D1. The session gets the operator's Claude token

Before the batch's first session, `fleet-followups` fetches the token once with
the orchestrator's own `claude_token()` (bin/orchestrator, plan 0116), which it
already loads as `orch`. The token goes into each session's environment as
`CLAUDE_CODE_OAUTH_TOKEN`, and nowhere else: not argv, not a file, not the log.

- If the fetch fails, the run stops before any session, with one log line that
  names the helper variable and says the token could not be fetched (the
  `Stop` reason `claude_token()` already gives, which never quotes helper
  output). No issue is marked as failed for it, because no issue was tried.
- `ANTHROPIC_API_KEY` stays out of the session environment, as today.

### D2. A failed session says why

`spawn_session` returns the reason when there is no usable result, and
`triage_issue` logs `triage failed — <reason>`. The reasons, in order of
checking:

- the session timed out after `SESSION_TIMEOUT`;
- the CLI's JSON says `"is_error": true`: log its `result` text, at most 200
  characters;
- non-zero exit with no JSON: log the exit code and the last line of stderr,
  at most 200 characters;
- exit 0 with empty output: `the session produced no output`, as today.

Any text logged from the session passes through the fleet's existing
credential redaction first.

### D3. The docs say how the session authenticates

`docs/followups.md` gains a short paragraph: the session spends the vault's
Claude token through `FLEET_CLAUDE_TOKEN_CMD`, there is no Keychain fallback,
and a failed session's reason is in `followups.log`.

## 3. Boundaries

- **Do not fall back to the operator's Keychain login, and do not tell anyone
  to run `claude auth login`,** because plan 0116 retired that login for the
  fleet: it lapsed unnoticed once, and a fallback would hide the next lapse
  exactly the way this one was hidden.
- **Put the token only in the child's environment,** because argv is visible
  to every process on the host and a log or file outlives the session.
- **Reuse `orch.claude_token()` rather than writing a second fetcher,**
  because one helper call path means one place that knows how a token is
  fetched and how its failure is reported.
- **Do not change the runner, the seat or the model selection,** because plan
  0186 gives triage its own seat and leases the same file. This plan changes
  only how the session authenticates and what a failure logs.
- **Do not log the session's full output,** because it can quote issue text
  and file contents. The 200-character reason is enough to act on.

## 4. Definition of done

- `python3 -m pytest tests/test_followups_claude_token.py tests/test_fleet_followups.py -q`
  passes. The new tests use a fake token helper and a fake `claude`:
  - the token reaches the session's environment as `CLAUDE_CODE_OAUTH_TOKEN`
    and appears in no argv and no log line;
  - a failing helper stops the run before any session and marks no issue;
  - a fake `claude` printing `{"is_error": true, "result": "Failed to
    authenticate: …"}` and exiting 1 is logged as `triage failed — Failed to
    authenticate: …`;
  - a timeout, a non-JSON non-zero exit and an empty exit-0 each log their
    own reason.
- Live, on opshost: `fleet-followups triage` for `operator/eunomia` with
  `followup_triage_batch` at 1 posts one triage comment on a follow-up issue.
  Link it in the PR body, and quote the `followups.log` line.

## 5. Handoff

In the pull request body, record:

- the live triage comment's link and its log line;
- that the 95 failed triages since 2026-10-05 will be picked up again by the
  normal tiers, at `followup_triage_batch` per day.

## 6. Resources

- `bin/fleet-followups`: `spawn_session`, `build_spawn`, `triage_issue`,
  `_ENV_ALLOW`.
- `bin/orchestrator`: `claude_token()`, `rejected_prefix()` (read only).
- `docs/followups.md`, `plans/0116-the-implementer-spends-a-minted-token.md` (the token move),
  `plans/0186-followup-triage-has-its-own-seat.md`.
