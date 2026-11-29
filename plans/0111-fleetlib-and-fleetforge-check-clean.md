---
id: 0111-fleetlib-and-fleetforge-check-clean
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: type-level fixes that preserve behaviour, plus two lines in the checker config"
paths:
  - "bin/fleetlib.py"
  - "bin/fleetforge.py"
  - "pyrightconfig.json"
  - "plans/0111-fleetlib-and-fleetforge-check-clean.md"
depends_on:
  - "0110-ci-type-checks-the-clean-bin-tools"
  - "0106-the-verdict-knows-the-merger-and-the-second-reviewer"
  - "0107-a-required-status-holds-what-a-pr-depends-on"
---

# fleetlib and fleetforge check clean and join the ratchet

## 1. Goal

`bin/fleetlib.py` and `bin/fleetforge.py`, the two modules every tool
imports, have zero pyright errors in basic mode and are listed in
`pyrightconfig.json`'s `include`. From then on, CI checks every change to
them.

## 2. Deliverables

- **D1. Fix every basic-mode error** in both files. At 9168378 there were
  seven in `fleetlib.py` and one in `fleetforge.py`. Re-measure first,
  because 0106 and 0107 change both files before this plan runs.
- **D2. Add both files to `include`** in `pyrightconfig.json`.
- **D3. For each fix that changes runtime behaviour,** record what used to
  happen and what happens now (see §3), in the PR body and the handoff.

## 3. Boundaries

- **A type fix must not change behaviour silently.** *Why it matters:* most
  of these errors are an `Optional` value used as if it were always present.
  The easy fixes, `assert x is not None` and `x or ""`, each quietly pick a
  new behaviour for the `None` case: a crash in one, a silent empty string in
  the other. Preserve what happens today, which is usually an
  `AttributeError`, by raising the same kind of failure on purpose with a
  clear message. Or handle `None` explicitly, and write the change down under
  D3. If a fix exposes a real bug, record it; do not fix it here beyond what
  the type error forces.
- **A `# pyright: ignore[rule]` needs a reason on the same line.** *Why it
  matters:* only use one where the runtime type really is right and pyright
  cannot see it, such as a dynamic `importlib` load. An ignore without a
  reason looks the same as one that hides a real bug.
- **Do not switch these files to strict mode.** *Why it matters:* strict mode
  on `fleetlib.py` alone reports 200 errors, mostly missing annotations.
  That is a separate plan with its own lease. Mixing it in here turns an
  eight-error fix into a review nobody can read.
- **Do not refactor the `importlib` loader pattern that the other tools
  repeat.** *Why it matters:* the same `ModuleSpec | None` error shows up in
  most of the 36 unchecked files, and one shared typed loader in `fleetlib`
  is tempting. But every tool that changes to use it widens this plan's lease
  across `bin/`, and a shared loader is its own decision.
- **Touch no other `bin/` file.** *Why it matters:* each file joins the
  ratchet in a plan that leases only that file, so ratchet plans never block
  feature plans.

## 4. Definition of done

- `.venv/bin/pyright` at the repo root reports `0 errors`, with both files
  in the checked list.
- `python3 -m pytest -q` passes the full suite, since everything imports
  `fleetlib`.
- **The alarm is proven for these files.** A planted
  `os.path.joinn("x")` in `fleetlib.py` turns the `typecheck` step red,
  naming the file and line. Removing it turns the step green.
- CI's `typecheck` step is green on both labels.

## 5. Handoff

List each fix that changed runtime behaviour (D3), and any real bug a type
error exposed. Record whether 0106 and 0107 added errors of their own
between the 9168378 baseline and this plan's run. That shows how quickly
unchecked code picks up new ones. Name the next candidate files for the
ratchet by error count.

## 6. Resources

- lease: branch `feat/0111-fleetlib-and-fleetforge-check-clean`; the paths
  above. `pyrightconfig.json` is shared with 0110, which this plan depends
  on, so the two never run at the same time.
- baseline: see plan 0110 §6
