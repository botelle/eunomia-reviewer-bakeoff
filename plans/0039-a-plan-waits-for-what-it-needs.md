---
id: 0039-a-plan-waits-for-what-it-needs
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "bin/fleet-plan", "tests/test_plan_dependencies.py", "docs/plan-dependencies.md", "docs/feature-plans.md", "plans/0013-fleet-repo-enable.md", "SPEC.md", "bin/fleet-emit", "bin/fleet-events", "tests/test_event_type_sync.py", "plans/0039-a-plan-waits-for-what-it-needs.md"]
depends_on: []
---

## 1. Goal

A plan does not dispatch until the things it declares it needs actually exist,
and a plan that can never dispatch says so instead of sitting `ready` forever.

## 2. Deliverables

**D1 — `depends_on` is read.** Nothing in `bin/` reads it today; grepping `main`
for any use returns nothing, and `fleet-plan` does not even validate the field.
`fleet-watch` checks it before spawning and skips a plan whose dependencies are
unmet, saying which one and why.

**D2 — three forms, and `path:` is the one to reach for.**

| form | satisfied when |
|---|---|
| `0012-session-pid-binding` | that plan is `done` on `main` |
| `path:bin/fleet-bind` | that path exists on `main` |
| `external:<text>` | **never automatically** — a human attests |

**Prefer the `path:` form.** A plan's status is a claim about work; a path is the
work. Plan 0032 is `draft` on `main` with a merged, five-times-reviewed pull
request and three deliverables its own handoff records as unimplemented, and
several `done` plans were built by hand outside the pipeline. Status is evidence,
not proof — `docs/plan-triage.md` is the long version.

**D3 — blocked is visible.** A plan skipped for an unmet dependency is reported
every cycle it is skipped, and paged once per plan through the existing
`_notify_once` discipline. A `ready` plan that silently never runs is the
`draft`-on-`main` failure wearing a different word.

**D3b — blocked is recorded as an event, so it can be queried** (review 2605, on
ADR-0008). ADR-0008 §4 requires "blocked, and on what" to be *queryable*, and
stderr plus a page is not: plan 0036's collector ingests the event ledger and the
per-lease run logs, and a plan withheld before dispatch has neither — no lease,
no run log, no event. It is invisible to the view whose job is to show it.

So `fleet-watch` emits **`plan-blocked`** — repo, plan id, the unmet dependency,
its form, and why (`unmet`, `abandoned`, `external`, `dangling`). Once 0036
ingests the ledger this is queryable with **no change to `bin/fleet-collect`**,
which stays 0036's lane. Until then it is at least a durable, greppable record,
which stderr is not.

- **On transition only.** Emit when a plan first becomes blocked, or when the
  reason changes — never once per cycle. The watcher cycles continuously, and a
  per-cycle emit floods a ledger that rotates at 10 MB. Use the same marker
  discipline as `_notify_once`.
- **No `plan-unblocked`.** A blocked plan that later dispatches already produces
  `plan-dispatched`, which is the exit. One addition to the closed set, not two.
- **The closed set changes in all three places at once** — `EVENT_TYPES` in
  `bin/fleet-emit`, its mirror in `bin/fleet-events`, and the event list in
  `SPEC.md` — and `tests/test_event_type_sync.py` must pass with the new type in
  each. `fleet-emit`'s own comment: *"Additions require a SPEC PR."* This plan's
  pull request is that SPEC PR, and says so in its body.

**D4 — cycles refuse.** `fleet-plan lint` fails on a dependency cycle and on a
`depends_on` naming a plan id that exists nowhere in the repo.

**D4b — both list shapes parse, or lint refuses** (review 2604 M1). Front
matter writes lists inline (`[a, b]`) and block-style (`depends_on:` then
`- a`). Both current readers return an empty list for the block form — the same
defect review 2573 found for `paths` — so a block-style plan would dispatch with
its dependencies **silently ignored**. Extend the reader to parse both, with a
test pinning a block-style `depends_on`. A shape the reader cannot parse is a
lint error, never an empty list.

**D4c — `external:` blocks, and removal is the attestation** (2604 M2).
`docs/feature-plans.md` currently presents `external:` as a marker "so it is
obvious" — informational. This plan makes it dispatch-blocking, so the doc is
revised in the same change. The human attestation is **deleting the `external:`
entry in a pull request**: no new command, no flag file, and the attestation is
then a reviewed, attributable commit on `main` saying who judged it satisfied.
The same revision fixes that document's example, which names
`0006-fleet-events` — an id that exists nowhere, and that D4's dangling-id lint
would reject if copied. Use a real one, such as `0002-fleet-emit-events` (2607 L3).

**D4d — a dependency on an `abandoned` plan is unsatisfiable, and lint knows
which plans that matters for** (reviews 2604 M3, 2607 M1). It is neither met nor
waiting: it will never be met. Report it as its own state — *blocked on abandoned
0005-heartbeat; edit the edge* — and:

- **fail lint** when the dependent plan can still dispatch (`ready` or `draft`)
- **warn only** when the dependent plan is `done` or `abandoned` — its edge is
  history, and failing lint on history would break the committed-plans lint test
  on day one without protecting anything

On `main` as of 2026-09-11 there are **five** such edges:

| dependent | status | edge | lint |
|---|---|---|---|
| 0008-installers | abandoned | → 0007-fleet-cr | warn |
| 0012-session-pid-binding | ready → **done via eunomia#322** | → 0005-heartbeat | warn once #322 merges |
| **0013-fleet-repo-enable** | **draft** | → 0008-installers | **error — fix in this change** |
| 0029-service-lease | done | → 0005-heartbeat | warn |
| 0029-service-lease | done | → 0008-installers | warn |

