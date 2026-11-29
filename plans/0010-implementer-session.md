---
id: 0010-implementer-session
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/orchestrator", "bin/implementer-preamble.md", "docs/plan-dispatch.md", "tests/test_orchestrator*.py"]
depends_on: [0004-plan-dispatcher]
---

# Orchestrator part 2a — the implementer session, and the credential seam

## 1. Goal

`bin/orchestrator` runs the implementation session it currently only prepares a
prompt for, and proves — in code, not by trusting the session — that the run
produced a implbot PR carrying `Plan: <id>` with the plan's `status:` flipped
to `done`. `UNBUILT_PHASES` loses its first entry.

## 2. Deliverables

- **`resolve_credential(initiator)`** — the seam. `initiator` is read from
  `EUNOMIA_INITIATOR`. **Unset means the operator** — today's only credential,
  `local_cli`: the operator's own `claude` CLI, with no token in the environment,
  **on whichever host runs `fleet-watch`** — which `docs/plan-dispatch.md` fixed
  as opshost, as the logged-in user, on 2026-09-01. Plan 0004's Resources section
  still says cihost; that is superseded, and the session runs where the watcher
  spawns it. A value that is *set and unrecognised* stops the run loudly. The
  distinction matters: unset is the normal production path, so the loud branch
  must be reachable by setting the variable, not only by a test double. The
  watcher learning the real initiator from the plan PR's merger is 0015's work
  and needs `bin/fleet-watch` in its lane; this plan does not touch the watcher.
- **`RUNNERS` + `route_implementer(fm)`** — a runner registry, not a model name.
  Each entry declares the harness to spawn, whether it is **local**, and which
  **credential kind** it requires:

  | runner | harness | local | needs |
  |---|---|---|---|
  | `sub-sonnet` (default) | `claude -p --model sonnet` | no | `local_cli` |
  | `sub-opus` | `claude -p --model opus` | no | `local_cli` |
  | `api-sonnet` | `claude -p` with `ANTHROPIC_API_KEY` | no | `api_key` |
  | `local-qwen` | qwen3-coder via Ollama (agent-bus worker harness) | yes | none |

  `EUNOMIA_IMPL_RUNNER` overrides per run — that is what makes a bakeoff arm a
  one-liner — and the override is **subject to** the zone check, not a way past
  it. `route_implementer` resolves the override first and applies the zone rule
  last, so ordering cannot be got wrong by reading the code top to bottom.
  A runner whose required credential kind the resolved credential does not
  provide is a **hard stop**, never a fallback.
- **`bin/implementer-preamble.md`** — the environment briefing, versioned as a
  file rather than built as a string, so it is reviewable in a diff (the same
  reasoning that will put the reviewer contract in its own file when 0004's
  `bin/reviewer-contract.md` is built). It states what the session already has:
  the worktree path and its branch, that the repo is cloned and `origin` reaches
  Forgejo, that a Forgejo token comes from **`~/bin/fetch-forgejo-token.sh`**
  (implbot, write-scoped) and is never echoed, that keyvault holds secrets and
  reading one is a refusal, and how to open the PR. It must **not name the admin
  helper at all**. `build_implementer_prompt` prepends it verbatim, ahead of the
  plan; a missing preamble file is a hard stop, not an empty string.
- **A per-run log** at `<work root>/logs/<lease-id>.log` — structured facts only
  (phase, exit code, fault class), itself redacted, so it stays inside the fleet
  tree without becoming the thing Principle 6 forbids. Opened **before** the
  lease is activated and appended at every phase transition, because the watcher
  spawns with `stderr=DEVNULL` (`bin/fleet-watch:791`) and a failure that happens
  before the repo is reachable currently leaves nothing to read. Every page names
  this path.
- **`run_implementer(worktree, prompt, cred, route)`** — spawns the session with
  the prompt built by `build_implementer_prompt` **verbatim**, in **its own
  process group**, with an **allowlisted environment** and an **explicit tool
  allowlist**, under a wall-clock timeout (`EUNOMIA_IMPL_TIMEOUT`, default
  90 min). On timeout: kill the **group**, then verify — and a marked PR that
  appears *after* the kill is a failure, not a late success.
