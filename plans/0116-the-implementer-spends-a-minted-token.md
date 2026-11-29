---
id: 0116-the-implementer-spends-a-minted-token
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none. No SPEC section moves and no lease shape changes. One credential kind joins `_INITIATOR_CREDENTIALS`, and one gate scope, `credential`, joins plan 0094's `quota_gate` and reuses its `quota-closed`/`quota-opened` events, and mopsus gains one failure class. No new event type."
paths:
  - "bin/orchestrator"
  - "bin/fleet-quota"
  - "bin/mopsus"
  - "tests/test_implementer_credential.py"
  - "docs/plan-dispatch.md"
  - "docs/quota-gate.md"
  - "plans/0116-the-implementer-spends-a-minted-token.md"
depends_on: []
---

# The implementer spends a minted token, not the operator's Keychain login

## 1. Goal

Every Claude implementer run authenticates with the `claude setup-token` OAuth
token from the vault. The orchestrator fetches the token for each run and puts
it in that child's environment only. The first run whose credential is
rejected closes a `credential` gate on plan 0094's machinery, which holds
dispatch fleet-wide until the owner reopens it. One dead credential then costs one failure and one page,
not a failure for every plan the watcher can reach.

## 2. Deliverables

### D0. The outage this answers, measured 2026-10-05. Re-measure before relying on it.

Every implementer run on opshost from 2026-10-05 21:02 local time onward exited
`rc=1` after 0 seconds. Each transcript ends in a `<synthetic>` assistant
message and a result with `is_error: true`,
`terminal_reason: "api_error"` and `result: "Failed to authenticate: OAuth
session expired and could not be refreshed"`. Eight plans failed that evening,
in eunomia (0110, 0114, 0115), speakhush (0006) and others. Each one emitted
`plan-failed`, and the watcher then paged "Orchestrator dead / no open marked
PR" for each.

The cause was the `local_cli` credential. It is the operator's interactive
`claude` login, which lives in the macOS login Keychain and is refreshed only
while something interactive keeps it alive. When the refresh token lapsed,
nothing in the fleet could tell until a spawn failed, and nothing stopped the
next spawn. The last successful implementer run was 2026-09-30.

The token this plan uses already exists, and so does its path. The vault on
vaulthost holds `kv/claude/oauth`, which `~/bin/fetch-claude-oauth-token.sh` reads
through the `claude-oauth-read` AppRole and revokes afterwards. The reviewer
(`~/agent/dispatch-review.py`, `REVIEWER_ENV_ALLOW`) already spends it this
way: the spawner fetches it, and the child receives it in its environment. The
implementer is the one Claude spawn on the fleet that does not.

### D1. A second credential kind: `oauth_token`

`_INITIATOR_CREDENTIALS["operator"]` becomes `"oauth_token"`. The `local_cli`
kind stays defined, so a runner can still name it, but the operator no longer
resolves to it.

Every runner in `RUNNERS` whose family is `claude` or `fable` and whose `needs`
is `"local_cli"` changes to `needs="oauth_token"` and
`extra_env=("CLAUDE_CODE_OAUTH_TOKEN",)`. That covers `sub-sonnet`, `sub-opus`,
`sub-fable`, `sub-opus-5-5` and `sub-sonnet-5`. `sub-antigravity` and
`sub-codex` keep `local_cli`, because their login is a different vendor's
(`~/.gemini/`, `~/.codex/`) and this plan is not about them. `api-sonnet` is
unchanged.

`resolve_credential`'s docstring and the comment above `_INITIATOR_CREDENTIALS`
are rewritten to say what is now true. The comment lists the branches that do
not exist yet; this plan builds one of them, so it moves out of that list.

### D2. The fetch: once per run, by the spawner, into the child only

Add `claude_token()` beside `token_for`. It runs the command in
`FLEET_CLAUDE_TOKEN_CMD`, defaulting to `~/bin/fetch-claude-oauth-token.sh`,
with the same `sh -c` / timeout / last-non-empty-line handling that `token_for`
uses. When the helper does not run, exits non-zero or prints nothing, it raises
`Stop`. The `Stop` message names the variable and the helper path, and never
any of the helper's stdout.

`run_implementer` calls it immediately before `Popen`, only when
`route.needs == "oauth_token"`. It sets the value into the dict that
`implementer_env(route)` returned, and nowhere else. Specifically, not into
`os.environ`, so the review command (`run_review`, which copies `os.environ`)
and any later spawn cannot inherit it.

The `implementer-start` log line already records `credential=cred.kind`, so it
will now read `credential=oauth_token`. No line, event, page or transcript
carries the token.

### D3. The `credential` gate, on plan 0094's machinery

