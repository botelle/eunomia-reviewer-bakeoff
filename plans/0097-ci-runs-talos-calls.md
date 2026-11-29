---
id: 0097-ci-runs-talos-calls
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: one CI job and one test; no runtime behaviour changes"
paths:
  - ".forgejo/workflows/ci.yml"
  - "tests/test_ci_workflow.py"
  - "tests/test_talos_contract_live.py"
  - "plans/0097-ci-runs-talos-calls.md"
depends_on: ["path:bin/fleet-db-migrate"]
---

# eunomia CI runs the calls talos makes into it, against the change under test

## 1. Goal

Every eunomia push runs each call that talos declares it makes into the eunomia
pin. The calls run as programs, against this commit's own `bin/`, with talos's
acceptance rules. A change that would break talos's dispatcher goes red before
it merges.

## 2. Deliverables

Measured 2026-09-28:

- **eunomia shipped a file talos could not run, with every eunomia test
  green.** `bin/fleet-config` was committed `100644`. Every eunomia caller loads
  it as a module by path, which needs no exec bit. talos (plan 0010) ran it as
  a program, and every review on the fleet failed for about 70 minutes.
  eunomia#637 fixed the mode, and its `tests/test_bin_modes.py` now guards the
  exec bit. It does not guard argv, output shape or exit codes.
- **No eunomia test knows talos's argv.** `tests/test_fleet_config.py:494`
  exercises `get review_bar --repo X --json` in-process via `mod.main`: the
  same argv, never exec'd.
- **talos plan 0016 publishes the calls** in talos's
  `contracts/eunomia-calls.json`, version 1: each entry has `program`, an
  `argv` template, `positions` and a named `accept` rule. talos's own test
  keeps the file in step with `dispatch-review.py`. The file is the interface
  this plan reads, so the calls are never restated here.
- **CI can read talos without a credential.** On cihost, Forgejo and the runner
  both run as `operator`, and the bare repositories live under
  `/opt/homebrew/var/forgejo/data/forgejo-repositories` (`app.ini` `ROOT`).
- **Every workflow here must share one literal concurrency lane**
  (`tests/test_ci_workflow.py:87`), and CI time is the merge train's cost. So
  this is a job inside `ci.yml`, not a new workflow.

**D1. A `talos-contract` job in `ci.yml`.**
- It runs on `cihost` only, not the matrix: the bare repositories exist only
  there. `timeout-minutes: 5`.
- **`needs: tests`**, so it never overlaps `tests (cihost)` in the runner's
  shared per-repo workspace. The concurrency group serialises runs, not jobs
  within a run, and this file already records a failure from two jobs sharing
  one checkout.
- It creates its own venv in `$RUNNER_TEMP`, with `pip install pytest`, as the
  `tests` job does in its workspace. It never reuses the workspace `.venv`.
- `FORGEJO_REPOS_ROOT` is set in the job's `env:` to the literal
  `/opt/homebrew/var/forgejo/data/forgejo-repositories`. That is cihost's
  Forgejo `app.ini` `ROOT`, noted in a comment beside it. The first step fails
  when that directory is missing.
- Steps:
  1. clone `file://$FORGEJO_REPOS_ROOT/operator/talos.git` at `main`,
     `--depth 1`, into `$RUNNER_TEMP`, then delete the clone's `origin`
     (hygiene, so nothing later can push through it);
  2. set `FLEET_DB` to a temp file;
  3. run this checkout's `bin/fleet-db-migrate` (plan 0096);
  4. seed the database with the host setup a live fleet has, through the
     eunomia CLIs run as programs:
     `bin/fleet-models set default code_reviewer <runner>` and
     `bin/fleet-models set default plan_reviewer <runner>`. `<runner>` is a
     runner id taken from `bin/fleet-models`'s own catalog, named once in the
     job with a comment. Without this seed, `fleet-models reviewers` exits 3
     ("no code_reviewer at ordinal 1"), measured on a freshly migrated
     database on 2026-09-28;
  5. run `tests/test_talos_contract_live.py` with `EUNOMIA_TALOS_CONTRACT` set
     to the clone's `contracts/eunomia-calls.json`.
