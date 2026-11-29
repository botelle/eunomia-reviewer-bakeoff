---
id: 0012-session-pid-binding
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-bind", "bin/fleetlib.py", "docs/enforcement.md", "tests/test_bind.py", "plans/0012-session-pid-binding.md"]
depends_on: [0005-heartbeat]
---

# A session's pid is knowable from the ledger

## 1. Goal
Given a **Claude Code session UUID**, the ledger can name the OS process
running it — so that something other than that session's own shell can act on
it.

**Which namespace, precisely.** `host` is keyed by the `session_id` the hook
receives, which is the Claude Code UUID. That is *not* always the ledger's
holder id: `fleet-watch:734` already assigns `orch-<slug>-<hex>` as the holder
for a dispatched orchestrator, and a launch preamble may set any id `_SID_RE`
accepts. So for exactly the sessions most likely to hang unattended, the lease
says holder `orch-…` while the binding lives under an unrelated UUID, and
`fleet-pkill --session orch-…` refuses with "no host binding". That fails
closed, which is the right direction, but it means **the holder → pid join is a
separate and currently unsolved step** — row 19 must not be designed as though
a lease holder id can be handed to `--session`.

Today nothing records the mapping. `fleet.db`'s `session` table is derived from
transcripts (no pid column, up to 120 s stale), and `~/dev/.fleet/` has no
`sessions/` tree at all because leases have never armed. `fleet-pkill` can
already prove ownership of a pid, but only for pids the *calling* session
registered at spawn time — a session cannot register itself, because at spawn
time there is nobody to run the command.

## 2. Deliverables

**`bin/fleet-bind`** — a `SessionStart` hook. Reads the hook's JSON on stdin
for `session_id` (hooks do not inherit shell exports — the `fleet-heartbeat`
lesson), resolves the Claude Code process by walking up its own ancestry, and
writes `sessions/<sid>/host` — a **single file**, not a directory — holding the
pid and that process's start time as reported by `fleet-pkill._lstart()`.

**And one binding per process, fleet-wide.** `/clear` starts a *new* session
(new `session_id`) and interactive `/resume` switches sid — both inside the
**same process**. Each fires `SessionStart`, so the new sid gets a `host` file
while `sessions/<old-sid>/host` still names that same pid with a start time
that is still, correctly, matching. Nothing prunes it. The old sid's `hb` stops
advancing, because the Stop hook now carries the new sid — so on row 19 the old
sid renders as a live pid with a growing heartbeat age, which is precisely the
"hung session" shape. `fleet-pkill --session <old-sid>` then passes every one
of 0014's refusals (sid known, host present, pid alive, lstart matches) and
TERMs the process serving the operator's *live* session, while the log records
a correct kill. The lstart guard defends against pid reuse; it cannot see
session turnover inside one pid.

The invariant that fixes it: **a process serves one session at a time.**
`fleet-bind` removes any other `sessions/*/host` whose content equals the
`(pid, lstart)` it is writing. 0014 carries the other half.

**And the converse, which is a different rule: a session is served by one
process at a time.** Claude Code does not lock a session against a second
`--resume`, and the realistic trigger is precisely the hung-session workflow —
the operator opens a fresh terminal and runs `claude --resume <sid>` to see
what the stuck session was doing. A blind overwrite rebinds `<sid>` to the new
pid: the hung process becomes unbound and invisible to row 19, while
`fleet-pkill --session <sid>` passes every 0014 guard and TERMs the operator's
*fresh resume window*, logs a correct kill, and leaves the hung process holding
its lease.

So `fleet-bind` **refuses to overwrite a binding whose recorded `(pid, lstart)`
is still live**, logs the refusal, and leaves the new session unbound — row 19
renders it as unbound, which is true.

**But prune FIRST, then decide.** The refusal must not skip the pruning step, or
it produces the decoy from the other side. Trace it: the operator is in live
session A served by process P (binding `A→P`) and runs `/resume B`, where B is
the hung session on live process Q. `SessionStart(B, resume)` fires *inside P*.
The refusal fires — and `A→P` is left standing while P now serves B. A's
heartbeat stops advancing, so A renders as a live pid with a growing heartbeat
age, and `fleet-pkill --session A` passes every 0014 guard and TERMs the
operator's live window. The hook's own `(pid, lstart)` is evidence regardless of what it decides about
writing. So: prune every `sessions/*/host` equal to the hook's own pair, then
decide whether to write. A refusal then leaves the process unbound under *any*
sid, which is the true statement. That closes the wrong-kill, and it also makes
the `compact` case fall out cleanly — the session's own binding is pruned and
then rewritten — where a bare refusal rule would have needed a special case.

