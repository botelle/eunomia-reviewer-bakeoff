---
id: 0004-plan-dispatcher
status: done
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-watch", "bin/orchestrator", "bin/orchestrator-prompt.md", "bin/reviewer-contract.md", "tests/test_fleet_watch.py", "tests/test_orchestrator.py", "docs/plan-dispatch.md"]
depends_on: [0002-fleet-emit-events, external:fleet-claim, external:oracle-route, external:intake-plan-ingress, external:spec-event-types]
---

# Plan dispatcher v2 — merge is ignition; a per-feature orchestrator owns the loop

## 1. Goal
A feature can be requested from anywhere and driven to a reviewed, ready-to-merge PR
by a headless orchestrator, with the human steering entirely from Minos — approving
plans, answering the orchestrator in PR comments, and merging. No interactive session
stays open, and the request itself can never cause execution.

## 2. Deliverables

**Ingress (intakebot — `operator/requests-intake`, vaulthost:8787; separate PR and its own plan
in that repo, since the session implementing intakebot will never read this file).**
`POST /plan` behind the existing Cloudflare tunnel + Access. Intakebot validates with
`fleet-plan lint` and opens a **plan PR** on the target repo — an epic `Plan.MD` is
welcome, but each feature is its own `plans/NNNN-slug.md` so each has its own paths
(lane disjointness), its own status, and its own merge. Intakebot never pushes `main`.
intakebot is the host because **Forgejo is airgapped from outside** — a `git push` from a
laptop off-LAN cannot reach it; intakebot already straddles the boundary.

**Whatever forge identity intakebot opens plan PRs under must be added to
`reviewable_authors` (plan 0026 §2), and must NOT be added to
`FLEET_IMPLEMENTER_UIDS`.** Two different sets, and each half of that sentence has its
own failure. Plan 0015's ignition gate requires an `APPROVED` review whose `commit_id`
is the merged plan PR's head, so an author the review queue skips is a plan that can
never ignite — silently, with an empty queue that looks healthy. And the implementer
set is what marks a plan *dispatched*: a plan-PR author inside it would mark every plan
dispatched at the moment it was filed. intakebot holds an `issue:write` token today and
opens no pull requests at all, so this costs nothing until the ingress ships — which is
also why it is written here rather than only in 0026, whose reader is not the person
implementing intakebot.

**Watcher (`bin/fleet-watch`, this repo, launchd on `opshost`; see §6).** One poll cycle:
scan allowlisted, branch-protected repos **on `main` only** for feature plans that are
`status: ready` with **no implbot-authored PR of any state carrying `Plan: <id>`**,
and spawn one orchestrator per such plan, up to the concurrency cap. The cap's source
of truth is the watcher's own config constant plus its `service` lease — one watcher,
one cap, no second scheduler. The watcher stays mechanical: it never edits repos,
never talks to models, only spawns and emits events.

**Orchestrator = a deterministic wrapper around a judgment core.** This is the
plan's central structural rule: **every guarantee lives in `bin/orchestrator`
(code), and only judgment lives in `bin/orchestrator-prompt.md` (prompt).** The
wrapper runs the loop below and invokes headless `claude -p --model opus` for the
judgment steps; the prompt cannot override what the wrapper refuses to do. An
earlier draft of this plan put the freeze, the comment filter, and the
approval-block in prompt text — in a plan that itself carries the boundary "text is
not a guarantee."

Wrapper-enforced (deterministic, testable without a model):
- lease claim + heartbeat for the whole run;
- the comment protocol (below): author check by **Forgejo numeric user id**, the
  ack ledger, oldest-first ordering;
- the branch **freeze** after revbot approval (any push intent post-approval
  is refused by the wrapper, not declined by the prompt);
- verification that the implementer's PR exists, carries `Plan: <id>`, and flips
  the plan's `status:` to `done` in its diff;
- **construction of the implementer's prompt**: a fixed template concatenated with
  the merged plan file **verbatim** — copying is deterministic, so the plan's most
  load-bearing guarantee (the Boundaries reaching the implementer intact) is
  performed by code, not entrusted to model compliance;
- `MAX_ITERATIONS` (default 3) and the budget slice; on either bound: structured
  failure comment, failure event, notify, lease release, exit;
- **no Forgejo approval is ever posted** — the wrapper simply has no code path
  that calls the review-approval API (and Forgejo structurally refuses an author
  approving its own PR besides);
- the secrecy filter on everything written to the thread (below).

Prompt-owned (judgment): interpreting review findings; deciding what an instruction
comment asks for; composing the fix-round guidance; drafting the DoD-verified
summary (minus its provenance line, which the wrapper appends).

