---
id: 0075-the-git-base-names-the-key-that-exists
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No SPEC section moves, no event type, no lease shape. This changes one default string, the test that pins it, and the page that documents the clone."
paths:
  - "bin/fleetlib.py"
  - "bin/fleet-candidate"
  - "tests/test_fleetlib_workspace.py"
  - "tests/test_agent_roles.py"
  - "docs/plan-dispatch.md"
  - "plans/0075-the-git-base-names-the-key-that-exists.md"
depends_on:
  - 0071-the-leak-watch-knows-the-fleets-own-credentials
---

# The git base names the key that exists

## 1. Goal

`fleetlib.git_ssh_base()`'s default names the ssh identity the fleet actually
pushes with, the override is documented on the page that documents the rest of
the dispatch environment, and issue #238 can be closed on a measurement rather
than on a launchd unit nobody reads.

## 2. Deliverables

**Measured 2026-09-23 on opshost, against `origin/main` at `3367625`.**

`bin/fleetlib.py:685-687`:

```python
def git_ssh_base() -> str:
    return os.environ.get("FLEET_GIT_SSH_BASE",
                          "ssh://implbot@forge.example:2222").rstrip("/")
```

It is read in exactly one place, `ensure_store()` at `bin/fleetlib.py:833`,
which builds `{base}/{repo}.git` and clones it. That clone's `origin` is the
remote every worktree attached to the store inherits, so this one string
decides the URL the implementer pushes to.

On opshost today:

```
$ git ls-remote ssh://git@forge.example:2222/operator/eunomia.git HEAD
3367625e13504b61d90bd79546bb4974f902ec77	HEAD

$ git ls-remote ssh://implbot@forge.example:2222/operator/eunomia.git HEAD
implbot@forge.example: Permission denied (publickey).
```

That is issue #238's finding, still true nine months of commits later: opshost
holds no implbot key, so the default names an identity that cannot
authenticate on the host `docs/plan-dispatch.md` fixes as the watcher's home.

What is new since #238 was written is *why the default cannot be fixed the way
#238 preferred*. #238 offered two candidates and argued for putting a implbot
ssh key on opshost, because that "preserves the separation the fleet is built on".
On 2026-09-22 git transport moved to ssh only and every remote on the fleet
became `ssh://git@forge.example:2222/operator/<repo>.git`; implbot's key
is not authorised on the git-ssh daemon, and a second authorised push identity
is the thing that move retired. #238's candidate (1) is off the table, and its
candidate (2) is what is actually installed:

```
$ grep -rn FLEET_GIT_SSH_BASE ~/Library/LaunchAgents
org.eunomia.fleet-watch.plist:13:  <key>FLEET_GIT_SSH_BASE</key>
                                   <string>ssh://git@forge.example:2222</string>
$ launchctl list | grep fleet-watch
51466  0  org.eunomia.fleet-watch
```

So production is correct and the source is wrong, which is the worst of the
three possible states: the code says one thing, the only host that runs it says
another, and nothing in the repo records that the disagreement is deliberate.
`docs/unit-audit.md:97` even classifies `FLEET_GIT_SSH_BASE` as `install-added`,
"a key present only in the installed copy is information, never drift", so the
audit that would otherwise catch the gap is told in advance to ignore it.

Also measured, and it is why this is a latent fault rather than a live one:
`~/.ssh/config` on opshost has **no** `Host forge.example` block at all (`grep -n
-A6 'forge.example' ~/.ssh/config` prints nothing). Nothing but the launchd
unit rescues the default. Anything that calls `ensure_store()` outside that unit
(a session running `bin/fleet-candidate` by hand, a test harness, a second host)
gets `implbot@` and a clone failure.

- **D1. The default becomes `ssh://git@forge.example:2222`,** with a
  comment above it saying why: this is the key that exists on the dispatch
  host, transport identity is not authorship, and authorship is set by the
  commit author and by `forgejo-open-pr.sh` opening the pull request with
  implbot's token (which is what `verify_marked_pr` checks). Without that
  comment the next reader sees a merger account in a clone URL, reads it as the
  role bug plan 0056 spent a whole plan removing, and "fixes" it back.

  **Rejected alternative, recorded because it is the obvious one:** drop the
  user and let ssh resolve it, `ssh://forge.example:2222`. It reads cleaner
  and it is wrong here. With no `Host forge.example` block in
  `~/.ssh/config`, ssh falls back to the local login name, so the URL means
  `operator@` on opshost, `operator@` or whatever the account is called elsewhere,
  and a different thing again under a launchd job whose `USER` differs from the
  console user. A default that resolves per host is not a default, it is a
  silent dependency on the environment it happens to run in, and the failure it
  produces is a publickey denial with no clue which name was tried. Naming the
  account keeps the string self-describing and keeps `FLEET_GIT_SSH_BASE` the
  single place a different deployment changes it.

