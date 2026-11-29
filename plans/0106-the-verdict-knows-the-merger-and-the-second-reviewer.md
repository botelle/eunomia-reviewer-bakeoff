---
id: 0106-the-verdict-knows-the-merger-and-the-second-reviewer
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: the protection verdict's rule changes per ADR-0019; no event, lease or contract changes"
paths:
  - "bin/fleetlib.py"
  - "bin/fleet-watch"
  - "tests/test_fleet_watch.py"
  - "tests/test_agent_roles.py"
  - "bin/fleetforge.py"
  - "tests/test_autonomous_verdict.py"
  - "docs/autonomous-merge.md"
  - "plans/0106-the-verdict-knows-the-merger-and-the-second-reviewer.md"
depends_on:
  - "path:docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md"
  - "0071-the-leak-watch-knows-the-fleets-own-credentials"
  - "0075-the-git-base-names-the-key-that-exists"
  - "0086-a-closed-marked-pr-can-be-sent-back"
  - "0095-a-broken-review-path-holds-the-fleet"
  - "0104-the-orchestrator-runs-the-test-lane"
---

# The protection verdict knows the agent merger and the second reviewer, and dispatch requires a human merge

## 1. Goal

`main_is_protected()` vouches for a repository whose `main` rule puts
`mergebot` on the merge whitelist and two agent reviewers on the approvals
whitelist, but only when that rule also requires the commit status
`eunomia/deps`. It still refuses the same configuration without the
required status. And fleet-watch dispatches a plan only if a `operator` merge
last changed its plan file on `main`. Together these implement ADR-0019's
amendment of ADR-0004, and its §2 second control.

## 2. Deliverables

Today `fleetlib.agent_roles()` knows three roles: `author`, `reviewer` and
`merger`. `merger` is `operator`, "this fleet's one human position".
`main_is_protected()` refuses any agent on the merge whitelist
(`_no_agents_on`), and refuses agents that could reach `required_approvals`
(`_agents_cannot_satisfy`).

- **D1. Two new roles in the one role table**, each with its own override
  key, following plan 0056's pattern:
  - `second_reviewer`: `FLEET_SECOND_REVIEWER_ACCOUNT`, default `rev2bot`;
  - `agent_merger`: `FLEET_AGENT_MERGER_ACCOUNT`, default `mergebot`.

  Both are in `agent_accounts()`. `merger` stays the human, `operator`.
- **D2. The status requirement is read from the rule itself.** A rule
  "requires `eunomia/deps`" when `enable_status_check` is true and
  `status_check_contexts` contains exactly the string `eunomia/deps`. An
  absent or non-list field counts as not required.
- **D3. The merge lane.** If the rule requires `eunomia/deps`, the
  `agent_merger` account may be on the merge whitelist, and every other
  agent is still refused. Without the requirement, today's absolute refusal
  applies to every agent, including `agent_merger`.
- **D4. The approvals lane.** If the rule requires `eunomia/deps` and
  `required_approvals` is at least 2, the `reviewer` and `second_reviewer`
  accounts may reach `required_approvals` between them. With
  `required_approvals` below 2, one agent review could satisfy the rule, so
  it is refused (review 3828). Unsatisfiability counts them. Any other agent on the
  whitelist is still refused. Without the requirement, today's sufficiency
  rule applies unchanged, **except as D4b says**.
- **D4b. A human-only merge lane lets the two reviewers reach the count.**
  *(Amended by the owner, 2026-10-07; ADR-0004 as amended 2026-10-07.)* If no
  agent account is on the rule's merge whitelist, then the `reviewer` and
  `second_reviewer` accounts may reach `required_approvals` between them, with
  or without `eunomia/deps`. This is today's critical shape:
  `[revbot, rev2bot, operator]` at 2, merge `[operator]`.
  - Unsatisfiability counts every whitelisted account, agents included.
  - Any other agent on the approvals whitelist (`author`, `agent_merger`) is
    still refused.
  - If any agent is on the merge whitelist, D3 and D4 decide as written.
  - Add fixtures to `tests/test_autonomous_verdict.py`:
    - `[revbot, rev2bot, operator]` at 2 with merge `[operator]` and no
      `eunomia/deps` → **ok**;
    - the same with merge `[operator, mergebot]` and no `eunomia/deps` → refused;
    - `[revbot, rev2bot, implbot, operator]` at 2 with merge `[operator]` →
      refused, because `implbot` is not a reviewer role.
- **D5. `docs/autonomous-merge.md`**, a short page: the three identities,
  what each may do, the rule the verdict now accepts, and ADR-0019 as the
  decision. It is a new page because `docs/plan-dispatch.md` is leased by
  three ready plans.
- **D6. Dispatch requires a human merge (ADR-0019 §2).** Before dispatching
  a `ready` plan, fleet-watch finds the latest commit on `main` that changed
  `plans/<id>.md` (the commits API, filtered by path, newest first), and the
  PR that commit belongs to. That PR's `merged_by` must be the `merger` role
  (`operator`). The check reads the *last* change, not the first, so a later
  agent-merged edit or a `done`→`ready` re-flip is caught (review 3844). If
  another account merged it, or no PR can be found, the plan is refused and
  it pages. It runs in the dispatch path before a plan is dispatched. The two
  forge verbs it needs are added to `bin/fleetforge.py`, which plan 0107
  extends after this one.