**Reviewer contract (`bin/reviewer-contract.md`, versioned here).** The reviewer's
prompt is **fixed text, parameterized only by structured facts** — repo, PR number,
head SHA, and the path of the human-merged plan file. The orchestrator supplies
those four values and nothing else: no free-form framing, no per-feature emphasis.
Reason: the orchestrator is graded on "revbot approved," so letting it author
the review mandate lets it steer the reviewer away from its own weak spots without
ever touching the reviewer token. Coder≠reviewer has to hold at the *mandate* level,
not just the credential level. Changing the contract is a PR to this repo, reviewed
like anything else.

**The command channel is the PR, with an ack protocol.** Disposability requires a
successor to re-read the whole thread, so instructions must be *consumable*:
- Actionable = comments authored by the operator's **numeric Forgejo user id**, not yet
  acknowledged, processed in ascending **comment id** order (ids are immutable;
  timestamps move when comments are edited).
- The orchestrator acknowledges each instruction by replying with the comment's id
  (`Ack: #<comment-id>`); the ack ledger **is** the thread, so a successor
  reconstructs consumed-vs-pending by reading it.
- An **edit to an already-acked comment is not an instruction** — this also closes
  the injected-edit vector, since an edited old comment stays consumed. **Deleting
  an ack re-arms its instruction, by design**: only the operator and admins can delete
  comments here, so ack-deletion is defined as the explicit human gesture for
  "run that instruction again," not defended against as an attack.
- Comments from any other author are quoted in the orchestrator's reply as data,
  explicitly not acted on. Today only the operator and the bots can comment here; the
  boundary is written for the day that changes.

**Loop and lifetime.** Implementer runs oracle-routed (`zone`/`tier` read once from
the merged plan) in a fresh worktree with `acceptEdits` confined to it (*neither
`acceptEdits` nor a `Bash(git:*)` allowlist actually confines a session — corrected
in `0010-implementer-session` §3*); the session
opens the PR as implbot; wrapper verifies marker + status-flip; reviewer dispatched
under the fixed contract; findings→fix→re-review, bounded; then the DoD-verified
comment (the wrapper appends `Orchestrator-provenance: model=<model>;
commissioned-implementation=yes` to it — the line is wrapper-emitted, not
prompt-remembered) and notify.

**The wrapper does not exit at DoD-verified.** the operator usually arrives *after*
revbot approves, so the steward phase is the common case, not an epilogue: the
wrapper stays alive — heartbeating its lease, polling comments, invoking the
judgment core only when an instruction arrives — until the marked PR reaches a
terminal state (merged or closed). Idle stewarding costs nothing: it is a Python
loop, not a model session. Then release and exit.

**Death and respawn.** If the wrapper dies at any phase, its lease expires by
heartbeat and the watcher — which never respawns on its own, since acting on
staleness is exactly what `SPEC.md` Principle 4 forbids automation — notifies via
ntfy ("orchestrator dead, PR #N open"). Respawn is a **human act with an automated
hand**: a `operator` comment `respawn` on the marked PR is an explicit instruction
the watcher scans for, and only then does it spawn a successor, which reconstructs
consumed-vs-pending from the thread's ack ledger.

