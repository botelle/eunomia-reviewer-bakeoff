---
id: 0177-a-plan-that-changes-a-surface-updates-its-spec
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-plan", "bin/fleet-deps", "tests/test_fleet_plan.py", "tests/test_fleet_deps.py", "docs/feature-plans.md", "docs/declared-behaviour.md", "plans/0177-a-plan-that-changes-a-surface-updates-its-spec.md"]
depends_on: []
---

# A plan that changes an API or a screen must lease and update the spec that drives its tests, and every fleet repo's plan PRs are linted

## 1. Goal
`fleet-plan lint` refuses a plan whose lease reaches a repo's declared API or
screen files unless the lease also covers the matching spec. A new
`eunomia/plan-lint` status runs that lint on every plan PR in every fleet repo,
not only in eunomia.

## 2. Deliverables

**Why this exists.** The owner ruled on 2026-10-31 that a change adding or
altering an API or a screen must update the spec that drives testing:
- **Routes** update the declared-behaviour document the black-box lane
  reads (ADR-0006).
- **Screens** update the feature's flow spec.
- **The check runs at plan time and at PR time.**

The PR-time half is speakhush plan 0073, a `spec_watch` rule in its provenance
gate. This plan is the plan-time half. Two facts make it necessary:

- **Spec text gets deferred and then dropped.** speakhush plans 0066–0068
  leased neither spec and put their declared-behaviour text in the handoff
  "for a docs PR". No docs PR followed. Five lead routes and their screens
  shipped missing from both specs. A plan is the cheapest place to catch it,
  before anything is built.
- **Nothing lints a non-eunomia plan PR.** `fleet-plan lint` runs in
  eunomia's own CI (`.forgejo/workflows/plans.yml`). speakhush's CI has no
  plan lint at all, so a speakhush plan is linted only if the filing session
  happens to run it by hand. Neither fleet-watch nor fleet-deps runs it.

**Deliverables:**

- **`fleet-plan lint` reads the target repo's `spec_watch`.** Next to the plan
  file, at `<repo root>/governance.yaml` (the plan's grandparent directory, the
  same directory-scoped, git-free way `_repo_plan_index` finds its siblings),
  read the optional `spec_watch:` list. Its shape is fixed by speakhush plan
  0073 §2:
  - `name`
  - `kind`: `api` or `screen`
  - `code`: a list of globs
  - `exclude`: a list of globs, optional
  - `diff_pattern`: optional, and ignored by the lint, which has no diff
  - `specs`: a list of globs

  A repo with no `governance.yaml`, or no `spec_watch` in it, gets no new
  problems.
- **The check.** For each rule, the plan's lease reaches its code when any
  one of these holds:
  - **a literal path:** a lease entry that is a literal path matches a `code`
    glob, and no `exclude` glob;
  - **an existing file:** a lease glob matches a file currently in the repo
    checkout that matches a `code` glob, and no `exclude` glob;
  - **a new file:** a lease glob's fixed prefix (the part before its first
    wildcard) lies inside a `code` glob's fixed prefix, or the other way
    round. This catches leases that create new files, like
    `ios/SpeakHush/Leads/**`.

  If a rule is reached, the lint reports a problem unless both of these hold:
  - some lease entry matches, or lies under, one of the rule's `specs` globs;
  - §4 (Definition of done) mentions a path matching one of those `specs`
    globs.

  The message names the rule, the lease entries that reached it, and the
  `specs` globs to add.
- **The escape hatch.** A front-matter key `spec_exempt: "<reason>"` (a
  non-empty string) turns the problem off for that plan, for a refactor that
  changes no route or screen. Lint reports an empty or non-string value as a
  problem. The reviewer judges whether the reason holds.
- **A new `eunomia/plan-lint` status from `fleet-deps`.** Beside
  `eunomia/deps` and `eunomia/meeting`, it uses the same identity (mergebot), the
  same `GET /user` check, and the same post-only-on-change rule. It covers every
  open PR targeting `main`, in every repo `conf_repos()` lists, that adds or
  modifies a file under `plans/`:
  - **Setup:** write that repo's `plans/` directory and `governance.yaml` at
    the PR head into a temporary directory, then run the same `lint()`
    function, loaded read-only. There is one definition of valid, not a second
    one.
  - **`success`:** zero problems.
  - **`failure`:** one or more problems. The description carries the first
    problem, truncated to fit; a status description has a length limit.
  - **`pending`:** the files couldn't be read. It pages once per episode, the
    way `eunomia/deps` does.
  - **No plan file changed:** no status at all.