- **The transcript**, which needs three things `redact()` does not currently give
  it. (a) It is redacted with `FINDINGS + PARANOID_FINDINGS`, **not** the
  `FINDINGS` set `redact()` uses today: the credential this session actually holds
  is a Forgejo PAT, which is 40 hex characters, and the only pattern that matches
  that shape is `long-hex` — which is in the PARANOID set. `redact()` itself is
  unchanged for PR comments, where a head SHA is load-bearing evidence; a
  transcript has no such field to protect. (b) The **buffered whole** is redacted,
  never per read or per line, because a 40-hex token split across two `read()`
  calls defeats any per-chunk regex. (c) It is written **outside `~/dev/.fleet`**
  — `SPEC.md` Principle 6 says nothing under that tree may contain secret
  material and atlas renders it — at `~/dev/.orchestrator-transcripts/`, mode
  0600. The path, never the content, is what any later comment names.
- **The branch.** `fleetlib.add_worktree` checks out `--detach` at `origin/main`,
  so the lease's branch does not exist in the tree yet. The wrapper creates it,
  learning its name from the lease record (`read_lease` / `resource_of`) rather
  than recomputing `slug_of` — a second copy of the slug rule drifts into a push
  the pre-push hook refuses.
- **`verify_marked_pr(repo, branch, plan_id, plan_path)`** — wrapper-enforced
  verification, run after the session regardless of its exit code: a PR exists,
  authored by an account in the implementer set, head is the lease's branch,
  base is `main`, body carries `Plan: <plan_id>`, and its diff flips that plan
  file's `status:` to `done`. All five, or the run stops. It authenticates with
  the **implbot helper directly** and never through `FLEET_TOKEN_CMD`.
- **`docs/plan-dispatch.md` updated** — its "what it does not do yet" section
  names the implementer session as unwired, and its line about the boundary
  releasing the lease is already false (`_stop` holds it). The plan that moves
  the boundary is the plan that corrects the doc.
- **Tests** driving every branch with the session stubbed: success; non-zero
  exit; timeout (asserting the process **group** was signalled); PR missing;
  PR present but unmarked; status not flipped; initiator set and unrecognised;
  runner/credential kind mismatch (`api-sonnet` + `local_cli`); `zone: private`
  with `EUNOMIA_IMPL_RUNNER` naming a non-local runner; child env contains no
  key outside the allowlist; transcript write passes through `redact()`. Plus
  the standing assertion that no approval API call exists anywhere in the suite.
- `UNBUILT_PHASES` drops `"the implementer session"`, and the `"part 1"` prefixes
  in `readiness()` and `_unbuilt()` become `"part 2a"` — as do
  `bin/orchestrator`'s module docstring, the "Part 1 has no path that legitimately
  retires a lease" comment, and the `orchestrator part 1:` string quoted verbatim
  at `docs/plan-dispatch.md:245`. `--ready` still exits non-zero because three
  phases remain.
- **The environment allowlist, listed rather than gestured at**: `PATH`, `HOME`,
  `LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TZ`, `USER`, `LOGNAME`, `SHELL`,
  `TERM`, plus whatever the chosen runner needs and nothing else.
- **A runner whose harness is absent is a hard stop with its own reason**, not a
  spawn `OSError` carrying a generic message. This matters most for `local-qwen`,
  which is the only runner a `zone: private` plan can resolve to and is expected
  to land unexercised — that path must fail loudly and legibly.

## 3. Boundaries

- **Do not release the lease when the implementer fails, even though "no PR
  exists" reads like nothing happened.** The rule is the one `_stop` already
  documents: the watcher skips a plan only while a dispatch lease is live, so a
  release returns the plan to the undispatched pool and the next cycle mints a
  fresh lease, a fresh model session and a fresh page — forever. The intuition
  that a clean failure deserves a clean release is exactly backwards here.