For **0013** — the only one that can still dispatch — replace the edge with the
`path:` of the deliverable it actually needed from 0008, verified on `main`. It is
a `draft` under no implementer, so editing it is safe.

**This plan merges after eunomia#322.** Until #322 lands, 0012 is `ready` and its
edge is an error. That ordering is written in a pull request body because the
mechanism this plan builds does not exist yet — which is the last time it should
have to be.

**D5 — `docs/plan-dependencies.md`**: the three forms, why `path:` is preferred,
what `external:` means, and how to see what is blocking what.

**D6 — tests**: an unmet dependency skips and reports; a met one dispatches; a
`path:` dependency reads `main` and not a working tree; `external:` never
auto-satisfies; a cycle fails lint; a dangling id fails lint.

## 3. Boundaries

**Read `main`, never a working tree.** Resolve every `path:` through the forge
contents API at `ref=main` (ADR-0005) — not the checkout the process is standing
in, and not a local `origin/main` ref, which can be absent or stale (2604 L1). *Why it
matters:* several sessions share each `~/dev/<repo>` and the branch it sits on is
whatever the last one left — ADR-0005. On 2026-09-11 a session read
`bin/fleet-watch:756` out of a shared checkout parked on someone else's branch
and cited it three times; the line on `main` was 867. A dependency check that
reads the wrong tree will unblock a plan whose prerequisite does not exist.

**Skipping is not acting on staleness, and must not become it.** Withholding a
dispatch is safe under Principle 4; *taking* an action because a dependency has
been unmet for a while is not. Nothing here retries, escalates, reorders, or
marks anything `abandoned`. *Why it matters:* the natural next feature is "if it
has been blocked for a day, do X", and every X is the unbounded automatic
behaviour Principle 4 exists to forbid.

**Reconcile existing edges before enforcement switches on — including
`external:` ones.** Sweep `main` for dependencies on `abandoned` plans, dangling
ids, and **`external:` entries on dispatchable plans**, and report every one;
enforcement landing on unreconciled edges blocks real plans on day one. *Why it
matters:* `0024-container-evaluation` is `ready` and carries three —
`external:cihost-runner-config`, `external:speakhush-deploy`,
`external:cihost-caddy` — which D4c turns from notes into blocks. That is the
correct outcome if they are unmet, since dispatching it would fail anyway. But it
must be announced, not discovered: the handoff names 0024 and the owner either
attests each by deleting the entry, or leaves it blocked on purpose. Never edit a
plan under a live implementer to make the sweep pass (2607 L2).

**Do not infer dependencies.** Only what the plan declares. No deriving edges
from overlapping `paths`, shared files, or plan ids mentioned in prose. *Why it
matters:* an inferred edge is invisible in the plan text, so a human reading the
plan cannot tell why it will not run — and the whole value here is that blocking
is legible.

**A dependency is not a lease and must not be reused as one.** `CAP` and the
branch lease decide what runs *at once*; `depends_on` decides what may run *at
all*. *Why it matters:* they answer different questions and collapsing them gives
you neither. `0014-fleet-pkill-session` needed `bin/fleet-bind` to be **on
main** — a condition no lease can express, because the lease was free the whole
time.

**`external:` never auto-satisfies, and never blocks silently.** It is a human
attestation with no machine meaning; a plan carrying an unmet one is reported as
awaiting a person, by name. *Why it matters:* the alternative is a plan that is
`ready`, blocked forever on something no code can observe, and indistinguishable
from one that is merely queued.

## 4. Definition of done

- `python3 -m pytest tests/ -q` passes, including D6.
- **The regression case is real and recent:** with `bin/fleet-bind` absent from
  `main`, a `ready` `0014-fleet-pkill-session` declaring
  `path:bin/fleet-bind` is **not** dispatched, and the skip names that path.
  Adding the path lets it dispatch. On 2026-09-11 that ordering existed only as
  the words "HOLD until #290 is built" in a pull request title.
- `fleet-watch --dry-run` prints what is blocked and on what, and mutates
  nothing — verified by diffing `~/dev/.fleet` before and after.
- A two-plan cycle fails `fleet-plan lint` with both ids named.
- A plan blocked across ten consecutive cycles produces **exactly one**
  `plan-blocked` event; unblocking it produces `plan-dispatched` and no further
  `plan-blocked`.
- `tests/test_event_type_sync.py` passes with `plan-blocked` in all three places.
- A block-style `depends_on` is parsed, not read as empty.
- A dependency on an `abandoned` plan fails lint on a `ready` or `draft` plan, warns on a `done` or `abandoned` one, and names the edge to edit.
- The committed-plans lint test passes on `main` with enforcement on: the five
  abandoned edges above produce four warnings and zero errors, after 0013's edge
  is rewritten and #322 has merged.
- The sweep lists all five abandoned edges and 0024's three `external:` entries,
  each with the action it needs.

## 5. Handoff

Record how many plans on `main` declare a `depends_on` that this now enforces,
and whether any currently-`ready` plan becomes blocked by it — that number is the
ordering the fleet has been getting right by luck.

## 6. Resources

- `bin/fleet-watch` — `cycle()`'s dispatch loop, `_notify_once`, `_plan_by_id`
- `bin/fleet-plan` — `lint`, and the front-matter reader
- `docs/plan-triage.md` — why a plan's status is evidence and not proof
- Worked example: eunomia #290 / #291, split into two pull requests on
  2026-09-11 because nothing could express "after the other one is built"
