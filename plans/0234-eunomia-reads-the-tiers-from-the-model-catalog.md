---
id: 0234-eunomia-reads-the-tiers-from-the-modeltiers
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "config/model-catalog.json"
  - "config/model-catalog.pin.json"
  - "bin/fleet-models"
  - "tests/test_fleet_models_tiers.py"
  - "docs/per-repo-models.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-models.md"
  - "plans/0234-eunomia-reads-the-tiers-from-the-model-catalog.md"
depends_on: []
---

# eunomia vendors the model catalog and answers which tier each runner is in

## 1. Goal

eunomia carries a hash-pinned copy of operator/modeltiers's `catalog.json`,
and `fleet-models tiers --json` says, from that copy alone, which runners are
in each of the owner's four tiers (Complex, General, Focused, Light), in the
catalog's order, and which runners are in no tier.

## 2. Deliverables

### Why (owner, 2026-11-13 and 2026-11-15)

This is the first of four plans that re-land plan 0193 (auto-model-tiers).
Its implementation, eunomia#1480, never got CI green, and every re-dispatch
died within seconds of resuming it. The owner closed it on 2026-11-15.
0193 also predates the tier design the owner settled on 2026-11-13:

- tiers are global, one per model, held in operator/modeltiers;
- each seat has a minimum tier and an exclusion list (plan 0235);
- the catalog decides what a model is.

A model with no tier can be chosen only by naming it explicitly, never
through Auto (owner, 2026-11-15).

operator/modeltiers is built: plans 0001, 0003 and 0004 are `done`.
`catalog.json` names 32 models, and its groups `class-complex`,
`class-general`, `class-focused` and `class-light` hold the owner's tiers
(modeltiers#10 moved Sonnet 5.5 to Focused and GLM 5.3 to Complex).
eunomia does not carry the catalog yet: `config/model-policy.json` is empty,
and nothing in `bin/` reads `catalog.json`.

### D1. Vendor the catalog

Run operator/modeltiers's `bin/vendor-catalog <this checkout>` at
modeltiers `main`. It writes `config/model-catalog.json` (the bytes of
`catalog.json`) and `config/model-catalog.pin.json` (its hash and source
commit). Commit both as they come out. Do not hand-edit either, because the
pin is what proves the copy is the reviewed catalog. Cite the modeltiers
commit in the PR body.

### D2. `fleet-models tiers [--json]`

A new read-only subcommand. It reads `config/model-catalog.json` from this
checkout (the pinned bin's sibling `config/`), and checks its hash against
the pin file before using it. A mismatch exits `2`, and so does an unreadable
or malformed file.

- **Tier membership** is the model ids listed in the four `class-*` groups,
  in the order each group lists them. That order is the catalog's, and plan
  0237 uses it to break ties.
- **Each member is mapped to every runner in `RUNNERS`** (`bin/orchestrator`)
  whose declared `model` equals that id. A member with no runner is listed
  with `"runners": []`, and the output says so. This plan does not add
  runners, because plan 0202 did.
- **A runner whose model is in no `class-*` group is "unclassified."** List
  those too, so the owner can see what Auto will never pick.
- **A model in two `class-*` groups is a catalog error.** Exit `2` and name
  it, because a model's tier must be unambiguous.

`--json`: `{"catalog": {"commit", "sha256"}, "tiers": {"complex": [{"model",
"runners": [...]}, ...], "general": [...], "focused": [...], "light": [...]},
"unclassified": [{"runner", "model"}]}`. Without `--json`, one line per
member. Exit `0` on success.

Also export a function, `tier_of_runner(runner) -> str | None`, for plans
0235 and 0237 to call. It is the same reading, with no second parser.

### D3. Docs

- `docs/per-repo-models.md`: the vendored catalog, how to refresh it
  (`vendor-catalog`, then a reviewed PR), and the `tiers` subcommand.
- The declared-behaviour entry for `bin/fleet-models`. **Edit whichever layout
  is on `main`.** If plan 0221 has split the document, edit
  `docs/declared-behaviour/fleet-models.md`. Never create the layout that is
  not on `main`.

### D4. Old plan 0193

This plan's filing PR sets `plans/0193-auto-model-tiers.md` to `abandoned`,
with a line naming plans 0234 to 0237. A closed `Plan: 0193` PR (#1480)
already stops it re-dispatching, and `abandoned` says so honestly.

## 3. Boundaries

- **Never read `catalog.json` from the network or another checkout at run
  time**, because the catalog's README makes consumers vendor it pinned by
  hash, so that a change reaches the fleet only through a reviewed PR here.
- **Do not hand-edit the vendored files**, because the hash in the pin file is
  the evidence that the copy is the reviewed one.
- **Do not change any seat, runner or routing here**, because this plan only
  makes the tiers readable. Plans 0235 to 0237 act on them, each with its own
  review.
- **Do not put tiers in `fleet-config` or a second file**, because the owner
  ruled that tiers live in the catalog (2026-11-13), and deskapp proposes
  changes to them as modeltiers PRs (ADR-0031).
- **Cross-repo evidence (ADR-0022):** a call-site comment where the pin is
  checked, naming operator/modeltiers, `bin/vendor-catalog` and the commit
  it was vendored from.

## 4. Definition of done

- `tests/test_fleet_models_tiers.py` (new):
  - With the vendored file, every one of the four tiers is non-empty and in
    the catalog's order. `sub-opus-5-5` is General, `sub-sonnet` is Focused
    (claude-sonnet-5-5), and `hosted-glm-5.3` is Complex, last.
  - `sub-sonnet-5` (claude-sonnet-5) is unclassified.
  - A copy whose bytes differ from the pin exits `2`. So does a model listed
    in two `class-*` groups.
  - A catalog member with no runner is listed with an empty `runners`.
  - `tier_of_runner` agrees with `tiers --json` for every runner.
- `python3 -m pytest tests/test_fleet_models_tiers.py tests/test_catalog_runners.py -q`
  passes, and so does the full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0234-eunomia-reads-the-tiers-from-the-model-catalog.md`
  reports 0 problems.

## 5. Handoff

In the PR body: the modeltiers commit vendored, the four tiers as
`fleet-models tiers` prints them, and the unclassified runners.

## 6. Resources

- operator/modeltiers: `catalog.json`, `bin/vendor-catalog`,
  `bin/check-catalog`, README ("Groups and the membership rule")
- `bin/fleet-models`, and `RUNNERS` in `bin/orchestrator` (plan 0202)
- `plans/0193-auto-model-tiers.md`: the plan this re-lands, and its reviews
  (eunomia#1287)
