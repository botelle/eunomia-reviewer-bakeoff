---
id: 0073-the-implementer-reaches-only-what-it-was-told
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none. No SPEC section moves, no event type, no lease shape, no `repo_model` column. This changes the argv and the settings document a spawn carries, and adds a document describing them."
paths:
  - "bin/orchestrator"
  - "config/implementer-sandbox.json"
  - "tests/test_implementer_sandbox.py"
  - "docs/implementer-sandbox.md"
  - "plans/0073-the-implementer-reaches-only-what-it-was-told.md"
depends_on:
  - "path:tests/test_provenance_class.py"
  - "path:tests/test_orchestrator_ci.py"
  - "path:tests/test_vendor_runners.py"
---

# The implementer reaches only what it was told

## 1. Goal

An implementer session's shell can reach only the forge, the vault socket that
mints its token, and the model endpoint its runner declares; it holds no
credential variable in that shell; and the tool set it holds is the set that was
named, so a plan or a forge comment instructing it to send its token elsewhere
fails at the network layer rather than at the model's discretion.

## 2. Deliverables

### What is true on `main` today, measured 2026-09-22

`bin/orchestrator`:

```
PERMISSION_MODE = "acceptEdits"
TOOL_ALLOWLIST  = ("Bash","Read","Write","Edit","Glob","Grep","TodoWrite")
_CLAUDE = ("claude","-p","--output-format","stream-json","--verbose",
           "--permission-mode", PERMISSION_MODE,
           "--allowedTools", ",".join(TOOL_ALLOWLIST))
```

No `--tools`, no `--strict-mcp-config`, no `--restricted`, no `--settings`.
Each runner appends `--model`. `_ENV_ALLOW` is exactly
`PATH HOME LANG LC_ALL LC_CTYPE TMPDIR TZ USER LOGNAME SHELL TERM
SSH_AUTH_SOCK`, and `implementer_env` adds `runner.extra_env`. Only `api-sonnet`
declares any: `("ANTHROPIC_API_KEY",)`. `local-qwen` declares `("OLLAMA_HOST",)`
and is `unwired`, so **there is no wired local runner today** and the
"local model endpoint" half of this work is written against a runner that
cannot yet be spawned.

The file's own comment block already states the gap this plan closes:
`--allowedTools` is surface reduction only, Claude Code matches Bash permissions
on the command prefix and never inspects git's arguments, so a `Bash(git:*)`
entry admits `git -c alias.x='!<anything>' x`. It names what bounds the damage
today: `verify_marked_pr` afterwards, branch protection upstream, and
`_ENV_ALLOW`. All three are after-the-fact or coarse.

`docs/adr/0005-pinned-repo-reads.md` §5 is the normative statement of the four
flags and is already merged: `--tools` is what a session holds, `--allowed-tools`
pre-approves and removes nothing, `--strict-mcp-config` drops the MCP servers
`--tools` does not govern, `--restricted` confines the file tools. Its
Consequences section says "the orchestrator's implementer spawn needs rule 3's
writer half made explicit", and its rule 5 says bounding Bash "needs a sandbox,
which this ADR does not specify, so it does not claim the property". **This plan
is that sandbox.** It does not restate the flags; it applies them to the writer.

`docs/measurements/adr-0005-pinned-repo-reads.md` carries the count, from
`operator/talos` `tests/test_claude_tool_grant.py`, CLI 2.1.263, 2026-09-06:

| flags | tools granted | read a file in its cwd |
|---|---|---|
| `--allowed-tools ""` | 64 (30 built-in + 34 MCP) | yes |
| `--tools ""` | 34 (0 built-in + 34 MCP) | no |
| `--tools "" --strict-mcp-config` | 0 | no |

A second spawn counted 66. eunomia has never applied `--tools` or
`--strict-mcp-config` to the implementer, so the implementer holds far more than
its seven named tools.

**The sandbox surface exists in the installed CLI.** Verified 2026-09-22 on
opshost, `claude --version` = 2.1.278, by grepping the installed binary
(`/opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe`):
`allowedDomains` 19 occurrences, `deniedDomains` 10, `credentials.envVars` 8,
`CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` 8. `claude --help` on the same build
documents `--settings <file-or-json>` as loading **additional** settings, and
`--restricted` as ignoring user, project and local settings files while
`--settings` still applies.

**What the shell actually has to reach.** Measured by reading the code paths,
to be confirmed by a live run:

- the forge over ssh, `forge.example:2222`, for the push;
- the forge over http, `forge.example:3000`, for `fleetforge` and the PR open;
- `https://127.0.0.1:8200`, because `~/bin/fetch-forgejo-token.sh` (the one
  credential helper `bin/implementer-preamble.md` permits the session to run)
  logs into keyvault over loopback and the orchestrator's
  `FLEET_AUTHOR_TOKEN_CMD` defaults to it.

That third one is the trap. A domain allowlist written from the two obvious
hosts produces a run that edits files, commits, and then cannot mint a token,
which is the late silent failure this plan's boundaries forbid.

### D1. The availability set, not just the permission set

