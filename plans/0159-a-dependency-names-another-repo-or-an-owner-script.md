---
id: 0159-a-dependency-names-another-repo-or-an-owner-script
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: depends_on gains two edge forms, path:<owner/repo>:<path> (a file on another repository's main) and owner:<script> (a hosttools script whose --check passes), both read by fleet-watch's existing dependency check and the existing plan-blocked event and page. No event type, lease or table changes."
paths:
  - "bin/fleet-watch"
  - "bin/fleet-plan"
  - "tests/test_plan_dependencies_cross_repo.py"
  - "docs/plan-dependencies.md"
  - "docs/feature-plans.md"
  - "plans/0159-a-dependency-names-another-repo-or-an-owner-script.md"
depends_on: []
---

# A dependency can name another repository's file, or an owner script

## 1. Goal

Every hold a plan pull request carries today can be written in `depends_on`
and enforced by fleet-watch, so plan pull requests are merged as soon as they
are approved and no title says HOLD. An owner step becomes a reviewed script in
`operator/hosttools` that the fleet can check, instead of a sentence the owner
has to remember.

## 2. Deliverables

### What is true on `main` today (2026-10-25)

- `depends_on` has three forms: a plan id (that plan is `done` on `main`),
  `path:<path>` (the file exists on **this** repository's `main`), and
  `external:<text>` (never satisfied automatically; a reviewed pull request
  deleting the line is the attestation). `fleet-watch`
  `_plan_dependency_block` enforces them, and an unmet edge emits
  `plan-blocked` once per change and pages once per plan.
- Seven plan pull requests are open with HOLD titles (2026-10-24 sweep). Their
  holds are of three kinds: another plan in the same repository (intakebot #10–#12,
  already expressible as `path:`), a file in another repository (talos #186
  waits on `bin/fleet-style` on eunomia), and an owner step (scanhost #2 and #3,
  pr-proxy #134).
- `docs/feature-plans.md` (2026-09-11) says a plan waiting on an owner step is
  held by leaving its pull request unmerged and titled HOLD. Nothing reads such
  a title; plan 0152 tried to and was abandoned because free prose cannot be
  checked without false READYs.
- Owner-run fleet scripts live in `operator/hosttools` `bin/` and are installed
  to `~/bin` by its `sync.sh`. `config/repos.conf` lists `operator/hosttools`,
  so `fleet-pin-advance --create-missing` can create its pin at
  `~/.local/share/pins/hosttools`.

### D1. `path:<owner/repo>:<path>`, a file on another repository's main

A `path:` entry whose text has the form `<owner>/<repo>:<path>` is met when
`<path>` exists on that repository's `main`, read through the same
`_path_exists_on_main` (positive evidence only; any non-200 is unmet). A
`path:` entry without the `<owner>/<repo>:` prefix keeps today's meaning, this
repository. The repository must be in `config/repos.conf`; any other is a lint
error and, at runtime, unmet with a reason naming it.

### D2. `owner:<script>`, an owner step that a script can check

An `owner:<name>` entry names an executable `bin/<name>` in the hosttools pin.
`<name>` must match `^[a-z0-9][a-z0-9-]*\.sh$`. Each cycle, for an unmet
`owner:` edge only, `fleet-watch` runs `<pin>/bin/<name> --check`:

- with no other argument, nothing from the plan interpolated, an environment
  holding only `PATH`, `HOME` and `LANG`, and a 30-second timeout;
- after resolving the path and refusing anything that is not a regular file
  inside the pin's `bin/`.

Exit 0 is met. Exit 1 is unmet, and the page names the step:
`owner step: run ~/bin/<name> --apply` (once per plan, the existing one-shot).
Any other exit, a timeout, a missing pin or a missing script is unmet with a
reason naming it, never met. The result for a met edge is cached per plan
until the plan dispatches, so a satisfied step is not re-run every cycle.

### D3. Lint

`fleet-plan lint` checks the new forms:

- `path:<owner/repo>:<path>` names a repository in `config/repos.conf`;
- `owner:<name>` matches the name pattern and names a file that exists in
  `operator/hosttools` `bin/` on `main`, read from the forge, unmet at lint
  time is fine, absent is an error.

The plan graph (`fleet-plan graph`) draws both forms.

### D4. Docs

- `docs/plan-dependencies.md`: the two forms; that an `owner:` script's
  `--check` is read-only and `--apply` does the step; that `external:` remains
  for a prerequisite no script can check.
- `docs/feature-plans.md`: the 2026-09-11 rule is replaced. A plan pull request
  is merged once approved; every hold is a `depends_on` edge; the title never
  carries HOLD. An owner step is an `owner:` edge on a hosttools script, filed
  in hosttools first.

### D5. Tests

`tests/test_plan_dependencies_cross_repo.py`, with the forge and the pin
stubbed:

- a cross-repo `path:` is met when the file exists on the other repo's `main`,
  unmet when it does not, unmet on a 5xx, and refused for a repo not in
  `repos.conf`;
- a plain `path:` keeps its meaning;
- `owner:` with `--check` exit 0 is met, exit 1 unmet with the `--apply` page,
  exit 2 / timeout / missing script / missing pin unmet with a reason;
- a name with `/`, `..`, a space or a shell metacharacter is refused before
  anything runs, and a symlink out of the pin's `bin/` is refused;
- the script sees no environment variable beyond the three, and no argument
  but `--check`;
- a met `owner:` edge is not re-run on the next cycle.

## 3. Boundaries

- **Do not run anything but a hosttools pin script, and only with `--check`**,
  because fleet-watch holds tokens and runs unattended; the script is code the
  owner reviewed and merged in hosttools, and nothing from a plan reaches its
  argv or environment.
- **Do not run `--apply` from the fleet**, because the step is the owner's;
  the fleet only checks and tells.
- **Do not treat an unreadable check as met**, because a false met dispatches
  onto a missing prerequisite; every ambiguous result is unmet.
- **Do not remove `external:`**, because some prerequisites have no script.
- **Do not edit open plan pull requests here**; converting the seven HOLD
  titles to edges is the handoff.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_plan_dependencies_cross_repo.py` passes
   with `pytest-randomly`.
2. `fleet-plan lint` passes on every plan on `main`.
3. A full `pytest` run shows no new failures.

**Owner step:** run `fleet-pin-advance --create-missing` once (or let its next
run create it) so `~/.local/share/pins/hosttools` exists before an `owner:`
edge is merged.

## 5. Handoff

- talos #186 rewritten to `path:operator/eunomia:bin/fleet-style` and
  `path:operator/eunomia:bin/fleet-style-evidence`, HOLD dropped from its title.
- scanhost #2, #3 and pr-proxy #134: their owner steps filed as hosttools scripts
  with `--check` and `--apply`, then `owner:` edges on the plans.
- The `file-a-plan` and `plan-a-feature` skills say the same as D4.

## 6. Resources

- `bin/fleet-watch` `_plan_dependency_block`, `_path_exists_on_main`,
  `_report_blocked`; `docs/plan-dependencies.md`; plan 0039 (dependencies),
  plan 0152 (abandoned: why holds are not parsed from prose).
