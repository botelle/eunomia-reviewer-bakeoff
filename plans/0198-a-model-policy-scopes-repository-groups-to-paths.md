---
id: 0198-a-model-policy-scopes-repository-groups-to-paths
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "config/model-policy.json"
  - "config/model-catalog.json"
  - "config/model-catalog.pin.json"
  - "tests/test_model_policy.py"
  - "tests/test_model_catalog.py"
  - "tests/lane/test_0155_model_policy.py"
  - "docs/model-policy.md"
  - "docs/per-repo-models.md"
  - "docs/declared-behaviour.md"
  - "ROADMAP.md"
  - "plans/0198-a-model-policy-scopes-repository-groups-to-paths.md"
depends_on:
  - "path:operator/eunomia:docs/adr/0031-a-model-policy-may-scope-a-repository-group-to-paths.md"
  - "path:operator/modeltiers:bin/vendor-catalog"
  - "path:operator/modeltiers:catalog.json"
  - "0179-a-finished-plan-releases-its-lease"
  - "0180-an-external-is-an-owner-attestation"
  - "0181-a-dependency-service-hears-every-merge"
  - "0182-measured-reviewers-can-use-repository-access"
  - "0183-muse-writes-tests-from-docs"
  - "0185-mediator-runs-the-selected-harness"
  - "0186-followup-triage-has-its-own-seat"
  - "0187-watcher-logs-explain-failures-and-rotate"
  - "0189-forgejo-queues-plan-reviews"
  - "0191-spec-and-regression-agree-before-merge"
  - "0192-gemini-writers-handle-headless-command-permissions"
  - "0194-a-failed-plan-is-named-until-it-is-settled"
  - "path:bin/fleet-modeltiers"
  - "path:bin/fleet-shell-floor"
  - "path:tests/test_fleetforge_lane_verbs.py"
  - "path:tests/test_plan_ledger_stages.py"
  - "path:config/model-prices.json"
---

# A model policy scopes repository groups to paths and takes its model groups from the vendored catalog

## 1. Goal

`bin/fleet-models` reads policy v2 (`config/model-policy.json`: path-scoped
repository groups with `tier` and `critical`, deny rules that say whether they
`cover` reading or only changing) and a vendored, hash-pinned copy of the
operator/modeltiers catalog for its model groups, and exposes the questions the
orchestrator and the merger will ask — "which paths is this runner denied here"
and "is this diff allowed" — proven through the CLI and tests (ADR-0031 §1–§3).

## 2. Deliverables

### Why, verified 2026-11-03 against origin/main 8c9a33e

- `load_policy()` (`bin/fleet-models:342`) accepts only `v: 1` with
  `model_groups` of `runners`/`families`/`provenance` judged from the `Runner`
  fields, and repo groups of `repos`/`all_except` with no paths. A rule can bind
  a whole repository only. ADR-0031 §1 needs a group to name paths; §2 needs a
  deny to say what it covers; §3 moves the model groups to a shared catalog.
- `config/model-policy.json` is v1 and has no rules, so retiring v1 removes
  nothing anyone relies on.