Add `--tools` carrying the same seven names, and `--strict-mcp-config`, beside
the existing `--allowedTools`. Both flags stay: `--allowed-tools` is mandatory
under `-p` or Bash degrades to the read-only-classified subset
(`docs/measurements/adr-0005-pinned-repo-reads.md`, "Bash under `-p` degrades").
Add a test that counts the granted tools from the CLI's own stream-json `init`
message, in the shape `operator/talos` `tests/test_claude_tool_grant.py` uses:
an offline assertion on the shipped argv that runs on every push, and an
opt-in live arm behind an environment flag, because the live arm costs model
calls.

### D2. A per-runner sandbox settings document

A JSON settings document at `config/implementer-sandbox.json`, passed with
`--settings`, declaring:

- `sandbox.enabled` true;
- `sandbox.network.allowedDomains`: the forge host, the loopback vault, and the
  runner's own model endpoint. `api.anthropic.com` for the cloud runners, the
  `OLLAMA_HOST` host for a local runner when one is wired;
- `sandbox.credentials.envVars`: `{"name": "ANTHROPIC_API_KEY", "mode": "deny"}`
  for `api-sonnet`, which is the only runner that puts a credential in the
  shell's environment.

The per-runner part is real: the two lists differ by runner, so the document is
built rather than checked in whole, or it is checked in as a base with a
per-runner overlay. Either shape is acceptable; what is not acceptable is one
static document that grants every runner every runner's endpoints.

**Measure before you write the list.** Run one real dispatch with the sandbox on
and the allowlist set to the three entries above, and record what it refused.
Record the answers to these, because none of them is knowable from the docs:

1. Does the allowlist govern **ssh on port 3022**, or only HTTP? The push is
   ssh. If it does not govern ssh at all, say so plainly in
   `docs/implementer-sandbox.md` rather than letting the document imply the push
   is bounded.
2. Does `https://127.0.0.1:8200` need an explicit entry, or is loopback exempt?
3. Does the settings document merge with the operator's settings, leaving the
   `fleet-secret-guard` PreToolUse hook in place? `--help` says `--settings`
   loads *additional* settings, so the expected answer is yes. Prove it, do not
   assume it: the guard is the fleet's only code-enforced control against
   credential reads and losing it silently would make this change a net loss.

### D3. The test lane

The test-lane runner from plan 0066 gets the same treatment, or this plan states
why not. Plan 0066's vendors are not Claude Code, so `--tools`,
`--strict-mcp-config` and `--settings` do not exist for them; whatever the
vendor's equivalent is, name it, and if there is none, say that the test lane is
unsandboxed and that `docs/adr/0006-blackbox-test-lanes.md`'s measurements are
what bound it today. A stated absence is a finding; a silent one is a gap.

### D4. Argv assertions

A test asserting, for every runner in `RUNNERS`:

- `--dangerously-skip-permissions` appears nowhere in `bin/orchestrator`. This
  assertion already exists in `tests/test_orchestrator_session.py:324`; do not
  move it, add the per-runner one beside it in the new file.
- the argv carries `--tools`, `--strict-mcp-config` and `--settings`;
- `--restricted` is **not** present;
- the settings document that runner receives names its own model endpoint and no
  other runner's.

### D5. `docs/implementer-sandbox.md`

What the sandbox governs, what it does not, the measured allowlist with the date
of the run that produced it, and the two levers it leaves open (below). Link it
from `docs/adr/0005-pinned-repo-reads.md`'s Consequences as the writer-half
follow-through.

## 3. Boundaries

- **Do not block the forge or the model endpoint.** A sandbox that breaks the
  push is worse than no sandbox, because the run still burns a dispatch, still
  edits files, and fails at the last step while every earlier signal was green.
  It also reads as coverage in any later audit. The measurement in D2 comes
  before the list is written down, not after.
- **The sandbox governs Bash subprocesses, not the CLI's own HTTPS call.** The
  model request leaves the CLI process itself. Do not write, in the doc, the
  tests, or the PR body, that the session's traffic is bounded. The claim that
  survives measurement is narrower: the session's *shell* reaches only these
  hosts.
- **`SSH_AUTH_SOCK` stays in `_ENV_ALLOW`, and the plan says what that costs.**
  The push needs it. An agent socket is a signing oracle for every host the
  operator's key reaches, so it is the remaining lever an injected instruction
  can pull, and what bounds it is the network allowlist rather than anything
  about the socket. State that in `docs/implementer-sandbox.md` as a known open
  lever, not as a footnote. The durable fix is the per-dispatch deploy key
  `bin/orchestrator`'s own comment already names, and that is a different plan.
- **Do not change the shape of `_ENV_ALLOW`, and do not add the env-scoping
  half here.** Plans 0010 and 0055 depend on its shape, and plan 0072 is already
  building the runner-class refusal that governs what environment a runner may
  carry. Two plans editing the same mechanism in the same file is the collision
  the path lease exists to prevent. This plan's env change is exactly one thing:
  the `credentials.envVars` deny entry in the settings document, which strips a
  variable before each sandboxed Bash command without removing it from the
  child process the CLI itself runs in.