- The job prints the talos commit it read.
- It emits the same timing line the `tests` job does
  (`test_tests_job_emits_timing_for_all_steps`'s form), so its cost shows up
  in the history.

**D2. `tests/test_talos_contract_live.py`.**
- It reads the contract and refuses a `v` other than 1, or an `accept` rule it
  does not implement: an unknown rule is a failure, never a pass.
- For each entry, and each of its `positions`, it runs this checkout's
  `bin/<program>` as a program with the argv rendered against `repo =
  operator/eunomia`, and applies the named rule:
  - `json-list-first-ordinal-1`: exit 0, stdout is a non-empty JSON list, and
    `[0]["ordinal"] == 1`;
  - `json-object-value-in`: exit 0, stdout is a JSON object, and `value` is in
    the entry's `values`.
- A failure names the entry `id`, the argv, the exit code and the first 300
  characters of stderr.
- **Without `EUNOMIA_TALOS_CONTRACT`**, the test skips, so a local `pytest`
  stays offline. In the job, the step fails when the test reports anything but
  one pass per entry and position.

**D3. `tests/test_ci_workflow.py` pins the job.** New assertions:
- `talos-contract` exists and runs on `cihost`;
- it clones with `file://` and `--depth 1`;
- it has `needs: tests`;
- it runs `fleet-db-migrate`, then the `fleet-models set default` seed, before
  the test;
- it references no `secrets.`.

## 3. Boundaries

- **Run the programs, never import them.** *Why it matters:* the in-process
  test of the same argv (`test_fleet_config.py:494`) passed through the
  incident. Only an exec fails where talos fails: mode, shebang, interpreter,
  argv parsing and exit code.
- **Read the calls from talos's contract; never restate them here.** *Why it
  matters:* a copy of talos's argv in eunomia would be a third place for the
  seam to drift. talos plan 0016 keeps the contract in step with the code that
  makes the calls, and this plan trusts that file and nothing else.
- **Test this commit's `bin/`, not the opshost pin.** *Why it matters:* the
  question is whether the change being merged breaks talos. The running pin's
  health is plan 0095's probe.
- **Credential-free access to talos, read-only by construction.** *Why it
  matters:* a CI secret that can read private repos would be a new standing
  credential, which the fleet is removing. The job runs as the forge's own OS
  user, so nothing stops it writing to the data directory. It is read-only
  because its only git operation there is a `clone`. Deleting the clone's
  `origin` is hygiene, not a boundary. Any change that adds a git write
  against `$FORGEJO_REPOS_ROOT` is out of scope for this job.
- **Seed only what a live host has, through the CLIs.** *Why it matters:* a
  seed written as raw SQL would be a second copy of `fleet-models`'s schema
  and meaning. The owner default is what every live host carries, and without
  it the call refuses correctly. Seeding more than that would test a fleet
  nobody runs.
- **Fail when the contract cannot be read.** *Why it matters:* a job that
  passed with no calls to run would be green having checked nothing. A missing
  root, a missing file or an empty `calls` list each fail the job.
- **Stay inside `ci.yml`'s existing lane and trigger.** *Why it matters:*
  `test_every_workflow_shares_one_literal_lane` and
  `test_only_one_trigger_fires_per_commit` exist because a second lane or
  trigger into one runner broke CI before. A new job in the same workflow
  keeps both.

## 4. Definition of done

- **The discriminating case.** A branch with `bin/fleet-config` at `100644`
  fails `talos-contract`, naming `review_bar` and `Permission denied`. `main`
  passes. `test_bin_modes.py` would also fail that branch; the point here is
  that the contract job fails independently of it.
- **Argv drift.** A branch that renames `fleet-models reviewers`'s `--json`
  flag fails the job, naming the entry.
- **Output drift.** A branch where `get review_bar --json` prints `{"bar":
  "high"}` fails on `json-object-value-in`.
- **Schema.** Removing the job's migrate step makes it fail, naming a missing
  table (whichever entry runs first decides which table).
- **Seed.** Removing the seed step makes the `fleet-models` entries fail with
  exit 3, while the `fleet-config` entry still passes.
- **No false green.** An empty `calls` list, `v: 2`, or an unknown `accept`
  rule each fail the test. `FORGEJO_REPOS_ROOT` pointed at a missing path fails
  the job.
- **Offline default.** `python3 -m pytest tests/` passes locally with the live
  test skipped, and `tests/test_ci_workflow.py` passes with D3's new
  assertions.

## 5. Handoff

- Record the job's measured duration, and the talos commit its first green run
  read.
- If talos adds an `accept` rule, this test fails until it implements the rule.
  Say so in `docs/` only if that happens.

## 6. Resources

- talos plan 0016 (`contracts/eunomia-calls.json` v1), and talos
  `dispatch-review.py`'s `resolve_reviewers` `:2349` and `resolve_review_bar`
  `:2388`.
- `.forgejo/workflows/ci.yml`: the `tests` job `:165`, `probe-reach` `:310`.
- `tests/test_ci_workflow.py`: the lane and trigger tests `:50`–`:107`.
- Plan 0096 (`bin/fleet-db-migrate`), and eunomia#637.
- `bin/fleet-models`: `set default` and its runner catalog, plus the exit-3
  refusal on a missing ordinal 1.
