---
id: 0080-every-repo-has-a-tester-and-extlane-is-gone
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-repo"
  - "bin/fleet-lane"
  - "config/repos.conf"
  - "tests/test_repo.py"
  - "tests/test_fleet_lane.py"
  - "tests/test_fleet_bundle.py"
  - "docs/test-lane.md"
  - "docs/declared-behaviour.md"
  - "docs/operating.md"
  - "docs/fleet-watch-remaining.md"
  - "plans/0080-every-repo-has-a-tester-and-extlane-is-gone.md"
depends_on:
  - "path:docs/adr/0013-every-repo-is-tested-and-its-reviewer-is-configuration.md"
---

# Every repository has a tester, and `extlane` is gone

## 1. Goal

`extlane` no longer exists anywhere in the fleet. `bin/fleet-lane` decides whether
it may send a repository's bundle to a runner by asking whether that runner is one
of the repository's resolved `tester` rows, and it can drive a Claude tester as
well as the two vendor CLIs.

## 2. Deliverables

ADR-0013 §§1-2, 6. Measured on `main` 2026-09-25: `extlane` is written by
`bin/fleet-repo`, read only by `bin/fleet-lane`'s `check_extlane` (gate 2), and
recorded for three repositories in `config/repos.conf` (eunomia, ares: `extlane`;
speakhush: `no-extlane`).

- **D1. `bin/fleet-repo` loses the flag.** `FLAGS` becomes `("enforce", "dispatch")`.
  `NEGATABLE`, the `no-` parsing, the tri-state prose in the module docstring, the
  header it writes, and the `--extlane` option on `enable`/`disable` all go. A
  `repos.conf` line still carrying `extlane` or `no-extlane` is read without error
  and dropped on the next write, so an old copy of the file is not a parse failure.
- **D2. `config/repos.conf`** loses the token from every row and the three header
  lines that describe it.
- **D3. Gate 2 in `bin/fleet-lane` becomes the tester gate.** `check_extlane` is
  replaced by `check_tester(repo, runner_name)`: it resolves the repository's
  `tester` rows through `bin/fleet-models` (`resolve_repo` for each enabled
  ordinal, repo row then `'default'` row) and refuses unless `runner_name` is one
  of them. No resolved ordinal 1 is its own refusal, naming ADR-0013 §2 and the
  command that fixes it (`fleet-models set default tester sub-opus`).
- **D4. `--runner` becomes optional.** Omitted, the lane runs ordinal 1. Given, it
  must pass D3.
- **D5. A Claude adapter.** `sub-opus` gets an entry in the adapter table: the
  prompt raw on stdin, the reply read from `--output-format json`'s `result`. The
  argv is a pinned literal tuple in `bin/fleet-lane`, asserted by equality like the
  other two, and grants nothing: `--tools ""`, `--strict-mcp-config`, no
  `--allowedTools`, working directory an empty temporary directory, environment
  from an allowlist that names no credential except the one the `claude` process
  itself needs.
- **D6. Docs.** `docs/test-lane.md` (gate 2, the adapter table, usage),
  `docs/declared-behaviour.md` (`fleet-repo`'s flags), `docs/operating.md` and
  `docs/fleet-watch-remaining.md` wherever they describe `extlane`.

## 3. Boundaries

- **Don't give `bin/fleet-models` a built-in tester default.** The default is a
  `'default'` row the owner writes (`sub-opus`, ADR-0013 §2), recorded with a
  `repo_model_change` row like every other setting. A constant in code would be a
  setting nobody wrote, and plan 0048 D3 already rejects that shape: an unattended
  process spending what the operator never set.
- **Don't let the gate pass on a non-empty list alone.** The question is whether
  *this* runner is one the repository named. A list check would send a bundle to a
  vendor the repository never chose — the failure `extlane` was meant to prevent,
  with extra steps. This is the one idea from plan 0077 (#548, closed) that
  ADR-0013 keeps.
- **Don't add a same-family refusal.** ADR-0013 §6 drops it on purpose: whether a
  same-family tester is worse is what the A/B evidence is for. The suite's PR
  already names its runner (ADR-0006 §5), which is the record.
- **Don't reuse `RUNNERS["sub-opus"].argv` for the tester.** That argv is the
  implementer's: it carries `--allowedTools` and a permission mode, which grant
  exactly what ADR-0006 §6 forbids a tester. A tester's argv lives in the adapter
  table, beside the other two, for the same reason theirs do.
- **Don't establish "grants nothing" from the flags' names.** ADR-0006 §6 is the
  record of three revisions that each named a flag which did not do what it
  appeared to. Measure it on the installed CLI: a tester asked to read a file
  outside its working directory must fail to, and the test must be shown to fail
  when `--tools ""` is removed. `~/agent/dispatch-review.py`'s `NO_TOOLS_FLAGS`
  (operator/talos) is prior art, not proof for this spawn.
- **Don't run the tester from a directory with a `CLAUDE.md` above it.** The CLI
  loads project instructions from its working directory's ancestors, so a lane
  started under `~/dev/<repo>` would carry that repository's instructions — and
  its paths — into a model that must see only the bundle.
- **Don't delete `extlane`'s history.** Plan 0017 stays `done`; ADR-0006 §1 stays,
  marked superseded. Rewriting what was decided hides what readers acted on.

## 4. Definition of done

1. `git grep -n extlane -- bin config tests` returns nothing but the tolerant-read
   test in D1.
2. `fleet-repo list` on a `repos.conf` carrying `extlane` and `no-extlane` exits 0
   and shows neither; the next `enable` rewrites the file without them.
3. `fleet-lane <repo> <plan> --sha <s> --dry-run` refuses when no tester resolves,
   and the message names ADR-0013 §2. With a `'default'` row of `sub-opus`, it
   passes gate 2 with no `--runner`, and with `--runner sub-antigravity` it
   refuses unless the repository has that row.
4. The Claude tester's argv is asserted by equality in the suite. A manual check,
   run on opshost and recorded in the handoff, shows the spawned `claude` cannot read
   a file outside its working directory, and can when `--tools ""` is removed from
   a copy of the argv. It is manual because CI holds no Claude login.
5. The full suite passes.

## 5. Handoff

Record the measured result for D5 (CLI version, what was attempted, what it
returned). Record the owner steps this plan does not perform, because they write
production configuration: `fleet-models set default tester sub-opus`; for eunomia
and ares, which consented to external lanes, `fleet-models set <repo> tester
sub-antigravity` if the owner wants a second tester; for speakhush, nothing — the
`sub-opus` default already keeps its contract with Anthropic, which is what its
ADR-0012 refusal protected.

## 6. Resources

The `paths` lease above. No service lease; no production `fleet.db` write.
