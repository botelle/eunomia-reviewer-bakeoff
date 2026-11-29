---
id: 0247-a-seat-offers-what-its-type-can-start-and-the-policy-allows
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-models"
  - "bin/fleet-watch"
  - "tests/test_seat_choices.py"
  - "tests/test_policy_preview.py"
  - "docs/per-repo-models.md"
  - "docs/declared-behaviour/fleet-models.md"
  - "docs/declared-behaviour/fleet-watch.md"
  - "plans/0247-a-seat-offers-what-its-type-can-start-and-the-policy-allows.md"
depends_on: []
---

# A seat offers only the runners its type can start and the policy allows, and a policy change lists the seats it would change before it merges

## 1. Goal

`fleet-models choices` prints, for one seat, every runner and whether the seat
offers it. A runner is not offered when its tool cannot be started for the
seat's type, or when a policy rule denies it there. A pull request that
changes `config/model-policy.json` gets one comment listing every seat the
change would alter. After the change merges, each seat whose runner it denies
moves to the replacement that comment named.

## 2. Deliverables

### Why (owner, 2026-11-17 and 2026-11-18)

This replaces plan 0235 (eunomia#1542), which went four review rounds on seat
floors and a set-time adapter check. The owner settled a simpler model:

- A seat has a **type**, which is what its program lets the model do: write
  the repository, read it, or read only its documents. "We found that the
  reviewer granted repo access performed much better than one without, so we
  have 3 seat types."
- Whether a tool can be started for a type is a fact about the tool, so it is
  checked once per tool and not once per model per position.
- A **policy deny** is about what a model may see. "glm53 can't really have
  real repo access to forgejo private."
- Tiers are a **convention, not a rule**: "pr1 being complex should be a
  convention not a hard rule."
- A policy change must show its effect first: "adding this rule will make the
  following seat changes to these repos (and list them all) - confirm."
  The policy stays a file, and the owner's merge is the confirm.
- A seat the change empties goes to its default list. "If default empty then
  force you to pick a list or withdraw rule."

ADR-0033's note of 2026-11-18 records the first two points. This plan is
where "the seat's type" is defined.

### D1. Seat types

`bin/fleet-models` gains `SEAT_TYPE`, one entry per position:

| Type | Positions |
|---|---|
| `write` | `implementer` |
| `read` | `plan_reviewer`, `code_reviewer`, `style_reviewer`, `lane_reviewer`, `mediator`, `followup_triage` |
| `docs` | `tester` |
| none | `impl_supervisor`, `test_supervisor` (nothing starts them today) |

and `SEAT_DEFAULT_TIER`: `complex` for `plan_reviewer#1` and
`code_reviewer#1`, `focused` for `implementer`, `general` for every other
seat. Nothing refuses on the default tier. It is used only by D2's `default`
list and D3's replacement.

### D2. `fleet-models choices <repo> <position> [--ordinal N] [--json]`

Read-only. It exits `0` for any known position and writes nothing.

It prints the seat's type, its default tier, the stored runner, and one row
per runner in `RUNNERS`: `runner`, `model`, `harness`, `tier`, `offered`, and
when not offered a `reason` with a `kind`:

- `type`: the tool cannot be started for this seat. The check is one
  function, `startable(runner, position)`, and it asks the program that
  starts the seat:
  - reviewer positions and `implementer`: `validate_runner(name, position)`
    with no repository, as today;
  - `tester`: the runner is in `bin/fleet-lane`'s adapter table;
  - `mediator` and `followup_triage`: the runner is in `bin/fleet-triage`'s
    `ADAPTERS`.
  The tables are read from those programs, loaded fresh as `_load_orchestrator`
  does. No copy of them is kept here. The reason text is the program's own.
- `policy`: `check_policy` refuses it at this repository, position and
  ordinal. The reason text is the rule's.

`type` is reported before `policy` when both apply. The output also carries
`default`: the offered runners of the default tier, in `tiers` order.

`--policy PATH` judges against that file in place of the shipped one. It is
the only place a second policy file is read, and it never launches anything.

### D3. `fleet-models policy preview --candidate PATH [--json]`

For `default` and every repository in `config/repos.conf`, and every seat
`resolve` would hand out there (an inherited `default` seat is judged against
that repository; a disabled row is not judged), it compares D2's offered set
under the shipped policy with the offered set under the candidate. One row
per seat whose offered set changes:

| `outcome` | Meaning |
|---|---|
| `narrowed` | the stored runner is still offered; the row lists the runners dropped |
| `moves` | the stored runner is dropped; `to` is the first runner in the candidate's `default` list |
| `blocked` | the stored runner is dropped and the candidate's `default` list is empty |

Rows whose offered set grows are listed as `widened`. Exit `0` with no
`blocked` row, `4` with one or more, `1` when either file does not load.

### D4. A policy pull request gets the preview as a comment

Once per cycle, `fleet-watch` looks at this repository's open pull requests
that change `config/model-policy.json`. For each, it runs D3 with the file
at the pull request's head as the candidate and posts one comment through
the orchestrator's `post_comment`:

- title line `Seat changes if this merges`, then the `moves` and `blocked`
  rows by repository, then a count of `narrowed` and `widened` rows;
- with a `blocked` row, a first line: `Do not merge: N seats would have no
  model. Set each to an allowed runner, or withdraw the rule.`;
- with no rows, `No seat changes.`

It posts again only when the head or the preview's content changes, keyed by
a digest kept under `<fleet dir>/policy-preview/`. Setting a blocked seat to
an allowed runner changes the content, so the next cycle posts the new
result. A candidate that does not load gets a comment naming the defect.

### D5. After the merge, denied seats move

At the start of a cycle, when the shipped policy's SHA-256 differs from the
one last applied (kept in the same directory), `fleet-watch` calls
`fleet-models policy reseat`:

- for each seat `resolve` would hand out whose stored runner the shipped
  policy now denies: write the first runner of D2's `default` list with
  `set_runner`, actor `fleet-watch`, source `policy`, so the change is a
  `repo-model-changed` event like any other;
- an inherited `default` seat that is denied on one repository gets its own
  row on that repository. The `default` row is not changed for it;
- a seat with an empty `default` list is left as it is and paged once:
  `Seat has no model the policy allows`, with repository and seat. `resolve`
  refuses that seat, as it does today;
- the digest is recorded only after every seat was handled, so a failed run
  is tried again next cycle. A run with nothing to move records the digest
  and does nothing else.

`reseat --dry-run` prints what it would write.

### D6. Docs

- `docs/per-repo-models.md`: seat types, the default tiers as a convention,
  the two reasons a runner is not offered, and how a policy change is
  previewed, confirmed by merge and applied.
- `docs/declared-behaviour/fleet-models.md`: `choices`, `policy preview`,
  `policy reseat`, their exit codes and JSON shapes.
- `docs/declared-behaviour/fleet-watch.md`: the comment, the reseat step and
  the state directory.

## 3. Boundaries

- **Do not change what `set`, `resolve` or `validate_runner` accept or
  refuse**, because plan 0235's set-time refusal broke tests in
  `test_repo_models`, `test_config_durability`, `test_fleet_arena` and
  `test_fleet_triage` (review of eunomia#1542 at `711df38b`), and its
  resolve-time refusal stopped every lane on a repository. The offered list
  is what a picker shows. A row written another way is still judged where it
  is judged today.
- **No floor, minimum tier or tier refusal anywhere**, because the owner
  made the tiers a convention on 2026-11-18. `SEAT_DEFAULT_TIER` chooses a
  replacement and a suggested list. It never makes a runner not offered.
- **`startable` reads each program's own table and keeps no table of its
  own**, because a second table drifts from the program that actually spawns
  (ADR-0026 §4: a missing spawn path is not a restriction, so it is not
  policy either).
- **Do not make `read` seats share one spawn path here.** Reviewers are
  started by operator/talos and the mediator by `bin/fleet-triage`, whose one
  adapter is `sub-opus` because that step sends source. One tool check per
  type is where the owner wants this to go, and it is its own plan. Until
  then `choices` is correct per position because it asks each program.
- **Do not add a deny rule or change `config/model-policy.json`**, because
  `tests/lane/test_0155_model_policy.py` pins the shipped deny list as empty
  and a source pull request may not edit `tests/lane/**`. The first real
  rule needs that test changed by the test lane first. Say so in the handoff.
- **The zone rule (ADR-0006 §7) and the provenance rule (ADR-0011 §3) are
  not judged here and still apply at spawn to whichever runner holds the
  seat.** A runner `choices` offers can still be refused for a private plan.
- **`reseat` never widens**: it moves only a seat whose stored runner the
  shipped policy denies, and only to a runner `choices` offers. It never
  touches a seat because of its tier, and never a bakeoff's rows.
- **`reseat` is the one place the fleet changes a seat without the owner**,
  and it is allowed because the owner merged the rule after seeing that
  exact move in D4's comment (ADR-0033 "What is still not permitted" forbids
  changing a seat to get past a limit, which this is not). If the move
  `reseat` would make differs from the last comment posted for that policy
  digest, it makes no move for that seat and pages instead.
- **The comment does not block the merge.** Only branch protection can, and
  a required status for it is a forge change outside this lease. A merged
  policy with a `blocked` seat leaves that seat refused and paged, which is
  the state the comment warned of.
- **`--policy` and `--candidate` are read-only views**, because ADR-0026 §2
  says no flag may make the fleet run with a policy nobody reviewed. Neither
  flag is accepted by `set`, `get`, `reviewers` or `reseat`.
- **Do not print a seat's account, quota or reset time**, because that is
  plan 0236's and plan 0237's output and `choices` is read by a phone app.
- **Do not edit anything under `tests/lane/**`.**

## 4. Definition of done

- `tests/test_seat_choices.py` (new), with a temporary fleet database and a
  fixture policy and catalog:
  - Every position in `POSITIONS` has a `SEAT_TYPE` entry, and the three
    types hold exactly the positions in D1's table.
  - `choices` at `tester` offers exactly the runners in `bin/fleet-lane`'s
    adapter table, and at `mediator` exactly `bin/fleet-triage`'s. Adding a
    stub adapter to the loaded table adds that runner to the offered rows.
  - At a reviewer position, a runner `validate_runner` refuses has
    `kind: type` with that refusal's text.
  - Under a `--policy` file that denies one model group on one repository,
    that group's runners have `kind: policy` there and are offered on another
    repository. A runner both unstartable and denied reports `type`.
  - `default` holds only offered runners of the seat's default tier, and a
    seat set to a runner outside its default tier is offered and unremarked.
  - `choices` writes no row and no event, and exits `0`.
  - `set` and `resolve` behave as before for a runner `choices` does not
    offer (one case each, asserting today's result).
- `tests/test_policy_preview.py` (new):
  - `preview`: a candidate equal to the shipped file gives no rows and exit
    `0`. A candidate denying a seat's stored runner gives `moves` with the
    expected `to`. Denying every member of the default tier too gives
    `blocked` and exit `4`. A seat that only loses other runners is
    `narrowed`. An inherited `default` seat is reported under the repository
    the rule names and not under one it does not. A disabled row is absent.
  - The comment, with `post_comment` replaced by a recorder: posted once per
    head, not again on the next cycle, again after a blocked seat is set to
    an allowed runner, and it opens with the `Do not merge` line only when a
    row is `blocked`. A pull request that does not touch the policy file
    gets no comment.
  - `reseat`: moves a denied seat to the previewed runner and records one
    `repo-model-changed` event with source `policy`. A second run writes
    nothing. An inherited seat gets a row on its repository and `default` is
    unchanged. A blocked seat is unchanged and paged once. A move that
    differs from the recorded comment is not made and is paged. A failure
    midway leaves the digest unrecorded.
- The full suite CI runs passes, `tests/lane/**` included, unchanged.
- `python3 bin/fleet-plan lint plans/0247-a-seat-offers-what-its-type-can-start-and-the-policy-allows.md`
  reports 0 problems.

## 5. Handoff

In the PR body:

- the output of `fleet-models choices operator/intakeapp plan_reviewer --json`
  and `fleet-models choices operator/eunomia tester --json` on opshost, reduced
  to runner, offered and reason kind;
- the output of `policy preview` on opshost for a candidate that denies the
  GLM runners on every private repository (write the candidate in the PR
  body; do not commit it);
- every seat in `repo_model` today that `choices` does not offer, by
  repository, seat and reason kind. These are the rows the owner should
  re-pick;
- a statement that no rule can ship until the test lane changes
  `tests/lane/test_0155_model_policy.py`.

Two follow-ups this plan leaves, to name in the PR body and not to build:
operator/lynceus reading `choices` for its model picker, and plan 0237
(eunomia#1544), whose D1 still refers to plan 0235's seat minimum.

## 6. Resources

- `bin/fleet-models`: `POSITIONS`, `validate_runner`, `check_policy`,
  `load_policy`, `tiers`, `resolve`, `active_ordinals`, `set_runner`,
  `_conf_repos`, `cmd_policy_check`
- `bin/fleet-lane`: the tester adapter table and `check_tester`
- `bin/fleet-triage`: `ADAPTERS`
- `bin/orchestrator`: `post_comment`, `RUNNERS`
- `bin/fleet-watch`: the cycle, and how it reads open pull requests
- ADR-0033 (the notes of 2026-11-17 and 2026-11-18), ADR-0026 §2 and §4,
  ADR-0031 §8
- eunomia#1542 and its reviews, for what not to rebuild
- operator/lynceus `api/lynceus/models.py`: how the picker reads
  `fleet-models` today
