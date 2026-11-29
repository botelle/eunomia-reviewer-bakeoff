---
id: 0025-capability-published
status: done
repo: operator/eunomia
zone: public
tier: 1
paths: ["SPEC.md", "bin/fleet-emit", "bin/fleet-events", "docs/launch-preamble.md", "tests/test_fleet_emit.py", "tests/test_fleet_events.py", "plans/0025-capability-published.md"]
depends_on: []
---

# capability-published — a long session can find out the estate changed under it


## 0. Marked done 2026-09-13, on capability evidence

Probed rather than assumed: `capability-published` is in both `EVENT_TYPES`
copies and in `SPEC.md`'s closed set, `bin/fleet-emit:53` and
`bin/fleet-events:57` both carry it, `docs/launch-preamble.md:57` is the
consumer-side line, and `tests/test_event_type_sync.py` keeps all three
declarations equal.

**This plan is back in `plans/` rather than shelved because code cites it as
authority.** `SPEC.md` and two binaries name "plan 0025" as the reason that event
type exists. A citation pointing outside the plan surface resolves to nothing,
which is a worse outcome than a `done` plan sitting in the directory.

That is the narrow case. It is not an argument that `done` is a useful ledger —
see the handoff.

## 1. Goal

There is a place to record that a skill, script, policy tag or repo changed, and
a session that **looks** can find it — using the log it is already told to read,
with no notification channel and no automation acting on the answer.

Stated that narrowly on purpose. An earlier draft claimed a session running for
hours would "discover" the change, which the deliverable does not do: the only
consumer-side change is a line in a document titled *every session's first
minute*, and a session five hours in has long since read it. **Nothing here
reaches a session mid-run.** That would need a Stop-hook surface — the hook that
already fires every turn for the heartbeat — and that is a separate plan, blocked
on the same session-identity gap as §3's first boundary: a per-session "since you
last looked" needs to know which session is asking. Recorded so the follow-on is
obvious rather than re-derived.

## 2. Deliverables

**One new event type**, `capability-published`, added to the v0.2 closed set in
`SPEC.md` and to the `EVENT_TYPES` constant in **both** `bin/fleet-emit` and
`bin/fleet-events` (`bin/fleet-bundle` reads the `fleet-emit` copy as the
contract's source).

Those sets **were** out of sync — `fleet-emit` carried `plan-dispatched`,
`plan-done` and `plan-failed` while `fleet-events` carried none, so
`fleet-events --type plan-dispatched` exited "unknown event type" for a type the
emitter writes. Recorded in plan **0014** and **ADR-0006**, and **fixed in
`6b41bcd`** (2026-09-07) by another change, which also added
`tests/test_event_type_sync.py` — an AST-based three-way equality test with a
named regression case for the dispatch events, and a parser sanity check so it
cannot pass by matching nothing.

**So this plan adds no sync test.** An earlier draft of this section specified
one, written before `6b41bcd` landed; carrying it forward would have put a
second copy with a different parser beside the first, failing on the same drift
with two different messages. The only assertion left here is the one that test
cannot make — that `capability-published` specifically reached `SPEC.md`, since
proving three sets are *equal* stays true if a type is absent from all three.

Detail fields, by convention rather than schema — `fleet-emit` does not validate
`--detail-json` and this plan does not ask it to: `kind` (`skill` | `script` |
`policy` | `repo`), `name`, and `where` (a repo or path to read). No summary of
*what* changed: the point is to send the reader to the artifact, and a summary in
the log is a second copy that goes stale.

**No new command.** The read is the existing CLI:

```sh
fleet-events --type capability-published --since 24h
```

`--type` and `--since` already exist. Adding a `fleet-news` wrapper would be the
third way to read one log.

**`docs/launch-preamble.md`** gains that line for **planning sessions only**, with
the reason, so it is a habit with a rationale rather than a ritual.

**Producer: cooperative, not enforced.** Whoever lands a capability change emits
the event. There is no merge hook, because `techne` has **no CI** (verified
2026-09-07: no `.forgejo/` or `.github/` on its `main`) and the Forgejo webhook
forwarder is minos row 9, unbuilt. That is a real gap and the plan says so rather
than implying coverage: an unemitted change is invisible, exactly as it is today.

**The producer must pass `--session` explicitly.** `bin/fleet-emit` exits
non-zero with "no actor — set EUNOMIA_SESSION or pass `--session`" when neither
is present, and §3's first boundary is that `EUNOMIA_SESSION` is unset in every
agent session here (measured 2026-09-06, plan 0014). An earlier draft of this
plan cited that fact and then wrote the producer command without `--session`,
which would have made the "someone forgot to emit" gap **systematic** rather than
occasional — the command fails, and a cooperative producer's failure is
absorbed silently by the same tolerance the section above accepts. The DoD's
example carries `--session`. Deriving the actor from a process-ancestry walk is
plan **0014**'s lane (it reuses 0012's `fleetlib` walk for the same reason); this
plan does not duplicate that, and adopts it if it lands.

