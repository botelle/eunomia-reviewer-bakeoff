---
id: 0212-a-marked-pr-that-leaves-its-plan-ready-gets-a-red-check
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-prhook", "tests/test_plan_status.py", "tests/test_fleet_prhook.py", "docs/plan-status.md", "docs/feature-plans.md", "docs/declared-behaviour/fleet-prhook.md", "docs/declared-behaviour/fleet-watch.md", "docs/declared-behaviour/mopsus.md", "plans/0212-a-marked-pr-that-leaves-its-plan-ready-gets-a-red-check.md"]
depends_on: ["0209-dedupe-reads-only-what-changed", "path:tests/test_stuck_plans.py", "path:docs/declared-behaviour/README.md"]
---

# A marked PR that leaves its plan ready gets a red plan-status check

*(Amended by the owner, 2026-11-12.)* This plan's declared-behaviour lease is
now `docs/declared-behaviour/fleet-prhook.md`, `docs/declared-behaviour/fleet-watch.md` and `docs/declared-behaviour/mopsus.md`, not
`docs/declared-behaviour.md`. Plan 0221 splits that document into one file per
program, so that plans which declare different programs stop sharing a leased
file. Where this plan says `docs/declared-behaviour.md`, read: the `bin/fleet-prhook`, `bin/fleet-watch` and `bin/mopsus` entries,
in `docs/declared-behaviour/`. The new `depends_on` edge,
`path:docs/declared-behaviour/README.md`, is met once plan 0221 has landed.
It is a real dependency: this plan writes into the layout 0221 creates.

Statements below that this plan waits for another plan on
`docs/declared-behaviour.md` no longer hold.

## 1. Goal

Every open pull request into `main` in a dispatch repository carries a
`plan-status` commit status. It is red when the PR carries `Plan: <id>` but
neither sets that plan to `status: done` nor says the build is partial and
where the remainder is recorded. So a hand-built PR can no longer merge and
leave its plan stuck at `ready` without anyone deciding it.

## 2. Deliverables

**D1. The decision.** Write it as one pure function in `bin/fleet-prhook`,
`plan_status(pr, files, read_plan) -> (state, description) | None`. `None`
means undecidable, and nothing is posted.

| PR | state | description |
|---|---|---|
| base is not `main` | no status | |
| no `Plan:` line | `success` | `no Plan: line` |
| for each `Plan: <id>` line, the PR changes the plan file (below) and it reads `status: done` at the head | `success` | `plan <id>: ready → done in this PR` |
| the plan is already `done` or `abandoned` at the base | `success` | `plan <id> is already <status> on main` |
| the body has `Plan-partial: <id>` with a non-empty `Remainder:` | `success` | `plan <id> partial — remainder: <text>` |
| `Plan-partial: <id>` with no `Remainder:` line | `failure` | `Plan-partial: <id> needs a Remainder: line` |
| the plan file is unchanged, or changed to anything but `done` | `failure` | `plan <id> stays <status>: set it done, or add Plan-partial: <id> and Remainder:` |
| no plan `<id>` on `main` | `failure` | `plan <id> is not on main` |

