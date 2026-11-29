---
id: 0141-a-lane-prompt-carries-what-the-plan-touches
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: fleet-lane's prompt carries the parts of the generated contract the plan touches, in full, plus an index of the rest, and every ADR the plan cites by path or by name, under a size budget measured against the testers' CLIs. The bundle itself, the result schema and the landing are unchanged."
paths:
  - "bin/fleet-lane"
  - "tests/test_fleet_lane.py"
  - "docs/test-lane.md"
  - "plans/0141-a-lane-prompt-carries-what-the-plan-touches.md"
depends_on:
  - "0139-a-lane-pr-is-reviewed-when-it-opens"
---

# A lane prompt carries what the plan touches

## 1. Goal

A tester sees, whole, the part of the contract that describes what the plan
changes, and the ADRs the plan relies on, so it neither guesses an interface
nor reports a gap for a section that was in its prompt but out of its sight.

## 2. Deliverables

### What is true on `main` today (2026-10-16)

- `fleet-lane`'s `build_prompt` writes the preamble, the plan, the text of
  every ADR the plan's Resources section cites (`_find_adr_paths`), and then
  the whole bundle JSON. For eunomia the prompt is about 218 KB.
- Plan 0138's `sub-antigravity` lane (eunomia#922) reported: "the prompt's
  GENERATED CONTRACT (declared_behaviour) was truncated at '<truncated 31011
  bytes>' right after bin/fleet-pkill, omitting the declared_behaviour
  section for bin/fleet-meet … and the cited ADR texts (ADR-0019, ADR-0006)".
  The `prompt.txt` that was sent has no such marker: antigravity 1.3.3 puts a
  large input in a file and its own file viewer cuts what the model reads.
  So the program the plan changes was the part the tester could not see.
- Plan 0130's `sub-codex` lane (2026-10-15) reported that ADR-0005 and
  ADR-0006, which the plan's Boundaries cite, were not supplied. The cause is
  not where they are cited: `_find_adr_paths` already scans the whole plan.
  It matches only a `docs/adr/NNNN-*.md` path, and deliberately ignores a
  bare name (plan 0070: "a name without a path is not an ADR reference").
  Plans cite ADRs by name: plan 0138 names ADR-0019 eight times and never by
  path, so no ADR reached its lanes.

### D1. Measure what each tester reads whole

Before changing the prompt, measure, by hand and recorded in
`docs/test-lane.md`: for every registered tester runner (`sub-antigravity`,
`sub-codex` and `sub-opus`), the largest
prompt (in bytes) the model reads without a truncation (for antigravity, no
`<truncated N bytes>` in its view; for codex, the whole prompt reaches the
model in one message). Use a prompt that asks the model to quote a marker
placed at the end. Record CLI versions and dates. The smallest of them, less
a margin of one quarter, is `PROMPT_BUDGET`.

### D2. The prompt carries the touched part whole

`build_prompt` assembles, in this order, stopping before `PROMPT_BUDGET`:

1. the preamble and the plan, verbatim (never cut);
2. every ADR the plan cites, by path **or by bare name**: `ADR-NNNN`
   resolves to the one `docs/adr/NNNN-*.md` in the worktree; no file, or
   more than one, is skipped and named in the prompt's notes, never guessed.
   This reverses plan 0070's "a name without a path is not an ADR reference"
   for the prompt only, because that rule kept every ADR out of plan 0138's
   lanes;
3. from the bundle, in full: the CLI entries of every program the plan's
   `paths` lease names, the `config_keys` entries whose `read_by` names one of
   those programs, and each section of the `declared_behaviour` document
   whose heading names a leased path (the document is one markdown string;
   split it at its headings);
4. an index of everything else in the bundle: each other program's name and
   one line of its CLI synopsis, so the tester knows it exists;
5. the rest of the bundle, as budget allows, cut only at whole top-level
   bundle keys or whole `declared_behaviour` sections, followed by a line
   naming what was omitted and how many bytes (`--- omitted: … (<n> bytes)
   ---`), so a tester knows it was not given everything.

If items 1–3 alone exceed the budget, the lane refuses before spending
(`refused: the plan's own contract is <n> bytes, over the <budget>-byte
prompt budget`), because a tester that cannot see the plan's own contract
would only guess. The prompt's sha256 is still taken of the exact text
sent, so two lanes given the same plan at the same commit still compare.

### D3. Tests

In `tests/test_fleet_lane.py`:

- a plan whose lease names `bin/fleet-meet` gets `fleet-meet`'s full
  declared-behaviour section in the prompt, ahead of the index;
- an ADR cited only by bare name in §3 (`ADR-0006`) is included; a bare
  name with no matching file is named in the notes and not included;
- the omitted-bytes line appears when item 5 is cut, and the cut falls on a
  section boundary;
- the prompt never exceeds `PROMPT_BUDGET`, with a bundle built to be larger;
- items 1–3 over budget: refused before the cap is reserved;
- two runners given the same plan at the same sha get byte-identical prompts.

### D4. Docs

`docs/test-lane.md`: the measurement (D1), the prompt's order and budget
(D2), and the refusal.

## 3. Boundaries

- **Do not shrink the bundle itself**, because `fleet-bundle` is the contract
  every consumer reads; only the prompt chooses what a tester sees first.
- **Do not cut the plan or the touched part to fit**, because a tester that
  reads half of the plan's own contract writes tests against the half it
  read; refusing is the honest result.
- **Do not set the budget from a guess**, since the 2026-10-16 truncation was
  the CLI's, not ours, and only a measurement against each CLI says where it
  is.
- **Do not change the order between runners**, because the meeting compares
  lanes by prompt hash, and two testers of one plan must get the same bytes.

## 4. Definition of done

1. `python3 -m pytest -q tests/test_fleet_lane.py` passes with
   `pytest-randomly`.
2. D1's measurement is recorded.
3. A real `sub-antigravity` lane for a plan that leases `bin/fleet-meet`
   reports no truncation gap. Record its gaps.
4. A full `pytest` run shows no new failures.

## 5. Handoff

- The measured thresholds, and the budget chosen.
- The prompt size for eunomia's largest plan after the change.

## 6. Resources

- eunomia#922's gaps (the truncation) and the plan 0130 `sub-codex` lane's
  gaps (ADRs missing).
- the reviews of the first version of this plan, eunomia#928, which
  corrected the ADR diagnosis.
- plan 0070 (`build_prompt`), plan 0018 (the bundle).