**After approval, the freeze — and the common case, traced.** the operator usually looks
*after* revbot approves, so a `operator` comment arriving on a frozen branch is
the normal path, not an edge:
- Default: the orchestrator acknowledges, opens a **follow-up branch and PR
  without the `Plan:` marker** — branched from the original branch (its fix depends
  on the original's changes), targeting `main`, body carrying `Follows: <original
  PR>` so the merge order is legible in Minos. The follow-up runs the same
  review loop, drawing on the same feature's iteration and budget ledger (posted in
  the thread, so a successor can reconstruct it). The approved PR stays frozen for
  the operator to merge first. Dedupe and the status-flip binding stay intact because the
  marked PR is untouched.
- Explicit override: if the instruction says **`unfreeze`**, the wrapper grants one
  **fix round**: pushes are permitted again (a failed push does not spend the
  grant), the first successful push knowingly dismisses the approval (dismiss-stale
  doing its job), the loop re-enters review, and the branch **re-freezes on the
  next approval**. The invariant is not "one push" — it is: **pushes are refused
  whenever an approval stands at the branch head.** Each `unfreeze` costs one
  iteration against `MAX_ITERATIONS`. The choice between follow-up and unfreeze is
  the operator's, made in the comment; the orchestrator never unfreezes on its own
  judgment.

**What the thread may never contain.** SPEC Principle 6 applies to PR comments
exactly as to the fleet tree: no secret material, ever. Failure comments carry
structured facts — exit codes, test names, file paths, iteration count — never raw
session output (the CF-leak class rode exactly such a dump). Full transcripts stay
on cihost; the comment names their path.

**Events.** `plan-dispatched`, `plan-done`, `plan-failed` are **new event types**,
which the SPEC defines as a closed set — so this plan depends on a small SPEC PR
adding them (`external:spec-event-types`); the watcher and wrapper emit only types
the SPEC names.

**Notify** = the existing ntfy path (Kuma → `Fleet-ops` topic → phone), the same
channel the bus failwatch uses; "surfaced" means a push notification, not a log line.

**`docs/plan-dispatch.md`** — the loop, its failure modes, and how to tell it is
actually working (the shape of `agent-bus/RUNBOOK.md`, which exists because this
loop's failures are invisible by default).

### Rollout
1. **Single-feature mode** (cap = 1): prove ignition → orchestrate → comment-steer →
   DoD → merge on one real feature end to end.
2. Raise the cap only after: one feature has round-tripped a `operator` comment
   instruction (acked, acted on), one has survived an orchestrator death (successor
   reconstructed consumed-vs-pending from the thread), and one has hit a bound and
   surfaced via ntfy.
3. Batch mode — then in-flight awareness and lane disjointness carry the load, and
   the 2026-08-17 postmortem's classes are the regression checklist. In-flight
   awareness (open marked PRs, leases, event tail) is for **avoiding collisions**
   — e.g. declining to touch a file another feature's lease covers — never for
   scheduling; scheduling is the watcher's cap, full stop.

## 3. Boundaries

*Carried from v1 (all still load-bearing):*

- **The watcher scans `main` only; a plan on an unmerged branch is invisible
  regardless of its `status:`.** Reachability on `main` is the authorisation — lint
  is a validity check, not an authorisation check — and only a human merge produces
  it. Merging a feature's plan file is therefore also the **ignition**; no separate
  arm step exists.
- **`main` must be branch-protected on every allowlisted repo, intakebot's credential
  unable to push it, and the watcher verifies protection at scan time**, refusing an
  unprotected repo.
- **Do not trust `Cf-Access-Authenticated-User-Email`** (forgeable LAN-side; the app
  binds 0.0.0.0) and **do not reuse `products_for()`** for plan submission — partner
  product scoping, default-allow for unmapped emails; a plan is a request to run
  code on cihost. The operator-only, own credential, checked server-side.
- **No contents-API writes; git over ssh, verified by re-read from the branch tip.**
  Contents-API pushes have silently dropped files; exit 0 is not evidence.
- **Dedupe on Forgejo, count implbot-authored PRs in any state, marker reserved for
  work PRs** — intakebot never emits `Plan: <id>`. A closed work PR does **not** re-arm
  the plan: rejection is a human decision (`abandoned`, or re-file under a new id).
- **The `status: done` flip rides in the implementer's marked PR** (a plan's own
  file is implicitly in-lane); no automation writes a plan file directly.
- **`zone`/`tier` are read once from the merged file before any session starts.**
- **Ask oracle for routing and verify the answer was honoured**; never re-implement
  the zone rule locally (`ROUTING.md` §3 — `private` never reaches a cloud backend).
  *Superseded for the implementer runner by `0010-implementer-session` §3: oracle
  has no surface naming an agentic harness, so there is no answer to honour about
  which runner to spawn. The drift this boundary guards against is handled there by
  a single `local` flag asserted against `ROUTING.md` in a test. Unchanged for
  completion routing.*
- **A failed dispatch leaves the plan `ready`, emits `plan-failed`, and notifies via
  ntfy** — skip-on-fail hid the bus's nightly failures for days.
- **Only allowlisted repos are dispatched**; an unlisted target is refused, nothing
  cloned.

*New in v2:*

- **Guarantees live in the wrapper, judgment in the prompt.** Any rule phrased as
  "the orchestrator must/never" in this plan is implemented in `bin/orchestrator`
  and covered by `tests/test_orchestrator.py` against stubs — not restated in the
  prompt and hoped for. The prompt file contains no enforcement language at all, so
  a drifted prompt cannot masquerade as a control.
- **The reviewer's mandate is fixed.** `bin/reviewer-contract.md` parameterized by
  exactly (repo, pr, sha, plan-path); the orchestrator cannot add, remove, or
  rephrase a word of it. The mandate-level version of coder≠reviewer.
- **Comment authorisation binds to the operator's numeric Forgejo user id, pinned as a
  reviewed config constant in this repo** — not resolved from the username at
  start (a rename could poison the resolution) and never compared by display name.
- **Instructions are consumed exactly once**, via the ack-by-comment-id protocol;
  edits to acked comments are inert. A successor reconstructs state from the thread
  and must not re-execute acked instructions — replay is the disposability
  boundary's failure mode, and the ack ledger is what closes it.
- **The orchestrator never posts a Forgejo approval and never touches the
  revbot token**; it speaks as implbot for everything on the author side. Its
  DoD comment carries the `Orchestrator-provenance:` line.
- **Post-approval pushes: follow-up PR by default; `unfreeze` only on the operator's
  explicit instruction**, which knowingly spends the approval and a fix iteration.
- **Nothing secret in the thread** — structured failure facts only; transcripts stay
  on cihost, named by path.
- **The orchestrator is disposable**: every decision that matters lands in the PR
  thread as it is made (the bakeoff lesson — the thread **is** the handoff); a
  successor resumes from Forgejo + the event log, never from session state.
- **Budget is advisory in v0 and says so**: the slice is checked against the fleet
  DB's per-session usage (the only meter that exists today); enforcement hardens
  when SPEC budget leases do. An advisory bound that trips still surfaces via ntfy
  and stops the loop — advisory describes the meter's authority, not the stop.

## 4. Definition of done

*(Eunomia half; the intakebot half verifies under its own plan. Orchestrator items run
`bin/orchestrator` against stubbed Forgejo/oracle/claude — the wrapper is code, so
these are ordinary pytest cases, not prompt evaluations.)*

- Watcher, repo with one `ready` plan: spawns exactly one orchestrator, emits
  `plan-dispatched`; run again while it lives → zero spawns. Two `ready` plans at
  cap 1 → one spawn; the second only after the first releases (fleet-claim stubbed
  with the same claim-or-refuse semantics `SPEC.md` §Grant flow defines — the stub
  is written from the SPEC, not from the implementation under test).
- Work PR opened then orchestrator exits → later watcher runs: zero spawns (marker,
  any state); close the work PR unmerged → still zero (no re-arm).
- A `ready` plan on an unmerged branch is never seen; an unprotected repo is refused
  at scan time; an unlisted repo is refused with nothing cloned.
- Wrapper: implementer PR missing marker or status-flip → `plan-failed`, plan stays
  `ready`, ntfy stub called.
- Wrapper: non-`operator`-uid comment → quoted, not acted on; `operator` comment →
  acted on and acked by id; **restart the wrapper mid-thread** → acked instructions
  are not re-executed; an edit to an acked comment changes nothing.
- Wrapper: `MAX_ITERATIONS` hit → structured failure comment (no raw output), lease
  released; while a stubbed approval stands at head, push attempts are refused;
  after an `unfreeze` instruction a failed push does not spend the grant, a
  successful push logs the approval-dismissal, and the branch re-freezes on the
  next stubbed approval.
- Wrapper: after DoD-verified it keeps stewarding — a later `operator` comment is
  acked and acted on; the wrapper exits only when the stubbed PR reports merged or
  closed.
- Watcher: an orphaned lease with an open marked PR → ntfy stub called, **zero
  spawns**; a `operator` `respawn` comment on that PR → exactly one successor
  spawned, which does not re-execute acked instructions.
- DoD comment carries `Orchestrator-provenance:`; the wrapper has no approval code
  path (asserted: the stub records zero approval API calls across the whole suite).
- `zone: private` never reaches a cloud backend; backend used matches oracle's
  answer (stubbed oracle).
- Secrecy filter: a planted token-shaped string in stubbed session output never
  appears in any thread comment (asserted against the stub's comment log).
- `python3 -m pytest tests/ -q` green.

## 5. Handoff

Record: why merge-is-ignition (no arm step, no status writer); the wrapper/prompt
split and which guarantees live where — with the reasoning, because "the prompt
seemed capable of following rules" is exactly the drift this split exists to stop;
why the reviewer contract is fixed and what would be lost if an orchestrator could
phrase it; the ack protocol and how a successor distinguishes consumed from pending;
the freeze default vs `unfreeze`, and that the choice is always the operator's; what may
never be written to a PR thread.

## 6. Resources

- lease: branch `feat/plan-dispatcher`, paths as in front matter. No sims.
- **Watcher on `opshost`**, a gui-domain LaunchAgent. Its single-instance guarantee
  is a **non-blocking `flock` on `locks/fleet-watch.lock` in the fleet tree**,
  not a lease: `_single_instance()` in `bin/fleet-watch` corrects the earlier
  "the cap's authority is this process plus its service lease" wording in terms —
  *"no service lease was ever assigned, so two watchers … could each compute
  `inflight` before either assigned and both dispatch the same plan"*. A
  `service` resource type does exist in `fleetlib`, and the watcher does not take
  one; what it does write is a `plan:`-prefixed **note** on an orchestrator's
  lease, which marks a dispatch slot and is a different mechanism again. An
  earlier draft of this section repeated the claim the code documents as false.
  This corrects "on cihost" as first written, which the merged
  `launchd/org.eunomia.fleet-watch.plist` already contradicts with "opshost only —
  the ledger host". Two reasons, both checked rather than assumed:
  - **The ledger is where the watcher's state lives, and it is on opshost.**
    `fleet-watch` loads `fleetlib` and emits through `fleet-emit`; both resolve
    `EUNOMIA_FLEET_DIR`, defaulting to `~/dev/.fleet`. That tree — `leases/`,
    `locks/`, `events.jsonl`, `sessions/` — exists on opshost and **does not exist
    on cihost** (verified 2026-09-07). Pointing a cihost watcher at its own
    would not share it: it would create a **second state root**, and a lease
    taken there serialises against nothing the rest of the fleet takes. The one
    thing the dispatch-slot lease exists to prevent — two orchestrators for one
    plan — is exactly what a disjoint ledger stops preventing.
  - **It must run as the logged-in user, not root** (decision 2026-09-01, in the
    plist). Verified file modes: **leases are `0600`** and **locks are `0644`**,
    both created by whichever uid runs the tool. So a root daemon leaves leases
    the operator cannot read *at all* and locks it cannot write — the operator's
    own `fleet-status` / `fleet-prepush` / `fleet-release` are then working
    against a ledger half-owned by root. That rules out the system-LaunchDaemon
    shape cihost's CI runner uses.

    An earlier draft said those three tools "hit `PermissionError` and skip with
    a warning". **That specific behaviour is not verified for any of them** and
    is not claimed here: `fleet-prepush`'s `OSError` handler is on `OWNERSHIP.yml`
    rather than on the ledger, and `fleet-release`'s handling was not established.
    What each tool does with a root-owned ledger is worth measuring before
    anyone relies on a particular failure shape.

  It also runs from the **pinned worktree** (`~/.local/share/pins/eunomia`), not
  `~/dev/eunomia`: the shared clone was observed on three different branches in
  one afternoon, and a scheduled job is the worst place for that.
- **Orchestrator host is NOT settled by the above, and *this section* stops
  claiming it is — while §2 and §3 still presume cihost in three places**
  (transcripts "stay on cihost, named by path" twice, and intakebot's boundary that
  "a plan is a request to run code on cihost"). Those are left standing
  deliberately: rewriting them would be *deciding* the question this bullet says
  is open, and they are the strongest existing argument for the cihost answer.
  Read them as the incumbent position, not as settled. The watcher is a ledger client; an orchestrator executes
  model-driven work in a worktree. Running that on `opshost` puts unattended
  execution of model output on the **identity host** — the separation
  agent-bus's ADR-0001 and ADR-0002 were written to establish, in the other
  direction. `cihost` is the compute tier and has verified subscription auth
  (2026-08-27). Spawning locally is the simpler build and may still be right;
  what is not acceptable is inheriting the answer from whichever document a
  reader opens first. Decide it explicitly before the first unattended run.
- **opshost is a laptop, and nothing here accounts for that.** A `StartInterval`
  agent does not run while the host sleeps or travels, and it does not announce
  the gap. A plan merged `ready` on a Friday evening can sit undispatched until
  the lid opens, which is indistinguishable from "no plans were ready". The
  boundary above says a failed dispatch surfaces via ntfy; a *missed* cycle
  surfaces nowhere, and no fleet unit can page today regardless (see
  `techne/skills/fleet-push`).
- Notify: Kuma push → ntfy `Fleet-ops` topic (the failwatch channel). **Note
  the fleet's actual push service is angelia, which this variable cannot
  reach** — `notify()` sends a bare headerless POST and angelia answers 401.
  Wiring it is a code change, not a config value.
- Cross-repo: intakebot ingress = separate PR + plan in `operator/requests-intake`.
- **Blocked on**: `0002` (events), row 3's leases (`external:fleet-claim`), oracle's
  `/route` surface (`external:oracle-route`), the SPEC event-type additions
  (`external:spec-event-types`), and the intake-side plan. Until oracle routes, the
  orchestrator may run implementers on local qwen via the existing bus path only — a
  valid first milestone.
