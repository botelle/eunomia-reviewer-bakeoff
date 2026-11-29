---
id: 0167-a-dependency-can-wait-for-the-pin
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: depends_on gains one edge form, pin:<owner/repo>:<path> (a file at the HEAD of that repository's pin), read by fleet-watch's existing dependency check and the existing plan-blocked event and page. No event type, lease or table changes."
paths:
  - "bin/fleet-watch"
  - "bin/fleet-plan"
  - "tests/test_plan_dependencies_pin.py"
  - "docs/plan-dependencies.md"
  - "plans/0167-a-dependency-can-wait-for-the-pin.md"
depends_on:
  - "path:tests/test_plan_dependencies_cross_repo.py"
---

# A dependency can wait until a file is on another repository's pin, not just its main

## 1. Goal

A plan that calls another repository's code at runtime can say
`pin:<owner/repo>:<path>` in `depends_on`. fleet-watch then holds it until that
path is at the HEAD of `~/.local/share/pins/<repo>`, the checkout the fleet
actually runs, so no title has to say "HOLD until … is on the pin".

## 2. Deliverables

### What is true today (2026-10-27)

- Plan 0159 (#1094) adds `path:<owner/repo>:<path>`, which is met when the file
  is on that repository's `main`. Merged code does nothing until
  `fleet-pin-advance` moves the pin, and several open plan PRs wait on exactly
  that gap: lynceus #155 and hosttools #95 ("HOLD until eunomia 0165 is on the
  pin"), and intakebot #51.
- Pins are the set `fleet-watch` `pins()` returns (plan 0134). Not every
  repository in `config/repos.conf` has one. On 2026-10-27 opshost had pins for
  intakeapp, epeius, eunomia, lynceus and techne.

### D1. `pin:<owner/repo>:<path>`

Added to `_plan_dependency_block` beside 0159's forms. The entry is met when
`git -C <pin> cat-file -e HEAD:<path>` succeeds. `<pin>` is the pin that
`pins()` maps to `<owner/repo>`. The check reads the pin's **committed HEAD**,
never its working tree, and it never fetches.

It is unmet, with a reason naming which case, when:

- the repository has no pin in `pins()` (`no pin`);
- the pin directory is missing or not a git checkout (`pin unreadable`);
- the path is not at HEAD (`not on pin`);
- `git` exits with anything but 0 or 1, or takes longer than 10 s.

Never met on a guess. `<owner/repo>` must match `^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$`,
and `<path>` is passed to git as one argument, refusing `..` segments and a
leading `/`.

`plan-blocked` carries `form: pin`. `fleet-deps` (plan 0107) loads
`_plan_dependency_block`, so it enforces the same form with no change of its
own.

### D2. Lint and graph

`fleet-plan lint`: a `pin:` entry names a repository in `config/repos.conf`. A
repository with no pin today is a **warning**, not an error, because the pin
can be created later. A malformed entry is an error. `fleet-plan graph` draws
the form.

### D3. Docs

`docs/plan-dependencies.md`: the form, its unmet reasons, and when to use it
instead of `path:<owner/repo>:<path>`. Use `pin:` when the dependent **runs**
the other repo's code (a runtime call through `~/.local/share/pins/…`), and
`path:` when it only needs the code to exist (tests against `main`, a file
copied at build time).

### D4. `tests/test_plan_dependencies_pin.py`

Using a real temporary git repository as the pin:

- path committed at HEAD → met;
- path only in the working tree, uncommitted → unmet `not on pin`;
- path on a branch other than HEAD → unmet;
- repository not in `pins()` → unmet `no pin`; pin directory missing →
  `pin unreadable`;
- a `..` segment or a leading `/` is refused before git runs;
- a stubbed git that hangs past the timeout → unmet;
- lint: unknown repository → error; repository with no pin → warning;
  malformed → error.

## 3. Boundaries

- **Read the pin's committed HEAD, never its working tree.** *Why it matters:* a pin can
  carry untracked host state (`__pycache__/` is in `.gitignore` for exactly
  that), and an advance in progress can leave the tree half-written. HEAD is
  what the fleet runs once the advance completes.
- **Never fetch or advance a pin from the dependency check.** *Why it matters:* moving
  pins is `fleet-pin-advance`'s job, gated on vouching. A check that advanced a
  pin would bypass that gate.
- **Do not make cross-repo `path:` mean the pin.** *Why it matters:* the owner decided
  (2026-10-27) to keep two forms. Code that runs a test against a sibling's
  `main` must not wait on a pin advance, and code that calls the pin at runtime
  must.
- **Never treat an unreadable pin as met.** *Why it matters:* a false met dispatches a
  plan whose runtime call then fails on opshost, unattended.
- **Build after 0159, which edits the same functions.** *Why it matters:* both plans
  change `_plan_dependency_block` and the lint. The `depends_on` edge on 0159's
  test file puts them in order, so the leases never run concurrently.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_plan_dependencies_pin.py` passes with
   `pytest-randomly`.
2. `fleet-plan lint` passes on every plan on `main`.
3. A full `pytest` run shows no new failures.

## 5. Handoff

- Record the unmet-reason table in the PR body.
- Open plan PRs with a "HOLD until … is on the pin" title are **not** converted
  (owner, 2026-10-27: a re-land costs two reviews each). New plans use `pin:`.

## 6. Resources

- `bin/fleet-watch` `_plan_dependency_block`, `pins()`; `bin/fleet-pin-advance`;
  plan 0159 (#1094); plan 0107 (`fleet-deps` reuses the check);
  `docs/plan-dependencies.md`.
