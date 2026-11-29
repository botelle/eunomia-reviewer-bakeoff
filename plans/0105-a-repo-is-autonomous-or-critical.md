---
id: 0105-a-repo-is-autonomous-or-critical
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: a new value for the existing repo-scoped fleet-setting-changed detail (plan 0085); no new event type"
paths:
  - "bin/fleet-config"
  - "tests/test_fleet_config.py"
  - "docs/autonomy.md"
  - "plans/0105-a-repo-is-autonomous-or-critical.md"
depends_on:
  - "path:docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md"
---

# A repository is autonomous or critical, and critical is the default

## 1. Goal

`fleet-config get autonomy --repo <r> --json` answers `autonomous` or
`critical` for every repository, and with no rows it answers `critical`. This
is the per-repo configuration that ADR-0019 §1 requires, and that the status
poster (plan 0107) and the merger (plan 0108) read.

## 2. Deliverables

- **D1. `autonomy`, a second repo-scoped key**, built exactly like
  `review_bar` (plan 0085): `set autonomy <autonomous|critical> --repo
  <owner/repo|default>`, `get autonomy --repo <owner/repo> [--json]`, and
  `unset autonomy --repo <owner/repo>`. The storage (`repo_setting`,
  `repo_setting_change`), the event and the ledger rebuild are all 0085's,
  unchanged. `get --json` returns 0085's shape `{key, repo, value, layer,
  source, changed_at}`.
- **D2. The builtin is `critical`.** With no row for the repository and none
  for `default`, `get` answers `critical` from `source: "builtin"`.
- **D3. A read failure is an error, never a value.** This inherits 0085's
  rule: exit non-zero and print no value.
- **D4. `docs/autonomy.md`**, a short page covering:
  - the two values;
  - that ADR-0019 is the decision;
  - that plans 0107 and 0108 are the readers;
  - the command that makes a repository autonomous.

## 3. Boundaries

- **Do not default to `autonomous`, not even for `default`'s builtin.** *Why
  it matters:* ADR-0019 §1 makes critical the default. A repository nobody
  classified must keep a human on every PR. Merging this plan must change no
  repository's behaviour.
- **Do not add a third value**, such as `supervised` or `none`. *Why it
  matters:* the ADR names two classes. A third would need readers that know
  what it means, and plans 0107 and 0108 would each guess.
- **Do not seed any repository's row in this plan.** *Why it matters:* which
  repositories are autonomous is the owner's call, made with `set` after the
  merger exists. A seeded row would make a repository autonomous before
  anything can enforce ADR-0019 §2.
- **Do not put this in `fleet-models`.** *Why it matters:* 0085's boundary
  applies unchanged. `fleet-models` maps positions to runners, and a policy
  value there would appear in lynceus as a model position.
- **Do not generalise the key table** into a plugin or registry while adding
  the second key. *Why it matters:* 0085's key set is closed on purpose, one
  decision per key. A second entry in the same dict is the whole change.

## 4. Definition of done

- With no rows, `get autonomy --repo operator/x --json` returns `critical`
  from `builtin`.
- `set autonomy autonomous --repo operator/ares` then `get` returns
  `autonomous` from layer `repo`.
- `unset` returns the repository to `default`, or to `builtin` when there is
  no default.
- `set autonomy yes`, `set autonomy autonomous` with no `--repo`,
  `set autonomy autonomous --repo default`, and `unset autonomy --repo
  default` are all refused with no write. The default layer may only say
  `critical`, so one command cannot make every unclassified repository
  autonomous (review 3844).
- With `fleet.db` unreadable, `get autonomy` exits non-zero and prints
  nothing on stdout.
- With `fleet.db` deleted, `fleet-collect` rebuilds the `autonomy` rows from
  the ledger.
- `python3 -m pytest tests/test_fleet_config.py -q` passes under
  `pytest-randomly`.

## 5. Handoff

Give plans 0107 and 0108 the exact `get autonomy --json` shape, and the exit
code for a read failure.

## 6. Resources

- lease: branch `feat/0105-…`; the paths above
- `plans/0085-the-review-bar-is-per-repo-configuration.md`: the pattern
- `docs/adr/0019-…` §1
