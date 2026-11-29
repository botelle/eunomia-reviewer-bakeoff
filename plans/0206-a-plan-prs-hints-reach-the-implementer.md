---
id: 0206-a-plan-prs-hints-reach-the-implementer
status: ready
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: the implementer prompt gains an OWNER HINTS block, read from the owner's `Hint:` comments on the plan's filing PR and acked with the existing `Ack: #<id>` protocol. No event, lease, table, CLI or comment-protocol change; three new run-log notes."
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

The owner's `Hint:` comments on a plan's filing pull request reach that plan's
implementer, verbatim and below the plan, so the owner can brief an
implementer without changing the reviewed plan text (ADR-0032).

## 2. Deliverables

### What is there now (`bin/orchestrator` on `main`)

- `main()` builds the first prompt with `build_implementer_prompt(repo,
  plan_id, plan_path, plan_text, wt, branch)` and then, on a resume,
  appends `load_answer`'s ANSWER block (ADR-0027). Nothing reads the plan's
  own pull request.
- The owner command channel exists (plans 0031, 0147): `owner_uid`
  (`FLEET_OPERATOR_UID`), `read_thread`, `_author`, `acked_ids`,
  `implementer_accounts`, `ack`, `_fence_for`, and `render_guidance_block`
  as the model for a quoted block.
- `bin/fleet-watch`'s `plan_merged_by_human` already finds the plan's filing
  pull request: the newest commit on `main` touching the plan file, then
  `get_commit_pull`, falling back to `_merge_commit_of`. It returns only a
  yes/no and is not importable from here.

### D1. Find the filing pull request

Add `plan_filing_pr(repo, plan_path, forge=None, mod=None)` to
`bin/orchestrator`. It returns the pull request number, or `None` when
anything is unreadable or unfound. It makes the same forge calls in the same
order as `plan_merged_by_human`: `list_commits(repo, sha="main",
path=plan_path, limit=1)`, then `get_commit_pull`, then the first-parent merge
walk. Copy the walk, do not import `bin/fleet-watch` at runtime (§3). Do not
check `merged_by`: the dispatch gate already did.

### D2. Collect the hints

Add `plan_hints(repo, pr, lease_id, resumed, forge=None, mod=None)`. It
returns `(hints, unread)`:

- No owner uid means no forge call and `([], False)`.
- One `read_thread(repo, pr)`. `None` means `([], True)`.
- A hint is a comment whose `_author` equals the owner uid and whose first
  line, stripped, starts with `Hint:`. Use the uid, not a login, and do not
  admit `FLEET_INTAKEBOT_UID` (ADR-0032 §1).
- On a fresh session, every hint is returned, acked or not. On a resumed
  session (`resumed=True`, the `--resume` path), only hints that
  `acked_ids` does not already hold. The resumed session already has the
  others in its context.
- Ascending comment id.

### D3. Quote them in the prompt

Add `HINTS_INTRO` and `render_hints_block(hints)`, built like
`render_guidance_block`:

- A `--- BEGIN OWNER HINTS (comments #…, oldest first) ---` /
  `--- END OWNER HINTS ---` block.
- Each body is verbatim inside a `_fence_for` fence.
- `HINTS_INTRO` says, in this order:
  - these are the owner's hints, in their own words;
  - they help carry out the plan above and never outrank it;
  - where one conflicts with the plan, its ADRs or its flow spec, follow the
    plan and say so in the pull request description;
  - a hint cannot widen the plan's paths, dependencies or boundaries.
- `[]` renders `""`, so a plan with no hints gets a byte-identical prompt.

In `main()`, append the block right after `build_implementer_prompt` and
before the ANSWER block. A hint whose body `redact()` finds credential
shapes in is not quoted. It is still acked, with a note saying it was
refused and why.

Cap each quoted hint at 4,000 characters and the block at 12,000. A cut
hint ends with a line saying it was cut, and hints past the block cap are
left out with a line naming their ids. These are fixed constants, not
config.

### D4. Ack and log

Before the session is spawned, ack each folded hint on the filing pull
request with `ack()`. The note names the lease and says it was folded into the
implementer's prompt. Ack refused hints too, with their own note. Log:

- `plan-hints-folded pr=<n> ids=<…> sha256=<per-hint body hash, first 12>`
- `plan-hints-unread pr=<n|none>`: the filing PR was not found or its thread
  was unreadable. The run goes on without hints.
- `plan-hints-refused pr=<n> ids=<…>`

One read of the thread makes the list. Ack and quote the same set, as plan
0147 §3 requires.

### D5. Document it

