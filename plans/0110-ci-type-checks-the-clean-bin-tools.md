---
id: 0110-ci-type-checks-the-clean-bin-tools
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: a new CI step and a checker config; no fleet behaviour changes"
paths:
  - "pyrightconfig.json"
  - ".forgejo/workflows/ci.yml"
  - "plans/0110-ci-type-checks-the-clean-bin-tools.md"
depends_on: []
---

# CI type-checks the bin/ tools that are already clean, and the list only grows

## 1. Goal

Every push runs pyright over an explicit list of `bin/` tools. The list starts
with the seven that have zero errors today. From then on, a type error in a
listed file turns CI red, and adding a file to the list is a one-line change.

## 2. Deliverables

- **D1. `pyrightconfig.json`** at the repo root:
  - `typeCheckingMode: "basic"`;
  - `include` lists exactly these files, one per line: `bin/fleet-emit`,
    `bin/fleet-heartbeat`, `bin/fleet-install-hooks`, `bin/fleet-prepush`,
    `bin/fleet-secret-guard`, `bin/fleet-snapshot`, `bin/fleetjob.py`;
  - a comment at the top (pyright reads JSON with comments) saying that
    `include` is the ratchet, that a file joins it only once it checks clean,
    and that nothing leaves it except by deletion from `bin/`.
- **D2. A new `typecheck` step** in `ci.yml`'s `tests` job, placed after
  `the bin/ tools parse`:
  - it installs `pyright==1.1.414` into the existing `.venv`, in its own step
    body, and runs `.venv/bin/pyright` with no file arguments, so the config
    is the only source of the file list;
  - it prints a `TIMING label=$CI_LABEL step=typecheck seconds=N` line, like
    its neighbours;
  - it exits non-zero on any error.

## 3. Boundaries

- **Do not edit the `install` or `tests` step bodies.** *Why it matters:*
  `plans.yml` carries verbatim copies of both, and
  `tests/test_ci_workflow.py` fails when the copies diverge. Installing
  pyright inside `install` would force a matching edit in `plans.yml` and pull
  the checker into the plans-only lane, which has no use for it. A separate
  step leaves both copies alone.
- **Do not add a file that has errors to `include`, or silence one to get it
  in.** *Why it matters:* measured on `main` at 9168378, 36 of the 43 Python
  tools in `bin/` have errors (184 in total). A gate that is red on its first
  run teaches everyone to read red as normal. Red CI does not block a merge
  here, so the gate is only as strong as the habit of treating red as broken.
  Every other file joins later, in its own plan, once it checks clean.
- **Do not edit anything under `bin/`.** *Why it matters:* plans 0075, 0106
  and 0107 are `ready` and lease `bin/fleetlib.py` and `bin/fleetforge.py`.
  Plan 0111 does the fixes once those plans have landed. This plan's lease
  stays clear of theirs.
- **Pin the pyright version exactly.** *Why it matters:* pyright ships often
  and its rules shift between releases. With an unpinned version, CI can go
  red on a day nobody changed the code, and that red lands on whoever pushes
  next.
- **Do not hardcode a path to `node`.** *Why it matters:* the job runs on two
  labels, `cihost` and `cihost-linux`. On cihost, Node is at
  `/opt/homebrew/bin/node` but not on a non-interactive shell's `PATH`, and
  what `cihost-linux` has has not been checked. The pip wrapper for pyright
  finds or fetches its own Node, so use that and record in the handoff what
  it did on each label.
- **Use pyright, not mypy, and do not add ruff in this plan.** *Why it
  matters:* the choice is already made and was measured. mypy treats an
  unannotated function as returning `Any`, so it misses misuse of that
  return value even with `--check-untyped-defs`, and 85% of the functions in
  `bin/` are unannotated. pyright infers the type from the body. A second
  tool is a separate decision, with its own review.
- **Do not point the checker at `tests/`.** *Why it matters:* the tests load
  the `bin/` tools through `importlib`, so pyright cannot see their types and
  would report noise. That noise would argue for loosening the config that
  the `bin/` ratchet depends on.

## 4. Definition of done

- `.venv/bin/pyright` run locally at the repo root reports `0 errors` and
  names exactly the seven files in D1.
- **The alarm is proven.** With a planted type error in one listed file
  (`os.path.joinn("x")`), the step exits non-zero and names the file and
  line. With the plant removed, it exits zero. Record both runs' output in
  the handoff.
- `python3 -m pytest tests/test_ci_workflow.py -q` passes, showing the
  `plans.yml` parity check still holds.
- The PR's CI run shows the `typecheck` step green on **both** `cihost` and
  `cihost-linux`, each with its `TIMING` line.

## 5. Handoff

Record how pyright got Node on each label, and whether its first run needed
the network. If `cihost-linux` downloads on every run, say so: that cost
belongs in the timing columns. Say that plan 0111 is next and that the
ratchet has 36 files to go.

## 6. Resources

- lease: branch `feat/0110-ci-type-checks-the-clean-bin-tools`; the paths
  above
- baseline measured with pyright 1.1.414 on `main` at 9168378: 184 errors
  across 36 files. The top files are fleet-watch (28), fleet-collect (17),
  fleet-quota (17) and orchestrator (17). The most common error is the
  `importlib` loader's `ModuleSpec | None` passed to `module_from_spec`,
  repeated in most tools.