`bin/fleet-quota`: `credential` joins `HOLDING_SCOPES`, so the
`quota.held()` check at the top of `fleet-watch`'s `_cycle` holds dispatch
while the gate is closed, with no edit to `bin/fleet-watch`.

**The reason (`bin/orchestrator`).** After the implementer exits, read the
final `result` record of the redacted transcript. Classify it as an auth
rejection when `is_error` is true and either `api_error_status` is 401 or 403,
or `result` matches the CLI's auth phrases: today "Failed to authenticate",
"Not logged in", "OAuth session expired" and "Invalid API key". A `Stop` from
D2's fetch is one too. Either way, the `plan-failed` reason starts with a
prefix that mopsus's classifier maps to a new class, `credential`, in the way
a usage-limit stop maps to `quota` today.

**Closing, holding and requeue (`bin/mopsus`).** A `credential` failure
follows the path a `quota` failure already takes (`close_gate_for_failure`,
held while closed, requeued once open). It closes the `credential` gate with
`resets_at` unknown and the lease as evidence. Generalise that path over the
scope rather than copying it. `credential` is not added to
`RETRYABLE_CLASSES`: the gate decides when it retries, not `retry_limit`.

**Opening.** Only the owner opens it, with `fleet-quota open credential --by
owner` after a re-mint. Two openers must be made unable to open it:
`observe()`, because the meter knows nothing about credentials, and mopsus's
gate probe (`_gate_probe_model` returns None for `credential`), for the reason
in Boundaries.

### D4. Docs

- **`docs/plan-dispatch.md`:** where it fixes the credential as "opshost, as the
  logged-in user", it now says the implementer spends the vault token, fetched
  per run. It names the helper and the variable, and states the renewal duty below.
- **`docs/quota-gate.md`:** adds the `credential` scope. Covers mopsus
  closing it, that only the owner opens it, the requeue, and the command to
  reopen it after a re-mint.
- **Renewal duty (same section of `plan-dispatch.md`):** a setup-token lasts
  about a year and carries no expiry the CLI will report (`claude auth status`
  has no expiry field). The control is a calendar reminder to re-mint before
  lapse, plus this gate as the backstop.

## 3. Boundaries

- **Don't put the token in a plist, in `fleet-watch`'s environment or in
  `os.environ`.** The comment above `_INITIATOR_CREDENTIALS` and the reasoning
  above `_ENV_ALLOW` say the same thing: a secret here is "a keyvault pull at
  startup, not an inherited variable". An inherited variable reaches every
  process the watcher spawns, so `fleet-watch:_child_env` would need a denylist
  entry. This codebase uses denylists only where it cannot avoid them.
- **Don't fall back to `local_cli` when the fetch fails.** That is the
  plausible kindness `resolve_credential`'s docstring already refuses. The
  fallback is the Keychain login that just failed silently, and a run served by
  it would be logged as `oauth_token`. Fail with `Stop` and close the gate.
- **Don't add `CLAUDE_CODE_OAUTH_TOKEN` to `_ENV_ALLOW`.** It belongs on the
  runners that need it (`extra_env`), so that `local-qwen`, `sub-codex`,
  `sub-antigravity` and any future open-weights runner never receive it. Plan
  0072's refusal of a credential on an open-weights runner depends on exactly
  that distinction.
- **Don't claim the token is confined to the CLI.** `claude`'s Bash tool
  inherits the CLI's environment, so the implementer's shell can read the token
  with `env`. Today that is the same exposure as `local_cli`, whose Keychain
  item the shell can also read (plan 0074 is about that read). The difference
  is that this token lives about a year rather than refreshing, so a leak costs
  more. Plan 0073 D2's `sandbox.credentials.envVars` deny list is the control
  that closes it, and it must name `CLAUDE_CODE_OAUTH_TOKEN` as well as
  `ANTHROPIC_API_KEY`. Record that in the Handoff for 0073. Don't edit 0073's
  file or build the sandbox here, because 0073 leases that mechanism.
- **Don't classify on `subtype` or `stop_reason`.** On 2026-09-05 a rejected
  run carried `subtype: "success"` and `stop_reason: "stop_sequence"` alongside
  `is_error: true`. Only `is_error`, `result` and `api_error_status` are signals.
- **Don't let any probe open the `credential` gate.** A live canary
  means a model call on a schedule against the very credential the gate says is
  dead. And a credential does not recover on its own the way a usage limit
  does: a human re-mints it. Owner-only opening matches what actually fixes it.
- **Don't edit `bin/fleet-watch`.** Plans 0086 and 0095 lease it. The gate
  works through `quota.held()`, which the watcher already calls.