- **D7. `tests/test_agent_roles.py`**: update its exact-set assertions for
  the two new roles.

## 3. Boundaries

- **Decide from the rule alone, never from `fleet-config autonomy`.** *Why it
  matters:* the broker on vaulthost imports this function from this file
  (`SourceFileLoader`) and has no `fleet.db`. A verdict that needed the
  config would be undecidable in the broker, and the broker's undecidable
  answer is a refusal. The required status is a precondition the verdict can
  read, not the gate. The gates are the merger's own checks (plan 0108) and
  D6's dispatch check. Neither is the status, which any writer can post
  (review 3837).
- **Do not accept the account names from the request or from the watcher
  host's environment.** *Why it matters:* the existing comment at
  `AGENT_ACCOUNTS` explains it. A caller that could supply the agent set
  could send an empty one and be vouched for. The overrides are read in the
  broker's environment, like `FLEET_AGENT_ACCOUNTS`.
- **Do not relax any other lane.** *Why it matters:* the push whitelist,
  deploy keys, teams, `apply_to_admins`, stale-approval handling and
  `unprotected_file_patterns` each closed a real self-ignition path (the
  r5–r9 comments in `main_is_protected()`). ADR-0019 changes the merge and
  approvals lanes only.
- **Do not match `eunomia/deps` loosely** (a prefix, a glob, or
  case-insensitively). *Why it matters:* Forgejo requires the exact
  context. A rule requiring `eunomia/deps-v2` would be vouched for while
  requiring nothing the poster writes.
- **D6 must not trust the plan PR's approvals, its title, or the status.**
  *Why it matters:* two agent approvals can satisfy the rule on an autonomous
  repository. `merged_by` is the one field that names the account that
  actually wrote `main`, and it is the property ADR-0019 §2 relies on.
- **Do not make `agent_merger` the `merger` role.** *Why it matters:*
  `merger` is read elsewhere as "the human whose merge is ignition". Plans
  and ADRs are still merged by that human (ADR-0019 §4).

## 4. Definition of done

`tests/test_autonomous_verdict.py` drives `main_is_protected()` with rule
fixtures and proves each of these:

- `mergebot` on the merge whitelist, with `eunomia/deps` required, is `ok`.
  The same rule without the requirement is refused, and the refusal names
  `mergebot`.
- `implbot` or `revbot` on the merge whitelist is refused, whether or
  not the requirement is there.
- `required_approvals: 2` with a whitelist of `[revbot, rev2bot]` and the
  requirement is `ok`. `required_approvals: 1` with the same whitelist and the
  requirement is refused. Without the requirement it is refused, as today.
- a `ready` plan whose merge was made by `mergebot` is not dispatched and
  pages; the same plan merged by `operator` dispatches. A plan that
  `operator` merged and a later `mergebot` merge edited is refused. A plan whose merging
  PR cannot be found is refused.
- `enable_status_check: true` with `["eunomia/deps-x"]` or `["EUNOMIA/DEPS"]`
  counts as not required.
- Every existing test in `tests/test_fleet_watch.py`, including
  `test_the_broker_imports_this_rule`, passes unchanged.
- `python3 -m pytest tests/test_fleet_watch.py tests/test_autonomous_verdict.py -q`
  passes.

## 5. Handoff

*(Hold added 2026-10-06 by the owner: `external:hosttools-0004-protection-sync-applied`.)*
*(Updated 2026-10-07.)* Every protected fleet repository is now
`[revbot, rev2bot, operator]` at 2, merge `[operator]`
(`forgejo-set-dual-review.sh --required 2`). D4b makes that shape valid once D1
counts rev2bot as an agent. Without D4b, the broker would refuse every one of
them. hosttools plan 0004 (`forgejo-sync-protection.sh`) is amended to the
same formula (`required = agents`). Remove this entry in a reviewed PR only
after `forgejo-sync-protection.sh --check` exits 0 across the fleet-watch list.
Quote that output in the PR.
*(Hold removed 2026-10-17: `--check` across the fleet-watch list reported
31 in sync, 0 drift, 0 unreadable; the output is quoted in the removing PR.)*


- Tell the owner the broker on vaulthost must load the new `fleet-watch` before any
  repository's rule changes. Until then the broker still refuses `mergebot`.
- Say which two env keys the broker plist may set, and that setting them on
  opshost does nothing.

## 6. Resources

- lease: branch `feat/0106-…`; the paths above
- `bin/fleet-watch` `main_is_protected`, `_no_agents_on`,
  `_agents_cannot_satisfy`; `bin/fleetlib.py` `agent_roles`, `agent_accounts`
- `docs/adr/0004-ignition-gate.md` Revision; `docs/adr/0019-…`
- the probe table in the PR body of eunomia#692
