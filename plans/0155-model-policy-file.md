---
id: 0155-model-policy-file
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "config/model-policy.json"
  - "bin/fleet-models"
  - "bin/orchestrator"
  - "tests/test_model_policy.py"
  - "docs/model-policy.md"
  - "docs/per-repo-models.md"
  - "plans/0155-model-policy-file.md"
depends_on: []
---

# A reviewed policy file denies a group of models at positions for a group of repositories

## 1. Goal

`config/model-policy.json` exists, and `bin/fleet-models` refuses a runner at
a position for a repository whenever a deny rule in it matches: when the row is
set, when it is resolved, and when the orchestrator spawns an implementer. The
file ships with **no deny rules**, so nothing that runs today changes. This is
ADR-0026 §2 (as amended 2026-10-24) and ROADMAP row 22, built now because the
next plan's hosted runners must be confined to bakeoff repositories by it.

## 2. Deliverables

### Why, verified 2026-10-25

- ADR-0026 §2: "`bin/fleet-models` reads the policy from the merged default
  branch and enforces it when a model is set and when a runner is spawned …
  None exists today, and building it is ROADMAP row 22." Row 22 says "No plan
  yet: the runners (ADR-0026 §4) come first." The first runners that need a
  restriction are the owner's hosted DeepSeek, Kimi and Muse Spark runners
  (2026-10-25), which the owner wants used only on bakeoff repositories.
- `validate_runner(name, position)` (`bin/fleet-models:239`) takes no
  repository, so no rule today can depend on one.
- `resolved_implementer_env()` (`bin/orchestrator:1065`) returns early when
  `EUNOMIA_IMPL_RUNNER` is already set, so an operator override never reaches
  `fleet-models` at all. A policy checked only there would be skipped by
  exactly the one-liner the bakeoff recipe uses.

### D1. The file

`config/model-policy.json`, JSON so the standard library reads it:

```json
{
  "v": 1,
  "model_groups": {},
  "repo_groups": {},
  "deny": []
}
```

- A **model group** names runners by any of `runners` (names in `RUNNERS`),
  `families` (`Runner.family`) or `provenance` (`Runner.provenance`); a runner
  is in the group if it matches any.
- A **repo group** is either `{"repos": ["operator/x", …]}` or
  `{"all_except": ["<repo group>", …]}`. `all_except` exists so that "every
  repository except the bakeoff ones" includes a repository created tomorrow.
  A list of today's repositories would leave a new one allowed, which fails open
  for exactly the rule that needs to fail closed.
- A **deny rule** is `{"models": "<group>", "repos": "<group>", "positions":
  [<position> | "*"], "why": "<text>"}`. `why` is required and is printed in
  every refusal.
- There are no allow rules (ADR-0026 §2, amended): anything no deny matches is
  allowed, including a runner added after the policy was written.

### D2. Loading it, and refusing a malformed one

`fleet-models` loads the file from its own checkout (`BIN.parent / "config"`),
which on the fleet is the eunomia pin that `fleet-pin-advance` keeps at
`main`, so the policy in force is the merged one. A missing file, invalid
JSON, an unknown key, an unknown `v`, a group referenced but not defined, a
runner, family, class or position named but not known, or an `all_except` cycle
is a refusal of **every** set and resolve, naming the defect. A policy that
cannot be read cannot be known to allow anything.

### D3. Enforcing it in three places

- `validate_runner(name, position, repo=None)`: with a repository, refuse when
  a deny rule matches `(runner, position, repo)`, naming the rule's groups and
  `why`. Called with the repository from `set_runner()` and from `resolve()`.
- **The `default` row.** At set time, `default` is checked as a member of every
  `all_except` group and of no `repos` group, so a runner denied anywhere
  "except the bakeoff repositories" cannot become the owner default. At resolve
  time the real repository is checked, so a `default` row denied for a given
  repository refuses there.
- **At spawn.** `route_implementer()` in `bin/orchestrator` calls
  `fleet-models`' policy check on the final runner and the plan's repository
  after the override is applied, so `EUNOMIA_IMPL_RUNNER` is subject to the
  policy exactly as it is to the zone rule.

### D4. `fleet-models policy`

A read-only subcommand: `fleet-models policy check <repo> <position>
<runner>` prints `allowed` or the matching rule and exits 0 or 4, and
`fleet-models policy show --json` prints the parsed file. lynceus and
dispatch-review can show a rule without parsing the file themselves.

## 3. Boundaries

- **Ship with no deny rules.** This plan builds the mechanism. The first rule
  lands in the same pull request as the runners it confines (the hosted-runner
  plan), so there is no window in which those runners exist unconfined, and no
  window in which a rule denies something nobody meant to deny.
- **The open-weights box stays where it is.** ADR-0026 §6 moves the box into
  this file "for a group of repositories", and "no repository sets it today".
  Moving it now would turn `check_open_weights_box()` from always-on into
  never-on until someone writes a box rule. That removes a standing control in
  order to make it configurable. That is a decision for its own plan, not a
  side effect of this one.
- **No app edits the policy.** It changes only by a reviewed pull request
  (ADR-0026 §2). `fleet-models policy` has no write verb, and nothing in the
  orchestrator or lynceus writes the file.
- **Read only the pin's copy.** No environment variable or flag points
  `fleet-models` at another policy file. An override path is a way to run with
  a policy nobody reviewed.
- **No allow rules, no precedence**, because a second rule kind would bring back the
  question the 2026-10-24 amendment removed.
- **No change to what lynceus offers.** Today it offers every runner, and a
  set that the policy refuses fails with the rule's text. Offering only what
  the policy allows is lynceus's change (row 22's last clause), and it can read
  `fleet-models policy` when it is made.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_model_policy.py`, against policies written into a tmp
  checkout:
  - the shipped `config/model-policy.json` parses and has no deny rules;
  - each D2 defect refuses every set and every resolve, with the defect named;
  - a rule denying group `G` at `["*"]` for `{"repos": ["operator/a"]}`
    refuses `set` and `resolve` for `operator/a` at every position, and allows
    `operator/b`;
  - with `all_except`, a repository not named anywhere is denied, and the
    excepted ones are allowed;
  - `default` is refused at set time when an `all_except` rule matches, and a
    `default` row that got into the table anyway refuses at resolve for a
    denied repository and resolves for an allowed one;
  - `EUNOMIA_IMPL_RUNNER` naming a denied runner `Stop`s in `route_implementer`;
  - a group by `families` and one by `provenance` each match;
  - `fleet-models policy check` exits 0 and 4 on the two cases.
- **Prove the alarm:** remove the D3 check from `set_runner()` in a scratch
  copy and show the deny test fails, then restore it. Recorded in
  `docs/model-policy.md`.
- `docs/model-policy.md` describes the file, the three enforcement points and
  the `default` rule; `docs/per-repo-models.md` links it.

## 5. Handoff

Record why `all_except` exists, why the box did not move, and why the spawn
check sits after the override. Name the follow-ups: the hosted-runner plan's
first deny rule; lynceus offering only what the policy allows; the box moving
into the file.

## 6. Resources

- ADR-0026 §2 and §6; ROADMAP row 22.
- `bin/fleet-models` `validate_runner`, `set_runner`, `resolve`;
  `bin/orchestrator` `resolved_implementer_env`, `route_implementer`.
- No cross-repository call.
