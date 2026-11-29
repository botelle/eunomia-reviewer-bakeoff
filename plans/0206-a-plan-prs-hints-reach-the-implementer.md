---
id: 0206-a-plan-prs-hints-reach-the-implementer
status: ready
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: the implementer prompt gains an OWNER HINTS block, read from the owner's `Hint:` comments on the plan's pull requests and acked with the existing `Ack: #<id>` protocol. No event, lease, table, CLI or comment-protocol change; three new run-log notes."
paths:
  - "bin/orchestrator"
  - "tests/test_orchestrator_plan_hints.py"
  - "docs/plan-dispatch.md"
  - "plans/0206-a-plan-prs-hints-reach-the-implementer.md"
depends_on:
  - "path:docs/adr/0032-the-owner-may-brief-an-implementer-on-the-plans-own-pull-request.md"
---

# A plan PR's hints reach the implementer

## 1. Goal

The owner's `Hint:` comments on a plan's pull requests reach every
implementer session for that plan, verbatim and below the plan, so the owner
can brief an implementer without changing the reviewed plan text (ADR-0032).

## 2. Deliverables

### What is there now (`bin/orchestrator` on `main`)

- `main()` builds the first prompt with `build_implementer_prompt(repo,
  plan_id, plan_path, plan_text, wt, branch)` and, when an answer resumes the
  run, appends `load_answer`'s ANSWER block (ADR-0027). Every run, the
  `--resume` successor included, spawns a new session with no memory of an
  earlier one.
- The `--resume` adopt path takes over an existing implementation pull request
  and spawns no implementer session.
- The owner command channel exists (plans 0031, 0147): `owner_uid`
  (`FLEET_OPERATOR_UID`, the numeric Forgejo user id), `read_thread`,
  `_author`, `ack`, `_fence_for`, and `render_guidance_block` as the model
  for a quoted block.
- `bin/fleet-watch`'s `plan_merged_by_human` and `_merge_commit_of` map a
  commit on `main` to the pull request it landed through. They are not
  importable from here.

### D1. Find the plan's pull requests

Add `plan_pull_requests(repo, plan_path, forge=None, mod=None)` to
`bin/orchestrator`. It returns the numbers of every merged pull request that
changed the plan file on `main`, oldest first, or `None` when anything is
unreadable.
- List the commits on `main` touching `plan_path`, newest first, at most 20.
- Map each commit to its pull request the way `plan_merged_by_human` does:
  `get_commit_pull`, falling back to the first-parent merge walk of
  `_merge_commit_of`. Copy that walk; do not import `bin/fleet-watch` at
  runtime (§3).
- Drop a commit with no pull request and de-duplicate.

This finds the filing pull request and every amendment. ADR-0032 §1 names
them all: an amendment must not hide the hints on the original.

### D2. Collect the hints

Add `plan_hints(repo, prs, forge=None, mod=None)`. It returns `(hints,
unread)`:
- No owner uid: no forge call, `([], False)`.
- One `read_thread` per pull request. Any `None` makes `unread` true; the
  threads that were read still count.
- A hint is a comment whose `_author` equals the owner uid and whose first
  line, stripped, starts with `Hint:`. Use the uid, not a login, and do not
  admit `FLEET_INTAKEBOT_UID` (ADR-0032 §1).
- Only hints created before the implementation pull request opened. On a
  first run there is none, so all count. On a `--resume`, use the open
  implementation pull request's `created_at`.
- Every hint, acked or not, oldest first by `created_at`. Every session gets
  all of them (ADR-0032 §2), because a resumed session remembers nothing.

### D3. Quote them in the prompt

Add `HINTS_INTRO` and `render_hints_block(hints)`, built like
`render_guidance_block`:
- A `--- BEGIN OWNER HINTS (comments #…, oldest first) ---` /
  `--- END OWNER HINTS ---` block, each body verbatim inside a `_fence_for`
  fence.
- `HINTS_INTRO` says, in this order:
  - these are the owner's hints, in their own words;
  - they help carry out the plan above and never outrank it;
  - where one conflicts with the plan, its ADRs or its flow spec, follow the
    plan and say so in the pull request description;
  - a hint cannot widen the plan's paths, dependencies or boundaries.
- `[]` renders `""`, so a plan with no hints gets a byte-identical prompt.

In `main()`, append the block right after `build_implementer_prompt` and
before the ANSWER block, on every path that spawns an implementer session.
The adopt path spawns none, so it reads, quotes and acks nothing.

A hint whose body `redact()` finds credential shapes in is not quoted.

Cap each quoted hint at 4,000 characters and the block at 12,000. A cut hint
ends with a line saying it was cut. Hints past the block cap are left out,
with a line naming their ids. These are fixed constants, not config.

### D4. Ack and log

Before the session is spawned, ack each hint on its own thread with `ack()`.
Each ack note names the lease and ends with `sha256: <hex of the body>`.
- Hints given to the session say "given to the implementer".
- Refused hints say "refused, not given" and why.
- Hints past the block cap say "not given: past the cap".

A hint acked by an earlier session is acked again, so its thread shows every
session that got it.

talos plan 0051 shows reviewers only hints whose ack says "given", and checks
the hash. Keep the ack note's wording stable and test it (D6).

Log:
- `plan-hints-folded prs=<…> ids=<…> sha256=<first 12 per hint>`
- `plan-hints-unread prs=<…|none>`: a plan PR was not found or a thread was
  unreadable. The run goes on with whatever hints it could read.
- `plan-hints-refused ids=<…>`

