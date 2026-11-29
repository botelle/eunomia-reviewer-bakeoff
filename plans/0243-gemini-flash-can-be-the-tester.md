---
id: 0243-gemini-flash-can-be-the-tester
status: done
repo: operator/eunomia
zone: public
tier: 1
flow: none
paths:
  - "bin/fleet-lane"
  - "tests/test_flash_tester.py"
  - "docs/test-lane.md"
  - "docs/per-repo-models.md"
  - "plans/0243-gemini-flash-can-be-the-tester.md"
depends_on: []
---

# Gemini Flash can be the tester

## 1. Goal

`sub-antigravity-flash` (`gemini-3.8-flash-high`) can run the test lane
exactly as `sub-antigravity` (`gemini-4-argon-high`) does today, so the
owner can move a repository's tester seat to it.

## 2. Deliverables

### Why (owner, 2026-11-17)

"argon is at 99% so we'll need to use a different gemini model for the
tests." On 2026-11-17 the owner moved the four tester seats that were on
argon (intakeapp, eunomia, intakebot, lynceus) to `sub-opus`, and raised
`lane_run_cap` for `sub-opus` from 4 to 12, as a stopgap until this plan is
built. The fleet already has a second Gemini runner, `sub-antigravity-flash`,
built from `sub-antigravity`'s template (plan 0202). But `fleet-lane`'s
adapter table has no entry for it, so the lane refuses it at gate 3 ("has no
entry in this program's adapter table"). Measured 2026-11-17: the table holds
`sub-antigravity`, `sub-codex`, `sub-muse` and `sub-opus`.

**ADR-0014.** `flow: none`: no flow spec changes. Every path here is `src`:
no kind map names them, and an unmapped path is `src` (ADR-0014 §2;
measured 2026-11-17: no file under `bin/` or `config/` maps a path to a
kind). The two docs are operational docs, not flow specs. No
declared-behaviour file changes: `docs/declared-behaviour/fleet-lane.md`
describes the lane's gates, exits and writes and names no runner, so a new
runner behind the same gates changes nothing it says. So this is one `src`
pull request, with no `docs` link before it.

### D1. The adapter

In `bin/fleet-lane`'s adapter table, add `"sub-antigravity-flash"` with the
same entry as `"sub-antigravity"`: the same stdin line, second turn,
no-document check, parser, quota recogniser and usage reader. Share the
entry, don't copy it (one dict bound to both names, or a helper both use),
so the two cannot drift.

The model a lane run records comes from the runner's own launch
configuration (`orchestrator.RUNNERS[name]`, its `--model`), as it does for
`sub-antigravity` today. The antigravity usage reader reports no model
(measured: it returns `None`), and this plan does not add a parser for one.
Nothing in the shared entry may name `argon`.

### D2. Docs

- `docs/test-lane.md`: `sub-antigravity-flash` in the adapter table, with
  the note that it shares `sub-antigravity`'s adapter.
- `docs/per-repo-models.md`: flash can hold `tester`. Add a warning that
  `fleet-models set … tester <runner>` does not check the lane's adapter
  table, so a runner with no adapter can be set and every lane then refuses
  it. Name the gate-3 message, so a reader recognises the cause. Also say
  that `lane_run_cap` must name the runner, or every lane refuses it
  ("lane_run_cap does not name …").

## 3. Boundaries

- **Do not switch any repository's tester seat,** because which model tests
  which repository is the owner's call, made with `fleet-models set` after
  this merges.
- **Do not make `fleet-models` refuse a tester without a lane adapter,** even
  though that is the gap D2 documents. `tests/lane/test_0153_*` requires Claude
  runners with no lane adapter (`sub-sonnet`, `api-sonnet` and others) to be
  accepted at `tester`, and a src PR may not edit `tests/lane/**` (ADR-0014
  §1; review of #1581). Closing it needs its own plan, with a `tests` link.
- **Do not change `sub-antigravity`'s argv, model or adapter behaviour,**
  because its measured second-turn handling (docs/test-lane.md) is what
  keeps the antigravity lanes working.
- **Share the adapter, never copy it,** because the antigravity CLI's quirks
  are the same for both models, and a fix applied to one copy would leave
  the other broken.
- **Leave `bin/fleet-models` alone,** because plan 0240 (Codex is never a
  tester), approved but not yet built, leases it, and this plan needs nothing
  there.

## 4. Definition of done

- `tests/test_flash_tester.py` (new):
  - `fleet-lane`'s gate 3 accepts `sub-antigravity-flash`, and its adapter is
    the same object (or built by the same helper) as `sub-antigravity`'s.
  - A lane run on `sub-antigravity-flash`, against a recorded antigravity
    stream-json transcript, records `gemini-3.8-flash-high` as its model (from
    the runner's launch configuration), and a run on `sub-antigravity`
    still records `gemini-4-argon-high`.
  - The shared entry's source contains no `argon`.
- `python3 -m pytest tests/test_flash_tester.py tests/test_fleet_lane.py -q`
  passes, and so does the full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0243-gemini-flash-can-be-the-tester.md`
  reports 0 problems.

## 5. Handoff

In the PR body, the owner's two steps to move to flash, in order:
1. `fleet-config set lane_run_cap '<the current value>,sub-antigravity-flash=<n>'`.
   The lane refuses a runner the cap does not name.
2. `fleet-models set operator/<repo> tester 1 sub-antigravity-flash` for each
   repository.

Add a note that `sub-opus`'s cap can go back to 4 once the four seats have
moved. Also say whether the dispatch waited behind another plan's lease on
the two docs (plan 0240 shares both).

## 6. Resources

- `bin/fleet-lane`: the adapter table (the `return {"sub-opus": …}` block),
  gate 3 `check_runner`, and how a lane run records its model
- `bin/orchestrator`: `RUNNERS["sub-antigravity-flash"]`, `_model_variant`
  (plan 0202)
- `docs/test-lane.md`: the measured antigravity adapter behaviour
