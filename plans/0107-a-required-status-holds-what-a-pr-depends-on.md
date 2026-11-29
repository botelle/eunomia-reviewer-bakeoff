---
id: 0107-a-required-status-holds-what-a-pr-depends-on
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: a new read-and-post-status program and its unit; it takes no lease and writes no event type the SPEC defines"
paths:
  - "bin/fleet-deps"
  - "bin/fleetforge.py"
  - "launchd/org.eunomia.fleet-deps.plist"
  - "tests/test_fleet_deps.py"
  - "docs/deps-status.md"
  - "plans/0107-a-required-status-holds-what-a-pr-depends-on.md"
depends_on:
  - "path:docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md"
  - "0106-the-verdict-knows-the-merger-and-the-second-reviewer"
---

# A required status, `eunomia/deps`, holds an implementation PR on what its plan depends on

## 1. Goal

For every open PR on every watched repository, `bin/fleet-deps` keeps a
commit status `eunomia/deps` on the head, as ADR-0019 §5 defines it. The
status is posted under the `mergebot` identity, and it is `failure` exactly
when a PR's named plan is missing from `main` or waiting on an unmet
dependency.

## 2. Deliverables

- **D1. `bin/fleet-deps once`**: one pass over `FLEET_WATCH_REPOS`, read the
  way the watcher reads it, for every open PR targeting `main`. Each PR gets
  one state:
  - **The PR body carries `Plan: <id>`** (the watcher's `MARKER`):
    - `failure` if `plans/<id>.md` is not on `main` at `ready` or `done`;
    - `failure` if `_plan_dependency_block` returns a blocker for that
      plan's `depends_on`. Load it from `bin/fleet-watch` with
      `SourceFileLoader`, the broker's pattern, so there is one definition
      of "satisfied": a plan id is satisfied at `done` on `main`, a `path:`
      when the path exists there;
    - `success` otherwise.
  - **Any other PR** (plans, ADRs, docs, reverts, unplanned work): `success`.
    ADR-0019 §2 leaves these to the owner's merge. The status does not
    judge them.

  The description names the blocker, or says `no plan named`.
- **D2. Undecidable is `pending`, and it pages.** An unreadable PR list, PR
  body or plan file, or a failed `_plan_dependency_block` call, posts
  `pending` with the reason. It notifies once per episode, through the same
  path `fleet-watch notify` uses. It never posts `success` on a guess.
- **D3. Post only on change, comparing mergebot's own latest status.** Read
  the head's statuses and find the latest `eunomia/deps` status *created by
  mergebot*. Post only when the state or description differs from it. Another
  account's status in the same context is ignored for this comparison and
  never suppresses a post.
- **D4. The identity check.** The token comes from `FLEET_DEPS_TOKEN_CMD`,
  default `~/bin/fetch-forgejo-mergebot-token.sh` (hosttools plan 0003).
  Before posting anything, `GET /user` must return the `agent_merger` login
  (plan 0106's role). Any other login refuses the whole run, and it pages.
- **D5. The forge verbs, in `bin/fleetforge.py`**, following its existing
  call pattern:
  - `get_user()`;
  - `list_pull_files(owner, name, number)`, which follows pagination to the
    last page, and fails rather than truncating if it reaches the watcher's
    page cap (review 3844);
  - `list_statuses(owner, name, sha)`;
  - `merge_pull(owner, name, number, head_sha)`, used by plan 0108, which
    does not lease this file.
- **D6. `launchd/org.eunomia.fleet-deps.plist`**, an opshost LaunchAgent that
  runs `fleet-deps once` every 60 s, following the shipped-unit conventions
  of the other `launchd/*.plist`.
- **D7. `docs/deps-status.md`**, covering:
  - the D1 rules;
  - what `pending` means and who is paged;
  - that the review dispatcher does not gate on this context (ADR-0019 §5);
  - the owner step that makes the status required, and why it must come
    after this unit has posted on every open PR.

## 3. Boundaries

- **Never post with the implbot token, and never fall back to it.** *Why it
  matters:* implementer tooling reaches implbot. Plan 0108 trusts only a
  status that `mergebot` created (ADR-0019 §4). A missing mergebot helper is a
  refusal, not a reason to use the default `FLEET_TOKEN_CMD`.
- **Do not add conditions about approvals or authorship.** *Why it matters:*
  ADR-0019 §2 puts the human requirement in the merge whitelist. A status
  that any writer can post cannot carry it (review 3824). A status that is
  red until the owner approves would also stop the reviewer from reviewing
  first.
- **Do not hold plan PRs on their `depends_on`.** *Why it matters:* dispatch
  already enforces those edges after merge (plan 0039). A PR carrying a
  chain of plans, like this one, would stay red until its own plans were
  built.
- **Do not edit `bin/fleet-watch`**, not even to add a call to this.
  *Why it matters:* it is leased by 0086, 0095 and 0104, and by 0106 after
  them. Loading a function from it read-only is not a lease.
- **Do not re-implement dependency satisfaction.** *Why it matters:* two
  definitions of "satisfied" drift. Dispatch and this merge gate would then
  disagree about the same plan, and neither disagreement would page.
- **A transient failure on a `path:` dependency shows as `failure`, not
  `pending`,** because `_plan_dependency_block` reports it as unmet. That is
  safe, since it holds the PR, and the next pass corrects it. Do not fork the
  function to tell the two apart. *Why it matters:* the one-definition
  boundary above outranks a better description.
- **Do not change any branch protection.** *Why it matters:* making
  `eunomia/deps` required is the owner's step. Done before this unit posts
  on every open PR, it blocks every merge in the fleet.

## 4. Definition of done

`tests/test_fleet_deps.py`, against a fake forge, proves:

- a `Plan: 0999-x` PR is `failure` while `plans/0999-x.md` is absent from
  `main`, and while it is on `main` at `draft`;
- the same PR is `failure` while one `depends_on` plan is not `done` on
  `main`, and turns `success` once it is, with no push;
- a PR adding two plans, one depending on the other, is `success`;
- a PR with no `Plan:` line is `success`, and the description says so;
- an unreadable plan file gives `pending` and one page, not two across two
  passes;
- `GET /user` returning `implbot` refuses the run, and no status is posted;
- a second pass with nothing changed posts nothing;
- a `success` in the same context created by `implbot` does not suppress
  mergebot's post.

Also: `python3 -m pytest tests/test_fleet_deps.py -q` passes, and
`plutil -lint launchd/org.eunomia.fleet-deps.plist` is clean.

## 5. Handoff

- Tell the owner the order of operations: install the unit, see
  `eunomia/deps` from mergebot on every open PR, then add the context to each
  repository's rule.
- Give plan 0108 the exact description strings and the `merge_pull`
  signature.

## 6. Resources

- lease: branch `feat/0107-…`; the paths above
- `bin/fleet-watch` `_plan_dependency_block`, `notify`, `MARKER`
- `bin/fleetforge.py` `post_status` (the pattern for D5)
- `docs/adr/0019-…` §2, §5; the probe table in eunomia#692 (a status flip
  dismisses no approval)