**A second consequence of the same input, which prune-first does NOT fix.**
Walk the fixed hook through it: prune removes `A→P`, `B→Q` is live so the write
is refused, and the end state is P unbound with `B→Q` standing — while the Stop
hook *in P* still touches B's `hb`. So B shows a live pid and a fresh heartbeat
while the pid it is bound to is the genuinely hung Q: **the hung session renders
healthy**, and nothing here changes that.

The cause is that liveness and identity are keyed at different moments by
different mechanisms — `hb` by whichever sid the Stop hook carries now, `host`
by the sid `SessionStart` saw.

**But the hook can record it, and this plan does.** At `SessionStart(B, resume)`
inside P the hook holds *both* sides at one instant: its own `(P, lstart_P)`,
the existing `(Q, lstart_Q)` it just probed and found live, and `source=resume`.
That IS the disagreement, observed in one process. So on refusal the hook writes
`sessions/<sid>/contested` — a sibling file, not a `host/` directory, so the
one-file rule and the no-lease/no-event boundaries are untouched — holding the
refused `(pid, lstart, source)`.

**And it is cleared the moment it stops being true**, or it becomes the stale
record it exists to expose. Two ways it goes stale, both from this plan's own
scenario: the operator kills Q, a later `compact` in P writes `B→P`, and a
surviving `contested` would claim "bound to P, also served by live P". Or the
operator `/clear`s in P into sid C, leaving B with `host=Q` and `contested=P`
while P serves C. So: **the hook deletes `sessions/<sid>/contested` whenever it
writes that sid's `host`, whenever the contested pair is no longer live, and —
on every `SessionStart`, for every sid — whenever the contested record names
*this* process.** A reader that finds one has to be able to trust it.

**That third rule is not redundant, and review 2547 M1 is why it is here.** The
first two do not clear the `/clear` case this plan names two paragraphs up.
Walk it: the operator `/clear`s in P into sid C, leaving B with `host=Q` and
`contested=P`. Rule one asks whether the hook wrote B's `host` — it wrote C's,
so no. Rule two asks whether the contested pair is still live — P is very much
alive, it is serving C — so no. B keeps a record claiming it is also served by
live P, which stopped being true the moment P moved to C, and nothing ever
clears it. The staleness the record exists to expose becomes the record's own
failure mode.

The sweep is cheap and bounded: the hook already knows its own `(pid, lstart)`,
and it walks `sessions/` once at start. It is the only rule that can clear a
record belonging to a sid this process is no longer serving, because it is the
only one keyed on the *claimant* rather than on the subject.

**The consumer is named here, before 0014 is dispatched.** Otherwise 0012's
implementer writes a file 0014's implementer never reads, row 19 has nothing to
render, and the hung session goes on looking healthy — the outcome this record
exists to prevent. Row 19 is tiphys, which calls 16–18 and reimplements nothing,
and `fleet-bind` is a hook with no read verb, so the reader must be 0014:
**`fleet-pkill --session` displays `contested` beside `host` and the heartbeat
age**, so "bound to Q, also served by live P since T" is what an operator sees
before deciding. That belongs to 0014's lane, which §6 already sequences after
this one — writing the requirement down is what keeps it from being discovered
later by its absence.

**Why not the obvious alternative.** Having the heartbeat record the pid that
touched it looks simpler and is worse on two counts. `SPEC.md:123–124` says the
mtime *is* the liveness record, so giving `hb` content is a SPEC change, and it
would pull the ancestry walk into a per-turn hook. And off-opshost the heartbeat
rides ssh (`bin/fleet-heartbeat:91–131`), so a laptop's pid would land in opshost's
`hb` — the exact cross-host garbage this plan's own HOST-LOCAL boundary
forbids. The in-lane record above avoids both.

Row 19 still must not present a fresh heartbeat as proof that the bound process
is the one doing the work — but now it has something to show instead.

Fail closed — an unbound session cannot be killed by this
verb, a wrongly-bound one can.

One file per session, because `SessionStart` fires on
`startup|resume|clear|compact|fork`: a
directory would accumulate `host/<oldpid>` beside `host/<newpid>` across a
resume, nothing would prune it, and 0014's "read the host binding" would have
to pick between them. An `iterdir()` that picks the stale one refuses with
"pid dead" while the live session it was meant to reach keeps running — and the
operator falls back to `kill -9` by hand, outside the ledger, which is the
outcome 0014 exists to prevent. Rewriting one file is the whole fix.