- **Don't have the orchestrator close the gate itself.** Mopsus is the one
  writer that turns a failure into a gate transition (plan 0094 D2). A second
  writer in the orchestrator would give two paths that can disagree about
  evidence and idempotence. The cost is that the gate closes on mopsus's next
  sweep, not at the stop. Up to `dispatch_cap` runs may fail before it holds,
  where D0 had eight; that bound is stated here, not hidden.
- **Don't use `--bare`.** `claude --help` says `--bare` reads only
  `ANTHROPIC_API_KEY` or an `apiKeyHelper`, never OAuth, so a `--bare`
  implementer would ignore this token. `_CLAUDE` does not pass it today; keep it
  that way.

## 4. Definition of done

`tests/test_implementer_credential.py` proves the following, with the helper
stubbed by a script on a temporary `FLEET_CLAUDE_TOKEN_CMD` and no real token:

1. `resolve_credential()` with `EUNOMIA_INITIATOR` unset returns
   `oauth_token`, and every `claude`/`fable` runner's `needs` is
   `oauth_token`.
2. `implementer_env` plus D2 gives a `sub-sonnet` child
   `CLAUDE_CODE_OAUTH_TOKEN` equal to the stub's last line. `os.environ` is
   unchanged after the call. A `local-qwen` or `sub-codex` route never gets the
   variable, even when it is set in the parent environment.
3. A helper that exits non-zero, prints nothing or times out raises `Stop`.
   The message contains neither the stub's stdout nor a token-shaped string,
   and no child is spawned.
4. A transcript ending in the 2026-10-05 result record (the D0 shape, including
   `subtype: "success"`) produces a `plan-failed` reason that mopsus classifies
   as `credential`. Its sweep then closes the `credential` gate with the lease
   id as evidence. A transcript ending in a 429 or overload is not classified
   `credential`.
5. While `credential` is closed, `fleet_quota.held()` returns it.
   `observe()` against a UsageBar snapshot showing every quota at 0% leaves it
   closed, and mopsus's probe sweep starts no probe for it.
6. `fleet-quota open credential --by owner` opens it. The next mopsus sweep
   releases a `credential`-class failure with no marked PR, and leaves one with
   a marked PR alone.
7. No log line, event or page written during cases 2–6 contains the stub
   token. Grep the temporary fleet dir for it.
8. The existing `tests/test_orchestrator_session.py`,
   `tests/test_vendor_runners.py` and `tests/test_reviewer_runner.py` pass after
   their `local_cli` expectations are updated for the Claude runners only. The
   full suite and `fleet-plan lint` pass.

Manual check on opshost, recorded in the PR: one real dispatch reaches
`implementer-exit rc=0` with `credential=oauth_token` and opens its marked PR.
If it can be arranged, run it while `claude auth status` reports
`loggedIn:false` in the launchd context; if it can't, say so.

## 5. Handoff

Record these:

- whether the real dispatch in §4 ran with the Keychain login absent, and how
  that was arranged or why it could not be;
- the exact auth phrases observed and added to the classifier, with the CLI
  version, so the next mismatch is a one-line diff;
- for plan 0073: `CLAUDE_CODE_OAUTH_TOKEN` must be in its `credentials.envVars`
  deny list, and why (§3, fourth bullet);
- the date the vault token was minted, and where the re-mint reminder lives.

## 6. Resources

The `paths` lease above. `bin/orchestrator` is also leased by ready plans 0072,
0073, 0086, 0101, 0104, 0106 and 0114, and `bin/fleet-quota` by 0095, so this
plan runs serially with whichever of them holds the lease. The owner may want
it ahead of them: until it lands, any of them can fail the same way D0 did.

Prerequisites outside the repo, held by the merge (`docs/feature-plans.md`,
"the merge is the hold"):

- `kv/claude/oauth` holds a live `claude setup-token` value.
- `~/bin/fetch-claude-oauth-token.sh` returns it from the launchd context on
  opshost, whose ssh agent reaches vaulthost. An interactive ssh session into opshost
  could not reach vaulthost on 2026-10-05 (`Permission denied (publickey)`), so that
  says nothing either way.
- The operator's interactive login on opshost is restored, so the fleet can
  dispatch this plan at all.

`bin/mopsus` is also leased by 0095, which adds a `review-path:<repo>` gate
family to the same machinery. Whichever lands second rebases onto the other's
generalisation.

Read, never edited: `bin/fleet-watch` (`_cycle`, `quota.held()`),
`~/agent/dispatch-review.py` (the reviewer's existing use of the same token),
and `plans/0073-the-implementer-reaches-only-what-it-was-told.md`.
