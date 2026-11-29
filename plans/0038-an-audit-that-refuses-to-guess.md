---
id: 0038-an-audit-that-refuses-to-guess
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-plan"
  - "tests/test_fleet_plan_audit.py"
  - "docs/plan-triage.md"
  - "plans/0038-an-audit-that-refuses-to-guess.md"
depends_on: []
---

## 1. Goal

`fleet-plan audit` reports which plans on `main` can never dispatch, shows the
evidence for and against each having been built, and **refuses to say which were
built** in the cases where the evidence cannot support it.

## 2. Deliverables

**D1 — the dead-end report.** Every plan on `main` at `status: draft`. Ignition
is `ready` on main, so each of these is filed, settled-looking, and unreachable.
Mechanical and always correct; it needs no judgement and must never be mixed with
the parts that do.

**D2 — declared paths that do not exist.** Evidence *against* the plan having
been built. The one signal that means what it looks like.

**`paths` entries are globs and the front matter has two shapes** (2556 M3). A
glob is matched against the tree, not compared as a literal. And the list is
written both inline (`paths: ["a", "b"]`) and block-style (`paths:` then `- a`);
a reader handling only the first reports plans 0036 and 0038 as declaring **no
paths at all**, and misreads 0032.

**Do not simply "share `fleet-plan`'s reader" — it is scalar-only** (review 2573
M1). An earlier draft of this deliverable said exactly that, which would have
prescribed the defect it is written to fix: that reader returns *no paths* for
0036 and 0038, the two block-style plans in the repo. **Extend the one reader to
parse both forms**, with a test pinning a block-style list, so `lint`, `list`,
`show` and `audit` agree. Fixing the shared reader is right; adopting it
unexamined is how the bug propagates.

**D3 — declared paths that pre-date the plan's own filing commit.** Evidence of
**nothing**, reported as such. The filing commit is
`git log --diff-filter=A -- plans/<id>.md`; a declared path older than it existed
before the plan did, so its presence says nothing about this plan.

**Excluding the plan's own file** (review 2556 M2). Every plan declares
`plans/<id>.md` in `paths`, and that file is *created by* the filing commit — so
it never pre-dates it, and a rule that counts it makes D4 unreachable for every
plan in the repo. The plan file is not evidence about the plan's implementation.

**Refuse outright in a shallow clone** (2556 M4). `--diff-filter=A` on a shallow
history silently finds no adding commit, which renders as "nothing pre-dated the
plan" — the most favourable possible reading, produced by missing data. Check
`git rev-parse --is-shallow-repository` first and stop.

**D3b — paths that exist and were added AFTER the filing commit.** A fourth
state, weaker than built and stronger than nothing (2556 M1): it says work
landed on a declared path after the plan was filed, by someone, for some reason.
0013, 0017 and 0032 are all this shape and all fell through the original three
states. It is **still not "built"** — the commit may be unrelated — but it is the
state that tells a human exactly which file to open.

**D4 — the refusal.** A plan whose declared paths all fall in D3 prints as
`UNDECIDABLE — this method cannot tell`, with the paths listed so a human knows
where to look. It is never graded, never scored, and never defaulted either way.

**D5 — `--json`**, so a dashboard can render it without re-deriving any of this.

**D6 — tests**, including the three probe failures that motivated this as
fixtures: a plan whose paths all pre-exist; a plan whose feature name appears in
a file that does not implement it; a plan whose id appears in its own filing
commit message. Each must come out `UNDECIDABLE` or `NOT BUILT`, never `built`.

## 3. Boundaries

**Never grep for a feature name and report "built".** *Why it matters:* this is
the defect the command exists to replace, and it has a documented cost. Plan 0013
was graded built because `bin/fleet-watch` contains `def repos(`; the function is
three lines long and reads `FLEET_WATCH_REPOS`, while `config/repos.conf` — the
thing the plan is about — is read by two other tools and never by the watcher.
An identifier existing is not evidence of what it does.

**Never treat a `Plan: <id>` commit as proof of implementation.** *Why it
matters:* it matches the plan's **own filing commit**. `0009-agent-asks-a-question`
scores a hit on that probe while `bin/fleet-ask` does not exist. If the tool uses
this signal at all, it must exclude the filing commit explicitly, and even then
report it as weak.

**Report; never mutate.** No status is written, no plan file is edited, nothing
is flipped. *Why it matters:* changing a plan's status is an authorisation —
`ready` is ignition and `abandoned` closes a question — and an auditor that also
decides has no one checking it. The output exists so a human can decide quickly,
which is a different job from deciding.

**No confidence score, no percentage, no "probably built".** *Why it matters:* a
number invites exactly the move this plan forbids — treating the undecidable as
decided, at a discount. **Four** plan-level states, and "built" is deliberately
not among them because nothing here can establish it:

| state | rule |
|---|---|
| **dead end** | `status: draft` on main — always true, independent of the rest |
| **not built** | any declared path (excluding the plan's own file) is missing |
| **undecidable** | every declared path exists and all of them pre-date the filing commit |
| **touched after filing** | every declared path exists and **at least one** post-dates the filing commit |

The last row is the plan-level verdict D3b needs (review 2573 M2). D3b as first
written was a per-*path* observation with no rule for a plan whose paths are
mixed — so 0013, 0017 and 0032, the exact three that motivated it, still fell
through into no state at all. The rule is deliberately "at least one": a single
post-filing commit on a declared path is the thing worth a human's attention, and
naming it is the whole job.

**Absent must not look like zero.** An unreadable plan, an unparsable front
matter, a git call that fails — each is reported as itself. *Why it matters:* the
whole subject is records that looked settled and were not; an auditor that
silently drops what it cannot read reproduces the bug it is auditing.

**Do not extend this to grade `done` or `abandoned` plans.** Scope is `draft` on
main. *Why it matters:* `done` and `abandoned` are human statements about
outcome, and re-litigating them from path evidence would produce exactly the
false corrections this plan was written after. Plan 0032 is on record as marked,
reviewed across five rounds, and incomplete by its own handoff — no path probe
would have got that right.

## 4. Definition of done

- `python3 -m pytest tests/ -q` passes, including D6.
- Run against `origin/main` as of 2026-09-11 and reproduce the twenty dead-end
  drafts, with output attached to the PR.
- **0013 and 0032 must not be reported as built.** Both were graded built by hand
  on 2026-09-11 and both gradings were wrong; they are the regression cases.
- `UNDECIDABLE` is **reachable**: at least one plan prints it. The earlier
  "seven plans" figure was not reproducible (0 under a strict reading, 4 under a
  lenient one) and is replaced by this, which is checkable.
- A shallow clone makes the command **refuse**, not report zero pre-existing paths.
- Plans 0036 and 0038, whose `paths` are block-style, are read as declaring
  paths — not as declaring none.
- Running it twice changes nothing on disk — verified by diffing the repo.

## 5. Handoff

Record which plans came out `UNDECIDABLE` and how many, because that count is the
real measure of how much of the backlog cannot be settled mechanically. If it is
most of them, say so plainly: it means the honest next step is a human reading
twenty plans against a running system, and the tool's job was only to narrow
where to look.

## 6. Resources

- `bin/fleet-plan` — `lint`, `list`, `show`; the subparser to extend
- `docs/plan-triage.md` (eunomia#298) — the three probes and how each lies
- `docs/feature-plans.md` — the status lifecycle, and the gap where "reality
  overtook this plan" has no word
- Worked failures: 0013 (`def repos(`), 0032 (PR #244), 0009 (`Plan:` on its own
  filing commit)