- `route_implementer()` (`bin/orchestrator:1445`) calls `check_policy(name,
  "implementer", repo, runner)` with no paths. That call is not changed here
  (it is plan 0199's lease); D5 makes it the strict case.
- ROADMAP row 22 still reads "No plan yet", although plan 0155 built v1.

### D1. Vendor the first catalog copy

From a clone of `operator/modeltiers` at its `main` (made outside the worktree, over
ssh), run that repository's `bin/vendor-catalog <this worktree>`. It writes
`config/model-catalog.json` (a byte copy of `catalog.json`) and
`config/model-catalog.pin.json` = `{"repo": "operator/modeltiers", "commit":
"<sha>", "sha256": "<hex of the copy>"}`. Commit both exactly as written: do
not reformat the copy, and do not hand-write either file.

Catalog shape (operator/modeltiers `catalog.json`, `v: 1`):

```json
{"v": 1,
 "models": {"<full-version-id>": {"family": "claude", "provenance": "us-hosted"}},
 "groups": {"<name>": {"families": [], "models": [], "provenance": []},
            "<name2>": {"all_except": ["<group>", "..."]}}}
```

A group is **either** a selector group (any of `families` / `models` /
`provenance`, each optional) **or** exactly `{"all_except": [...]}` with no
selector keys. A model is in a selector group when its id is in `models`, its
family in `families`, or its class in `provenance`. It is in an `all_except`
group when it is in none of the listed groups, so `{"all_except": []}` is every
catalogued model. So a deny naming an
`all_except` group also denies a model added to the catalog later, which is
intended: a restricted group fails closed.

### D2. Load and check the catalog

`fleet-models` reads `config/model-catalog.json` from its own checkout, like
the policy, and refuses every set, resolve and policy query, naming the defect,
when:

- the file or its pin is missing or not JSON, or the copy's sha256 is not the
  pin's `sha256`;
- `v` is not 1, or a key is unknown at any level;
- a model's `provenance` is not in `bin/orchestrator`'s `PROVENANCE_CLASSES`.
  That is eight classes today, including `cn-hosted` and `routed-hosted`. Read
  them from the registry module. Never retype the list;
- a group mixes `all_except` with any selector key, names an undefined group in
  `all_except`, names a model id that is not in `models`, or names a family no
  catalogued model has (a typo would otherwise match nothing, silently);
- an `all_except` chain has a cycle (refused by name, as repo groups already
  are).

Put the call-site comment on the loader: the format is operator/modeltiers
`catalog.json` at the commit in the pin.

### D3. Policy v2

```json
{"v": 2,
 "repo_groups": {"loyalty-core": {"repos": ["operator/loyalty"], "paths": ["core/**"],
                                  "tier": 2, "critical": true}},
 "deny": [{"models": "<catalog group>", "repos": "loyalty-core", "positions": ["*"],
           "covers": "read", "why": "..."}]}
```

- Top level: exactly `v`, `repo_groups`, `deny`. `v: 1` is refused with a
  message saying v1 is retired by this plan and how to rewrite it. `model_groups`
  is an unknown key.
- A repo group is `{"repos": [...]}` with optional `paths` (globs), `tier`
  (integer 0–3, PROVENANCE.md §3) and `critical` (boolean), or
  `{"all_except": [...]}` with none of those three. `paths` absent means the
  whole repository, as in v1.
- A `paths` glob uses `bin/fleet-style`'s matcher (`match()`: `**` is whole
  segments, `*` and `?` stay in one segment). Load that function from the
  sibling file; do not write a second matcher. A glob that is empty, absolute,
  or has an empty, `.` or `..` segment, or holds a `"`, a backslash or a control
  character, is refused (plan 0200 writes these globs into YAML).
- A deny rule is exactly `models` (a catalog group), `repos` (a repo group),
  `positions`, `covers` (`"change"` or `"read"`; required) and `why`.
- A `positions` entry is `"*"`, a position from `POSITIONS`, or one seat of a
  position written `<position>#<ordinal>` (ADR-0031 §8), with the ordinal a
  positive integer and the position not in `SINGLETON`. A bare position binds
  every seat of it. Anything else is refused by name.
- **A minimum class is an ordinary deny.** The catalog's `class-*` groups are
  member groups like any other; a minimum is written as a deny on a group
  `{"all_except": ["class-complex"]}` (or the classes at and above the
  minimum). Add no `min_class` key and no class ordering to this file: the
  format stays deny-only, and an unclassed model is below every minimum because
  `all_except` contains it.
- Ship `{"v": 2, "repo_groups": {}, "deny": []}`. The `loyalty-core` example is
  the shape, not a rule to ship.

### D4. Whose model is it

A runner is judged by `Runner.model` looked up in the catalog. A runner whose
model is not in the catalog is treated as a member of **every** model group, and
the refusal says it is uncatalogued. `Runner.family` and `Runner.provenance`
are not consulted for policy.