- **Docs.**
  - `docs/feature-plans.md` gains a short rule under §3 or §4 of the format:
    a plan that adds or changes a route or a screen leases and updates the spec
    named by its repo's `spec_watch`, and never defers it to a handoff note.
  - `docs/declared-behaviour.md` gains entries for the `eunomia/plan-lint`
    context: its three states and its no-status case.

## 3. Boundaries

- **Do not hard-code any repo's paths in eunomia**, because each repo knows
  which of its files are an API or a screen, and eunomia does not. eunomia
  reads the repo's own `spec_watch` and applies it. If a repo has no
  `spec_watch`, the check is off there, and turning it on is that repo's
  change.
- **Do not change the `spec_watch` shape from speakhush plan 0073 §2**,
  because the PR gate there reads the same keys. A renamed key on one side
  silently disables the check on the other. A shape change goes through both
  repos.
- **Do not let `eunomia/plan-lint` block a merge by itself**, because whether
  a status is required is each repo's branch-protection setting, and that
  belongs to the owner. This plan posts the status. Making it required is an
  owner step recorded in the handoff.
- **Do not run anything from the PR's checkout but `lint()` on its files**,
  because the PR is untrusted input. The temporary directory holds only
  `plans/*.md` and `governance.yaml`, read through the API, and nothing is
  executed from it. Load `governance.yaml` with a safe YAML loader only.
- **Do not lint every plan in the directory into the status**, because a
  pre-existing bad plan on `main` would fail every unrelated plan PR. Report
  only the problems in the plan files the PR adds or modifies. The others are
  still read, for the index.

## 4. Definition of done

- `pytest tests/test_fleet_plan.py tests/test_fleet_deps.py` passes, with new
  tests.
- **Lint, against a fixture repo whose `governance.yaml` has speakhush 0073's
  two rules:**
  - a plan leasing `api/speakhush/leads.py` without
    `docs/declared-behaviour.md` → one problem naming `api-routes`;
  - the same plan with the spec leased but not mentioned in §4 → still a
    problem;
  - with both → no problem;
  - a plan leasing `ios/SpeakHush/Leads/**` (no existing file) without a flow
    spec → a problem, through the fixed-prefix rule;
  - `spec_exempt: "refactor, no route or screen change"` → no problem, and
    `spec_exempt: ""` → a problem;
  - no `governance.yaml`, or no `spec_watch` → no new problems;
  - **the replay:** speakhush's `plans/0066-investigate-a-lead.md`,
    `0067-draft-a-lead-reply.md` and `0068-save-or-decline-a-lead.md`, copied
    as fixtures, each fail.
- **`fleet-deps`, with the forge faked:**
  - a PR that changes a plan with a problem → `failure` on `eunomia/plan-lint`;
  - a fixed head → `success`;
  - a PR with no plan change → no status;
  - an unreadable `governance.yaml` → `pending`;
  - a repeat run with no change → nothing posted;
  - a bad plan already on main does not fail an unrelated plan PR.
- `python3 bin/fleet-plan lint plans/*.md` on eunomia itself still reports 0
  problems. eunomia has no `spec_watch` yet, so its plans are unaffected.

## 5. Handoff

Record:
- **The owner step:** add `eunomia/plan-lint` to the required status checks on
  `main` for speakhush first, then the other fleet repos, with the exact API
  call or console path.
- whether any currently `ready` plan, in any fleet repo, would now fail. List
  them; do not edit them.

## 6. Resources

- Branch `feat/0177-a-plan-that-changes-a-surface-updates-its-spec`; the lease
  is as above. No `ready` plan on main leases these files.
- **The cross-repo contract** is the `spec_watch` YAML shape only, defined in
  speakhush plan 0073 §2 (operator/speakhush#454). No speakhush code is called.
  Put a comment at the parser naming that plan and PR as the shape's other
  reader.
