---
id: 0082-the-published-flow-follows-adr-0013
status: done
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "docs/diagrams/gen-plan-dispatch-flow.py"
  - "docs/diagrams/plan-dispatch-flow.svg"
  - "docs/diagrams/gen-dispatch-dataflow.py"
  - "docs/diagrams/dispatch-dataflow.svg"
  - "docs/diagrams/README.md"
  - "docs/dispatch-dataflow.md"
  - "docs/docsite/index.html"
  - "docs/docsite/dispatch-dataflow.svg"
  - "ROADMAP.md"
  - "plans/0082-the-published-flow-follows-adr-0013.md"
depends_on: []
---

# The published flow follows ADR-0013

## 1. Goal

Both generated figures, the docsite page at `Products/eunomia/`, and the roadmap
show every repository with a test lane, the tester and reviewer as per-repo
configuration with their defaults, and no `extlane`.

## 2. Deliverables

Measured on `main` 2026-09-25:

- `gen-plan-dispatch-flow.py` (v1.10) says "Test lanes are opt-in per repo,
  default off" (line 92) and draws a "Repo opted in?" decision box (line 178).
- `gen-dispatch-dataflow.py` and the docsite page name "a Fable session" as the
  reviewer at plan review and at the review round.
- `ROADMAP.md` row 17a describes `extlane` as live.

**D1. `gen-plan-dispatch-flow.py`** → v1.11: the opt-in box and its "no" branch
are removed; the test lane's entry reads the repository's tester rows
(`sub-opus` by default); the header label states every repository is tested.
Regenerate the SVG.

**D2. `gen-dispatch-dataflow.py`**: "a Fable session" becomes "the repo's
reviewer (default Fable)" at both steps, and the review round notes that
additional reviewers annotate. Regenerate `docs/diagrams/dispatch-dataflow.svg`
and copy it to `docs/docsite/dispatch-dataflow.svg`.

**D3. `docs/docsite/index.html`**: the inlined figure is replaced with D2's
output, and the table rows ② and ⑩ say the same as the figure.
`docs/dispatch-dataflow.md` matches.

**D4. `ROADMAP.md`**: row 17a is marked superseded by ADR-0013 with the date, and a
row records plans 0080-0082. `docs/diagrams/README.md`'s notes on the opt-in box
and on 0017 are updated.

## 3. Boundaries

- **Don't hand-edit either SVG.** `docs/diagrams/README.md` states it: the next
  generation silently discards the edit. Change the generator and re-run it.
- **Don't ship a figure the layout checker has not passed**, because the checker is
  the gate that caught the 2026-09-08 unescaped `~/dev/<repo>` label that made the
  document fail to load. Run `check-svg-layout.py` on both outputs.
- **Don't draw a model name inside the implementation lane.** ADR-0009's Context
  records that v1.5 labelled node ④ "Opus" and that the error was attaching any
  model to a mechanical position. Defaults belong on the tester and reviewer
  positions, and only there.
- **Don't publish before 0080 and 0081 are merged** — `docs/docsite/**` deploys on
  merge (`.forgejo/workflows/deploy-docsite.yml`), so a figure ahead of the code
  is a public description of behaviour that does not exist. The plan PR is held
  unmerged until both are `done`; `depends_on` cannot name them, because their
  plan files are not on `main` yet.
- **Don't draw the talos half as built** unless the talos plan that makes
  `dispatch-review.py` read `fleet-models reviewers` is merged. If it is not,
  the review box says the default is Fable and configuration is pending.

## 4. Definition of done

1. Both generators run clean, and `check-svg-layout.py` passes on both outputs.
2. `grep -rn "extlane\|opted in\|opt-in" docs/diagrams/*.py docs/docsite/index.html`
   returns nothing.
3. `docs/docsite/dispatch-dataflow.svg` is byte-identical to
   `docs/diagrams/dispatch-dataflow.svg`.
4. The docsite page renders in a browser with the new figure (screenshot in the PR).

## 5. Handoff

Record the version numbers the figures moved to and whether the talos reviewer
change was drawn as built or pending.

**Done.** `gen-plan-dispatch-flow.py` → v1.11 (2026-09-27); `gen-dispatch-dataflow.py`
→ v1.1 (2026-09-27). The talos change (`dispatch-review.py` reading
`fleet-models reviewers`) is **not merged** — confirmed via
`docs/per-repo-models.md`'s "Setting a reviewer row changes nothing about what
runs until `dispatch-review.py` reads `reviewers`; that is its own plan in
`operator/talos`." So the review box is drawn as pending: "the repo's reviewer
(default Fable)... Per-repo routing is a talos plan, not yet merged."

## 6. Resources

The `paths` lease above.