### D5. What a rule binds, and most restrictive wins

`matching_rules(runner_name, position, repo, paths=ALL, runner=None)` returns
every matching deny rule, not just the first:

- a rule on a whole-repository group matches as in v1;
- a rule on a path-scoped group matches when **any** given path can name a
  file the group's globs match. For a concrete file (a diff) this is
  `match()`. For a declared lease glob it is a deliberate over-approximation:
  the two globs overlap if either matches the other, or one's literal prefix
  (the segments before the first wildcard) is a prefix of the other's. Saying
  "overlaps" when they do not is allowed. Saying "does not overlap" when they do
  is a defect;
- a `read` rule binds **all** work on its repository, whatever paths that work
  touches (ADR-0031 §1–§2 as amended at ddf3f47). Its globs are what the runner
  must not be shown, so `denied_paths()` returns them for every
  (runner, position, repo) the rule matches, with no paths argument. The
  `paths` argument decides only which rules refuse the work outright: a rule
  refuses work whose paths touch its group, a `change` rule only for changing
  those paths, and a `read` rule for touching them at all;
- `paths=ALL` (the default, and what every current caller gets) means the paths
  are unknown, so the work is treated as touching **every** group of the
  repository;
- work touching several groups is held to every matching rule. A `read` rule
  outranks a `change` rule, and a whole-repository rule outranks both.

Where the paths are known:

- **set and resolve** take no paths. At the `implementer` position they judge
  only whole-repository rules, because the implementer's spawn check (today
  strict, after plan 0199 the plan's declared paths) judges the path-scoped
  ones. At every other position, set and resolve judge path-scoped rules as if
  they bound the whole repository. No spawn site passes paths for those
  positions yet, so this keeps them failing closed;
- every call that judges a position also takes the seat's `ordinal` (default
  1, as `set` already defaults it). A `<position>#<n>` entry matches only that
  ordinal; set, resolve and `check_policy` pass the ordinal of the seat they
  are judging;
- `check_policy(runner_name, position, repo, runner=None, paths=ALL, ordinal=1)` raises
  `PolicyRefused` naming every matching rule's groups, `covers` and `why`.

### D6. The functions plans 0199, 0200 and 0201 call

They depend on this plan and cannot lease `bin/fleet-models`, so they get these
functions and nothing else. Each takes a repo `owner/name` and raises
`PolicyRefused` on an unreadable policy or catalog:

- `denied_paths(runner_name, position, repo, runner=None)` → `{"whole_repo":
  [rules], "read": [globs], "change": [globs], "rules": [rules]}`. `change`
  includes every `read` glob, because a read deny covers change.
- `diff_allowed(runner_name, position, repo, files, runner=None)` → `None`, or
  `(rule, file)` for the first changed file a `change`-or-`read` rule binds.
  `files` are concrete repo-relative paths; a rename counts under both names
  (the caller passes both).
- `critical_globs(repo)` → `[(group, glob)]` for every `critical: true` group
  naming `repo`. A whole-repository critical group yields `(group, "**")`.
- `tier_groups(repo)` → `[(group, tier, paths_or_None)]` for every group naming
  `repo` that has a `tier`, in file order.

### D7. CLI (`fleet-models policy`, still read-only, never opens the db)

- `policy check <repo> <position> <runner> [--ordinal N] [--path P ...]`: no `--path` is the
  strict `ALL` case. Prints `allowed` (exit 0) or one `denied:` line per
  matching rule (exit 4).
- `policy denied <repo> <position> <runner> --json`: `denied_paths()` as JSON
  (exit 0).
- `policy diff <repo> <position> <runner> --files-from <file|->`: one path per
  line. Exit 0 `allowed`, exit 4 naming the rule and the file.
- `policy show --json`: the parsed policy and the catalog's groups.
- Exit 1 for a refused policy or catalog, or an unknown runner. argparse's 2 for
  bad arguments.

### D8. Docs