**The `host/` directory is deliberately NOT `pids/`.** `fleet-pkill`'s
`cmd_kill` builds its kill set from `_registered(sid)`, which reads
`sessions/<sid>/pids/`, and discards only `me` and `shell`
(`bin/fleet-pkill:190–192`). Writing the session's own Claude process into
`pids/` would make it a legitimate substring target from inside that very
session: the live command line here is
`claude -p --model claude-fable-5-1 --output-format text --allowed-tools …`,
so `fleet-pkill claude` — or `model`, or `text`, or `Bash` — would TERM the
session mid-task, leases still held, and the substring path emits no event so
nothing would record it. Same content, same `_lstart` comparison, one shared
guard helper; a different directory, because the two records answer different
questions ("what did I spawn" vs "what am I").

**Ancestry resolution: the NEAREST matching ancestor, and stop there.** Walk up
from `getppid()`, bounded (≤8 hops, stop at pid 1), matching the **exact
executable basename**; take the first match and stop. Record nothing if no
ancestor matches.

Two traps, both live on this host:

- A "command contains `claude`" rule matches the intervening
  `/bin/zsh -c source ~/.claude/shell-snapshots/…` shell, which exits
  immediately — the record is dead on arrival. Match the basename, not the
  command line.
- **Ancestries routinely contain more than one match.** Measured 2026-09-06
  from a Bash tool call in a desktop session: `zsh(22450) → claude(67731) →
  disclaimer(67730) → Claude(80803)`. A `claude -p` reviewer or
  orchestrator-spawned implementer adds a third. Collecting all matches and
  taking the last, or walking to the top, binds the **inner** session's sid to
  the **outer** process's pid — with the outer process's genuine start time, so
  0014's lstart guard passes and `fleet-pkill --session <inner-sid>` TERMs the
  operator's desktop session while the event log records a correct kill.
  Nearest-match-wins is the property that prevents this.
- Note the basenames differ only in case (`claude` the CLI, `Claude` the
  desktop app). Match case-sensitively and name which one is the target.

**`docs/enforcement.md`** gains a section on the binding: what it records, why
`host/` is separate from `pids/`, and the install line for
`~/.claude/settings.json`.

## 3. Boundaries

- **Print nothing on stdout.** A `SessionStart` hook's stdout is injected into
  the session's context. A debug line here is not noise, it is a prompt — and
  a token or path printed once lands in every transcript that session writes.
  Failures append to `<fleet>/bind.log` when that is writable, exactly as
  `fleet-heartbeat` does with its own — **plus a channel outside the fleet
  tree**, because the failure that matters most is the tree being unwritable,
  and a log inside it then records nothing. Reuse the ntfy push
  `fleet-leak-watch` already uses (the condition, never a value), or a file
  under `~/Library/Logs`. Same never-print-to-stdout rule.
- **Always exit 0.** Same contract as the heartbeat: a binding failure is
  telemetry lost, never a session lost. A hook that can refuse to start a
  session is a hook that will eventually refuse to start every session.
- **Do not write into `sessions/<sid>/pids/`** — see the deliverable above. If
  a later change makes `cmd_kill` read `host` too, that is a decision with an
  argument, not a convenience.
- **`host` is one file and stays one file.** A resume must overwrite it, not
  add beside it. If a future need genuinely wants N host records, it needs a
  rule for which one 0014 acts on, written down before the directory exists.
- **The binding is HOST-LOCAL; an off-opshost session binds nothing.** `SPEC.md`
  §Session identity: hosts other than opshost do not mount the ledger and their
  `fleet-*` calls shell to opshost — and `fleet-heartbeat`, which this plan tells
  the implementer to mirror, has exactly such an `EUNOMIA_LEDGER_HOST` ssh
  path. Mirroring it here would write a laptop's `(pid, lstart)` into opshost's
  `sessions/<sid>/host`, where 0014 evaluates it against **opshost's** process
  table: a misleading "pid dead" or "pid was reused" refusal, and row 19
  rendering a foreign pid as live whenever opshost happens to hold that number. A
  pid without a host is not a valid record in a ledger with cross-host writers.
  The hook does not take the ssh path.
- **The ancestry walk lives in `bin/fleetlib.py`, not in the hook.** 0014 needs
  the same walk at kill time, and importing a `SessionStart` hook script from a
  kill path is how a hook's side effects end up running where nobody expects
  them. **`_lstart()` is COPIED there under this plan's lease, and 0014
  retires the original under its own** — a move would edit `bin/fleet-pkill`,
  which is 0014's lease, not this one's. It currently lives there, and "reuse `fleet-pkill._lstart()`" literally
  instructs the mirror-image mistake: a `SessionStart` hook importing a kill
  CLI. Side-effect-free today; a shared home is what keeps it that way.
- **Reuse the record's *content* format exactly.** The start time is what makes
  the record survive pid reuse; `_lstart()` and the comparison it feeds are
  already written and tested, and a second stringification of process start
  time is a second thing to get wrong.