One read per thread makes the list. Ack and quote the same set, as plan 0147
§3 requires.

### D5. Document it

Add a section to `docs/plan-dispatch.md` next to the owner-guidance one:
- how to write a hint (`Hint:` as the first line, on any plan PR, from the
  owner's account);
- that every implementer session gets every hint;
- that hints posted after the implementation PR opens are not read; guidance
  goes there instead (plan 0147);
- the ack note's format;
- the ADR-0032 rule that a hint never outranks the plan.

### D6. Tests: `tests/test_orchestrator_plan_hints.py`

Each case's docstring names it:

1. no owner uid: no forge call, and the prompt is unchanged byte for byte;
2. no hints: the prompt is unchanged byte for byte, and nothing is acked;
3. one owner `Hint:` is quoted verbatim after the plan and before an ANSWER
   block, and acked with the lease and `sha256:`;
4. a `Hint:` from any other account is ignored: implbot, the intakebot uid, or
   a login equal to the owner's under another id;
5. an owner comment that does not start with `Hint:` is ignored;
6. a `--resume` session gets the hints an earlier session was given, and
   acks them again;
7. hints on the filing PR and on a later amendment PR both reach the
   session;
8. a hint created after the implementation PR opened is not read on
   `--resume`;
9. the adopt path reads, quotes and acks nothing;
10. a hint with backtick runs cannot close its own fence;
11. a hint with a credential shape is not quoted, is acked as refused, and
    logs `plan-hints-refused`;
12. the per-hint and block caps cut and say so, and a hint past the block cap
    is acked "not given: past the cap";
13. an unreadable thread or unfound PR: the run proceeds and logs
    `plan-hints-unread`;
14. for a merge-commit merge and a fast-forward, `plan_pull_requests`' last
    element is the PR `bin/fleet-watch`'s `plan_merged_by_human` checks, on
    the same fake forge. Load fleet-watch in the test only.

## 3. Boundaries

- **The plan text is never edited, and hints never outrank it,** because the
  plan PR's review approved the plan, not the hints (ADR-0032 §3). If the
  intro, the block order or the ack note read as "the owner has changed the
  plan", an implementer will widen its work on a comment nobody reviewed.
- **Bind by numeric owner uid only: no intakebot, no login allowlist, no
  implementer account.** An implementer posts as implbot. If its own
  comments could brief the next session, a model could steer the session
  that follows it. That is the self-approval hole plan 0147 §3 closes for fix
  rounds. Intakebot may be added later only by amending ADR-0032.
- **Give every session every hint,** because `--resume` is a new process with
  no memory. An "only new hints on a resume" rule loses all the rest, and
  the resumed session is exactly the one that stopped on a decision.
- **Do not read the implementation PR here, and do not change fix rounds.**
  Plan 0147 already folds owner comments on the implementation PR. Reading
  both would quote the same guidance twice in a round.
- **Do not touch `bin/fleet-watch`,** because it is outside this lease and
  many plans lease it. Copy the lookup, and hold the two to the same answer
  with test 14. A shared helper is a later refactor.
- **No new event type,** because `bin/fleet-emit` and `bin/fleet-events`
  enforce a closed set (SPEC). The facts go in run-log notes, as plan 0147
  did.
- **An unreadable thread does not stop the run.** A hint is help, not
  authority. Stopping a dispatch over a forge hiccup costs a respawn for
  something the owner can still give on the implementation PR. `load_answer`
  stops for the opposite reason: there, the answer is the only reason the run
  exists.
- **Ack before the session runs, and quote exactly what was acked,** for plan
  0147's reasons. The ack is also what the reviewer reads (ADR-0032 §4), so a
  hint quoted without an ack would be invisible to review.
- **The reviewer side is talos plan 0051.** Do not edit anything under
  `~/agent` or in `operator/talos`. Until 0051 lands, a reviewer can't see the
  hints and may question a hinted change. Say so in the PR body; it is
  expected.

## 4. Definition of done

- `python3 -m pytest tests/test_orchestrator_plan_hints.py` passes with all
  fourteen D6 cases named.
- `python3 -m pytest tests/test_orchestrator_owner_guidance.py
  tests/test_orchestrator_review.py tests/test_declared_behaviour.py` passes
  with no assertion changed. A change there means the no-hint path changed.
- Prove-the-alarm, stated in the PR body:
  - drop the uid check in D2 and confirm case 4 fails;
  - re-add an "only unacked on resume" filter and confirm case 6 fails;
  - read only the newest plan PR and confirm case 7 fails.
- `python3 bin/fleet-plan lint plans/0206-a-plan-prs-hints-reach-the-implementer.md`
  reports 0 problems, and `status` is `done` in the implementation PR.

## 5. Handoff

In the implementation PR body, record:
- the exact `HINTS_INTRO` text and ack note format, which talos plan 0051
  parses;
- any real plan where `plan_pull_requests` found more than one PR, and
  which;
- that hints posted after the implementation PR opens are not read here,
  because plan 0147 covers them.

## 6. Resources

- Branch lease: assigned by fleet-watch at dispatch.
- Paths: `bin/orchestrator`, `tests/test_orchestrator_plan_hints.py`,
  `docs/plan-dispatch.md`, this plan file.
- ADR-0032 (this plan's `depends_on`), ADR-0027, ADR-0019 §2, plans 0031 and
  0147.
- No cross-repo calls. Everything is in `bin/orchestrator`, and
  `bin/fleet-watch` is loaded only by a test in this repo, so no call-site
  evidence is needed.