- **Do not pass `os.environ` to the session.** Use an allowlist in the shape of
  `bin/fleet-candidate:_candidate_env`, not `fleet-watch`'s denylist. The
  reasoning is stated at `bin/fleet-candidate:115`: the child here runs arbitrary
  shell, and enumerating what to withhold from that is the wrong way round.
  Concretely, `bin/fleet-watch:_child_env` pops `FLEET_TOKEN_CMD` and its
  docstring says the hazard is "latent rather than live" because nothing reads it
  in a child *yet* — **this plan is that yet**. On this fleet the variable names
  the admin helper, and an admin token can PATCH a branch-protection rule, push a
  `status: ready` plan and restore the rule: forging the ignition the whole
  system exists to make unforgeable.

  **And do not describe that as closed, because it is not.** The allowlist removes
  the *variable*, not the *recipe*: `~/bin/fetch-forgejo-admin-token.sh` is a fixed
  path that takes no arguments and mints an admin PAT for any process running as
  the operator with `HOME` — which the allowlist keeps. Its name is written in
  `docs/plan-dispatch.md`, inside the worktree the session is told to read, so
  "the preamble must not name the admin helper" does not keep the name from the
  session; and per the boundary above, the session can execute arbitrary commands.
  What would actually close it is the helper not being runnable on the implementer
  host, or gated on something the session does not have. That is outside this
  plan's lane and is named here so the next plan can pick it up rather than
  inheriting a control that reads as finished.
- **Do not claim the run is confined — by `cwd`, or by the tool allowlist
  either.** A starting directory confines nothing, and neither does
  `Bash(git:*)`: Claude Code matches Bash permissions on the command *prefix* and
  never inspects git's arguments, so `git -c alias.x='!<anything>' x`,
  `git -c core.sshCommand=<anything> fetch` and `git -C /any/path` are all
  "git commands". That is arbitrary execution as the operator's user. Still name
  the permission mode, still pass an explicit `--allowedTools`, still forbid
  `--dangerously-skip-permissions` — the allowlist is worth having as surface
  reduction. But nothing in this plan confines the session to the worktree, and
  what actually bounds the damage is stated plainly instead: `verify_marked_pr`
  afterwards, branch protection upstream, and the env allowlist below.