- **Do not write leases, and do not emit events.** Binding is not claiming.
  A session that has a pid recorded has asserted nothing about what it is
  working on, and the ledger must not imply otherwise.
- **There is exactly one binding per session, not one per subagent.**
  `SPEC.md` §Session identity: subagents inherit the parent's id and a lease is
  held by a session, not a subagent. Do not invent per-subagent records, and do
  not write a test for a case the identity model does not produce.
- **Do not use `EUNOMIA_SESSION` as a fallback identity.** For the heartbeat
  that fallback is harmless (a touch on the wrong file loses telemetry). Here
  it would bind a pid under an identity the hook did not actually observe, and
  a later `fleet-pkill --session` would kill the wrong process on that record's
  authority. No stdin `session_id`, no binding.
- **`_SID_RE` is not optional.** The sid becomes a path segment; the existing
  validator (leading alphanumeric, rejecting `.`/`..` and trailing newlines) is
  reused verbatim, not re-derived.

## 4. Definition of done
- Hook fed a synthetic `SessionStart` JSON writes `sessions/<sid>/host` holding
  the resolved pid and its `_lstart(pid)`.
- **Nested-ancestry case:** with two matching ancestors in the chain, the
  NEARER pid is recorded. Asserted with the measured shape above, not a
  two-process synthetic.
- **Resume case:** a second `SessionStart` for the same sid with a different
  pid leaves exactly one `host` file, naming the new pid.
- **`--resume` case:** a `SessionStart` for a sid already bound to a
  still-LIVE pid does NOT overwrite; the refusal is logged and the new session
  is left unbound.
- **`--resume` from a BOUND session:** the caller's own sid loses its binding
  even though the write was refused — asserted, because this is the case where
  a refusal that skipped pruning would leave a live-pid decoy behind. The same
  test asserts the refusal wrote `sessions/<sid>/contested` naming the refused
  `(pid, lstart, source)`, **and that a later `SessionStart` writing that sid's
  `host` removes it** — a record outliving its truth is the staleness this plan
  is about — the disagreement the hook observed, recorded rather
  than left for a reader to infer from a heartbeat that lies. Asserted against the live-pid case specifically, since the
  dead-pid case must still overwrite.
- **`/clear` case:** a `SessionStart` for a NEW sid naming a pid already bound
  to an old sid leaves exactly one binding fleet-wide — the old sid's `host` is
  gone. Without this the old sid is a live-pid/stale-heartbeat decoy.
- **Regression test for the self-kill path:** with a binding present, a
  `fleet-pkill <substring>` matching the bound process reports it as *not
  provably yours* and does not signal it.

  **The test only has teeth with `EUNOMIA_SESSION` set to the bound sid.**
  `_registered()` is gated on `_SID_RE.match(sid or "")` where `sid` is
  `EUNOMIA_SESSION` (`fleet-pkill:114,177`); with it unset — which 0014
  measured is the state of every agent session on this fleet — `_registered`
  returns the empty set no matter what is in `pids/`, so a naive test passes
  even after the record is moved there, masking the exact defect it exists to
  catch. Set the variable in the test, and record that the §2 self-kill
  scenario is reachable only in preamble'd sessions where the two ids
  coincide.
- Ancestry walk finds the Claude process across the intervening shell —
  asserted with the real argv shape. Note hooks are spawned via `sh -c`, so the
  hook's own ancestry has `sh`, while `/bin/zsh -c source ~/.claude/shell-
  snapshots/…` is the Bash *tool's* shape; the test must use the `sh -c` one; records nothing (exit 0, log line) when no ancestor matches;
  terminates at the hop bound with a cycle-shaped or pid-1 ancestry.
- Malformed stdin, absent `session_id`, an sid failing `_SID_RE`, and an
  unwritable fleet tree each exit 0 having written nothing to stdout/stderr.
- Live check: with the hook installed, starting a session creates the file and
  `ps -p <pid>` is that session's Claude process, not a shell.

## 5. Handoff
Record the executable-match rule that actually worked and what it had to
tolerate (wrapper scripts, a renamed binary, a resumed session). That rule is
the transferable part; the file that changed is not.

## 6. Resources
- lease: paths `bin/fleet-bind`, `bin/fleetlib.py`, `docs/enforcement.md`,
  `tests/test_bind.py` — `fleetlib` is shared with 0013 and 0014, so all three
  are sequenced, not concurrent (ROADMAP rows 16–19)
- sequenced BEFORE 0014, which also edits `docs/enforcement.md`; nothing reads
  `depends_on` today, so do not dispatch the two concurrently.
