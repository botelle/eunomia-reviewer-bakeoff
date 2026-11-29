---
id: 0233-a-repositorys-named-tests-contexts-gate-its-merges
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-merge"
  - "tests/test_fleet_merge_named_contexts.py"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "plans/0233-a-repositorys-named-tests-contexts-gate-its-merges.md"
depends_on:
  - "0227-a-repository-names-its-own-tests-contexts"
  - "0228-mergebot-merges-only-onto-a-green-main"
---

# A repository's named tests contexts gate mergebot's merges, so `main` need not require CI and test lanes can land

## 1. Goal

`fleet-merge` check 8 requires a repository's `main_tests_contexts` (plan
0227) to be green at an implementation PR's head whenever that key is set.
Then intakeapp, intakebot and lynceus can drop their CI contexts from `main`'s
rule, and their test lanes can land, without any implementation merging on
red or missing CI.

## 2. Deliverables

### Why (measured 2026-11-15; the owner's choice)

- **No test lane can land in intakeapp, intakebot or lynceus.** Their `main` rules
  require CI contexts. intakeapp requires `CI / core-ios (push)`,
  `CI / ios-app (push)`, `CI / mac-tests (push)` and `Plans / lint (push)`;
  intakebot requires `CI / tests (push)`. Their CI skips `agent/tests/**`
  (intakeapp#63, intakebot#138, lynceus#226), because ADR-0006 forbids running
  vendor files before they are read and `bin/fleet-lane`'s gate 7 enforces
  that. So no CI context is ever posted on a lane head, and neither mergebot nor
  the owner can merge a lane without lifting protection. The owner did that
  for intakeapp#68.
- **The owner chose to drop CI from those repositories' `main` rules** over
  running CI on an approved lane. The second design was filed as eunomia#1538
  and withdrawn after four review rounds, each of which found a real HIGH.
  This PR amends ADR-0019 §4 to record the choice.
- **Dropping the contexts today would let implementations merge without
  CI.** Check 8 (`_check_ci`) requires every context on `main`'s rule except
  `eunomia/deps`. intakebot's rule would then be `eunomia/deps` and
  `eunomia/meeting`, so check 8 would pass on `eunomia/meeting` alone. The
  owner's other merge path, Minos, refuses unless the combined status is green
  (pr-proxy `merge_block_reason`). mergebot would be the hole. So this plan
  lands first, and the hosttools owner script that drops the contexts refuses
  until it has.

### D1. Check 8 reads the named contexts

In `bin/fleet-merge`, check 8 (`_check_ci`) keeps today's rule for every PR
and every repository, unchanged: every context `main` requires except
`eunomia/deps` must be `success`, and a `main` that requires nothing besides
`eunomia/deps` is refused. In a repository that has switched, `main` requires
`eunomia/deps` and `eunomia/meeting`. The hosttools owner script
(operator/hosttools plan 0028) writes exactly those two, so `eunomia/meeting`
is what today's rule then requires, for lanes and implementations alike. That
is why a lane's files must have run in its meeting before it can land.
Nothing about that rule is lifted. Lifting it would let a lane merge on a
`main` that lists only `eunomia/deps` (review of #1539, round 2).

**For an implementation PR (`decide_src`) only, when the repository's own
`main_tests_contexts` row is set,** check 8 also requires, at the head:

- every prefix in the parsed value (0227's `parse_main_tests_contexts`) to
  match at least one context, by `startswith`; and
- every context that matches any prefix to be `success`, taking the latest
  status per context as `_latest` already does.

A missing match refuses as `8 ci: no context for <prefix>`. A non-success
refuses as `8 ci: <context> is <state>`. A cancelled run is `failure` here:
check 8 merges only on success, and plan 0227's cancelled-run rule is for
reading `main`'s state, not for gating a merge.

Read the key the way `fleet-merge` already reads `autonomy` (`autonomy()`,
which runs `fleet-config get … --repo <repo> --json`): run
`fleet-config get main_tests_contexts --repo <repo> --json`. Then split the
returned value with 0227's `parse_main_tests_contexts`, loaded from
`bin/fleet-config`. A non-zero exit or unparseable output is `Undecidable`
(no merge, and no refusal logged as a verdict), as an unreadable branch is
today. `"value": null` means the repository has no row, and it behaves
exactly as it does now.

`decide_tests` (a lane) is not changed. It does not require the named
contexts, because a lane head never carries CI. Its CI gate is today's rule,
which in a switched repository means `eunomia/meeting`. In a repository whose `main`
then requires `eunomia/deps` and `eunomia/meeting`, a lane is green on
`eunomia/meeting`, which is the meeting that ran its files. That is the point.

### D1a. Why this plan waits for plan 0228

In a switched repository a lane's whole CI gate is `eunomia/meeting`, and
today's check 8 takes that status from any account with write access. Plan
0228 makes `decide_tests` require it from the merger account. Until 0228 is
built, a lane whose meeting failed or never ran could merge in intakeapp, intakebot
or lynceus on a status someone else posted. So this plan depends on 0228
(`depends_on`), and the owner's order below starts only after both are built
(review of #1539, issue #1540).

### D2. Docs

- `docs/fleet-merge.md`, check 8: the named-contexts rule, why it exists, that
  it applies to implementation PRs only, and the order the owner must follow:
  this plan built, then `fleet-config set main_tests_contexts`, then the
  hosttools script drops CI from `main`.
- The same section says, in its own paragraph, that `main_tests_contexts` is
  one key with two readers. `fleet-watch` reads it for `main`'s health (plan
  0227). Once this plan is built, setting it on an autonomous repository also
  adds a merge gate: mergebot refuses every implementation PR whose head lacks
  a named context. A context whose workflow runs on `main` only blocks every
  such merge with `8 ci: no context for <prefix>`. So before setting the key
  on an autonomous repository, confirm each prefix at the head of a recent
  implementation PR, not only on `main`.
- The declared-behaviour entry for `bin/fleet-merge`: the new refusal texts.
  **Edit whichever layout is on `main`.** If plan 0221 has split the document,
  edit `docs/declared-behaviour/fleet-merge.md`. Never create the layout that
  is not on `main`.

## 3. Boundaries

- **Never weaken check 8 for a repository with no `main_tests_contexts` row**,
  because every autonomous repository that has not opted in still relies on
  `main`'s rule. Adding a requirement is safe. Removing one is not.
- **Do not apply the named contexts to `decide_tests`**, because a lane's head
  never carries CI (gate 7), so requiring CI there would keep every lane
  unlanded, which is the problem this plan exists to solve. The meeting is the
  lane's run (ADR-0019 §4, as amended in this PR).
- **Do not treat a cancelled run as passing**, because merging is irreversible.
  A cancelled run at the head means nobody knows whether the code passes.
- **Do not change any repository's protection, workflow or `fleet-config`
  row**, because the owner runs those steps, in order, after this plan is
  built. The hosttools script is filed separately and refuses until this plan
  is `done` on the pin.
- **Do not copy 0227's parser or its validation**, because two parsers of one
  stored value drift. Load `fleet-config` and call it.

## 4. Definition of done

- `tests/test_fleet_merge_named_contexts.py` (new, using `tests/test_fleet_merge.py`'s
  doubles and `env` fixture, with a `fleet-config` database holding the rows):
  - intakebot-shaped: `main` requires `eunomia/deps` and `eunomia/meeting`, and
    `main_tests_contexts` is `CI / tests`. `CI / tests (push)` success merges.
    `failure`, `pending`, missing, or `Has been cancelled` refuses with the
    D1 texts.
  - The row set and `main` requiring `eunomia/deps` and `eunomia/meeting`: a
    lane with `eunomia/meeting` success and no CI context passes check 8, and
    one with `eunomia/meeting` missing or `failure` is refused. An
    implementation additionally needs the named contexts.
  - The row set and `main` requiring only `eunomia/deps`: refused, exactly as
    today, for both kinds.
  - intakeapp-shaped, with three prefixes: one prefix with no matching context
    refuses, naming it.
  - No row for the repository: identical decisions to today's for every
    `_check_ci` case in `tests/test_fleet_merge.py`.
  - `fleet-config get` exits non-zero or prints unparseable output: undecidable, no merge.
  - A lane (`decide_tests`) in a repository with the row set and no CI context
    at its head, `eunomia/meeting` success: passes check 8.
- `python3 -m pytest tests/test_fleet_merge_named_contexts.py tests/test_fleet_merge.py tests/test_fleet_merge_owner_ready.py -q`
  passes, together with 0228's, 0229's and 0231's test files when they exist
  on `main`. The full suite the repo's CI runs also passes.
- `python3 bin/fleet-plan lint plans/0233-a-repositorys-named-tests-contexts-gate-its-merges.md`
  reports 0 problems.

## 5. Handoff

In the PR body, give the owner the exact `fleet-config set` commands, with the
prefixes read from each repository's latest `main` push:

- intakeapp: `CI / core-ios|CI / ios-app|CI / mac-tests`. Not `Plans / lint`:
  plan 0227 left it out on purpose, and this key also drives fleet-watch's
  main-health read and plan 0228's check 11. A plan file's lint is posted as
  `eunomia/plan-lint` on the PR that changes it (plan 0177).
- intakebot: `CI / tests`
- lynceus: its contexts, read then

Say that the hosttools script that drops CI from `main` comes after those.

Say also that the key now gates merges, for every autonomous repository that
sets it and not only these three. Plan 0227's handoff gives commands for
eight repositories and was written when the key only read `main`'s health.
For each repository named in either handoff that is autonomous when this plan
is built, read the statuses at the head of its newest merged implementation
PR and list, per prefix, whether a context matched. Put that table in the PR
body. A prefix with no match there must not be set until its workflow runs on
implementation branches.

Read on 2026-11-18, to be checked again, not trusted: of 0227's eight,
intakeapp and devicerepo are autonomous. Their workflows (`CI` in intakeapp; `ci`
and `ios-ci` in devicerepo) trigger on a push to any branch, so their contexts
should be on an implementation head. The other six are `critical`, where
mergebot does not merge.

## 6. Resources

- `bin/fleet-merge`: `_check_ci`, `decide_src`, `decide_tests`, and how
  `autonomy` is read
- `bin/fleet-config`: `main_tests_contexts`, `parse_main_tests_contexts` (plan
  0227), `resolve_repo_setting`
- `docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md` §4,
  as amended by this plan's filing PR
- operator/pr-proxy `app.py` `merge_block_reason`: Minos's own CI gate
- eunomia#1538: the withdrawn alternative, and its four reviews
