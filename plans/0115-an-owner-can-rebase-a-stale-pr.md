---
id: 0115-an-owner-can-rebase-a-stale-pr
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none. No event type is added: the record of each rebase, and of each refusal, is the reply comment on the pull request, which is where the owner asked."
paths:
  - "bin/fleet-rebase"
  - "tests/test_fleet_rebase.py"
  - "docs/rebase.md"
  - "docs/declared-behaviour.md"
  - "launchd/org.eunomia.fleet-rebase.plist"
  - "plans/0115-an-owner-can-rebase-a-stale-pr.md"
depends_on: []
---

# An owner can rebase a stale pull request from a comment

## 1. Goal

When the owner posts `rebase` on an open, unapproved pull request, the fleet
rebases the branch onto `main` and pushes it, so CI runs again on the new head.
If it cannot do that safely, it replies on the pull request and says why. The
same verb is also available as the command line `fleet-rebase <repo> <pr>`.

## 2. Deliverables

### D0. The gap, measured 2026-09-30. Re-measure before relying on it.

talos#137 merged at 21:33 on 2026-09-29 and added a `fleet-config get autonomy`
call to `contracts/eunomia-calls.json`. The eunomia side of that call was #713,
which merged at 15:55 on 2026-09-30. In the 18 hours between, every eunomia
head failed `CI / talos-contract (push)`. That included `main` and every branch
that was pushed in that window.