- **Do not cite the pre-push hook as a control here, because it is not
  installed.** `fleetlib.ensure_store` is a bare `git clone`, nothing runs
  `fleet-install-hooks` against it, and there is no global `core.hooksPath` on
  this host — so a wrong branch name or a push into another lane's `paths` is not
  refused in the orchestrator's worktree. `verify_marked_pr` catches the
  wrong-branch case after the fact, which bounds it. If a later plan does install
  the hook into the store, two things change together: the env allowlist must
  carry `EUNOMIA_SESSION` (`bin/fleet-prepush` refuses a push whose branch lease
  is held by a different session, and without the variable the orchestrator's own
  lease blocks the orchestrator's own push), and `FLEET_PUSH_OVERRIDE` is
  forbidden — it is the nearest fix a stuck session will find, and it disables row
  6 entirely.
- **Do not write the session transcript unredacted.** "Never echo the token" in
  the preamble is prompt text, i.e. a hope — and the token helper's own header
  records the 2026-08-28 leak where a PAT reached a transcript exactly this way.
  `fleet-secret-guard` is a Claude Code hook whose loading under `claude -p`
  depends on settings this plan does not pin, and the `local-qwen` runner has no
  hook at all, so `redact()` on write is the load-bearing control rather than a
  second belt. The SHA objection does not apply: a transcript is free text.
- **Do not fall back to the operator's credential when the initiator is set and
  unrecognised, or when the runner needs a credential kind the resolved
  credential does not provide.** A fallback is the plausible kindness and it is
  wrong twice over: a run filed by someone else must bill someone else, and an
  `api-sonnet` run served by `local_cli` silently spends the operator's Max while
  every event and every cost report calls it metered.
- **Do not treat a zero exit from the session as success.** The session is the
  judgment core; the guarantee is `verify_marked_pr`. A model that reports
  success having opened nothing, or having opened a PR without the marker, must
  fail this run — dedupe is "a marked PR exists," so an unmarked PR means the
  plan re-dispatches while its work sits in a branch nobody will look at.
- **Do not rely on `subprocess.run(timeout=)` to stop the session.** It kills the
  direct child; `claude -p` has grandchildren. A grandchild that survives the
  timeout can open the marked PR *after* the wrapper declared failure — and then
  the plan dedupes as done on a PR nothing verified, forever, with an orphaned
  lease. Spawn in a new process group, kill the group, and only then verify.
- **Do not select the runner from the plan's `tier:` field.** `tier` is the
  PROVENANCE risk tier and drives review depth; oracle's identically-named cost
  tiers are a different axis entirely. A session reading only this repo will see
  `tier: 2` next to a routing function and reasonably conclude they are the same
  number — they are not, and conflating them silently routes a high-risk plan by
  its cost band.
- **Do not route the implementer through oracle — and know that this supersedes
  plan 0004 §3.** 0004 says "Ask oracle for routing and verify the answer was
  honoured; never re-implement the zone rule locally." That boundary was written
  against **drift**: two copies of the zone rule diverge, and the local copy is
  the one that leaks. The reason it is superseded here is that oracle answers a
  different question — it is a completion gateway with one request and one reply,
  and it has no surface that names an agentic harness, so there is no oracle
  answer to honour about which *runner* to spawn. Oracle's tier table remains the
  right precedent and the wrong mechanism. Two mitigations for the drift the
  original boundary was protecting: the registry's `local` flag is the single
  local expression of the rule and is asserted against `ROUTING.md` §3 in a test,
  and this boundary reverts the moment oracle gains a runner-aware route.
- **Do not build the preamble as a string in `bin/orchestrator`.** It is the
  operator's only window into what a headless session was told; a file changes
  visibly in review, a formatted string does not.
- **Do not treat the run log as the failure channel.** The page is; the log is
  what the page sends the reader to. A failure that only appends to a log is a
  failure nobody sees — the exact shape `docs/plan-dispatch.md` says the ntfy
  path exists to prevent.
- **Do not summarise, trim, or template-substitute the plan text into the
  prompt.** `build_implementer_prompt` concatenates verbatim on purpose: the
  Boundaries section reaching the implementer intact is this system's most
  load-bearing guarantee, and a model asked to "include the plan" is not a
  guarantee. Length is not a reason to change this.
- **Do not add a Forgejo approval call, not even guarded by a flag.** The
  control is the absence of the code path, because the orchestrator is graded
  on "approved." A flag-guarded approval is an approval.
- **Do not wire the review loop, comment protocol, or freeze in this PR** even
  though the natural next call site is right there. Each is its own plan; a PR
  that lands two of them is a PR whose review cannot bound either.

## 4. Definition of done

- `bin/orchestrator --ready` exits non-zero, naming three remaining phases, with
  no string in the file still claiming "part 1".
- The test suite passes, including: a zero-exit session with no marked PR is a
  `plan-failed` that holds its lease; a timeout signals the process group, and a
  marked PR appearing after the kill still fails; the child environment contains
  nothing outside the allowlist and no `FLEET_TOKEN_CMD`; a `zone: private` plan
  refuses a non-local `EUNOMIA_IMPL_RUNNER`; `api-sonnet` with only `local_cli`
  available stops; an absent runner harness stops with its own reason.
- **The transcript test plants a real 40-hex token — including one split across a
  read boundary — and asserts the string is absent from the written file.** Not
  that `redact()` was called: the whole of H1 in review 1861 is that the call can
  be made and the token still land.
- No file written by a run lives under `~/dev/.fleet` carrying session output.
- A test proves `bin/implementer-preamble.md` reaches the prompt byte-for-byte,
  ahead of the plan text, and that a missing preamble file is a hard stop.
- A test proves the run log exists and names the fault when the workspace step
  fails — i.e. it is opened before the failure, not after it.
- No test, fixture, or helper anywhere in the repo calls a Forgejo review or
  approval endpoint (existing assertion, still green).
- A **scratch-repo run** on the default runner (`sub-sonnet`) produces:
  `plan-dispatched`, a implbot PR carrying the marker, the plan flipped to
  `done`, and a `plan-failed` whose reason begins `part 2a:` and names the review
  loop — the boundary having moved exactly one phase.
- `docs/plan-dispatch.md` no longer lists the implementer session as unwired and
  no longer says the boundary releases the lease.

## 5. Handoff

Record which runners were actually exercised and which are declared but
untested, so a bakeoff does not discover an arm is theoretical mid-run —
`local-qwen` in particular needs the agent-bus worker harness and is expected to
land declared-but-unexercised. Record which `resolve_credential` branches exist
and what each one needs before it can be filled in (a Forgejo-uid→person map;
an API key path). Record the transcript path convention and the tool allowlist,
because 0011's failure comments will name the first and 0012's successor
sessions inherit the second.

## 6. Resources

- lease: branch `feat/0010-implementer-session` — this is what
  `bin/fleet-watch` mints (`feat/{slug_of(plan_id)}`), not a hand-chosen name.
  Paths as in front matter.