- `docs/model-policy.md` rewritten for v2: the catalog and its pin, path-scoped
  groups, `covers`, `tier`, `critical`, the D5 table of where paths are known,
  and a line naming plan 0199 (restricted view), 0200 (tiers) and 0201 (merge)
  as the consumers of D6.
- `docs/per-repo-models.md` §"The local runners" pointer updated: the policy
  denies catalog model groups for repository groups, which may be path-scoped.
- `docs/declared-behaviour.md` `bin/fleet-models`: add the `policy` subcommands
  and exit 4 (the section omits `policy` today), and add that it reads
  `config/model-catalog.json` and its pin.
- `ROADMAP.md` row 22: v1 built by plan 0155; v2 is this plan under ADR-0031,
  with 0199–0201 following.

## 3. Boundaries

- **Do not keep reading v1.** Two schemas would mean two meanings of "model
  group": runner names judged from `Runner` fields, and catalog groups judged by
  model id. The file has no rules, so nothing is lost by refusing v1.
- **Do not fall back to `Runner.family` / `Runner.provenance`** when the
  catalog lacks a model. That fallback lets a model nobody catalogued past a
  rule written against the catalog. An uncatalogued model is in every group.
- **Do not edit the catalog copy, or regenerate it here.** It is a byte copy
  pinned by hash. A reformatted copy fails the hash and refuses everything,
  which is the point. The next copy comes from operator/modeltiers' publish job, as
  a mechanical PR.
- **No variable or flag points at another policy or catalog file** (plan 0155's
  rule, unchanged). An override path is a way to run with a policy nobody
  reviewed.
- **Do not scope a read deny to the work's paths.** ADR-0031 §2 as amended
  keeps read-denied paths out of everything the model is given for that
  repository, whatever its own work touches, because a model working on `api/`
  can still read `core/` in the same checkout. `denied_paths()` must not take
  the work's paths.
- **Do not treat "no paths given" as "no path-scoped rule applies".** Every
  existing caller passes no paths. Reading that as permissive would quietly
  disable each path-scoped rule until 0199 lands. Strict is the safe reading.
- **Do not write a glob matcher.** `bin/fleet-style`'s `match()` exists because
  `fnmatch`'s `*` crosses `/` (plan 0150). A second matcher would drift from it,
  and plan 0201 and the tiers file must agree with this one.
- **Do not touch `bin/orchestrator` or `bin/fleet-merge`.** Wiring the spawn
  check to the plan's paths is plan 0199. The merge check is plan 0201. Both are
  leased there, and this plan's job is that their calls exist and are proven.
- **"tier" here is PROVENANCE.md §3 risk tier, not plan 0193's Auto capability
  tiers.** The capability ladder is the catalog's `class-*` groups (ADR-0031
  §8), so the policy never says "tier" for it. Do not read plan 0193's Auto
  tier membership (`fleet-config`) or `bin/fleet-modeltiers`'s labels for
  policy: that membership changes without review, and a minimum that read it
  could be lifted by editing a tier list. The policy judges the concrete model
  an Auto choice resolved to, by catalog id, like any other runner.
- **Do not edit lynceus.** `operator/lynceus` `demo/entrypoint.sh` writes a v1
  policy into its demo checkout, and this plan makes that refused. Name it in
  the handoff as lynceus's follow-up rather than leaving the v1 reader in place.
- **The lane test `tests/lane/test_0155_model_policy.py` asserts the v1 shape.**
  Change only its v1-shape assertions to v2, and say so in the PR body. The
  lane's intent, that malformed policies refuse, still holds.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_model_catalog.py`: the shipped copy's sha256 equals the pin's,
  and the pin names `operator/modeltiers` and a 40-hex commit. Each D2 defect
  refuses with the defect named. An `all_except` group contains a model added
  to a tmp catalog after the group was written. `{"all_except": []}` holds every
  catalogued model. A group mixing `all_except` with a selector key is refused,
  and so is a cycle. A `routed-hosted` and a `cn-hosted` model load, and an
  unknown class is refused with the eight known classes named, as read from
  `PROVENANCE_CLASSES`.
