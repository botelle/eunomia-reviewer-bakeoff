---
id: 0013-fleet-repo-enable
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-repo", "bin/fleet-watch", "bin/fleetlib.py", "config/repos.conf", "docs/plan-dispatch.md", "tests/test_repo.py", "tests/test_fleet_watch.py", "plans/0013-fleet-repo-enable.md"]
depends_on: [0004-plan-dispatcher, path:bin/fleet-install-hooks, 0012-session-pid-binding]
---

# Enabling a repo for the fleet is a command, not an env var

> **Abandoned 2026-10-14, replaced by plan 0134-enrolment-is-one-list.** `bin/fleet-repo` and
> `config/repos.conf` were built by other plans, and this plan's design (an admin token
> reading `repos.conf` from `main` through the contents API) was overtaken by the
> protection broker and the pins. Plan 0134 has the units read the file from the pin.

## 1. Goal
"Which repos is the fleet acting on" is answerable from a reviewed file on
`main`, and changing it is one command that reports what it did — including the
reasons a repo is not eligible.

Today enrolment is two unrelated gestures with no shared record:
`fleet-install-hooks <repo>` for the enforcement side, and
`FLEET_WATCH_REPOS=a,b` for the dispatch side. The env var has no default, no
command, and no persistence — it lives in whatever shell or launchd plist last
set it, which as of 2026-09-06 is nowhere on this fleet.

## 2. Deliverables

**`config/repos.conf`** — the enrolment record. Flat, one line per repo, parsed
by the same narrow reader idiom as `OWNERSHIP.yml` and `secret-patterns.conf`
(known keys, `#` comments, no nesting, no YAML dependency in a control-plane
binary that must run when things are broken):

```
# owner/repo        flags
repo: operator/sniff  enforce dispatch
repo: operator/ares   enforce
```

**`bin/fleet-repo`**:

```
fleet-repo list                       # every repo, both flags, and eligibility
fleet-repo enable  <owner/repo> [--enforce] [--dispatch]
fleet-repo disable <owner/repo> [--enforce] [--dispatch]
fleet-repo check   <owner/repo>       # why it would be refused, lane by lane
```

`--enforce` runs `fleet-install-hooks` against the local checkout and records
the result. `--dispatch` sets the flag and then runs the *same*
`main_is_protected()` the watcher runs, printing each failing lane. Neither
flag implies the other; with neither, `enable` is an error rather than a guess.

**`main` is the authority; the working copy is a draft.** `fleet-watch` reads
`config/repos.conf` **from `main` via the Forgejo contents API**, not from the
checkout it is running out of. **404 is not by itself "no allowlist".** Forgejo answers 404 — not 401 or
403 — for a repo the caller cannot see, and eunomia is private (an
unauthenticated `GET` returns 404). So a implbot PAT that loses read access —
collaborator removed, scope trimmed — yields 404 on
`contents/config/repos.conf?ref=main`, which under a naive reading means "no
allowlist", falls back to an empty `FLEET_WATCH_REPOS`, and returns at
`warn("… nothing to scan")` before any repo is scanned. The blind page never
arms. That is the failure this section exists to prevent, reached through the
one status that looked safe. `plan_files()` already treats 404 as *unreadable*
rather than absent — follow it.

So: confirm the repo itself is visible (`GET /repos/{owner}/{repo}` → 200)
before reading a contents 404 as absence, **and** page once if an allowlist
that has previously been read goes missing. Every other non-200 — network
failure, malformed body, outage, the LAN-privacy `EHOSTUNREACH` the runbook
anticipates — is "allowlist unreadable" and takes the one-shot page path. `~/dev/eunomia` is a working tree with feature
branches in it — a working-copy read would mean enrolment takes effect
uncommitted (a "record" with no review), and checking out any branch predating
this plan would silently empty the allowlist and stop dispatch with no page.
Reading `main` is the same rule the watcher already applies to plans:
reachability on `main` is the authorisation. `fleet-repo enable` therefore
edits the file, prints the diff, and **says explicitly that the change takes
effect when the PR merges**.