- **D2. A test in `tests/test_fleetlib_workspace.py` pins both halves.** Its
  `_load()` already pops `FLEET_GIT_SSH_BASE` before importing, so the default
  is directly observable. Two claims:
  1. with the variable unset, `git_ssh_base()` returns a base whose user is the
     account that the rest of the fleet pushes as, asserted against the same
     constant the role table calls the **merger** account
     (`fleetlib`'s `_ROLE_ACCOUNT_DEFAULTS`, plan 0056), not a second copy of
     the literal `"operator"` in the test. Asserting a hardcoded string here
     would pass against a default that had drifted away from the fleet's own
     account table, which is the class of bug this plan is fixing;
  2. with `FLEET_GIT_SSH_BASE` set, the override still wins, a trailing slash is
     still stripped, and `ensure_store()` clones from the override and not the
     default. The existing local-`file://`-forge fixtures in this file already
     prove the override path; the new assertion is that the *unset* path is
     not the broken one.

- **D3. `_ENV_ALLOW` keeps excluding the override, and the reason is written
  down.** `bin/orchestrator:1015` allowlists `PATH HOME LANG LC_ALL LC_CTYPE
  TMPDIR TZ USER LOGNAME SHELL TERM SSH_AUTH_SOCK` and nothing else;
  `FLEET_GIT_SSH_BASE` is absent, and that is correct, not an oversight. The
  orchestrator builds the workspace, so the worktree's `origin` is already set
  before the implementer starts; the implementer pushes to a remote it was
  handed and has no business recomputing the URL. `SSH_AUTH_SOCK` is in the
  allowlist precisely because the credential, not the address, is what the
  child needs (`tests/test_orchestrator_session.py:1486`). Record this as one
  sentence in the comment block above `_ENV_ALLOW`; do not add the variable.

- **D4. `docs/plan-dispatch.md` `### Workspaces` (line ~752) documents the
  base.** One short paragraph: the per-repo store is cloned from
  `FLEET_GIT_SSH_BASE`, its default names `operator` because that is the key
  authorised on the git-ssh daemon since 2026-09-22, the implementer inherits
  that remote rather than being told about it, and the pull request is still
  implbot's because authorship is the commit author plus the API token that
  opens it. This page is where `FLEET_WATCH_REPOS`, `FLEET_SPAWN`,
  `FLEET_BROKER_SOCKET`, `FLEET_TOKEN_CMD` and the rest of the dispatch
  environment are already documented, and `FLEET_GIT_SSH_BASE` appears on it
  nowhere today.

- **D5. `bin/fleet-candidate:36`'s help text is corrected** in the same change.
  It reads `FLEET_GIT_SSH_BASE    ssh base for clones (default
  ssh://implbot@forge.example:2222)`. It is the only user-facing statement of
  this default in the tree, so leaving it is how the old value survives the fix.

- **D6. Handoff comment on issue #238** quoting the two `git ls-remote` results
  above and the installed plist line, so the issue closes on evidence. Post it;
  do not close the issue.

## 3. Boundaries

- **Do not touch `FLEET_FORGEJO_URL` or anything else naming
  `http://forge.example:3000`.** Only the *git transport* moved to ssh on
  2026-09-22. The HTTP API base is unchanged, and it is read in two separate
  places that `docs/plan-dispatch.md:333` explicitly says are not the same read.
  A session that sees one example.org URL corrected will reasonably look for the
  others; every one of them outside `git_ssh_base()` is already right.

- **Do not make implbot's ssh key authorised on the forge.** This is the fix
  issue #238 itself recommends, so a session reading only #238 will do it, and
  it is now the wrong answer: the 2026-09-22 move to a single push identity was
  a deliberate retirement of the second key, and re-adding it reopens exactly
  the reach this fleet just narrowed. If the separation #238 wanted is ever
  wanted back, the shape is a per-dispatch deploy key scoped to one repo and
  one branch, which `bin/orchestrator:1010-1014` already names as "a real
  change, not a variable". That is its own plan and its own ADR.

- **Do not change how authorship is established.** Authorship is the commit
  author trailer plus the account whose token opens the pull request
  (`forgejo-open-pr.sh`, `verify_marked_pr`), per plan 0056 and the
  author/reviewer/merger roles. Pushing over `operator@` does not make the pull
  request operator's, and the corollary matters more: **do not "restore"
  attribution by setting the commit author from the transport user**, which is
  the natural-looking move once the URL says `operator`. It would make every
  fleet commit self-authored by the merger and make every fleet pull request
  unmergeable under the two-approval rule.

- **Do not remove or narrow `FLEET_GIT_SSH_BASE`.** With the default finally
  correct it looks like dead configuration. It is not: plan 0052's second forge
  backend needs the base to be settable, and every test in
  `tests/test_fleetlib_workspace.py` and `tests/test_fleet_candidate.py` points
  it at a local `file://`-style fixture forge. Deleting it takes the suite
  offline in the literal sense.

- **Do not widen `_ENV_ALLOW`** (D3). The allowlist is a security boundary with
  a comment above it explaining that it is not a denylist because the child runs
  arbitrary shell. Adding a variable "so the implementer can clone too" gives
  the child a second, independent way to reach the forge, which is the opposite
  of what plan 0073 is narrowing.

- **Do not rewrite `tests/test_agent_roles.py`'s literal-name guard, only its
  prose.** `test_fleetlibs_only_literal_account_names_are_the_documented_defaults`
  allowlists the *line range of the `git_ssh_base` function*, so changing the
  string inside it passes unchanged. Two lines of its docstring go stale and
  must be corrected: "the untouched `git_ssh_base` default" and "(boundary: do
  not change `bin/fleetlib.py:686`)", which was plan 0056's boundary and is
  this plan's subject. Correct the wording; leave the AST walk, the allowlist
  mechanism, and the `fleet-watch`/`orchestrator` guard beside it alone.

