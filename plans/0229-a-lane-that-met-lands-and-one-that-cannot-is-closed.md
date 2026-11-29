---
id: 0229-a-lane-that-met-lands-and-one-that-cannot-is-closed
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-merge"
  - "tests/test_fleet_merge_lane_landing.py"
  - "docs/fleet-merge.md"
  - "bin/fleet-triage"
  - "tests/test_fleet_triage.py"
  - "docs/meeting-triage.md"
  - "docs/test-lane.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-merge.md"
  - "docs/declared-behaviour/fleet-triage.md"
  - "plans/0229-a-lane-that-met-lands-and-one-that-cannot-is-closed.md"
depends_on: ["0228-mergebot-merges-only-onto-a-green-main"]
---

# A lane that met its implementation lands without a person, and one that never can is closed and filed

## 1. Goal

On an autonomous repository, `fleet-merge` merges a test-lane PR whose meeting
passed, with no human step. A lane that can never land is closed with a
comment and recorded on an issue. A meeting whose triager produced nothing
usable is tried once more, and then filed instead of only paged.

## 2. Deliverables

### Why (measured 2026-11-15)

- **Every lane that has ever landed needed a person to edit its title first.**
  `fleet-merge` (mergebot) has merged six lane PRs: #1178, #1250, #1283, #1371,
  #1450 and #1464 (`~/dev/.fleet/merge.log`). The forge timeline of each shows a
  `change_title` from `WIP: tests: …` to `tests: …` before the merge. implbot
  made those edits from Claude sessions (Nov 6 and Nov 12), and the owner edited
  #1475 by hand on Nov 15. `bin/fleet-lane` opens every lane as
  `WIP: tests: <plan> via <runner>`, and nothing in the fleet removes the prefix.
  ADR-0019 §4 already gives the lane's merge to the two no-tool reviews ("ADR-0006
  §5's human reader is replaced there by the two no-tool reviews"). The title
  prefix is the one human step left, and it is not a decision anybody makes. It
  is a chore.
- **A passing lane can also be refused for a stale plan status.** #1475 (plan
  0191) has approvals from both reviewers and `eunomia/meeting` success at its
  head, and it is mergeable. `merge.log` still refuses it at `t2 marker: plan
  0191-… is not ready or done on main`: 0191 was parked as `draft` (becd676)
  after its implementation #1476 merged. ADR-0019 §4 only asks that the lane
  name "a plan on `main`". `decide_tests` adds the stricter `ready`/`done` test.
- **A lane that will never meet sits open forever.** On Nov 15 the owner had
  five such lanes closed by hand: #1473, #1452 and #1478 (the lane reviewers
  withheld, so `fleet-meet` never met them, and the implementation merged
  without them), and #1446 and #1470 (met and failed). Plan 0176 already
  disposes of a lane that met and failed, by the mediator's triage: close it when
  the tests are wrong, keep it and file an issue when the code is wrong. That
  worked for 0187: issue #1507, "lane tests for 0187-… found a defect". Nothing
  disposes of a lane whose reviews withheld it from ever meeting.