**Both `check` and `enable --dispatch` require an admin token.**
`/repos/{owner}/{repo}/branch_protections` is behind `reqAdmin()`, and the
default `FLEET_TOKEN_CMD` helper mints a write-scoped PAT that 403s on every
repo — which the watcher's own runbook records as having sent an operator
after a network fault that did not exist. `fleet-repo` reads **`FLEET_ADMIN_TOKEN_CMD`** for this — a variable separate
from `FLEET_TOKEN_CMD`, defaulting to `~/bin/fetch-forgejo-admin-token.sh`, with
an operator-set value overriding it (default-to, not force-to); it says so in
`--help`. The split landed in `bin/fleet-watch` first: one variable serving both
needs breaks the moment the admin PAT is read-only, because
`bin/fleet-candidate:238` posts a commit status through the same name.

It must **distinguish a 403 from a refusal** in both output and exit status:
"cannot read this repo's protection with the token I have" is not "this repo is
ineligible". Two exit codes cannot carry three answers — 0 would read as
eligible (false green) and non-zero as refused (the misdiagnosis this plan
forbids) — so `check` exits **0 eligible / 1 refused / 2 not determinable**, and row 19's
consumer branches on 2.

Exit 2 covers every could-not-tell, not just 403. `_api` returns status 0 on
network failure and passes through 401/5xx, and `main_is_protected` returns
`False` for all of them — **though not with one string**: 401/403 get
"rejected the token (…)" (`fleet-watch:385–391`) and only the rest get
"unreadable (HTTP n)", so an implementer matching on the text will miss a
branch. A Forgejo outage, an
`EHOSTUNREACH`, an expired token, or the token helper itself failing would each
exit 1 and render as "refused, here is a lane to fix". That is the same
misdiagnosis, reached by a different status.

**`docs/plan-dispatch.md`** replaces the env-var invocation with the command
and keeps the lane table as the reference `check` prints against.

It must **not** claim that `fleet-watch:716` stripping `FLEET_TOKEN_CMD` keeps
this out of a dispatched session's reach. Plan 0010 already states the
opposite in terms: the allowlist removes the *variable*, not the *recipe*. The
helper is a fixed-path, no-argument script that reads a stored admin PAT over
`BatchMode` ssh to vaulthost for any process running as the operator with their ssh
key, so a binary that names it needs no inherited variable. This plan opens no
new hole; it must simply not restate a closed-ness that does not exist.

## 3. Boundaries

- **The file is intent; the branch-protection check is authority.** Do not
  cache the check result into the file, and do not let a `dispatch: true` line
  skip it at cycle time. A repo's protection can be weakened after enrolment,
  and a cached "eligible" is exactly how a repo stays vouched-for after the
  property stopped holding.
- **`fleet-repo` does not change branch protection.** It reads and reports.
  An account that can `PATCH` a rule can weaken it, plant a `status: ready`
  plan, and restore it — the guard inspects a rule's content precisely because
  it cannot police who may rewrite it. Remediation is a human in the Forgejo
  UI; `check` exists to tell them which lane to fix.
- **Do not add a YAML dependency.** The format above is flat on purpose; a
  nested one would need a real parser, and `fleet-prepush`'s existing reader is
  single-level.
- **`enable --enforce` must not report success when the hook was refused.**
  `fleet-install-hooks` refuses bare repos, `core.hooksPath` repos, and foreign
  hooks — surface the refusal verbatim and leave the flag unset. An enrolment
  record claiming enforcement that is not installed is the false-green shape
  the pre-push polarity rule exists to avoid.
- **`list` shows flags only; protections cost a token.** Rendering eligibility
  for every repo means one helper call and N protections reads. `list` prints
  the recorded flags; `list --check` opts into the reads and fetches the token
  once, not per repo.
- **The helper does not mint a short-lived credential.** It reads a *stored*
  admin PAT (`bao kv get kv/forgejo/admin`) and revokes only its own bao login.
  The token it hands back is static until someone rotates it — so "fresh PAT"
  wording anywhere in this plan or its implementation would understate what a
  leak costs.
- **The admin token never leaves a local variable.** Not into argv, not into
  stdout or stderr, not into a log line, and not into the text of a 403
  message. It is sent as a header through the same `_api` idiom
  `fleet-watch:199` uses. Every leak in this repo's own history is one of those
  paths, and this plan adds a credential-bearing binary that did not exist.
