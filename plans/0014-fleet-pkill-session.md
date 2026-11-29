---
id: 0014-fleet-pkill-session
status: done
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-pkill", "bin/fleet-emit", "bin/fleet-events", "bin/fleetlib.py", "SPEC.md", "docs/enforcement.md", "tests/test_pkill_session.py", "plans/0014-fleet-pkill-session.md"]
depends_on: [0012-session-pid-binding, 0002-fleet-emit-events]
---

# Ending someone else's session, on an operator's say-so, with a record

## 1. Goal
A human can end a named session that has stopped responding, from outside that
session, and the event log says who ended what and why it was allowed.

`fleet-pkill` today kills only what is *provably the caller's* — live
descendants of the invoking shell, or pids the calling session registered.
That is the right default and it stays the default. But the case that actually
bites is a session that is hung: it cannot register, cannot release, and cannot
be reached from its own shell, because its own shell is the thing that is
stuck.

## 2. Deliverables

**`fleet-pkill --session <sid> --reason "<text>"`** — kills the process named
in `sessions/<sid>/host` (0012's single-file binding) when *and only when* the
recorded start time still matches the live process.

**The kill path reads every `sessions/*/host`** — it must, for the two-sid
uniqueness check and the caller checks below — plus `hb` for the displayed age.
The boundary that holds is the one that matters: **`pids/` is the session's own
spawn registry and is never a candidate set for this verb.** A malformed or
empty `host` file is a refusal, not a fallback.

**Refuse a self-target.** If the target pid appears in the *caller's own*
ancestry, refuse: "target is the caller's own session — this verb is
cross-session only". Without it, an agent in session S running
`fleet-pkill --session S` from a Bash call passes every other guard and TERMs
its own host process — leases still held, and because the emitting process is a
grandchild of the one just signalled, "kill first, then emit" means the event is
probably never written and the exit 3 is read by nobody. That is the mid-task
self-kill 0012 spends three paragraphs keeping out of the `pids/` path,
reopened one flag away. The ancestry walk this verb already runs for
attribution answers it in one check.

**Refuse when `(pid, lstart)` is bound under more than one sid** — matched on
the pair, not the pid alone. A stale record under a dead sid whose pid was
since reused by the target would otherwise block a legitimate kill and send the
operator to `kill -9`, the outcome this plan exists to prevent. 0012 makes
`fleet-bind` clear the losing binding on `/clear` and `/resume`; this is the
other half of that invariant, and the half that still holds when a binding was
written before 0012's pruning existed, or by a hand-run. A pid claimed by two
sids is a live session wearing a dead session's name, and TERMing it on the
dead name's authority is the failure 0012 describes.

**`session-killed` joins the event set** — `bin/fleet-emit`'s `EVENT_TYPES` is
a closed set whose comment says "Additions require a SPEC PR", and `SPEC.md`
names events with hyphens (`session-spawned`, `session-stopped`). So this plan
carries the SPEC change with it: `SPEC.md`'s event list and **both** copies of
`EVENT_TYPES` gain `session-killed` — `bin/fleet-emit:36` *and*
`bin/fleet-events:32`, which keeps its own set ("kept in sync with
bin/fleet-emit") and hard-exits `_parse_types` on anything outside it.
Otherwise the emit succeeds, the log holds the record, and
`fleet-events --type session-killed` — the query row 19 and any operator
reconstructing a kill will run — exits "unknown event type".

That sync is **already broken**: `fleet-emit` carries `plan-dispatched`,
`plan-done` and `plan-failed`; `fleet-events` carries none of the three, and no
test asserts the sets are equal, which is why nobody noticed.

The event carries the target sid, the pid, the reason string, and the killer.

**The killer must not default to `human`.** Measured 2026-09-06: an agent
session on this fleet has *no* `EUNOMIA_*` variables — the launch preamble sets
`EUNOMIA_SESSION` and Claude Code does not, so an agent invoking this from a
Bash tool call would be recorded as `human`, and the one record this plan
exists to create would name the wrong who. Reuse 0012's ancestry walk (from `fleetlib`) on the
**caller's own** process: a Claude ancestor means the killer is that session
(`killer=session:<sid>` when it is itself bound, else `killer=session-pid:<pid>`).

**A caller with no Claude ancestor is `unattributed`, not `human`.** The walk
can prove a session; it cannot prove a person. `fleet-pkill`'s own docstring
records that a process backgrounded from a Bash call reparents to launchd — so
`nohup sh -c '… fleet-pkill --session X …' &` has no Claude ancestor, and the
row 19 server once daemonized has none either (or, if started foreground from a
session, wrongly inherits *that* session). Recording those as `human` is a
positive claim about a person that the mechanism cannot support, in exactly the
automated shapes this plan worries about. So: `--killer <value>` for a
sanctioned consumer to state its own identity, and `killer-basis:
ancestry|explicit` in the event `detail` so a reader can tell which it is.

`SPEC.md` defines `actor` as the session UUID, so the SPEC change this plan
already carries must also permit these non-session actors. (`fleet-emit`
validates `actor` only for non-emptiness, so the values pass today — the SPEC
line is what makes them legitimate rather than tolerated.)

The identity proof does not change; **what changes is whose record authorises
it**. Today: "this pid is in my process tree, or I registered it." With
`--session`: "the ledger says this pid is that session's host process, and the
start time still says so." Both are proofs about a record or a tree, neither is
a proof about intent — which is why the verb stays human-triggered.

## 3. Boundaries

- **This is a cross-session kill and must read like one.** No short flag, no
  inference from a substring, no default. `--session` and `--reason` are both
  required, and the message names the target session, its pid, and its last
  heartbeat age before acting.
- **`--reason` is scanned and capped BEFORE ANYTHING IS SIGNALLED**, at
  argument-parse time — not before it is *emitted*, which is what an earlier
  draft of this line said (review 2544 M2). The two orderings differ in the
  case that matters: the emit happens after the kill (see "Kill first, then
  emit" below), so a scan sitting there rejects a reason carrying a token
  only once the session is already dead — leaving a cross-session kill with
  no record, the exact outcome this plan exists to prevent. A refused
  `--reason` must cost nothing: exit non-zero, signal nobody. It is operator
  text that lands in `events.jsonl` `detail`, which atlas renders, and
  **The refusal names the RULE and never the CONTENT** (review 2554 M2). A
  message like `--reason matched github-pat` is actionable; one that quotes the
  matched span reprints the credential into a terminal, a scrollback and very
  likely a transcript — which is the leak the scan exists to stop, moved three
  lines later. Specifically: **do not implement this as an argparse `type=`
  validator.** `argparse` formats a `ValueError` from `type=` as
  `argument --reason: invalid ... value: '<the string>'`, echoing the whole
  reason including the token, before this code sees it. Parse the argument
  plainly, then scan it, then refuse.
  `fleet-emit` never inspects `detail` by design. This repo already decided
  this question for a short operator-typed field: `fleetlib.validate_cr`
  scans `intent`, `patch` and even `target` against
  `config/secret-patterns.conf` and caps their sizes, commented "atlas renders
  this tree". Row 19 will feed this field from a web form, and "hung after it
  echoed ghp_…" is the shape. Same `_content_rules()`, same cap.
- **Two residual holes, named rather than papered over.** 0012's hook exits 0
  having written nothing when the fleet tree is unwritable. A `/clear` during
  such a window leaves the old sid's binding alive (pid live, lstart matching,
  single binding) and the new sid unbound — so every guard here passes and a
  kill on the old sid hits the operator's live session. No ledger evidence
  distinguishes it. **It is unmitigated, and the mitigation this plan
  previously named does not exist**: 0012's `bind.log` lives inside the fleet
  tree, so in the one case this is about — that tree unwritable — no log line
  is written either, and the new sid's `hb` (same tree) is never touched. There
  is no signal for row 19 to render. 0012 now adds a channel outside the tree,
  which narrows the window without closing it; row 19 must not be designed as
  though a bind failure is always visible.
  Second: the self-target refusal shares the attribution walk's reparenting
  blind spot — `nohup fleet-pkill --session S … &` from session S has no Claude
  ancestor, so the check cannot fire and the killer records `unattributed`.
  Cooperative-strength, like everything else here.
- **Claim only what the design can prove.** Nothing in this code path triggers
  itself — that is the property, and it is worth stating. "Human-triggered"
  is not: an agent can run this from a Bash call, which is why the killer
  attribution above exists rather than a claim that the caller is a person.
- **Never act on staleness.** SPEC Principle 4, and the reason `fleet-watch`
  surfaces an orphaned orchestrator and *stops* rather than respawning. A
  heartbeat age is displayed as evidence for a human; nothing in this code may
  branch on it. No `--if-idle`, no timeout, no sweep. If a future row wants
  automated reaping it needs its own ADR and its own argument.
- **Refuse a pid that is not in the ledger.** No fallback to matching by
  command line when the binding is absent — an unbound session is a session
  this verb has nothing to say about. The failure mode of a fallback is killing
  a same-named process belonging to someone else, which is the 2026-08-17 shape
  with extra steps.
- **Refuse on a start-time mismatch, and say the pid was reused.** Do not
  prune-and-continue: `_registered()` prunes mismatches because it is
  *filtering* a kill set, but here the mismatch is the whole answer and the
  human needs to see it.
- **SIGTERM only. No `-9`, not behind a flag.** A hung Claude session holding a
  lease should get the chance to run its exit path; a `-9` escape hatch will be
  reached for reflexively and then always. `kill -9` by hand remains the human
  escape, outside the ledger, as `simctl` is for sims.
- **The emit is not optional and not best-effort-silent.** If the event cannot
  be written, say so loudly on stderr — an unrecorded cross-session kill is the
  exact thing this plan exists to prevent. Kill first, then emit: a ledger
  failure must not become a reason the stuck session survives. **This is
  about the ledger being unwritable, never about the reason text** — the
  content scan ran at parse time and a bad reason never reached this point. **That case gets
  its own exit code (3): killed-but-unrecorded is neither success nor failure,
  and row 19's surface will branch on it.**
- **Render `sessions/<sid>/contested` when 0012 has written one** (review 2544
  M1). 0012 creates that file for exactly this consumer: a sid whose binding is
  claimed by two live hosts. Killing on a contested binding can signal the wrong
  process, and this tool is the one place a human decides. It goes in the
  pre-action message beside the pid and heartbeat age — *shown*, never acted on,
  because which of the two is right is not derivable here. Absent means
  uncontested; unreadable is reported, not assumed to be absent.
- **Do not touch the target's leases.** Killing a process does not release what
  it held; a dead session's lease keeps blocking until takeover or release, on
  purpose (Principle 4, and the pre-push hook depends on it). `fleet-claim
  --takeover` is the separate, deliberate verb.
- **The ownership proof stays cooperative-strength.** The descendant walk parses
  `ps` text and a same-user process can spoof rows. That bound is documented in
  `fleet-pkill` already and `--session` does not narrow it — say so rather than
  letting a ledger-backed flag read as stronger than it is.

## 4. Definition of done
- `--session <sid>` TERMs the pid named in `sessions/<sid>/host`; a stubbed
  `kill` records the signal.
- Refuses, with a distinct message and non-zero exit, for each of: unknown sid,
  sid present but no host binding, a malformed `host` file, pid dead, pid alive
  with a mismatched start time, **and the target pid bound under two sids**.
- **`/clear` decoy case:** an old sid whose `host` names a pid now serving a
  new sid is refused, not killed — the case where every other guard passes.
- **Self-target:** `--session` naming a sid whose pid is the caller's ancestor
  is refused before anything is signalled.
- Heartbeat age renders when there is **no `hb` file at all** — which is every
  session on this host today, the Stop hook not being installed — without
  throwing and without printing an age that implies zero.
- Killer attribution: a caller with a Claude ancestor records that session; an
  ancestor-free caller records `unattributed`; `--killer` overrides and sets
  `killer-basis: explicit`. A reparented (launchd-parented) caller is asserted
  explicitly, since that is the shape the ancestry walk cannot reach.
- A successful kill whose emit fails exits 3, distinctly from both success and
  a refusal.
- `--reason` absent is a usage error before anything is signalled.
- A `session-killed` event lands in the log with sid, pid, killer, reason —
  and `fleet-emit` accepts the type, asserted by a test that goes through
  `EVENT_TYPES` rather than around it.
- `fleet-events --type session-killed` returns it, and a test asserts
  `fleet-emit`'s and `fleet-events`' `EVENT_TYPES` are **equal** — which fails
  today on the three `plan-*` types and must be fixed in the same lane.
- With an unwritable event log the kill still happens and the failure is
  reported non-silently.
- Existing `fleet-pkill` behaviour (register, substring, ownership refusal) is
  unchanged — the current test file passes untouched — **and** a bound host pid
  is still not a substring target (0012's regression test still passes).
- Target's lease files are byte-identical before and after.

## 5. Handoff
Record what a real hung session looked like when it was killed — whether TERM
was enough, and whether the lease it left behind made the next session's push
refuse. That second question decides whether a takeover prompt belongs in the
surface that calls this.

## 6. Resources
- lease: paths `bin/fleet-pkill`, `bin/fleet-emit`, `bin/fleet-events`,
  `bin/fleetlib.py`, `SPEC.md`, `docs/enforcement.md`,
  `tests/test_pkill_session.py` — `fleetlib` is shared with 0012 and 0013
- sequenced AFTER 0012 (shares `docs/enforcement.md`, and depends on the host
  binding existing); nothing reads `depends_on` today, so do not dispatch the
  two concurrently.