After #713 merged, `main` went green by itself, because the merge was a push.
Two open pull requests (#739 and #740) stayed red. Their heads had last been
pushed before the fix, and nothing re-runs CI on a branch that nobody pushes.

Three things that looked like a rerun were checked, and none of them works:

- **The Forgejo API has no rerun endpoint** in 15.0.2 (installed) or in 16.0.
- **Workflow dispatch writes a separate status.** Each status name carries its
  trigger, for example `CI / talos-contract (push)`. A dispatched run would
  write `… (workflow_dispatch)` alongside it, and the red `(push)` status would
  stay on that commit for good. The pull request stays red, and so does
  `dispatch-review`'s CI gate.
- **The web UI's "Re-run" button** reuses the same name, but it is a browser
  session route. A token cannot call it.

A new push is the only thing that replaces a stale red status. Today that means
a person rebasing the branch in a terminal.

`bin/fleet-stalled` (plan 0060) already reports this state as `stale-base`: red
at the head, with `main` green. It deliberately never rebases. This plan adds
the explicit request from a person that plan 0060 left as the fix.

### D1. `bin/fleet-rebase <repo> <pr> [--dry-run]`

The command rebases pull request `<pr>`'s head branch onto `main` and pushes it.
It does so only when all of the following hold, and each refusal names the check
that failed:

1. **The pull request is open, its base is `main`, and its head branch is in the
   same repository.** A fork's branch is not the fleet's to push.
2. **It carries no approval.** Any `APPROVED` review that has not been
   dismissed, at any head, refuses. Merged and closed pull requests refuse too.
   This is the rule `forgejo-safe-push.sh` enforces for sessions. It is
   re-implemented here from `fleetforge` reviews, not by calling that script,
   because the script lives in the operator's `~/bin` and is not in this
   repository.
3. **No live session holds the branch.** Two things refuse:
   - an active `branch` lease on `(repo, head branch)` that
     `fleetlib.is_orphaned` does not report as dead;
   - if the pull request carries a `Plan:` marker, a live dispatch lease for that
     plan (`fleet-watch`'s `dispatch_leases`).

   **An unreadable ledger also refuses.** `fleetlib.all_leases()` does not signal
   this itself: it returns `[]` when `leases_dir()` is missing and skips an
   unparseable file with a `fleet: WARN` line on stderr. So the verb refuses when
   `leases_dir()` is not a directory, or when a call to `all_leases()` (with its
   stderr captured) writes any `fleet: WARN` line. It uses fleetlib's own reader
   and fleetlib's own signal, and never a second parser.

   **This refuses every pull request that has a live orchestrator**, because the
   orchestrator holds its dispatch lease, heartbeating, through CI-fix rounds and
   stewarding until the pull request closes. That includes a `stale-base` red.
   The reply says so and names the lease. It is the ADR-0005 hazard, not an
   oversight: that orchestrator's worktree is on this branch. (On 2026-09-30,
   #739's plan-0086 lease was `active` but `is_orphaned`, so #739 would have
   been rebased.)
4. **The branch is behind.** If `main`'s head is already an ancestor of the pull
   request's head, the command prints "already on main" and pushes nothing.
   Pushing an unchanged tree only to get a new commit id is not what this verb
   is for.

When every check passes, the command:

- clones the repository into a fresh temporary directory over ssh, checks out
  the observed head SHA, and runs `git rebase origin/main`;
- on conflict, runs `git rebase --abort`, refuses, names the conflicting paths,
  and pushes nothing;
- **refuses when the rebase delta touches only `plans/`.** It computes
  `git diff --name-only <old head> <new head>`. If every path is under `plans/`,
  it refuses and pushes nothing. `.forgejo/workflows/ci.yml`'s `paths-ignore`
  judges a force-push by exactly this delta (that file's comment, case (c)), so
  such a push would leave the new head with **no** status at all. That is worse
  than the red it replaces. The refusal says a rebase cannot re-run CI here,
  because `main` has moved only in `plans/`;
- otherwise re-reads the reviews (check 2) immediately before the push, then
  pushes with `--force-with-lease=<branch>:<observed head sha>`;
- removes the temporary clone on every path.

It prints the old and new head SHAs. Rebased commits keep their authors. The
committer is `ROLES["author"]`'s commit identity (`fleetlib.agent_roles()`).

`--dry-run` runs every check, including a trial rebase in the temporary clone
and the delta check, and reports what it would push. It pushes nothing and posts
nothing.

**One instance at a time.** Both modes take a non-blocking `flock` on
`fleetlib.locks_dir() / "fleet-rebase.lock"` before reading anything, which is
`fleet-watch`'s `_single_instance` pattern. A second instance exits non-zero
with "another fleet-rebase is running". Without the lock, a hand run beside the
sweep would observe the same head: both would rebase, one lease push would win,
and the other would post a contradictory refusal on the same request.

### D2. `fleet-rebase --sweep`: the comment gesture

For each repository in `FLEET_WATCH_REPOS`, and each open pull request in it,
the sweep reads the comments posted since the head commit's **committer** time.

That time comes from `fleetforge.list_commits(repo, sha=<head>, limit=1)`, as
`commit.committer.date`. It never comes from `get_branch`'s `commit.timestamp`:
that is the author date, which `git rebase` preserves, so a bound built on it
would never move past the request that caused the rebase.

**The sweep refuses to start when `FLEET_WATCH_REPOS` or `FLEET_OPERATOR_UID` is
empty.** It exits non-zero and names the variable. Otherwise an empty repo list
or an unset owner id would make it a silent no-op that looks installed.

It acts on a comment when all of these hold:

- the comment was posted by the Forgejo user `FLEET_OPERATOR_UID`, the same
  owner id `respawn` uses;
- it has a line that reads `rebase` and nothing else, optionally in backticks.
  This is the `_RESPAWN_RE` shape: a whole line, so Minos's `_via minos (…)_`
  signature does not stop the match, and "please rebase it" does not trigger it;
- no reply from the author account carries the line `rebase: <comment id>`.

For each such comment, the sweep runs D1 and posts **one** reply as the author
account. The reply starts with the line `rebase: <comment id>` and then gives
either the old and new head SHAs, or the refusal with its reason. A comment
older than the head is never acted on: either it succeeded and moved the head,
or the head moved for some other reason and the request is stale.

A push failure is also a refusal. The reply quotes git's stderr, which never
contains a token, because the transport is ssh.

### D3. `launchd/org.eunomia.fleet-rebase.plist`

This copies `fleet-stalled`'s shape: it runs `--sweep` from the pinned worktree,
with `StartInterval` 120. **It does not copy `fleet-stalled`'s environment**,
which sets only `FLEET_NTFY_URL`. The plist sets:

- `FLEET_WATCH_REPOS`;
- `FLEET_OPERATOR_UID`;
- whatever `fleet-watch.plist` sets for the author-role token helper.

The header says the values must match the installed `fleet-watch.plist`'s. It
also says the unit must be able to reach the ssh agent for the push. That is
the same constraint the orchestrator's `_ENV_ALLOW` comment documents for
`SSH_AUTH_SOCK`.

The header gives the install steps and the verification step: one hand
`--dry-run` that names a repository count. It is not installed by this plan
(see §5).

### D4. `docs/rebase.md`

Covers when to use the verb and when not to, each refusal and what to do
instead, why workflow dispatch is not a rerun (D0), and how to add `rebase` to
Minos (§5).

### D5. `docs/declared-behaviour.md`

Adds a `### bin/fleet-rebase` entry in the form the other programs use.
`tests/test_declared_behaviour.py` requires one for every program
`fleet-bundle` reports.

## 3. Boundaries

- **Never push to an approved pull request, and re-check approval right before
  the push.** *Why it matters:* the owner merges the moment an approval lands,
  so the window between approved and merged is zero. A push into it either races
  the merge and strands the commits on a dead branch, or lands first and
  silently dismisses the approval. Both happened on 2026-09-07 (talos#11,
  requests-intake#27). A check made only at the start leaves the whole rebase
  duration open.
- **Never rebase under a live session, and treat an unreadable ledger as live.**
  *Why it matters:* ADR-0005. Another session may hold a worktree on this
  branch, and a history rewritten under it is the collision worktrees exist to
  prevent. Plan 0060 refused to rebase for exactly this reason. This verb is
  allowed because a person asked for it, not because the hazard went away.
  `fleet-prepush` fails open on an unreadable ledger because it guards a session
  that is already running. This verb starts a write nobody is watching, so it
  fails closed.
- **Push with `--force-with-lease` against the head SHA that was checked, never
  a bare `--force`.** *Why it matters:* the checks describe one head. If someone
  pushes between the read and the push, a bare force would erase their commits
  without a trace. The lease turns that race into a refused push and a reply.
- **Work in a fresh temporary clone. Never touch `~/dev/<repo>`, a pin, or any
  worktree.** *Why it matters:* the shared checkout is on whatever branch the
  last session left it on (ADR-0005). The pin is what the watcher runs from. A
  rebase that stops halfway in either leaves the fleet on a detached,
  half-rebased tree.
- **Commit as the author role, never as `operator`.** *Why it matters:*
  `operator` is the merger position. A branch rewritten under the merger's
  identity would make the merger an author of the pull request it approves,
  which is the separation that two-approval protection exists to keep.
- **Dispatch no review, and do not comment `respawn`, `unfreeze` or any other
  verb.** *Why it matters:* a review is real money against a quota window.
  Whether the rebased head deserves a new review is a separate decision, and
  plan 0060 drew the same line. The one comment this verb posts is its reply.
- **Do not trigger on anyone but `FLEET_OPERATOR_UID`, and do not match on
  login.** *Why it matters:* a force-push is an owner's act. Logins can be
  renamed, and uids cannot. `respawn` moved to a uid for this reason (see
  `fleet-watch`'s comments on `FLEET_OPERATOR_UID`).
- **Do not use workflow dispatch, the web "Re-run" route, or an empty commit as
  the mechanism.** *Why it matters:* see D0. The first two leave the red
  `(push)` status in place. An empty commit changes zero paths, so `ci.yml`'s
  `paths-ignore` skips it and the new head carries no statuses at all. That is
  worse than red: `dispatch-review` treats a missing status as honest absence
  and proceeds.
- **Do not edit `bin/fleet-watch`, `bin/fleet-stalled`, `bin/orchestrator`,
  `bin/fleetforge.py` or `bin/fleetlib.py`. Import them and call them.** *Why it
  matters:* `bin/fleet-watch` and `docs/plan-dispatch.md` are touched by open
  pull requests, and this plan must not wait on unmerged work. A second copy of
  `dispatch_leases` or the lease reads would drift from the ones dedupe uses. If
  something here truly needs a change to one of those files, stop and say so in
  the handoff. Do not widen the lease.
- **Add no new event type.** *Why it matters:* SPEC's event-type set is closed
  and duplicated in `fleet-emit` and `fleet-events`. The reply comment is the
  record the owner reads, in the place they asked.

## 4. Definition of done

`tests/test_fleet_rebase.py` runs against local bare repositories standing in
for the forge remote, a temporary ledger, and a stubbed `fleetforge`:

1. A branch behind `main`, with no approval and no lease, is rebased and pushed.
   The remote head changes, its parent chain ends at `main`, the authors are
   kept, and the committer is the author role.
2. An `APPROVED` review refuses before the clone. An approval that appears
   between the first check and the push (the stub changes between calls) also
   refuses, and the remote is unchanged.
3. A live `branch` lease refuses. So does a marked pull request whose plan has a
   live dispatch lease; the reply names the lease. A dead lease does not refuse.
   An unreadable ledger refuses in both forms:
   - `leases_dir()` is missing;
   - one lease file is unparseable, while the others are fine.
4. A conflicting branch refuses and names the conflicting path. The remote is
   unchanged, and the temporary directory is gone.
5. A head already on `main` prints "already on main" and pushes nothing.
6. The remote head moved after the check: the lease push is refused, reported,
   and nothing else is overwritten.
7. A fork's head, a closed pull request, and a base other than `main` each
   refuse.
8. `--dry-run` on the success case leaves the remote unchanged and posts
   nothing.
9. The sweep acts on `rebase` from `FLEET_OPERATOR_UID`, including with a Minos
   signature line. It does not act on:
   - `rebase` from any other uid;
   - "please rebase";
   - a comment older than the head;
   - a comment that already has a `rebase: <id>` reply.

   Each comment it acts on gets exactly one reply, in both the success case and
   the refusal case. After a successful rebase, the same comment is not acted on
   again. This is tested with a rebased head whose **author** date is older than
   the comment and whose **committer** date is newer.
10. When `main` has moved only in `plans/`, the rebase is refused as
    plans-only, and the remote is unchanged.
11. A second instance, holding the lock, exits non-zero without reading
    anything. `--sweep` with `FLEET_WATCH_REPOS` or `FLEET_OPERATOR_UID` empty
    exits non-zero and names the variable.
12. The full suite passes, and `fleet-plan lint` passes.

## 5. Handoff

- **Owner steps (not this plan's to do):**
  - install the plist on opshost, following its header;
  - add `rebase` to `MINOS_VERBS` in the edgehost quadlet
    (`operator/pr-proxy` `runbooks/`, "Advanced verbs"), and update that
    runbook's "configure only verbs the fleet reads" line to name `rebase`.

  Do the Minos step after the plist is live. Before then, the button posts a
  comment nothing reads.
- Run `fleet-rebase --dry-run` against every open eunomia pull request on the day
  this merges, and record what each one would do.
- Record the first real `rebase` from Minos: the pull request, the old and new
  SHAs, and whether CI went green on the new head.
- Name, but do not build, a follow-up: `fleet-stalled`'s `stale-base` page could
  name `rebase` as the gesture that would act. That change is in
  `bin/fleet-stalled`, which is outside this lease.

## 6. Resources

The `paths` lease above. `docs/declared-behaviour.md` is also touched by open
pull requests (#720 and #735). The D5 entry is a new section, so the overlap is
a merge-time rebase, not a dependency. These files are imported and never
edited:

- `bin/fleet-watch`: `_ts_utc`, `_comments_since`, `dispatch_leases`, `repos`,
  the `_single_instance` pattern, and the `FLEET_OPERATOR_UID` convention;
- `bin/fleetforge.py`: `get_pull`, `list_reviews`, `list_commits`,
  `list_issue_comments`, `create_issue_comment`;
- `bin/fleetlib.py`: `agent_roles`, `all_leases`, `leases_dir`, `locks_dir`,
  `is_orphaned`;
- `.forgejo/workflows/ci.yml`: the `paths-ignore` comment (case (c)) that the
  plans-only refusal rests on;
- `launchd/org.eunomia.fleet-stalled.plist` and
  `launchd/org.eunomia.fleet-watch.plist`: the shape and the environment D3
  draws on.