- **Validate `<owner/repo>` before it becomes a path or a URL.** It is
  interpolated into `~/dev/<name>` and into an API path; 0012 reuses `_SID_RE`
  for the analogous case and this needs the same treatment. **Use `fleetlib.validate_repo()` / `repo_slug()`,
  which already exist** (`bin/fleetlib.py:325–339`, `:587–599`) — do not write
  a second regex. They are **lowercase-only on purpose**
  (`bin/fleetlib.py:320–324`): Forgejo repo identity is case-insensitive while
  every gate here is exact-string, and APFS is case-insensitive too, so a
  new validator admitting uppercase (the natural reading of "like `_SID_RE`",
  which is `[A-Za-z0-9]`) would let `fleet-repo enable Operator/Sniff` record a
  line the watcher's exact-string allowlist can never match while `~/dev/Sniff`
  still resolves — `--enforce` installs the hook and reports success on a repo
  that will never dispatch.
- **Precedence is not a fallback chain when both are set.** A `repos.conf` on
  `main` means `FLEET_WATCH_REPOS` is ignored entirely, and the run says so —
  otherwise a stray plist value silently widens the allowlist.
- **Do not make the local checkout path a config field.** Derive it
  (`~/dev/<repo name>`), and when it is missing say so. A configurable path
  invites a second source of truth about where a repo lives, and `REPOS.md` is
  already that.
- **Removing a repo does not uninstall its hook.** `disable --enforce` clears
  the flag and says the hook is still in place, with the one-line command to
  remove it. Deleting a file in someone's `.git/hooks` on the strength of a
  config edit is not a thing this tool gets to do.

## 4. Definition of done
- `enable`/`disable` are idempotent; re-running either changes nothing and says
  so. Concurrent writers cannot interleave (same lock idiom as the ledger).
- `check` on a repo missing a lane prints that lane and exits non-zero; on a
  passing repo it exits 0. Output matches what `fleet-watch` would decide for
  the same repo (asserted by a test calling both against one stubbed response).
- A 403 **and an HTTP 0 (network failure)** from the protections endpoint each
  exit **2** and are reported as not-determinable, **not** as a refusal — asserted by a test, as the
  stubbed-API DoD would otherwise never see it.
- A non-200 response for `repos.conf` pages once as "allowlist unreadable" and
  does **not** fall back to an empty allowlist — **including 404 when the repo
  itself is not visible to the token**, asserted with a stub that 404s both the
  contents path and the repo path.
- `fleet-watch` reads `config/repos.conf` from `main` via the API; a file
  present only in the working tree changes nothing. With no file on `main`,
  existing dispatch **assertions** are unchanged — and the shared stub in
  `tests/test_fleet_watch.py` gains the two new paths. It returns `404, None`
  for anything it does not model, so under this plan's own "404 plus an
  unreadable repo means unreadable, page and do not scan" rule every existing
  dispatch test would otherwise stop scanning and fail. An implementer reading
  "existing tests unchanged" literally would satisfy it the only way left —
  treating 404/404 as absence — which is the exact failure §2 exists to
  prevent.
- A repo flagged `dispatch` that fails the live protection check dispatches
  nothing and refuses with the lane named — the file cannot override the check.

## 5. Handoff
Record which lanes real repos actually failed on and the fix in the Forgejo UI.
As of 2026-09-06 all 20 repos checked fail on `apply_to_admins` first, and then
on `revbot` holding approval rights — which is what
`forgejo-create-repo.sh` installs by standing instruction. That collision is a
policy decision, not a bug in this tool, and it needs an ADR before any repo
can carry `dispatch`.

## 6. Resources
- lease: paths `bin/fleet-repo`, `bin/fleet-watch`, `bin/fleetlib.py`,
  `config/repos.conf`, `tests/test_repo.py`
- **`bin/fleetlib.py` is shared with 0012 and 0014, so these are SEQUENCED, not
  independent.** This plan writes the `<owner/repo>` validator there, and
  sharing `main_is_protected()` means either importing `bin/fleet-watch` (an
  extension-less script that reads env and warns at module level) or moving the
  check into `fleetlib` — both touch the same file. `docs/feature-plans.md:65`
  makes `paths` the path lease and requires disjoint paths to go ready; with
  0012 active, `fleet-prepush` rule (2) would refuse this plan's pushes, and
  with neither active two branches edit `fleetlib.py` unleased and collide at
  merge, which is the 2026-08-17 failure class. Dispatch after 0012 lands.
