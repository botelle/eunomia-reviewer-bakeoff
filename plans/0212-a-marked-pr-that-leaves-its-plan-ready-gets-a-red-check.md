---
id: 0212-a-marked-pr-that-leaves-its-plan-ready-gets-a-red-check
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-deps", "tests/test_plan_status.py", "docs/plan-status.md", "docs/feature-plans.md", "docs/declared-behaviour/fleet-deps.md", "docs/declared-behaviour/fleet-watch.md", "docs/declared-behaviour/mopsus.md", "plans/0212-a-marked-pr-that-leaves-its-plan-ready-gets-a-red-check.md"]
depends_on: ["path:tests/test_stuck_plans.py", "path:docs/declared-behaviour/README.md"]
---

# A marked PR that leaves its plan ready gets a red plan-status check

*(Amended by the owner, 2026-11-16.)* This check is now posted by
`bin/fleet-deps`, not by plan 0209's `fleet-prhook`. 0209 is a draft for a
whole new webhook service, so this plan sat held behind it. Meanwhile
`fleet-deps` already reads every open pull request into `main` in every
dispatch repository, every minute. It posts three `eunomia/*` contexts as the
agent merger after checking its own identity, posts only on change, and
already lists each PR's files for `eunomia/plan-lint`. The context is
**`eunomia/plan-status`**, beside the three `eunomia/*` contexts `fleet-deps`
already posts. D1's table is unchanged. D1's read, D2, D3, D5's tests, the
test boundary in §3 and §5's owner step are rewritten below. Where the text
below names `fleet-prhook` or 0209, read `fleet-deps` and "the `fleet-deps`
pass"; where it names the status context `plan-status`, read
`eunomia/plan-status` (the file `docs/plan-status.md` keeps its name). A real case this would
have caught: infra#160, a plan PR that carried `Plan: 0008`, so plan 0008 was
counted as dispatched and never built (abandoned 2026-11-16).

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

**D1. The decision.** Write it as one pure function in `bin/fleet-deps`,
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
  Read the contents through D2's reader, never `get_contents`, at the head
  SHA, and at the base SHA for the "already done" row.
- Any unreadable read (file list, contents, a page that is not 200) returns
  `None`. Never post `success` on a guess, and never post `failure` on one.
- Descriptions are cut to 140 characters, as `fleet-deps` `DESC_MAX` does.

**D2. Where it runs.** In `fleet-deps`'s per-PR loop, beside
`decide_meeting` and `decide_plan_lint`, for every open PR into `main` in
every repository it already visits.
- **Reuse the file list** `_changed_plan_files` already reads for
  `decide_plan_lint`, so the pass makes no `list_pull_files` call beyond the
  ones it makes today (`_tests_markers` and `_changed_plan_files`).
- **Read a plan's front matter through the trees-and-blobs path** plan 0216
  gave `fleet-deps` (`_tree_lookup` and `_blob_text`, cached on disk by blob
  sha), the same reader `decide_plan_lint` uses, so a plan read at a SHA the
  lint already read costs no forge call.
  Read at the head, and at the base only for the "already done" row.
- **Post only on change**, through `fleet-deps`'s existing `_post` with context
  `eunomia/plan-status`. It already reads the poster's own latest status
  (`_own_latest_read`), and ignores other accounts in the same context.

**D3. Who posts.** `fleet-deps`'s own identity, the agent merger (`mergebot`),
which `once()` already checks with `GET /user` before posting anything, and
pages and posts nothing when it is wrong. Add no second token and no second
identity check.

**D4. Docs.**

- `docs/plan-status.md` (new), modelled on `docs/deps-status.md`: the
  table, who posts and why, post-only-on-change, which PRs it bites (§3),
  and "Making it required — an owner step" (§5).
- `docs/feature-plans.md`, "Lifecycle": `ready → done` is written in the
  implementation PR. A deliberate partial build instead carries
  `Plan-partial: <id>`, followed on the next line by `Remainder: <a plan id,
  or "§5 of the plan">`. `plan-status` reads both lines.
- `docs/declared-behaviour.md`:
  - `fleet-deps`'s entry (`docs/declared-behaviour/fleet-deps.md`): the
    fourth context, `eunomia/plan-status`, with its table.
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
  `GET /user` returning `implbot` → nothing posted and one page.
- `tests/test_plan_status.py` also proves the pass makes no more
  `list_pull_files` calls per PR than before, never calls `get_contents`,
  and reads plan front matter through `_tree_lookup` and `_blob_text`.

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
- **Do not make `fleet-deps`'s pass noticeably slower**, *because* it runs
  every minute across every repository and its statuses gate merges. Reuse
  the file list, read through cached trees and blobs, and test the read
  count.
- **Do not make the check required from code.** *Why:* changing branch
  protection is an owner step (§5) and needs the admin token, which never
  leaves vaulthost (forgejo-broker). Until it is required, the check is
  advisory: red in Minos and on the forge, but merge is not blocked.
- **Tests never reach the real forge or write the real `fleet.db`.** *Why:*
  `fleet-deps` posts gating statuses and its rows feed the live watcher, so a
  test that escapes its fakes changes what merges.

## 4. Definition of done

- `python3 -m pytest tests/test_plan_status.py tests/test_fleet_deps.py
  tests/test_stuck_plans.py` passes.
- With the post-only-on-change read removed, the "same decision twice"
  test posts twice. With the `GET /user` check removed, the implbot test
  posts. The session shows both failing runs.
- `tests/test_declared_behaviour.py` passes.
- The full suite has no failures beyond those already failing on `main` when
  the work starts. List them in the PR body.

## 5. Handoff

In the PR body:

- **Owner step, which does not block the merge:** after the first
  `fleet-deps` pass on the new code has posted `eunomia/plan-status` on every
  open PR into `main` in every dispatch repo (a minute after the pin
  advances),
  add `eunomia/plan-status` to `main`'s required status contexts. That needs a
  `operator/hosttools` script with `--check` (read-only, exit 0 when every
  dispatch repo requires it) and `--apply`. `forgejo-require-deps-status.sh`
  does this for `eunomia/deps` and is the model. File it there first.
  **Until then, `eunomia/plan-status` is advisory.** Done earlier, a PR the
  pass has not reached yet is held by a missing context.
- For each of the six stuck plans in plan 0211, whether its PR would have
  been red, and on which row.
- Whether any open PR on the dispatch repos is red on the first pass, with
  its number.
- A follow-up for `fleet-merge`: it should also require `plan-status` from
  `mergebot`, as D1.7 does for `eunomia/deps`. That file is not in this lease.

## 6. Resources

- (No longer used: `bin/fleet-prhook`, plan 0209.) Formerly the worker, D3's re-read, D4's walks,
  D5's daily listing, its lease and its notify path.
- `bin/fleetforge.py` (read only): `post_status`, `list_statuses`,
  `list_pull_files`, `get_git_tree`, `get_git_blob`, `get_user`. Not
  `get_contents` (D2).
- `bin/fleet-deps` (leased): the per-PR loop, `_own_latest_read`, `_post`,
  the identity check in `once()`, `DESC_MAX`, `decide_plan_lint`, and the
  trees-and-blobs reader (plan 0216).
- `bin/fleet-watch` (read only): `MARKER`, `front_matter`, and plan 0211's
  `partial_remainder`.
- `bin/orchestrator` (read only): `verify_marked_pr`.
- `docs/deps-status.md`: the model for `docs/plan-status.md`.
- Lease overlap: `bin/fleet-deps` with any in-flight plan that changes it.
  fleet-watch runs them one after another.
