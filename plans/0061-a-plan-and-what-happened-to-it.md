---
id: 0061-a-plan-and-what-happened-to-it
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-plan"
  - "docs/plan-ledger.md"
  - "tests/test_plan_ledger.py"
  - "plans/0061-a-plan-and-what-happened-to-it.md"
depends_on:
  - "path:tests/test_plan_graph.py"
---

# The provenance of a plan: who ran it, what merged, how many rounds

## 1. Goal

`fleet-plan ledger` joins every plan to its dispatch record, its marked pull
request and its review rounds — **the provenance of the work, not a verdict on
whether it is finished.** Whether a plan was built is `audit`'s question and is
answered from capability; this one answers who ran it, what merged, and at what
cost.

## 2. Deliverables

### The join exists in the data and nowhere in the tools

Built by hand on 2026-09-17 against the pin and `fleet.db`:

| | |
|---|---|
| plans on the pin | 45 |
| **marked `done` with no dispatch record at all** | **12** |
| **a failed dispatch and no successful one** | **2** (`0045`, `0057`) |
| dispatches total | 62 |

Both numbers are the same defect from two sides. **A plan's `status` is a claim
someone typed; a dispatch row is a thing that happened**, and nothing puts them
side by side. `fleet-plan list` reads only the files. The `dispatch` view reads
only the runs. `fleet-plan audit` (0038) asks whether a plan *can* dispatch, not
what became of it when it did.

The cost is not theoretical. **`0057` failed at 12:16Z on 2026-09-17** — *"round
1: fix session timed out after 90 min"* — and its plan file still read `ready`,
which is indistinguishable from a plan nobody has merged. The owner found it on
a hand-built join, not from any tool.

**D1 — `fleet-plan ledger`**, a report. One row per plan: `status`, run count,
outcome, marked PR, review rounds, implementer seconds, and for a failure its
reason.

**D2 — two classes where the claim and the provenance disagree**, named and
counted. **Neither is a verdict that the plan is unfinished** — both are
pointers at a place to look.

| class | meaning |
|---|---|
| `claimed` | `status: done`, **no dispatch record** — a person decided it; the fleet has no run to show |
| `stalled` | a failed dispatch and no successful one, whatever the file says |

**D2b — `--verdict` runs `audit`'s capability probe** for the rows in either
class, and is opt-in because it costs forge reads. The ledger's own columns never
assert built-or-not.

**D3 — `--format json`**, the shape a service serves. `plan-graph` (0047) already
publishes a node set; this adds the outcome per node rather than a second graph.

**D4 — scoped to one repo, and it says which.** 23 of the plan ids in `dispatch`
belong to other repositories. A ledger that lists them as eunomia plans missing
from the pin is wrong in the most confusing possible direction.

**D5 — `docs/plan-ledger.md`** and **D6 — `tests/test_plan_ledger.py`**.

## 3. Boundaries

**It never writes a plan's status.** *Why it matters:* this is the tool best
placed to "just fix" the twelve, and that is exactly the act `docs/plan-triage.md`
exists to forbid — **#292 flipped six plans on evidence revbot proved wrong
twice**. A ledger that edits what it measures cannot be checked against anything.

**`claimed` is not an accusation.** *Why it matters:* most of the twelve predate
the dispatcher and were built by hand because there was nothing to dispatch them.
The finding is that `status: done` answers *"did someone decide this was
finished"* while being read as *"did the fleet build it"* — and the report must
carry that sentence, or a reader will treat the column as a list of lies.

**The link from plan to pull request is the `Plan:` marker, never the branch
name.** *Why it matters:* branch names are truncated — `feat/0057-the-verb-
inventory-covers-fleet-orp` — so matching on them is a prefix guess that will
collide the first time two plans share one. The marker is the fleet's own
identifier and `marked_pr` already resolves it.

**A stalled plan is not the same finding as an unreviewed pull request, and this
tool reports only the first.** *Why it matters:* `0057` is both — its dispatch
failed **and** its pull request #443 has been sitting green with zero reviews.
Plan 0060's `fleet-stalled` owns the second. Two tools reporting one condition
in different words is how an operator learns to read neither; this one names the
PR and stops.

**Nothing here judges whether a plan was built, and the report says so.** *Why
it matters:* the repo already settled the hierarchy — *"a plan's status is a
claim about work, a path is the work"* (`docs/feature-plans.md`) — and
`fleet-plan audit` (0038) is the verb that asks the work. **Path existence alone
is not enough either:** the 2026-09-13 sweep returned **6 of 6 paths present for
both `0025` and `0021`**, one fully built and the other not started. A ledger
that printed "done" from a merged PR would be a third answer competing with two
better ones.

**`fleet.db` is an index over the forge, not an authority.** *Why it matters:*
`docs/fleet-db.md` says it outright — *"nothing here is authoritative for any
decision an automated process makes"* — and `dispatch.pr` is **frozen at emit
time**, never polled. A pull request that has since closed unmerged still reads
as it did when the event was written. So a PR's current state is either read from
the forge or labelled as-of; it is never presented as fresh.

**Read `fleet.db` read-only, and survive it being absent.** *Why it matters:* the
database is derived and can be mid-rebuild, and `fleet-plan` runs on hosts that
may never have run `fleet-collect`. No dispatch data means every plan reports
`unknown`, not `claimed` — the absence of a record is not evidence that nothing
ran.

## 4. Definition of done

- Against the pin and a real `fleet.db`, `ledger` reports **12 `claimed`** and
  **2 `stalled`**, and `0057`'s row names pull request **#443**.
- A plan id belonging to another repository never appears. Asserted with a
  fixture carrying `operator/pr-proxy` rows, which the live database has.
- A plan whose only link is a branch **name** matching is **not** joined; only a
  `Plan:` marker joins. Asserted with two plans whose ids share a prefix.
- With `fleet.db` absent, every plan reports `unknown` and the command exits 0 —
  a missing database is not a finding about plans.
- `--format json` round-trips: every row in the table appears in the JSON with
  the same values, asserted by parsing both.
- The report contains no statement that any plan is wrong, **no column asserting
  built-or-not**, and no write path to `plans/` — asserted by grepping the
  module for writes and for verdict words.
- A pull request whose stored outcome is `merged` but which the forge now shows
  closed is reported with the forge's answer under `--verdict`, and **labelled
  as-of** without it.
- `python3 -m pytest tests/test_plan_ledger.py -q` passes.

## 5. Handoff

Record what the first run finds that the hand-built join did not. The hand
version ran once, on one pin, and its two classes were chosen from what it
happened to surface.

Record whether `claimed` shrinks. If plans built by hand keep appearing after the
dispatcher has been armed for a while, that is a finding about how work actually
gets done here, and it belongs in front of the owner rather than in a column.

## 6. Resources

- `bin/fleet-plan` — `list`, `audit` (0038) and `graph` (0047) already parse this
  front matter; this is a fourth verb over the same reader
- `bin/fleet-watch` `marked_pr` — the `Plan:` marker resolution D3 must reuse
- `docs/plan-triage.md` — why this tool reports and never flips
- `plans/0060-a-pull-request-nobody-is-coming-for.md` — the sibling that owns the
  unreviewed-PR half of `0057`