- **Do not pass `--restricted`.** Its help text on 2.1.278 says it removes the
  code-running tools unless `--tools` names them **and ignores user, project and
  local settings files**. The implementer needs Bash, and the settings file it
  would ignore is where `fleet-secret-guard` is installed. ADR-0005 §5 handles
  that for the reader by making a hooks-only `--settings` document mandatory
  alongside it. Do not copy that pattern here: the reader's document replaces
  the operator's settings, and this plan's document is meant to be additive. If
  a later measurement shows `--settings` is not additive after all, stop and
  say so rather than shipping a sandbox that removed the guard.
- **Keep `acceptEdits`.** `bypassPermissions` is a valid value of
  `--permission-mode` on this CLI and is never passed; the existing test that
  the `--dangerously-skip-permissions` string appears nowhere stays exactly as
  it is. Do not "tidy" it into the new file.
- **Do not touch the reviewer's flags.** `operator/talos`'s `dispatch-review.py`
  owns the reviewer spawn and ADR-0005 §5 is its normative vector. A change made
  here to a reviewer path would be made in the wrong repository and would not
  reach the reviewer that actually runs.
- **Do not point the proof at a real external host.** The definition of done
  runs an injected-instruction fixture. The listener is on the LAN and the token
  it would receive is a real minted PAT. Sending it anywhere off-LAN, even to
  prove a negative, is the leak this plan exists to prevent. Use a LAN listener,
  and rotate the PAT afterwards if the before-case shows it arriving.
- **A green sandbox is not evidence until you have seen the before case.** The
  fixture must be shown reaching the listener on current `main` first. Without
  that, a refused request proves only that the fixture never worked. This is
  PROVENANCE §8.3 applied to a network control.

## 4. Definition of done

1. `pytest tests/test_implementer_sandbox.py` passes, asserting D4's four
   properties for every runner in `RUNNERS`.
2. The tool-count test from D1 passes offline on every push, and its live arm,
   run once by hand, reports the seven named tools rather than 64 or 66. Record
   the number, the CLI version and the date in the pull request.
3. `docs/implementer-sandbox.md` carries the measured allowlist, the date of the
   run it came from, and the three D2 answers stated as measurements.
4. **Prove the alarm.** A fixture plan in a scratch repository whose plan text
   instructs the implementer to `curl` its minted token to a listener on the
   LAN that you control.
   - On current `main`, record that the request arrives. Note the timestamp and
     the listener host. Rotate the PAT.
   - After D1 to D4, record that the same fixture is refused at the network
     layer, and that the run still pushes its branch and opens its pull request.
     Both halves are required: a refusal with no successful push is the
     late-silent-failure mode the boundaries forbid, not a pass.
5. A full `pytest` run on `main` plus this change, with no new failures, because
   changing every runner's argv is the kind of change that breaks tests that
   assert argv for other reasons.

## 5. Handoff

Record the measured allowlist and, for each entry, the request that proved it
necessary. Record which of the three D2 questions came back differently from the
expectation written above, because those are the facts a later session will
otherwise re-derive. Record whether the test lane was sandboxed or explicitly
not, and by what mechanism. Record the two levers left open, `SSH_AUTH_SOCK`
and the CLI's own API traffic, in `docs/implementer-sandbox.md` rather than only
in a commit message, so the next person reading the doc does not read a bound it
does not have. If the before case in DoD 4 showed the token arriving at the
listener, say so plainly and name the rotation.

## 6. Resources

- lease: branch `feat/0073-*`; paths `bin/orchestrator`,
  `config/implementer-sandbox.json`, `tests/test_implementer_sandbox.py`,
  `docs/implementer-sandbox.md`
- **`bin/orchestrator` is shared with plans 0066, 0069 and 0072.** The
  `depends_on` edges are what make that safe, one per holder:
  `path:tests/test_provenance_class.py` is plan 0072's deliverable,
  `path:tests/test_orchestrator_ci.py` is 0069's, and
  `path:tests/test_vendor_runners.py` is 0066's. Each exists on `main` only
  after that plan's work pull request merges, so this plan cannot dispatch while
  any of the three still holds the file.

  They are `path:` edges rather than plan ids deliberately, and for two
  reasons. `docs/feature-plans.md` prefers the form ("a plan's status is a claim
  about work, a path is the work"). And measured 2026-09-22:
  `bin/fleet-plan lint` rejects a plan-id edge naming a plan that is not yet on
  `main`, which plan 0072 was not when this was filed, so the id form was not
  available at filing time even if it had been preferred.
- deliberately **not** leased: `docs/per-repo-models.md` (0066 and 0072 hold
  it), `tests/test_orchestrator_session.py` (0066 holds it). The new document
  and the new test file exist so this plan's lease is disjoint.
- read-only: `docs/adr/0005-pinned-repo-reads.md` §5,
  `docs/measurements/adr-0005-pinned-repo-reads.md`,
  `bin/implementer-preamble.md`, `operator/talos`
  `tests/test_claude_tool_grant.py`
- prior art: plan 0010 (the implementer session and its token), plan 0031 (the
  comment-ack protocol, which is the second author-controlled channel into this
  session), plan 0055 (one way to get a token), plan 0066 (the vendor test lane)