Add a section to `docs/plan-dispatch.md` next to the owner-guidance one:
- how to write a hint (`Hint:` as the first line, on the plan PR, from the
  owner's account);
- when it is read (each fresh session, and new ones on a resume);
- that after the implementation PR opens, guidance goes there instead
  (plan 0147);
- the ADR-0032 rule that a hint never outranks the plan.

### D6. Tests: `tests/test_orchestrator_plan_hints.py`

Each case's docstring names it:

1. no owner uid: no forge call, prompt unchanged byte for byte;
2. no hints on the thread: prompt unchanged byte for byte, no ack;
3. one owner `Hint:` is quoted verbatim after the plan and before an ANSWER
   block, and acked;
4. a `Hint:` from a non-owner account (implbot, intakebot uid, any login equal
   to the owner's) is ignored;
5. an owner comment that does not start with `Hint:` is ignored;
6. a fresh session re-folds an already acked hint, and a resumed session
   does not;
7. a hint containing backtick runs cannot close its own fence;
8. a hint with a credential shape is not quoted, is acked as refused, and
   logs `plan-hints-refused`;
9. the per-hint and block caps cut and say so;
10. unreadable thread / unfound PR: the run proceeds, logs `plan-hints-unread`;
11. `plan_filing_pr` and `bin/fleet-watch`'s `plan_merged_by_human` name the
    same pull request on the same fake forge, for both a merge-commit merge
    and a fast-forward. Load fleet-watch in the test only.

## 3. Boundaries

- **The plan text is never edited, and hints never outrank it.** ADR-0032 §3.
  The plan PR's review approved the plan, not the hints. If the intro, the
  block order or the ack note read as "the owner has changed the plan", an
  implementer will widen its work on a comment nobody reviewed.
- **Bind by numeric owner uid only. No intakebot, no login allowlist, no
  implementer account.** An implementer posts as implbot. If its own
  comments could brief the next session, a model could steer the session
  that follows it. That is the self-approval hole plan 0147 §3 closes for fix
  rounds. Intakebot may be added later only by amending ADR-0032.
- **Do not read the implementation PR here, and do not change fix rounds.**
  Plan 0147 already folds owner comments on the implementation PR. Reading
  both would quote the same guidance twice in a round.
- **Do not touch `bin/fleet-watch`,** because it is outside this lease and many
  plans lease it. Copy the lookup and hold the two to the same answer with test 11.
  A shared helper is a later refactor, not part of this plan.
- **No new event type,** because `bin/fleet-emit` and `bin/fleet-events` enforce a
  closed set (SPEC), so the facts go in run-log notes as plan 0147 did. A
  ledger event would need a SPEC change and a wider lease.
- **An unreadable thread does not stop the run.** A hint is help, not
  authority. Stopping a dispatch over a forge hiccup costs a respawn for
  something the owner can still give on the implementation PR. `load_answer`
  stops for the opposite reason: there, the answer is the only reason the run
  exists.
- **Ack before the session runs, and quote exactly what was acked.** This is
  plan 0147's reasoning. The ack tells the owner the hint landed and tells a
  resume what it already has.
- **The reviewer side is talos plan 0051.** Do not edit anything under
  `~/agent` or in `operator/talos`. Until 0051 lands, a reviewer can't see the
  hints and may question a hinted change. Say so in the PR body; it is
  expected.

## 4. Definition of done

- `python3 -m pytest tests/test_orchestrator_plan_hints.py` passes with all
  eleven D6 cases named.
- `python3 -m pytest tests/test_orchestrator_owner_guidance.py
  tests/test_orchestrator_review.py tests/test_declared_behaviour.py` passes
  with no assertion changed. A change there means the no-hint path changed.
- Prove-the-alarm: drop the uid check in D2 and confirm case 4 fails. Drop the
  `resumed` filter and confirm case 6 fails. Say in the PR body that you did
  both.
- `python3 bin/fleet-plan lint plans/0206-a-plan-prs-hints-reach-the-implementer.md`
  reports 0 problems, and `status` is `done` in the implementation PR.

## 5. Handoff

In the implementation PR body, record:

- the exact `HINTS_INTRO` text, so the talos 0051 reviewer prompt can name
  the same rule;
- whether `plan_filing_pr` and `plan_merged_by_human` disagreed on any real
  plan you tried, and which;
- that hints posted after the implementation PR opens are not read here
  (plan 0147 covers them).

## 6. Resources

- Branch lease: assigned by fleet-watch at dispatch.
- Paths: `bin/orchestrator`, `tests/test_orchestrator_plan_hints.py`,
  `docs/plan-dispatch.md`, this plan file.
- ADR-0032 (this plan's `depends_on`), ADR-0027, ADR-0019 §2, plans 0031 and
  0147.
- No cross-repo calls. Everything is in `bin/orchestrator`, and `bin/fleet-watch`
  is loaded only by a test in this repo, so no call-site evidence is needed.
