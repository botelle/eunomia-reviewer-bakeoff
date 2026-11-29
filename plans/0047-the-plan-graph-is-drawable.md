---
id: 0047-the-plan-graph-is-drawable
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-plan"
  - "tests/test_plan_graph.py"
  - "docs/plan-graph.md"
  - "plans/0047-the-plan-graph-is-drawable.md"
depends_on:
  - "path:tests/test_fleet_plan_audit.py"
---

# The dependency structure of the plan set is visible in one artifact

## 1. Goal

`fleet-plan graph` emits the plan set's dependency structure — as JSON a service
can serve, as Mermaid a pull request renders, and as an SVG a person can read —
so that "what is blocked behind what" is a glance instead of an afternoon.

## 2. Deliverables

### What a hand-built prototype already showed, on 42 plans

Run against `main` on 2026-09-13, before any of this was built. Each finding
took seconds from the graph and had been missed by reading plans one at a time:

| | |
|---|---|
| plans with **no plan-id edge either way** | **13 of 42** — nothing sequences them |
| `external:` entries, which nothing automatic can clear | **12, across 7 plans** |
| **`done` plans depending on `draft` or `abandoned` ones** | 4 — `0010`←`0004`, `0012`←`0005`, `0020`←`0013`, `0029`←`0005`+`0008` |
| plans hanging off the single busiest node (`0004`) | 5 |

The last row is the one that pays for this plan. `0004-plan-dispatcher` is
`draft` and carries four `external:` entries; the ignition-gate chain
(`0009` → `0015` → `0016`) sits behind it. **Nothing in a per-plan reading makes
that visible**, because each plan names only its own edges.

**D1 — `fleet-plan graph`, a subcommand.** Not a second binary: the parser,
the front-matter reader and the `main` reads already live in `fleet-plan`, and
a graph that parses front matter differently from the audit is two answers to
one question. See §3 on why this waits for `audit`.

**D2 — `--format json`**, the model everything else renders. One node per plan
(`id`, `status`, `repo`, `paths`), one edge per `depends_on` entry carrying its
**form** — `plan`, `path`, or `external` — and, for `path` and `plan` forms,
whether it is currently satisfied. This is the artifact `operator/lynceus` will
serve; it is specified here so the view does not invent a second shape.

**D3 — `--format mermaid`**, because Forgejo renders Mermaid in a pull request
body and in Markdown under `docs/`. This is the cheap surface: it costs one
fenced block and needs no service.

**D4 — `--format svg`**, laid out in layers by longest path.

**D5 — unreachability is computed, not implied.** A node is reported
**unreachable** when a `depends_on` chain above it contains an `external:` entry
or an `abandoned` plan. Reachability is the actual question; colour-by-status is
not an answer to it.

**D6 — `docs/plan-graph.md`** and **D7 — `tests/test_plan_graph.py`**.

## 3. Boundaries

**Wait for `audit` (0038) and extend it; do not race it.** *Why it matters:*
0038 leases `bin/fleet-plan` and is armed. The `path:` dependency above is
satisfied only once 0038's work is on `main`, so the two can never hold that
lease at the same time — the edge is what makes sharing the file safe, and
removing it reintroduces the collision the lease exists to prevent. A separate
`bin/fleet-plan-graph` would dodge the lease and leave the fleet with two tools
that must agree about front matter forever.

**Draw all three dependency forms distinctly, and never flatten them.** *Why it
matters:* they clear by completely different rules — a `plan:` edge by a status,
a `path:` edge by a file existing, an `external:` edge **only** by a human
deleting the line in a reviewed pull request. A graph that draws twelve
`external:` entries as ordinary arrows says the set is nearly unblocked when
seven plans are held by something no code can satisfy. That is the specific way
this artifact would mislead, and it is the reason to build it carefully rather
than a reason not to.

**A cycle is drawn, never crashed on, and never silently broken.** *Why it
matters:* the front matter is hand-written and nothing rejects a cycle today.
The tempting implementation recurses and blows the stack; the next-most tempting
one drops an edge to make the layout work, which hides the defect the graph
exists to surface. Detect, report, draw.

**`path:` edges are same-repo, and the graph must say so.** *Why it matters:*
`_plan_dependency_block` resolves `path:` against **the plan's own repo**
(`fleet-watch:1825`). A cross-repo prerequisite therefore cannot be expressed in
the preferred form at all. A reader looking at a multi-repo feature will assume
the graph is complete; it is complete *per repo*, and the output must not let
that assumption pass silently.

**Report, never write.** *Why it matters:* the graph is a mirror. Nothing here
edits a plan, flips a status, deletes an `external:` line or opens a pull
request. `docs/plan-triage.md` exists because a tool that acted on this evidence
got it wrong — and #292 flipped six plans on evidence revbot proved wrong
twice.

**Do not infer an edge that is not declared.** *Why it matters:* it is tempting
to join two plans because their `paths` overlap or their slugs rhyme. An
inferred edge is indistinguishable from a declared one once drawn, and the whole
value of the artifact is that it shows what the fleet will actually enforce.

## 4. Definition of done

- `fleet-plan graph --format json` on `main` emits 42 nodes and every declared
  edge, each tagged with its form.
- The four prototype findings in §2 are reproduced from that JSON by the tests —
  13 unlinked plans, 12 `external:` entries across 7 plans, the 4 `done`-on-
  `draft`/`abandoned` edges, and 5 dependents on `0004`.
- A plan whose chain contains an `external:` entry is reported **unreachable**,
  and `0016-independent-test-lane` is one of them.
- `--format mermaid` output renders in a Forgejo pull request body.
- `--format svg` produces a file with no box overlapping another box, asserted
  geometrically the way `tests/test_svg_layout.py` already does.
- A synthetic cycle is reported as a cycle; the command exits non-zero, draws the
  graph anyway, and does not recurse without bound.
- A plan declaring `path:` against another repo's file is flagged, not silently
  treated as satisfiable.
- `python3 -m pytest tests/test_plan_graph.py -q` passes.

## 5. Handoff

Record whether the JSON shape survived contact with a real view. It is specified
here so `operator/lynceus` does not invent a second one, and the first consumer is
the test of whether that was the right shape.

Record whether `external:` turned out to be the dominant blocker it looks like.
Twelve entries across seven plans is either a real backlog of human decisions or
an artifact of plans written before `path:` was preferred — and the graph is the
instrument that tells the two apart.

## 6. Resources

- `docs/plan-dependencies.md` — the three forms and their clearing rules
- `docs/plan-triage.md` — why evidence about plans is read carefully
- `bin/fleet-watch` `_plan_dependency_block` — the resolver this must agree with
- `plans/0038-an-audit-that-refuses-to-guess.md` — the sibling this extends
- `tests/test_svg_layout.py` — the geometric-assertion pattern for D4