- **A triager that fails once leaves only a page.** For 0196 (#1470), triage
  recorded `failure: the triager's output did not parse into a JSON document`
  and disposition `undetermined`: page once, keep the lane open. Nothing ran the
  triager again, and nothing filed an issue.

### What plan 0228 already does, and this plan builds on

0228 (`ready`, on `main` at `eddd60f`) adds check `t5 meeting` to
`decide_tests`: the latest `eunomia/meeting` at the lane head is `success` and
was posted by the merger account. That guarantees a lane never lands ahead of
the code it tests. It also adds check `11 main state`, a branch read kept as
the last forge read before the merge call, and one merge per repository per
pass. This plan depends on 0228 and **does not redefine any of those checks**.
It uses 0228's test doubles and puts its own cases in a new file.

### D1. `fleet-merge` lands a passing lane, prefix and all

In `decide_tests` (`bin/fleet-merge`):

- **t2 relaxed to what ADR-0019 §4 says.** The `Tests-for:` plan must exist on
  `main` at any status except `abandoned`. A parked `draft` plan whose
  implementation already merged still gets its regression tests landed.
- **The prefix is dropped after every check except `11 main state`.** When
  every other check (including 0228's `t5 meeting`) holds and the title starts
  with `WIP:` or `[WIP]` (Forgejo's default work-in-progress prefixes,
  case-insensitive, with any following spaces):
  1. PATCH the title to the remainder.
  2. Re-read the PR, and refuse if the head moved or the title still reads as
     WIP.
  3. Run check `11 main state` as 0228 places it: the last forge read before
     the merge call.
  4. Merge with `head_commit_id`.

  This keeps 0228's one-request window between the branch read and the merge.
  If check 11 or one-merge-per-pass then refuses, the lane is left retitled but
  unmerged. That is harmless: the next pass merges it with no title step.
  A failed PATCH is logged once, and the merge is left to the next pass, like a
  failed merge. A title edit does not change the head, so the approvals stand.
  `fleetforge` has no title verb: hold the PATCH in `fleet-merge` through the
  module's transport, with a call-site comment citing plan 0176 D2's close and
  `bin/fleet-rebase` `_close_relanded` as precedent. Do not add a verb.
- The log line for this merge says `merged (dropped WIP prefix)`. That way the
  first unattended lane landing can be told apart in `merge.log`.

### D2. `fleet-merge` closes a lane that can never land, and files it

On an autonomous repository, a `tests` PR is **closed** when it is open and
either of these holds:

- **(a) Withheld by review, after the implementation merged.** At the lane's
  current head, a reviewer account withholds as `bin/orchestrator`'s
  `approval_stands` defines it. That means either:
  - its latest APPROVED-or-REQUEST_CHANGES review at the head is
    `REQUEST_CHANGES`; or
  - it has a non-empty `COMMENT` review at the head and no `APPROVED` there.

  The fleet's reviewers withhold with a `COMMENT`, never `REQUEST_CHANGES`, so
  the second form is the usual one. Reuse the definition: import it or follow it
  line for line with a call-site comment naming `approval_stands`. Do not write
  a third definition. The plan's implementation PR must also be merged. Find
  it the way `fleet-merge` already finds a `Plan: <id>` PR.
- **(b) Plan abandoned.** The `Tests-for:` plan is `abandoned` on `main`.

**Its own issue and markers, not 0176's.** `fleet-triage` only trusts items
written by the `author` role (implbot), and it rebuilds its
`Lane-defects-for:` issue body from scratch each run. mergebot's writes there
would be invisible to it or erased by it. So D2 uses records of its own, all
written by the `agent_merger` account and looked up filtered to that account:

- An issue per `(repo, plan)`, marked `Lane-closed-for: <plan>` and titled
  `lane tests for <plan> were closed without landing`.
- One line per lane. Each line carries `<!-- lane=<n> head=<sha> -->`, and the
  body is edited by **upserting lines by that key**, never rebuilt. A repeated
  pass therefore cannot duplicate a line or erase one.
- Comment markers `<!-- eunomia:lane-closed-unlanded plan=<plan> head=<sha> -->`
  and `<!-- eunomia:lane-closed-unlanded-confirmed plan=<plan> head=<sha> -->`.

**Order, so every step can be retried while the lane is still open:**
1. For (a) only: upsert the lane's line on the issue (the lane PR, runner and
   the withholding review URLs), creating the issue if needed.
2. Post the comment. It names the reason and links the issue (for (a)) or the
   plan (for (b)). It links each withholding review by URL and quotes none of
   its text. It carries the `lane-closed-unlanded` marker.
3. Close the PR (PATCH `state: closed`, through the transport as in D1).
4. Post the `…-confirmed` marker.

A pass that fails at step 1 or 2 leaves the lane open, so the next pass sees
it and tries again. Step 1 is an upsert, so a retry never adds a second line. A
pass that fails at step 4 finds the PR closed, with this pass's
`lane-closed-unlanded` marker at the current head and no confirmed marker. In
exactly that case it posts the confirmed marker, the same retry 0176 D2a
describes.

**Reopen guard.** A `lane-closed-unlanded-confirmed` marker at the current
head means a person reopened the lane, so D2 leaves it alone until its head
moves. D2 also leaves alone any lane carrying 0176's `lane-closed-confirmed` at
the current head. D2 reads 0176's markers and never writes them, and
`fleet-triage` is not changed to read D2's. A lane D2 closed and a person
reopened is one that was never met, so `fleet-triage` has no disposition to
make on it until a meeting runs.

Write failures follow 0176 D2a: up to 3 tries in the pass (2 s, then 8 s), on
`(0, None)` or 5xx only, then one page per (lane, head) through
`fleet-watch notify`, and the next pass tries again.

**Check the account first.** Until now mergebot only merged and read. Before
building D2, the implementer confirms that mergebot's account can comment on, edit
and create issues and close PRs on an autonomous repository, using one read of
`GET /repos/{repo}/collaborators/mergebot/permission` (write or higher). If it
cannot, D2 is still built and tested against the fake forge. The PR body then
says the owner step that gives mergebot that access, and a live 4xx is paged, not
retried.

### D3. The triager is tried twice before a meeting is left undetermined

In `bin/fleet-triage`, when the triager's output does not parse or does not
validate against `config/meeting-triage.schema.json`, spawn it once more in the
same run, with the same prompt and directory. Record both attempts in
`triage.json` (`attempts: 2`). Only a second failure takes today's exit-3 path.

On that path, and for any lane whose disposition is `undetermined`,
`fleet-triage` also upserts the lane on an issue of its own, separate from the
`Lane-defects-for:` issue:
- marked `Lane-undetermined-for: <plan>` and titled
  `lane tests for <plan> need a decision`;
- one line per `(lane, digest)`, keyed `<!-- lane=<n> digest=<sha256> -->` and
  upserted, never rebuilt;
- each line carries the triage comment's URL and the re-run command,
  `fleet-triage <repo> <plan> --impl-sha <sha>`.

It is a separate issue because the defect issue is rebuilt from the current
run's defects only, and 0176's no-defect notice comments on any open
`Lane-defects-for:` issue. That notice would misread "could not be triaged" as
"was a defect". The page 0176 sends stays as it is.

### D4. Docs

- `docs/fleet-merge.md`, "A `tests` PR":
  - the new t2 wording;
  - where the prefix drop sits relative to 0228's check 11;
  - a new subsection, "Closing a lane", for D2.

  In "What it never touches", say that its non-merge writes are D1's title edit
  and D2's issue, comments and close.
- `docs/meeting-triage.md`: the second attempt and the
  `Lane-undetermined-for:` issue.
- `docs/test-lane.md`, "The landing pull request": the `WIP:` prefix now means
  "not yet met". `fleet-merge` removes it when it lands the lane.
- The declared-behaviour entries for `bin/fleet-merge` and `bin/fleet-triage`,
  one line per new behaviour. **Edit whichever layout is on `main`.** If plan
  0221 has split the document, edit `docs/declared-behaviour/fleet-merge.md`
  and `docs/declared-behaviour/fleet-triage.md`, because 0221's reader reports a
  gap when both layouts exist. Never create the layout that is not on `main`.

## 3. Boundaries

- **Do not make `fleet-lane` open lanes without the prefix**, because the
  prefix is what stops a person or Minos merging a lane before its meeting. The
  fix is that the program that decides the lane may land is also the one that
  removes it. Leave `bin/fleet-lane` unchanged.
- **Do not redefine `t5 meeting`, check 11 or one-merge-per-pass**, because
  0228 owns them and two definitions drift. Where this plan needs one, it calls
  0228's.
- **Do not write a third definition of "withheld"**, because the
  reviewers withhold with a `COMMENT` that carries findings. A rule that waits
  for `REQUEST_CHANGES` matches none of them, and the lanes it exists for stay
  open (review of #1533, H1). `approval_stands` is the definition.
- **Do not write into 0176's `Lane-defects-for:` issue or its
  `lane-closed` markers from `fleet-merge` or from D3**, because `fleet-triage`
  rebuilds that body each run and trusts only the author role. A record written
  there by mergebot is invisible or erased without notice (review of #1533, M1).
- **Do not close before the issue line exists**, because a closed lane drops
  out of the open-PR scan. If the issue write came after the close, a failure
  would lose the lane from the record for good (review of #1533).
- **Do not spawn the mediator for D2(a)**, because the mediator decides whether
  the code or the tests are wrong when tests *ran* and disagreed with the code
  (ADR-0003 §5, `docs/meeting-triage.md`). A withheld lane never ran: its two
  no-tool reviews already judged the tests, and that judgment is what ADR-0019
  §4 makes binding.
- **Do not close a withheld lane before its implementation merges**, because
  until then the plan can be re-dispatched with a new lane, and a closed lane
  beside a live one confuses which tests are current. After the merge, nothing
  will read it again.
- **Do not add verbs to `fleetforge`**, since `docs/forge.md` keeps closing and
  editing pull requests out of the module on purpose. Use the transport, with
  call-site comments, as 0176 and `bin/fleet-rebase` do.
- **Do not quote review or triage text into a comment or an issue**, because
  both carry content shaped by vendor-written test files. Link by URL, as the
  existing comments do (0176, `assert_body_safe`).
- **Do not retry the triager more than once per run**, because each attempt is a
  subscription-billed Opus run that reads source. One retry covers a transient
  bad output. A second identical failure is a prompt or schema problem, which
  needs a person and an issue, not a loop.
- **A critical repository is still not touched at all**, not to retitle, close,
  comment or file, because the `fleet-merge` docstring promises that. D1 and D2
  run inside the same `autonomy(repo) == "autonomous"` guard as merging.

## 4. Definition of done

- `tests/test_fleet_merge_lane_landing.py` (new, using the doubles and `env`
  fixture in `tests/test_fleet_merge.py`), each case against a fake forge:
  - A passing lane titled `WIP: tests: …`, with every check holding: the order is
    title PATCH, PR re-read, branch read (check 11), then the merge PUT carrying
    the same head. With `[WIP]` and with `wip:`, the same.
  - The head moves between the PATCH and the re-read: no merge.
  - Check 11 refuses after the PATCH: no merge. On the next pass, with check 11
    holding, the lane merges with no second PATCH.
  - A plan at `draft` on main: passes t2. A plan at `abandoned`: refused at t2
    and closed under D2(b), with no issue.
  - D2(a) with a `COMMENT` review that has a body and no approval at the head,
    and the implementation merged: the order is issue upsert, comment, close,
    confirmed marker. With `REQUEST_CHANGES`: the same. With the implementation
    still open: nothing is written.
  - The issue write fails for a whole pass: the lane stays open. On the next
    pass the issue holds exactly one line for it, and the lane closes.
  - The close succeeds but the confirmed marker fails: the next pass posts only
    the confirmed marker.
  - A `lane-closed-unlanded-confirmed` or 0176 `lane-closed-confirmed` marker
    at this head: no write.
  - Two withheld lanes of one plan: one issue, two lines.
  - A critical repository: no write of any kind.
- `tests/test_fleet_triage.py`:
  - First triager output unparseable, second valid: triaged normally, and
    `attempts: 2` is recorded.
  - Both unparseable: exit 3, the untriaged comment is posted, and the
    `Lane-undetermined-for:` issue holds one line for this lane and digest. A
    re-run for the same digest adds no second line.
  - The `Lane-defects-for:` issue's body is unchanged by either path.
- `python3 -m pytest tests/test_fleet_merge_lane_landing.py tests/test_fleet_merge.py tests/test_fleet_merge_owner_ready.py tests/test_fleet_triage.py -q`
  passes, together with 0228's test files when they exist on `main`. The full
  suite the repo's CI runs also passes.
- `python3 bin/fleet-plan lint plans/0229-a-lane-that-met-lands-and-one-that-cannot-is-closed.md`
  reports 0 problems.

## 5. Handoff

In the PR body:
- Name the open lane PRs, read from the forge at that time, that D1 or D2 will
  act on in the first pass after the pin advances. Then the owner knows what to
  expect in `merge.log`.
- Give the result of D2's mergebot permission read, and the owner step if it
  fell short.

## 6. Resources

- `bin/fleet-merge`: `decide_tests`, `_handle`; plan 0228 D1, D2 and D4
- `bin/orchestrator` `approval_stands`: the definition of withholding
- `bin/fleet-deps`: `eunomia/meeting` (plan 0145)
- `bin/fleet-triage` and `docs/meeting-triage.md`, "What happens to the lane"
  (plan 0176): its markers, issue and D2a retries, which D2 and D3 parallel but
  do not share
- `bin/fleet-rebase` `_close_relanded`: the precedent for closing through the
  transport
- `docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md` §4
- `~/dev/.fleet/merge.log` and `~/dev/.fleet/work/meetings/<plan>/<impl12>/`
  for the measurements above