- The `Plan:` lines use `fleet-watch`'s `MARKER` needle, line-anchored.
  `Plan-partial` and `Remainder` use plan 0211's `partial_remainder(body,
  plan_id)`, loaded from `bin/fleet-watch`. Do not write a second parser.
- With several `Plan:` lines, each must pass. The description names the
  first one that fails.
- "The plan file": a file in the PR's `list_pull_files` whose name starts
  with `plans/<id>` and ends `.md`, and whose front matter at the head has
  `id: <id>`. Parse the front matter with `fleet-watch`'s `front_matter`.
  Read the contents with `get_contents(repo, path, ref=<sha>)` at the head
  SHA, and at the base SHA for the "already done" row.
- Any unreadable read (file list, contents, a page that is not 200) returns
  `None`. Never post `success` on a guess, and never post `failure` on one.
- Descriptions are cut to 140 characters, as `fleet-deps` `DESC_MAX` does.

**D2. Where it runs.** This is in `fleet-prhook`'s worker, never in the
webhook handler. 0209 D3 requires the handler to answer in milliseconds.

- After the worker re-reads a queued PR (0209 D3) and upserts it, evaluate
  the PR if it is open and either its `head.sha` or its body differs from
  the ledger row it replaced, or there was no row. Forgejo sends `opened`,
  `edited` and `reopened` as `pull_request` and `synchronize` as
  `pull_request_sync`. 0209's owner step 2 already subscribes both.
- At service start, and after each daily listing (0209 D5), evaluate every
  open PR in the ledger. This posts the context on PRs that existed before
  the hook did, and it is the condition for making it required (§5).
- **Post only on change.** Read the head's statuses (`list_statuses`). Find
  the newest `plan-status` that the posting account itself created. Post
  only when the state or description differs. Statuses from other accounts
  in the same context are ignored. This is `fleet-deps` `_own_latest_read`.
  Load that function read-only from `bin/fleet-deps`, as `fleet-deps` loads
  `fleet-watch`, rather than copying it.

**D3. Who posts.** Post through `fleetforge.Forge.post_status(repo, sha,
state, description, "plan-status")`. `fleet-candidate` and `fleet-deps` use
the same verb, and it is the Statuses API, which takes a plain PAT
(`fleetforge.py`'s `post_status` docstring, plan 0052 D2).

- The posting token is `FLEET_PRHOOK_STATUS_TOKEN_CMD`, default
  `~/bin/fetch-forgejo-mergebot-token.sh`. It runs like `fleet-deps` `_token`
  and is held in memory only. There is no fallback to the token
  `fleet-prhook` reads with.
- At start, and once an hour, `GET /user` with that token must return
  `lib.agent_roles()["agent_merger"].account` (`mergebot`). Otherwise post
  nothing, keep reading, and page once ("plan-status: poster is not the
  agent merger"). The page is re-armed when the check passes.
- Call-site comment: the helper is a `operator/hosttools` host tool,
  `bin/fetch-forgejo-mergebot-token.sh`, added by commit f625a94 (PR #35, plan
  0003). Name it the way `bin/fleet-deps` does (`file-a-plan` check 5).
- Reads keep the token 0209 gave `fleet-prhook`.

**D4. Docs.**

- `docs/plan-status.md` (new), modelled on `docs/deps-status.md`: the
  table, who posts and why, post-only-on-change, which PRs it bites (§3),
  and "Making it required — an owner step" (§5).
- `docs/feature-plans.md`, "Lifecycle": `ready → done` is written in the
  implementation PR. A deliberate partial build instead carries
  `Plan-partial: <id>`, followed on the next line by `Remainder: <a plan id,
  or "§5 of the plan">`. `plan-status` reads both lines.
- `docs/declared-behaviour.md`:
  - `fleet-prhook`'s entry. 0209 wrote that it never writes to the forge;
    it now creates `plan-status` commit statuses under the agent merger's
    identity, and nothing else.
  - Plan 0211's two changes, which that plan left to this one (its §3): in
    `fleet-watch` "Writes", `blocked.json` and the stuck forms of
    `plan-blocked`; in `mopsus` "Writes", the `stuck_paged` state, its
    briefs and its pages.

**D5. Tests.**

- `tests/test_plan_status.py` (new): one case for each row of the D1 table,
  with a fake forge; several `Plan:` lines with one failing; a
  `Plan-partial` for another id does not count; an unreadable file list,
  contents read or statuses page → nothing posted; the same decision twice
  → one post; a changed description → a second post; a status from
  `implbot` in the same context neither suppresses nor satisfies;
  `GET /user` returning `implbot` → nothing posted and one page; the
  webhook handler makes no forge call (the worker does).
- `tests/test_fleet_prhook.py`: change only what asserts that
  `fleet-prhook` never writes to the forge, if 0209 wrote such an
  assertion. It now allows exactly `POST /statuses/{sha}` with context
  `plan-status`. Name each changed assertion in the PR body.

## 3. Boundaries

- **Never change a plan's status, and never comment on or edit a PR.**
  *Why it matters:* the check says a decision is missing, and it does not
  make the decision. On 2026-11-06 two of the six stuck plans, talos 0040
  and eunomia 0207, were deliberate partial builds that had to stay
  `ready`. talos#294 and eunomia#1387 tried to flip them and were refused at
  review. A bot that "fixed" a red check by flipping a status would have
  made the same mistake.
- **Never post as the owner, and never as `implbot`.** *Why it matters:*
  implementer sessions hold the implbot token, so a `plan-status` that
  implbot can post is one an implementer can pass for itself.
  `fleet-merge` already trusts only statuses whose creator is `mergebot` (plan
  0108 D1.7), and `fleet-deps` refuses to run as anyone else (plan 0107). A
  Forgejo required check matches on context and not on creator, so this
  only narrows who can post. The `fleet-merge` creator check is what closes
  the gap for the autonomous merge.
- **Never spawn, redispatch or dispatch anything.** *Why:* this is a status
  on an open PR. What happens to a plan after a merge is plan 0211's report
  and the owner's choice.
- **Post `success` on every unmarked PR into `main`.** *Why:* the context
  is meant to become required, and a required context that is missing
  blocks the merge. A plan PR carries no `Plan:` line (`file-a-plan`) and
  must not be held by this. `docs/deps-status.md` hit the same issue and
  answered it the same way.
- **This bites hand-built PRs, not the orchestrator's.** *Why:* the
  orchestrator's `verify_marked_pr` (`bin/orchestrator`) reads the plan at
  the PR head. It stops the run with `no verified marked PR: #<n>:
  <plan> still says status: <status>` unless the head says `done`. So every
  PR it carries forward is already green here. The exception is a PR left
  open by a run that stopped at that check. It is still mergeable by hand,
  and it is red here, which is correct. Do not change the orchestrator.
- **Do not treat the webhook payload as a fact.** *Why:* 0209 D3 re-reads
  every queued PR because a payload can be stale, reordered or forged. The
  check is computed from the re-read PR and the forge's file list.
- **Do not make the check required from code.** *Why:* changing branch
  protection is an owner step (§5) and needs the admin token, which never
  leaves vaulthost (forgejo-broker). Until it is required, the check is
  advisory: red in Minos and on the forge, but merge is not blocked.
- **Tests never bind the LAN address or write the real `fleet.db`.** *Why:*
  0209's same rule: test rows feed the live watcher.

## 4. Definition of done

- `python3 -m pytest tests/test_plan_status.py tests/test_fleet_prhook.py
  tests/test_pr_ledger_dedupe.py tests/test_stuck_plans.py` passes.
- With the post-only-on-change read removed, the "same decision twice"
  test posts twice. With the `GET /user` check removed, the implbot test
  posts. The session shows both failing runs.
- `tests/test_declared_behaviour.py` passes.
- The full suite has no failures beyond those already failing on `main` when
  the work starts. List them in the PR body.

## 5. Handoff

In the PR body:

- **Owner step, which does not block the merge:** after the first daily
  listing has posted `plan-status` on every open PR in every dispatch repo,
  add `plan-status` to `main`'s required status contexts. That needs a
  `operator/hosttools` script with `--check` (read-only, exit 0 when every
  dispatch repo requires it) and `--apply`. `forgejo-require-deps-status.sh`
  does this for `eunomia/deps` and is the model. File it there first.
  **Until then, `plan-status` is advisory.** Done earlier, every PR opened
  before the hook is held by a missing context.
- For each of the six stuck plans in plan 0211, whether its PR would have
  been red, and on which row.
- Whether any open PR on the dispatch repos is red on the first pass, with
  its number.
- A follow-up for `fleet-merge`: it should also require `plan-status` from
  `mergebot`, as D1.7 does for `eunomia/deps`. That file is not in this lease.

## 6. Resources

- `bin/fleet-prhook` (plan 0209): the worker, D3's re-read, D4's walks,
  D5's daily listing, its lease and its notify path.
- `bin/fleetforge.py` (read only): `post_status`, `list_statuses`,
  `list_pull_files`, `get_contents`, `get_user`.
- `bin/fleet-deps` (read only): `_token`, `_own_latest_read`, `_post`, the
  identity check in `once()`, `DESC_MAX`, the hosttools call-site comment.
- `bin/fleet-watch` (read only): `MARKER`, `front_matter`, and plan 0211's
  `partial_remainder`.
- `bin/orchestrator` (read only): `verify_marked_pr`.
- `docs/deps-status.md`: the model for `docs/plan-status.md`.
- Lease overlap: `bin/fleet-prhook` and `tests/test_fleet_prhook.py` with
  0209, which creates them (a `depends_on` edge here).
  `docs/declared-behaviour.md` with seventeen ready plans (listed in plan
  0211 §3). fleet-watch runs them one after another.
