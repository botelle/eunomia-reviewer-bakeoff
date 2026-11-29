---
id: 0203-a-change-deny-judges-a-plan-by-its-declared-paths
status: ready
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/orchestrator"
  - "tests/test_spawn_path_policy.py"
  - "docs/model-policy.md"
  - "docs/declared-behaviour/orchestrator.md"
  - "plans/0203-a-change-deny-judges-a-plan-by-its-declared-paths.md"
depends_on:
  - "0198-a-model-policy-scopes-repository-groups-to-paths"
  - "0183-muse-writes-tests-from-docs"
  - "0176-a-triaged-lane-is-closed-or-kept"
  - "0197-tokens-cost-and-findings-are-recorded"
  - "path:tests/test_catalog_runners.py"
  - "path:docs/declared-behaviour/README.md"
---

# A change deny judges a plan by its declared paths, and a read deny never does

*(Amended by the owner, 2026-11-11.)* The `depends_on` edge on plan 0191 is
dropped. It was there to order this plan after 0191 on `bin/orchestrator`, not
because this plan uses 0191's work: 0191 added the `spec_gate_*` functions, and
this plan changes `route_implementer()`. The edge cannot clear soon. 0191
merged its implementation (#1476) and stays `ready` with a stated remainder, so
this plan would still have waited on it after plans 0198, 0201 and 0200 had
landed.

fleet-watch's overlap hold (plan 0171) still orders the two in flight. It keeps
this plan behind a live dispatch, or an open `Plan: <id>` pull request, of any
plan whose declared paths share a file with this lease. Besides 0191, that
covers plan 0193 (`bin/orchestrator`) and plans 0209 and 0212
(`docs/declared-behaviour.md`), none of which has an edge here.

*(Amended by the owner, 2026-11-12.)* This plan's declared-behaviour lease is
now `docs/declared-behaviour/orchestrator.md`, not
`docs/declared-behaviour.md`. Plan 0221 splits that document into one file per
program, so that plans which declare different programs stop sharing a leased
file. Where this plan says `docs/declared-behaviour.md`, read: its `bin/orchestrator` entry,
in `docs/declared-behaviour/`. The new `depends_on` edge,
`path:docs/declared-behaviour/README.md`, is met once plan 0221 has landed.
It is a real dependency: this plan writes into the layout 0221 creates.

Two edges are dropped: plan 0201 and `path:bin/fleet-tiers` (plan 0200's file).
§2 lists both under "Lease overlaps, held by `depends_on`", for
`docs/declared-behaviour.md`. Neither plan shares a file with this one now, and
this plan uses nothing either builds: it calls plan 0198's `check_policy` and
`denied_paths`, and reads the repository's class from `fleet-config` (plan 0105).
The edges on plans 0176 and 0197 were for the same file; both are `done`, so
they hold nothing and are left.

Statements below that this plan waits for another plan on
`docs/declared-behaviour.md` no longer hold.

## 1. Goal

A runner with a `change` deny on some paths of a repository can be given a plan on that repository whose declared paths avoid them. A `read` deny, or a whole-repository deny, still refuses the runner every plan on that repository, whatever paths the plan declares.

## 2. Deliverables

### Why, verified 2026-11-04 against origin/main 6f245e6

- `route_implementer()` calls `check_policy(name, "implementer", repo, runner)` with no paths (`bin/orchestrator`, near line 1445). After plan 0198 that call is the strict case: a path-scoped deny refuses the runner for the whole repository. In loyalty, the planned change deny on `api/points_api/routes/trade.py`, `exchange.py` and `api/points_api/valuation.py` would then refuse a hosted model every loyalty plan, including plans that never touch those files.
- This is D1 of closed plan 0199 (eunomia#1309). Its restricted view was dropped, because ADR-0031 §2 as amended (eunomia#1336) says a read deny refuses the whole repository and no view is built. Its runtime diff check (0199 D4) was dropped too. Four review rounds on this plan's earlier text (reviews 7379, 7382, 7385, 7389) found each version of that check could be got around by the session it checked: untracked files, a rewritten `refs/remotes/origin/main`, a pull request on another head, and a push after the check. A check that holds has to judge the exact head that merges, at merge, and that is a separate decision (§3).
- **A read deny is never judged by paths.** A model working on `api/` in a checkout that also holds `core/` can read `core/`, so declared paths cannot make a read deny pass. Plan 0198's text on main still says otherwise (review 7322 on eunomia#1336). Its fix is filed after eunomia#1329 merges. D1 refuses that case itself, so this plan is safe either way.
- **Lease overlaps, held by `depends_on`.**
  - `bin/orchestrator` is also leased by 0183, 0191 and the unmerged plan 0202. 0202 is held by `path:tests/test_catalog_runners.py`, a file it creates. Plan 0191's edge was dropped on 2026-11-11 (see the note under the title), and the overlap hold orders it instead.
  - `docs/declared-behaviour.md` is also leased by 0176, 0197, 0201, the unmerged plan 0200 (held by `path:bin/fleet-tiers`), and plans held through the 0198 edge.
  - The `path:` edges have no inline comments, because fleet-watch would read a comment as part of the path (review 7382).

### D1. The spawn check passes the declared paths, for change rules only

In `route_implementer()`, keep the policy call last, after the override, and make it two steps:

1. **Refuse a read or whole-repository deny outright.** Call `denied_paths()` (plan 0198 D6) for this runner, position and repository. If it reports any `read` glob or any whole-repository rule, `Stop` naming the rule, without consulting the plan's paths.
2. **Judge change denies by the declared paths, on a critical repository only.** Otherwise, read the repository's class with `fleet-config get autonomy --repo <r> --json` (plan 0105).
   - **On a `critical` repository**, call `check_policy(..., paths=<declared>)` with the plan's declared paths. A plan whose declared paths overlap a group the runner has a `change` deny on `Stop`s, naming the rule.
   - **On an `autonomous` repository, or when the class cannot be read**, keep the strict case (`paths=ALL`). There, mergebot merges without the owner, and nothing yet checks the merged diff against a change deny (review 7392). The strict case stays until the merge-time check in §3 exists.
   - **Get the declared paths from `fleet-plan`'s `parse_list_field(fm_raw, "paths")`** (`bin/fleet-plan`), not from `read_plan()`'s front-matter dict. That dict yields `""` for a block list and a raw string for an inline list (review 7392). fleet-watch takes the lease with its own `_parse_list_field` (`bin/fleet-watch`), so a test feeds both parsers the same block and inline lists and requires the same result. The paths judged here are then the lease the plan holds (review 7398).

A plan with no `paths:`, or with an empty `paths: []`, keeps the strict case (`paths=ALL`), because an empty lease says nothing about what the run will touch (review 7385).

3. **Say what the runner may not change.** When step 2 allows the plan and some `change` rule still binds this runner on this repository, the orchestrator does two things (review 7398):
   - it adds a line to the implementer's prompt naming those globs as not to be changed;
   - it posts a comment on the run's pull request, once it exists, naming the runner, the rule and the globs.

   The reviewers and the owner then know what to check the diff against, because on a critical repository their review and the owner's merge are what hold the deny.

### D2. Tests and docs

- **`tests/test_spawn_path_policy.py`** uses a policy fixture with a read rule on one group, a change rule on another, and a whole-repository rule on a third repository. It covers:
  - Declared paths outside the change group are allowed, and declared paths inside it `Stop`.
  - No `paths:` and `paths: []` are strict.
  - A read rule `Stop`s whatever paths are declared, including paths that avoid the group.
  - A whole-repository rule `Stop`s whatever paths are declared.
  - The override (`EUNOMIA_IMPL_RUNNER`) is still subject to the check.
  - On an `autonomous` repository, and when `fleet-config` fails, a plan with paths outside the change group still `Stop`s (strict).
  - A plan file with a block-list `paths:` and one with an inline list, read through `read_plan()` and the real spawn path, yield the same declared paths.
  - With a change rule binding the runner, the prompt carries the globs and the pull request gets the comment. With none, neither appears.
  - `parse_list_field` and fleet-watch's `_parse_list_field` agree on block and inline lists.
  - **Step 1 holds on its own.** With `check_policy` stubbed to allow everything, a read rule still `Stop`s. Show this test failing when step 1 is removed (review 7389).
- **`docs/model-policy.md`**: say where paths are now known (the implementer spawn), that a read deny is never judged by paths, and that a declared lease is what the plan says, not what the run did.
- **`docs/declared-behaviour.md`**, `bin/orchestrator` section: add the two refusals.

## 3. Boundaries

- **Never judge a read deny by paths.** ADR-0031 §2 as amended: the fleet does not hide part of a checkout, so a model given any work on the repository is given all of it.
- **Do not edit `bin/fleet-models`.** Plan 0198 holds it. This plan calls only `check_policy` and `denied_paths`, so a policy rule has one implementation.
- **Do not build a view, a separate account, or a filtered checkout.** All three were tried in plan 0199 and closed.
- **Do not add a runtime diff check.** The session can rewrite everything such a check reads on this host, and four review rounds showed each version could be got around. This plan only decides which plans a runner is given. On a critical repository (loyalty is one), the owner's merge and the review hold the change deny: every pull request there is the owner's to merge (ADR-0019 §1). A merge-time check of a change deny, on the exact head being merged, belongs in `bin/fleet-merge` and is filed when an autonomous repository first carries a change deny.
- **A class change after spawn is not re-judged.** Step 2 reads the repository's class at spawn. If the owner makes the repository autonomous while a hosted model's pull request is open, `mergebot` could merge a diff that touches a change-denied group outside the critical groups (review 7398). The merge-time check in `bin/fleet-merge` closes this. Until then, making a repository with change rules autonomous is the owner's call, made knowing it.
- **Do not wire reviewer or tester spawn sites here.** Plan 0198 keeps every other position strict at set and resolve. Changing that is its own decision, because a reviewer seat reads the whole diff and its context.

## 4. Definition of done

- `python3 -m pytest -q tests/test_spawn_path_policy.py` passes, and so does the full `python3 -m pytest -q`, including `tests/lane/`.
- Removing D1's step 1 turns the stubbed read-rule test red. Show the failing run.
- `python3 bin/fleet-plan lint plans/0203-a-change-deny-judges-a-plan-by-its-declared-paths.md` reports 0 problems.

## 5. Handoff

- Record why a read rule is checked before paths are passed.
- Name the follow-ups:
  - A merge-time change-deny check in `bin/fleet-merge`, after which step 2 can judge declared paths on autonomous repositories too.
  - `fleet-models set` and resolve accept an implementer that has a read deny on a path of the repository, and D1 step 1 then refuses it at every spawn. Refusing it at `set` is a `bin/fleet-models` change, so it belongs to a plan that leases that file (review 7392).
  - Wiring paths for reviewer and tester positions, if wanted.
  - The loyalty policy entries, which wait for the plan that retires policy v1.

## 6. Resources

- ADR-0031 §1 and §2 as amended (eunomia#1336), plan 0198 D5 and D6 (`check_policy`, `denied_paths`).
- Closed plan 0199 (eunomia#1309), and this pull request's review rounds 7379–7389 on the dropped diff check.
- `bin/orchestrator` `route_implementer`.
