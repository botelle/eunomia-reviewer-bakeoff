---
id: 0244-the-claude-tester-spends-the-fleet-token
status: done
repo: operator/eunomia
zone: public
tier: 1
flow: none
paths:
  - "bin/fleet-lane"
  - "tests/test_fleet_lane.py"
  - "tests/test_lane_claude_token.py"
  - "docs/test-lane.md"
  - "plans/0244-the-claude-tester-spends-the-fleet-token.md"
depends_on: []
---

# The Claude tester spends the fleet's token, never the stored login

## 1. Goal

`fleet-lane`'s `sub-opus` tester starts `claude` with the fleet's
subscription token (`CLAUDE_CODE_OAUTH_TOKEN`, from the vault, for that one
process), exactly as the implementer and the follow-up triage do. So a lapsed
interactive `/login` on the host can no longer stop the test lane.

## 2. Deliverables

### Why (owner, 2026-11-17)

On 2026-11-17 the owner moved four tester seats (intakeapp, eunomia, intakebot,
lynceus) from argon to `sub-opus`, because argon was at 99%. The first lane
on `sub-opus`, for plan 0240, was refused at 16:23 UTC with "Failed to
authenticate: OAuth session expired and could not be refreshed".
`claude auth status` on opshost read `"loggedIn": false`.

The cause is by design. `CLAUDE_TESTER_ENV` passes `USER`, `LOGNAME` and
`TMPDIR` so that `claude` finds the operator's stored `/login`, "and no
credential" (`bin/fleet-lane`). The rest of the fleet stopped depending on
that login after it lapsed on 2026-10-05 and stopped every implementer
(`docs/plan-dispatch.md`; infra `runbooks/fleet-auth-resilience.md`: "fleet
workers must never depend on the `/login` credential"). The tester was never
moved, because its seats were on argon until today.

The owner asked for this plan after seeing the alert: "I thought we were
using a token that would last".

**ADR-0014.** `flow: none`. Every path is `src`: no kind map names one, and an
unmapped path is `src` (§2). `docs/test-lane.md` is an operational doc. No
declared-behaviour file changes: `docs/declared-behaviour/fleet-lane.md`
describes the lane's gates, exits and writes, and none of those changes.

### D1. The token, for the `sub-opus` child only

In `bin/fleet-lane`, the `sub-opus` adapter declares that it needs the
operator's Claude token (an adapter key, say `"claude_token": True`). The lane
calls `bin/orchestrator`'s `claude_token()` (plan 0116; the operator
principal) once, as a gate: after the existing gates and **before** the
`lane_run_cap` reservation (`rec.reserve`), so a missing token is a gate
refusal that uses no cap slot and records no `vendor-error` run (review of
#1588). The value is held in memory until the spawn, and puts the value
in that child's environment as `CLAUDE_CODE_OAUTH_TOKEN`. Nowhere else: not
argv, not a file, not `os.environ`, not a log or a page. This is the same
handling `bin/fleet-followups` gives the triage seat (plan 0219,
`bin/fleet-followups` near line 606). Follow it,
and name it in a comment at the call.

- The lane already loads `bin/orchestrator`. Call `claude_token()` there,
  with no second fetch path and no direct call to the helper script.
- `ANTHROPIC_API_KEY` stays out of the child, as today, so billing stays on
  the subscription.
- No other adapter (`sub-antigravity`, `sub-codex`, `sub-muse`, and
  `sub-antigravity-flash` once plan 0243 lands) receives the token.

### D2. A missing token refuses the lane, and never falls back

If `claude_token()` raises its `Stop` (the helper did not run, failed, or
printed nothing), the lane refuses with exit 1 and that `Stop`'s reason, which
names the variable and the helper path but never the helper's output. It
never spawns `claude` without the token, so it never falls back to the stored
login. That fallback is the failure this plan removes.

A run that the CLI rejects on authentication ("Failed to authenticate",
"OAuth session expired", "Not logged in", "Invalid API key", the orchestrator's
existing credential pattern) keeps today's `vendor-error` outcome. Its page
says the fleet token was rejected, so the reader renews the setup-token
(`docs/plan-dispatch.md`, "Renewal duty") and does not log in by hand.

### D3. Docs

`docs/test-lane.md`, the `sub-opus` paragraph: the environment is now
`PATH`, `HOME`, `USER`, `LOGNAME`, `TMPDIR` and `CLAUDE_CODE_OAUTH_TOKEN`
from the vault. Say why (this plan, and the 2026-11-17 alert), and that a
logged-out `/login` on the host no longer matters to the lane.

## 3. Boundaries

- **Never let `claude` fall back to the stored login,** because a lapsed
  `/login` is invisible until a lane fails, and the host has no interactive
  surface to renew it. A missing token is a refusal.
- **The token goes to the `sub-opus` child alone,** because no other vendor
  CLI needs it, and each extra holder is one more place it can leak.
- **Do not change the tester's argv or its `--tools ""` confinement,** because
  `--tools ""` is what stops the model reading anything, and the token in its
  environment is harmless only while it has no tool to read that environment
  with.
- **Do not close the `credential` gate from the lane,** because that gate
  holds dispatch fleet-wide, and the implementer's own runs already close it
  when the token is dead. The lane only refuses and pages.
- **Do not edit `tests/lane/**`** (ADR-0014 §1). No lane test pins the
  `sub-opus` tester's environment. `tests/test_fleet_lane.py`'s allowlist
  assertion is a unit test, and this plan updates it.

## 4. Definition of done

- `tests/test_lane_claude_token.py` (new), with a fake token helper
  (`FLEET_CLAUDE_TOKEN_CMD` pointing at a test script):
  - A `sub-opus` lane spawns `claude` with `CLAUDE_CODE_OAUTH_TOKEN` equal to
    the helper's output, and with no `ANTHROPIC_API_KEY`.
  - A `sub-antigravity` lane's child has no `CLAUDE_CODE_OAUTH_TOKEN`.
  - A helper that exits 1, or prints nothing, refuses the `sub-opus` lane with
    exit 1, spawns nothing, reserves no `lane_run_cap` slot, and records no
    `lane_run` row as spawned.
  - The token's value appears in no file the lane writes (its lane directory,
    the run log, `stdin.bin`) and in no page text.
- `tests/test_fleet_lane.py`: the environment-allowlist assertion admits
  `CLAUDE_CODE_OAUTH_TOKEN` for `sub-opus` only, and still refuses
  `ANTHROPIC_API_KEY` and `FORGEJO_TOKEN`.
- `python3 -m pytest tests/test_lane_claude_token.py tests/test_fleet_lane.py -q`
  passes, and so does the full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0244-the-claude-tester-spends-the-fleet-token.md`
  reports 0 problems.

## 5. Handoff

In the PR body: confirm that after the pin advances, a `sub-opus` lane runs
while `claude auth status` on opshost reads logged out. Give the lane's run id
or its tests PR.

## 6. Resources

- `bin/fleet-lane`: `CLAUDE_TESTER_ENV`, the `sub-opus` adapter, the spawn
  environment (`env = {}` … `fixed_env`)
- `bin/orchestrator`: `claude_token()`, `CREDENTIAL_REJECTED` (plans 0116,
  0125)
- `bin/fleet-followups`: how the triage seat passes the token (plan 0219)
- `docs/plan-dispatch.md`: the 2026-10-05 lapse and the renewal duty
- infra `runbooks/fleet-auth-resilience.md`