- `tests/test_model_policy.py`, against tmp checkouts carrying a tmp catalog and
  pin:
  - the shipped policy is v2 with no rules, and a v1 file is refused naming v1;
  - a `read` rule on `{"repos": ["operator/l"], "paths": ["core/**"]}`:
    `denied_paths` lists `core/**` under both `read` and `change`;
    `diff_allowed` refuses `core/a/B.java` and allows `api/x.py`;
    `check_policy` with `paths=["api/**"]` allows, with `["core/**"]` refuses,
    and with no paths refuses;
  - declared-glob overlap: `core/**` against `core/src/x/**`, `**/*.java` and
    `c*/**` all overlap;
  - a whole-repository rule and a path rule both match, and both are named;
  - `denied_paths` returns a `read` rule's globs with nothing about the work's
    paths given, and `check_policy(paths=["api/**"])` allows that work (the
    view is 0199's job);
  - set and resolve at `implementer` ignore the path rule. At `code_reviewer`
    they refuse on it;
  - a minimum class: a deny of `{"all_except": ["class-complex"]}` at
    `["plan_reviewer#1", "code_reviewer#1"]` refuses a `class-light` model and
    an unclassed model at seat 1 of each, allows a `class-complex` model there,
    and allows the `class-light` model at seat 2; `policy check --ordinal 2`
    agrees. `implementer#1` (a singleton), `code_reviewer#0` and
    `code_reviewer#x` are refused at load;
  - an uncatalogued runner model is refused by a rule on any group;
  - `critical_globs` and `tier_groups` return the declared values. `tier`
    outside 0–3, `critical` not boolean, `paths` on an `all_except` group, and
    each refused glob shape are each refused;
  - CLI: `policy check` (0/4, with and without `--path`), `policy denied --json`,
    `policy diff` from a file and from stdin (0/4), and exit 1 on a bad catalog.
- **Prove the alarm:** in a scratch copy, make `paths=ALL` permissive and show
  the "no paths refuses" test fails. Then replace the catalog lookup with
  `Runner.provenance` and show the uncatalogued-model test fails. Restore both,
  and record the counts in `docs/model-policy.md`.
- D8's four documents updated as stated.

## 5. Handoff

Record why "no paths" is strict, why a minimum class is a deny and not a new key, why non-implementer positions are strict at
set and resolve, and why an uncatalogued model is in every group. Name the
follow-ups: plan 0199 (spawn passes paths; read view), 0200 (tiers), 0201
(critical merge), lynceus's v1 demo policy, and that no reviewer or tester spawn
site passes paths yet.

## 6. Resources

- ADR-0031 (on `adr-0031-path-scoped-model-policy`, eunomia#1304), ADR-0026 §2,
  plan 0155, `docs/model-policy.md`.
- `bin/fleet-models` `load_policy`, `matching_rule`, `check_policy`,
  `validate_runner`, `cmd_policy_*`. `bin/fleet-style` `match`.
  `bin/orchestrator` `PROVENANCE_CLASSES` (eight classes, including `cn-hosted`
  and `routed-hosted`).
- Cross-repository: operator/modeltiers `bin/vendor-catalog` and `catalog.json`, used
  once to vendor and evidenced by the pin file plus a call-site comment on the
  loader. No `contracts/` file (not a contract repository).
- Lease ordering: every `depends_on` entry past the first three is an open plan
  sharing a file in this lease. `bin/fleet-models`: 0182, 0183, 0185, 0186 and
  0193, the last branch-only and held by `path:bin/fleet-modeltiers`.
  `docs/per-repo-models.md`: 0182, 0192. `docs/declared-behaviour.md`: 0179,
  0180, 0181, 0183, 0185, 0186, 0187, 0189, 0191, 0194, plus the branch-only
  0174, 0176, 0196 and 0197, held by a file each creates. 0177 and 0195 also
  lease `docs/declared-behaviour.md`, but they create no file of their own, so
  no lint-valid edge exists until they are on `main`. fleet-watch's overlap hold
  (plan 0171) serializes them in flight.