- **Do not edit the installed `org.eunomia.fleet-watch.plist` or any file under
  `~/Library/LaunchAgents`.** It is already correct, it is host state rather
  than repo state, and a plan that changes a loaded unit out from under a
  resident watcher is a plan that can stop dispatch mid-run. If the override
  should later be dropped from the unit now that the default matches it, that is
  a separate, observable change with its own `docs/unit-audit.md` consequence.

## 4. Definition of done

- With `FLEET_GIT_SSH_BASE` unset, `git_ssh_base()` returns
  `ssh://git@forge.example:2222`, and the assertion derives the account
  from `fleetlib`'s merger-role default rather than repeating the literal, so a
  default that drifts from the account table fails.
- With `FLEET_GIT_SSH_BASE` set to a fixture forge, `ensure_store()` clones from
  the fixture and not from `forge.example`; with a trailing slash, the built
  URL has exactly one separator before `<repo>.git`. Both asserted on the URL
  the clone actually used, not on the return value alone.
- `python3 -m pytest tests/test_fleetlib_workspace.py tests/test_agent_roles.py
  tests/test_fleet_candidate.py -q` passes under `pytest-randomly`, and the full
  suite passes.
- `git ls-remote <the built default> HEAD` succeeds from opshost and prints a SHA,
  run and pasted into the handoff. The pre-change command against the old
  default is pasted beside it, so the record shows the discriminating pair and
  not just a green.
- `grep -rn 'implbot@forge.example' bin/ docs/ tests/` returns nothing, or
  returns only lines that are explicitly about the *retired* identity and say so.
- `docs/plan-dispatch.md` `### Workspaces` names the variable, the default, and
  why the default is the merger account without that making the pull request the
  merger's.
- A comment on issue #238 carries both `git ls-remote` results and the installed
  plist line.

## 5. Handoff

Record which D1 form was taken and the argument against the other, because the
bare-host form will look like an obvious simplification to the next reader and
the reason it is not is a property of `~/.ssh/config` on one host, which is not
discoverable from the repo. Record that the clone user and the pull-request
author are deliberately different accounts, and that this is the design rather
than a leak of the merger identity into the author role. Record whether the
launchd override was left in place and why.

## 6. Resources

- lease: branch `feat/0075-…`; paths above
- `bin/fleetlib.py:685-687` (`git_ssh_base`), `:833` (`ensure_store`)
- `bin/orchestrator:1008-1023` (`_ENV_ALLOW`, `implementer_env`)
- `bin/fleet-candidate:36` (the stale help line)
- `tests/test_agent_roles.py:175-196` (the literal-name guard and its allowlist)
- `docs/plan-dispatch.md` `### Workspaces`; `docs/unit-audit.md:97`
- `~/Library/LaunchAgents/org.eunomia.fleet-watch.plist:13` (the installed override)
- eunomia issue #238, and #228 which it cites
- plan 0056 (author/reviewer/merger are roles), plan 0052 (second forge backend),
  plan 0073 (the implementer reaches only what it was told)
