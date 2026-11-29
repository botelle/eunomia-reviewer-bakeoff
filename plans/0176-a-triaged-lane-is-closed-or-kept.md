---
id: 0176-a-triaged-lane-is-closed-or-kept
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-triage"
  - "tests/test_fleet_triage.py"
  - "docs/meeting-triage.md"
  - "docs/declared-behaviour.md"
  - "plans/0176-a-triaged-lane-is-closed-or-kept.md"
depends_on: ["0175-a-meeting-names-its-lanes-and-a-slow-forge-is-later"]
---

# A lane whose failures are all the lane's own is closed, and one that found a defect is kept and filed

## 1. Goal

After `fleet-triage` posts its verdict for a meeting, every lane PR in that
meeting ends in one of three states the owner can see without reading the
triage comment: closed because its tests are wrong, kept open with an issue
because it found a defect, or kept open with one page because nobody could tell.

## 2. Deliverables

### Why (measured 2026-10-30/31)

- On 2026-10-31 the owner asked for every open lane PR on eunomia to be
  screened. Of 23, 9 failed against main, and all 9 were the lane's own
  fault: three did not parse (#1211, #1136, #1209), five were stale against
  a later plan (#1196, #1197, #1187, #1217, and #1184 in part), and one read
  the wrong field (#1200). They were closed by hand, with the reason on each.
- Nothing in the fleet closes a lane. `fleet-triage` posts one comment on the
  implementation PR, and the lane PR stays open with its `WIP:` title.
  `fleet-merge` (mergebot) has no meeting condition for a lane PR: its `tests`
  list is lane-only files under `tests/lane/**`, the lane wrapper as author,
  both reviewers approved, CI green and mergeable (`decide_tests` in
  `bin/fleet-merge`; `docs/fleet-merge.md`, "A `tests` PR"). The meeting's
  all-pass is check 9 of the implementation PR's list, not the lane's. So a
  failing lane that is never approved waits forever, and the owner's only
  signal is a growing list of `WIP:` PRs. On 10-29 that list was merged by hand, unmet, and four files broke main
  (#1225).
- Triage already makes the decision this plan acts on. Each non-pass gets
  one of `implementation-defect`, `spec-or-contract-defect`,
  `test-harness-gap`, `skip-needs-contract` or `undetermined`, with evidence
  the wrapper verifies (`docs/meeting-triage.md`, "The triager's answer is a
  claim").

### D1. The disposition rule

After `fleet-triage` posts its comment for this findings digest (exit `0`, or
exit `3`, where the untriaged comment is still posted), it reads its own
verified triage document and decides per lane PR:

| the lane's non-pass tests | disposition |
|---|---|
| none: every test passed | nothing. The lane PR follows its normal review and merge path |
| every one is `test-harness-gap` | **close** the lane PR |
| any `implementation-defect` or `spec-or-contract-defect` | **keep** it open; open or update one issue per plan |
| otherwise, any verified `skip-needs-contract` and nothing worse | **keep** it open; one lane comment naming the contract it needs; no page |
| otherwise (`undetermined`, or triage exit `3`) | **keep** it open; page once |

Before acting on a lane, the rule re-reads the lane PR from the forge, and acts
only when both hold:

- **The PR is open.** A lane PR that is already closed gets nothing: no
  comment, no close, no event, whatever the new meeting says. `fleet-meet`
  meets closed lanes too (it lists `state=all`), so without this every later
  meeting would re-comment and re-close.
- **Its head is the `lanes[].head_sha` the findings were made at.** A lane
  pushed during the triage window is skipped and logged, because its new head
  gets its own meeting and digest. A verdict on the old head must not close
  the fixed one.

A lane is judged only by tests classified in **this** document, for **this**
findings digest. The rule's list of a lane's non-pass tests comes from the
findings document this run read (`findings.json`, through `nonpass_tests()`),
matched to the lane PR by its `lanes[].runner` and `lanes[].pr`. It never comes
from the triage document's `items`, because an item the triager omitted would
otherwise be invisible. Each of those non-passes must appear in the verified
document's `items` with `verified: true` to count under its class. A non-pass
listed in the verified document's `untriaged` (which `verify_document()`
already computes from the same findings), or one whose item did not verify, is
`undetermined` for this rule. So a lane is closed only when every non-pass in
`findings.json` for it has a verified `test-harness-gap` item.

### D2. Closing a lane

- **`fleetforge` gains no verb.** `docs/forge.md` and `edit_pull_body`'s
  docstring say a verb that can close a pull request "is a different
  capability from one that can annotate it, and the module has no business
  holding the first". So `bin/fleet-triage` holds the close itself, the way
  `bin/fleet-rebase` `_close_relanded` (plan 0129) already does: one
  `forge._request("PATCH", f"/repos/{repo}/pulls/{n}", body={"state":
  "closed"})` through the module's transport, with a call-site comment citing
  that precedent. D3's issue writes and the issue lookup go through the same
  transport in `fleet-triage`, for the same reason: the module's write list
  stays as `docs/forge.md` describes it. Any `(0, None)` or non-2xx is a
  failed step for D2a.
- Comment first, then close. The comment names the triage comment (its URL),
  the implementation SHA, the lane head, and for each failing test its class
  and one-line rationale. It ends with how to reopen: the owner reopens the PR,
  and this rule never re-closes it at the same lane head.
- **The closed state lives on the forge, not in `triage.json`.** `fleet-triage`
  rewrites `meetings/<plan>/<impl12>/triage.json` for every new digest at the
  same implementation head, so a record kept there is lost the next time
  another lane of the plan pushes. Instead, the closing comment carries a
  marker line, `<!-- eunomia:lane-closed plan=<plan> head=<lane head sha> -->`.
  Before closing an open lane, the rule reads the lane PR's comments (the
  existing `list_issue_comments`, all pages). A marker by the fleet's author
  account for the current lane head means the fleet closed it at this head
  before and a person reopened it, so the rule leaves it alone. A new lane
  head clears that, because the marker names the old head.

### D2a. A failed forge write: retried in the run, then paged, then retried by hand

There is no automatic "next triage of the same digest" (review of #1254).
Both callers return before calling `fleet-triage` once a findings document is
current for the heads: `orchestrator.meeting_step` on its `findings_current()`
check, and `fleet-watch.meeting_sweep` on `orch.findings_current()`. Named by
function rather than line, because the line numbers move. Closing a PR does
not change its head, so `findings_current` stays true. Those callers are
outside this lease and this plan does not change them. What happens instead:

- **Within the run.** Each disposition write (lane comment, close, issue
  create or edit) is tried up to 3 times with a short backoff (2 s, then 8 s)
  when the verb returns `(0, None)` or a 5xx. A 4xx is not retried.
- **Recorded before the triage comment is posted.** Once the verified
  document exists, the rule decides every lane's disposition and writes
  `triage.json`'s `dispositions` list, one entry per lane, with every step
  pending: `{pr, lane_head, action, comment_id, closed, issue, pending}`. Only
  then is the triage comment posted. Each step is updated as soon as it
  succeeds. So a triage comment whose POST landed on the server but reported
  failure still leaves the dispositions on disk, and the re-run's thread-marker
  return replays them. This list is a retry queue for this digest only. The
  reopen guard never reads it (D2).
- **Paged once.** A disposition still pending after the in-run retries pages
  once per (lane PR, digest) through `notify()`, naming the lane, the action
  that failed, and the exact command that retries it:
  `fleet-triage <repo> <plan> --impl-sha <sha>`. The failure reaches the
  owner, not only `logs/triage--<plan>.log`.
- **Retried by hand, for the same digest.** Both of `fleet-triage`'s
  already-done returns (the `posted_comment_id` check and the thread-marker
  check in `main`) first run any `pending` dispositions recorded in
  `triage.json` for this digest, then return `0`. Every replayed step
  re-checks D1's open-and-same-head conditions first. A retry never posts a
  second lane comment: it skips a step whose `comment_id` is recorded, and
  also checks the lane thread for this digest's disposition marker before
  commenting. After a triage that exited `3`, the `posted_comment_id` check
  does not return, because a failure record is not "done". So the same command
  runs the triager again, and the rule decides afresh from the new document.
  The page says which of the two the command will do.
- **Superseded by the next meeting.** When a new implementation or lane head
  produces a new meeting and digest, the steward or the sweep runs triage
  again and the rule decides afresh from that document; the old digest's
  pending entries are not replayed.
- None of this makes `fleet-triage` exit non-zero, because triage's own
  comment is already posted.

### D3. Keeping a lane that found a defect

- One issue per (repo, plan), titled `lane tests for <plan> found a defect`.
  A marker line (`Lane-defects-for: <plan>`) in its body lets a later triage
  find it. The lookup lists the repository's issues, open and closed, through
  the transport (`GET /repos/{repo}/issues?state=all&type=issues`, every page
  to a confirmed empty one, as `fleetforge.paged` does). It matches the marker
  line in an issue the fleet's author account opened. It never relies on
  `triage.json`, which D2 explains is overwritten. An unreadable listing is a
  failed step for D2a, never "no issue": creating one on a failed read is how
  duplicates happen.
- The body is built **once per run, for the plan**, from every lane in this
  document kept for a defect. Each lane PR, its defect tests, their classes
  and the triage comment URL are listed together, and the issue is written
  once. It is never rewritten per lane, so a second defect lane in the same
  meeting cannot replace the first in the body. A later meeting's run rebuilds
  the body from its own document, because a new digest supersedes the old one
  (D2a).
- When a later meeting for the plan keeps no lane for a defect, an open marked
  issue gets one comment saying so, naming that triage comment. The rule does
  not close the issue: closing it is the owner's call, and the rule holds no
  issue-close capability.
- A short comment on the lane PR links the issue.

### D4. Keeping a lane nobody could classify

One page per (plan, findings digest), through the orchestrator's `notify()`,
naming the lane PRs and the triage comment. The lane PR gets the same short
comment.

### D5. Events and docs

- Events: `lane-closed` (`repo`, `pr`, `plan`, `digest`) and `lane-kept`
  (`repo`, `pr`, `plan`, `reason`: `defect` or `undetermined`), registered
  where `bin/fleet-emit` and `bin/fleet-events` already list event types.
  **That registration is outside this lease, and SPEC.md's event set is
  closed: "additions require a SPEC PR"** (SPEC.md, "Event record"; the same
  note heads `EVENT_TYPES` in `bin/fleet-emit`). See §3.
- `docs/meeting-triage.md`: a "What happens to the lane" section with the D1
  table.
- `docs/declared-behaviour.md` `### bin/fleet-triage`: the new forge writes
  (close, issue create and edit, lane comments) and the page.

## 3. Boundaries

- **Never merge, never delete a branch, never reopen.** Merging belongs to
  mergebot's rules and the human merger (ADR-0019 §4). A closed PR keeps its
  branch so the owner can reopen it, and reopening is a person's decision
  that this rule must not undo at the same lane head.
- **Do not change `bin/orchestrator` or `bin/fleet-watch`**, because they are
  outside this lease and the steward's meeting cadence is plan 0104's and
  0140's. A failed disposition reaches the owner by page and is retried by
  re-running `fleet-triage`, not by the callers (D2a).
- **Close only on `test-harness-gap` for every non-pass.** The 0156 lane on
  10-29 failed because the implementation was missing two runners: a real
  gap that looked like a broken test. Closing on anything less than a
  verified lane-side citation for every failure would throw that finding
  away.
- **Act on triage's verified document only, never on the raw findings or on
  test names.** The triager's classes pass the wrapper's evidence checks, and
  a raw pass/fail line does not. A collection error, such as a file that does
  not parse, is no exception: triage classifies it like any other non-pass.
- **No new event types without their registration.** If the implementer
  cannot register `lane-closed` / `lane-kept` inside this lease, they log the
  disposition through `fleet-triage`'s existing log and stop, naming the
  registration as the follow-up, rather than editing `bin/fleet-emit` outside
  the lease.
- **Wait for 0175.** Until 0175 lands, a meeting for a merged implementation
  can time out on its listing, so this rule may not fire for those plans.
  Both plans also touch `docs/declared-behaviour.md`.
- **`fleetforge` gains no verb, and `docs/forge.md` is not edited.** The doc's
  rule is that the module holds no close capability, and D2 keeps it. The
  close and the issue writes live in `bin/fleet-triage`, following the
  `fleet-rebase` precedent.

## 4. Definition of done

- `python3 -m pytest -q tests/` green, with no network.
- `tests/test_fleet_triage.py`, with a stub forge and fixture triage documents:
  - every non-pass `test-harness-gap` → one comment, then one close, on that
    lane only;
  - one `implementation-defect` → no close; an issue with the marker is
    created. A second run for the **same** digest goes through the
    already-done path, runs only pending dispositions, and creates no second
    issue. A run for a **new** digest of the same plan with a defect finds the
    marker and edits that issue's body rather than creating another;
  - two lanes each with an `implementation-defect` in one meeting → one issue
    whose body lists both lanes;
  - a non-pass present in `findings.json` but absent from the triager's
    `items` (so it is in `untriaged`) → that lane is not closed, even when
    every item that is present is a verified `test-harness-gap`;
  - `undetermined`, or triage exit `3` → no close, no issue, exactly one page
    per digest;
  - a lane PR the owner reopened is not re-closed by a later run with a
    **different** digest while its head is unchanged, **after `triage.json`
    for that implementation head has been overwritten** (the guard reads the
    lane-closed marker from the PR's comments). It is closed again only after
    its head moves;
  - a lane PR that is already closed gets no comment, no close and no event
    from a later meeting;
  - a lane whose current head differs from its `lanes[].head_sha` is skipped
    and logged: no comment, no close;
  - the triage comment POST reports failure but the comment exists: the
    dispositions are already in `triage.json` as pending, and the re-run's
    thread-marker return performs them;
  - a verified `skip-needs-contract` with nothing worse → no close, no page,
    one lane comment;
  - the issue lookup's listing fails → no new issue, a pending step;
  - a later meeting with no defect lane → one comment on the open marked
    issue, and the issue stays open;
  - `bin/fleetforge.py` is unchanged (a test asserts its write verbs are still
    the documented list);
  - a close that returns `(0, None)` three times: logged, `pending: "close"`
    recorded, exactly one page per (lane, digest) naming the retry command,
    exit code unchanged;
  - a close that fails once then succeeds within the run: no page;
  - after that failure, a second `run()` for the same digest goes through the
    already-done path, performs the pending close, and posts no second lane
    comment;
  - a caller-level test: with `findings_current` true for the heads,
    `orchestrator.meeting_step` (called with stubs, unchanged) does not run
    `fleet-triage`, which documents that the hand re-run in D2a is the only
    retry path;
  - an item classified `test-harness-gap` whose evidence did not verify
    counts as `undetermined`: no close.
- In `tests/test_fleet_triage.py`, with a stub transport: the close's
  method, path and payload (`PATCH`, `/repos/{repo}/pulls/{n}`,
  `{"state": "closed"}`), and the issue create, edit and list requests.

## 5. Handoff

- Name, in the PR body, the event-registration follow-up if D5's events were
  not registered. That follow-up is a SPEC.md pull request plus the two
  `EVENT_TYPES` edits, because the event set is closed.
- The owner decides whether `eunomia/meeting` becomes a required check on
  `main`, which would stop a lane from being merged by hand without a meeting.
  That is a branch-protection change, not code.

## 6. Resources

- `bin/fleet-triage` (`CLASSES`, the evidence rules, `main`'s post path).
- `bin/fleetforge.py` (read-only: `list_issue_comments`, `paged`, the
  transport) and `docs/forge.md` ("Four of these WRITE").
- `bin/fleet-rebase` `_close_relanded` (plan 0129): the close-through-transport
  precedent.
- `docs/meeting-triage.md`; plans 0102, 0103, 0140 and 0175.
- The 2026-10-31 sweep: closing comments on #1211, #1136, #1209, #1200, #1197,
  #1196, #1187, #1184 and #1217; issue #1253.
