---
id: 0165-intakebot-filing-is-a-repo-setting
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: one more repo-scoped fleet-config key, beside review_bar and autonomy; its change rides the existing fleet-setting-changed event."
paths:
  - "bin/fleet-config"
  - "tests/test_fleet_config.py"
  - "plans/0165-intakebot-filing-is-a-repo-setting.md"
depends_on: []
---

# Whether intakebot may file plans in a repo is a repo setting

## 1. Goal

`fleet-config` holds a repo-scoped key, `intakebot_filing`, set to `enabled` or
`disabled` (built-in `disabled`). It is the record lynceus switches, the
hosttools reconciler grants access from, and intakebot reads before filing a plan
PR. So "may intakebot write here" has one owner-set source.

## 2. Deliverables

The owner decided on 2026-10-26 that intakebot's write access to product repos is
granted per repo, by a switch in lynceus's repos view, like auto merge
(`autonomy`, plan 0105). The readers are operator/intakebot plan 0020, operator/hosttools
plan 0012 and operator/lynceus plan 0040.

- **D1. `REPO_SETTINGS["intakebot_filing"]`** in `bin/fleet-config`, with a
  validator accepting exactly `enabled` and `disabled`, `builtin: "disabled"`,
  and `default_values: ("disabled",)`. The `default` layer can never turn it
  on for every repo, which is the same guard `autonomy` has.
- **D2. Tests.** `tests/test_fleet_config.py` covers `set`, `get --json` and
  `unset`. A repo with no row resolves to `disabled` with source `builtin`.
  `set intakebot_filing enabled --repo default` is refused, and `set intakebot_filing
  on` is refused. A change emits `fleet-setting-changed` with
  `REPO_EVENT_DETAIL_KEYS`.

## 3. Boundaries

- **Disabled is the built-in, and the default layer may only hold disabled,**
  because one command must not hand a write-capable account to every repo in
  the fleet. A repo becomes intakebot-writable only by its own row, set by the
  owner.
- **Two values, and no third,** because each reader would have to guess what a
  third meant. This is the reason `autonomy`'s validator gives.
- **Record intent only.** This key grants nothing by itself, because adding a
  collaborator is a forge admin write, and that belongs to the hosttools
  reconciler, which uses temp tokens.

## 4. Definition of done

1. Each D2 case passes.
2. The existing `tests/test_fleet_config.py` cases are untouched and green.
3. `python3 -m pytest tests/ -q` is green.

## 5. Handoff

Record the key's name and values for the three readers.

## 6. Resources

The lease above.