## 3. Boundaries

- **Do not key this on session identity.** The obvious design — "show me what
  changed since *my* session started" — needs a session id, and `EUNOMIA_SESSION`
  is unset in every agent session in this estate. That is not a detail: plan
  0012's regression test could not fail for precisely this reason, and review
  round 4 caught it. `--since` takes a duration or timestamp the **caller**
  supplies. No lookup, so nothing can silently resolve to "no events" and read as
  "nothing changed".
- **Display, never action.** SPEC Principle 4 — automation must not act on
  staleness. A `capability-published` event never causes a session to reload, to
  abort, or to re-plan; it is read by a human or surfaced to one. This is the
  same rule that stops the fleet page auto-reaping a stale session, and the 08-17
  autopilot is what it is written from.
- **This is not a notification channel.** ntfy is for a condition needing a human
  *now*; this is awareness, read when a session next looks. Pushing it would make
  every skill edit interrupt every session, which is worse than the problem.
- **Do not wire it into coding sessions.** Per plan 0004 the per-feature
  orchestrator is disposable and reads state at spawn, so it cannot be stale in
  the way this addresses — a read there is a guaranteed no-op that also invites
  treating the event as an input to automation, which the boundary above forbids.
  Planning sessions are long-lived by nature and are the only consumer.
- **Do not generalise until the dispatcher runs.** `FLEET_WATCH_REPOS` is unset,
  so merge-is-ignition is merged and inert. Until coding sessions are actually
  short-lived in practice, which staleness problems survive automation is
  unknown, and building a broader awareness system now risks solving the version
  of the problem that is about to disappear.
- **No secrets in detail fields.** Principle 6 — this tree is rendered by atlas.
  `where` is a repo or path, never a token, URL with credentials, or command.

## 4. Definition of done

- `fleet-emit capability-published --session <sid> --detail-json '{"kind":"skill",...}'`
  appends one well-formed line; a typo'd type (`capability-publish`) is
  **rejected non-zero**, and the log is unchanged — the closed set still closes.
  Note the `--session`: without an actor the command exits non-zero (see §2).
- `fleet-events --type capability-published` returns only those events; combined
  with `--since` it honours the window, including one event either side of the
  boundary.
- The `EVENT_TYPES` constants in `fleet-emit` and `fleet-events` are equal, and
  both match the list in `SPEC.md` — asserted by a test that parses all three, so
  the next addition cannot land in two places out of three.
- `tests/test_event_type_sync.py` (from `6b41bcd`, not this plan) keeps the
  three sets equal; this plan adds only the assertion it cannot make, that
  `capability-published` reached `SPEC.md`.
- `fleet-events --type capability-published --since` honours the window,
  including an event either side of the boundary.
- `python3 -m pytest tests/ -q` green.

## 5. Handoff

Record why there is no session-scoped "since I started" (`EUNOMIA_SESSION` is
unset, and a lookup that silently resolves to nothing reads as good news), why
the producer is cooperative rather than hooked, and why coding sessions are
deliberately excluded — that last one will look like an omission to anyone who
has not read plan 0004's disposability argument.

## 6. Resources

- lease: branch `feat/capability-published`, paths as in front matter. No sims.
- No new dependency, no new file: three constants, a doc line, and tests. The
  `plan-*` catch-up in `fleet-events` is **not** part of this work — it landed in
  `6b41bcd` with its own test.
- **Path overlap with plan 0014** (`session-killed`), which leases `SPEC.md`,
  `bin/fleet-emit` and `bin/fleet-events` for the same three constants. Both are
  `draft`, so `docs/feature-plans.md`'s disjointness check does not bite yet;
  whichever goes `ready` second rebases on the other's edit.
- Not blocked. Deliberately small; the general version waits on the dispatcher.
