---
id: 0241-a-followup-decision-is-recorded-and-acted-on-from-any-source
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-followups"
  - "bin/fleet-depsd"
  - "bin/fleet-db-migrate"
  - "bin/fleet-collect"
  - "tests/test_followup_decisions.py"
  - "tests/test_fleet_depsd_followups.py"
  - "tests/test_config_durability.py"
  - "tests/test_fleet_followups.py"
  - "docs/followups.md"
  - "docs/depsd.md"
  - "docs/fleet-db.md"
  - "docs/declared-behaviour/fleet-followups.md"
  - "docs/declared-behaviour/fleet-depsd.md"
  - "plans/0241-a-followup-decision-is-recorded-and-acted-on-from-any-source.md"
depends_on: []
---

# A follow-up decision is recorded, and acted on, from a comment or from Lynceus

## 1. Goal

The owner decides each triaged follow-up issue as `close`, `keep` or `fix`,
from an issue comment as today or from an authenticated API the Lynceus app
will call. Every decision is recorded beside the triage's verdicts, with each
finding's severity, and every pull request is shown as a Minos link. `close`
and `keep` are acted on whichever way they were made. `fix` is recorded here,
and a later plan turns it into a plan PR.

## 2. Deliverables

### Why (owner, 2026-11-16)

This is the first half of a re-land of plan 0220, which the owner split in
two after its implementation (#1502, 1,882 lines, 15 files) failed five
review rounds. Its HIGHs were not in the idea but in the size:
- a decision made through the API was recorded and never acted on;
- a decision that failed to act was never retried;
- `keep` stopped an issue from ever being re-triaged;
- an issue's plan PR was found by a substring match.

The owner chose to land this half first (2026-11-17): decisions and the API,
the half that lets the owner decide from the phone. Filing a plan for a
`fix` is a later plan, designed once this one has run on real issues. Plan
0220 is set to `abandoned` in this filing PR.

Three review rounds on the two-plan version (#1572, #1574) each found a
HIGH in the rule for when a decision is "new", because it was keyed on the
verb and the row's state. This plan keys it on the event instead (D2).

The triage runs every night. On 2026-11-16 it judged ten issues and
recommended `fix` on all ten, and nothing acts on that today unless the owner
comments a verb on each issue.

### D1. Triage items are stored with their severity

As plan 0220 D1, unchanged. `followup_item`, owned by `fleet-followups` and
created by `fleet-db-migrate`, has these columns:
- `repo`, `issue`, `item_key`, `item_text`;
- `severity` (`high`/`medium`/`low`/`unknown`, from the line's `**HIGH**`,
  `**MEDIUM**` or `**LOW**` marker);
- `verdict` (`holds`/`gone`/`unclear`);
- `evidence` (at most 500 characters);
- `triage_sha`, `runner`, `current`, `created_at`, `updated_at`.

The primary key is `(repo, issue, item_key)`. `item_key` is the SHA-256 of
the line after its checkbox and marker. A triage writes its items with
`current = 1`, and sets `current = 0` on that issue's other rows, in one
transaction through one stamping helper.

**Backfill (review of #1574, HIGH).** An issue triaged before this plan has
no items. The first run after deploy, and any run that finds an open
follow-up issue with a triage comment but no `current` items, parses that
latest triage comment with the same parser and stamps its items, with no
model session. So every issue triaged before deploy is in the GET and can
be decided at once.

**Open or closed.** Each run records each follow-up issue's forge state
(`issue_state`, `open`/`closed`, on `followup_decision`'s sibling
`followup_issue` row: `repo`, `issue`, `reviewed_pr`, `issue_state`,
`triaged_at`, `updated_at`; it also goes in `DURABLE_TABLES`).
`reviewed_pr` is the number in the issue's title (`TITLE_RE`), and is what
the Minos link in D5 points at. An issue closed by hand or by a PR keyword
is marked closed on the next run and leaves the GET.

### D2. A decision is one event, acted on at most once

- **`followup_decision`**: `repo`, `issue` (primary key), `decision`
  (`close`/`keep`/`fix`), `source` (`comment`/`api`), `source_ref`,
  `decided_at`, and two more columns (review of #1502, H1–H2):
  - `acted_at`: null until this plan's run has carried out the decision.
  - `act_attempts`: the number of failed attempts.

  Plus `created_at` and `updated_at`.
- **`followup_decision_change`**: as plan 0220 D2. One row per decision,
  unique on `(source, source_ref)`, with `principal` (`owner-comment` or
  `lynceus`) and the `current` verdict counts at that moment.
- **A decision is an event, identified by `(source, source_ref)`**: the
  comment's id, or for the API, the request's `request_id` (a client-chosen
  id, so a retried POST is the same event; D5 refuses a POST without one).
- **An event already in `followup_decision_change` is never applied again.**
  Re-reading an old comment on every run does nothing. Nothing about the
  verb or the row's state decides this.
- **A new event becomes the current decision if it is later than the
  current row's event**, whatever its verb, and resets `acted_at` and
  `act_attempts`. "Later" is `decided_at`. On an exact tie, an API event
  beats a comment (a tap in the app is the more deliberate act), and two
  comments order by comment id, which the forge assigns in order. Two API
  events order by the time `fleet-depsd` received them (microseconds), then
  by `request_id`. So every pair of events has one order. An earlier one is
  recorded in the history only. So deciding
  again on purpose (a new comment, a new tap) always acts again, and nothing
  else does (reviews of #1574, rounds 1 to 3).
- **Applying an event, and marking it acted, are each one transaction**
  (review of #1574, HIGH). The history insert and the current-row update
  commit together. Marking acted, and counting a failure, update the row
  only `WHERE source = ? AND source_ref = ?` of the event that was acted on.
  If a newer event replaced the row meanwhile, the update touches nothing,
  and the newer event is acted on by its own run.
- **The comment rule is today's**: a whole line, from `FLEET_OPERATOR_UID`,
  newer than the latest triage, and a comment naming two verbs is ignored.
  A comment is one event when first read. Editing it later changes nothing;
  a new decision is a new comment.
- **Every act is idempotent, checked on the forge, so no seed is needed**
  (review of #1574, rounds 4 and 5). Each comment this plan posts carries a
  hidden marker, `<!-- followup-decision:<source>:<source_ref> -->`. Before
  posting, the run reads the issue's comments, and if the marker is already
  there, on a comment by the fleet's own posting account, it sets
  `acted_at` and posts nothing. A marker in anyone else's comment is
  ignored. A `fix` comment that already
  has today's `fix-pending` note after it counts as acted, and a `close` on
  an issue already closed counts as closed. So the first run after deploy
  acts on every pending comment exactly once, a decision posted just before
  deploy is not lost, and a comment whose `acted_at` write failed is never
  posted twice.
- All four tables (`followup_item`, `followup_issue`, `followup_decision`,
  `followup_decision_change`) go in `bin/fleet-collect`'s `DURABLE_TABLES`.

### D3. `close` and `keep` are acted on, whatever their source, and retried

Each run, for every current decision with `acted_at` null, in every
repository `fleet-followups` triages today (its existing repository list,
with `followups.conf` `OFF` respected), whether or not any repository's
timer is due. The run's "no repo is due" early return comes after acting;
its "every repo is off" return still comes first.
`followup_triage_batch = 0` still pauses the whole run, acting included.
- **Re-read the current row right before each forge write.** If its event is
  no longer the one being acted on, stop; the newer event is acted on in
  its turn.
- **`close`**: close the issue, ticking `gone` items in the body as today's
  close does, then post one marked comment naming the decision, its source
  and the time, then set `acted_at`. A failed close posts nothing.
- **`fix`**: post today's one `fix-pending` note, with its text saying that
  filing a plan is not built yet. It no longer names the abandoned plan
  0084. Then set `acted_at`. Nothing is filed.
- **A close is final (owner, 2026-11-17).** Any decision on an issue that
  is closed on the forge, closed by this plan, a person or a PR keyword, is
  set acted and nothing is posted. This plan never reopens an issue. To
  change a decision after a close, the owner reopens the issue by hand, and
  a decision made after that is acted on normally (reviews of #1574, rounds
  5 to 7).
- **A decision older than the issue's latest reopen is history only.** When
  a current `close` is about to be acted on, read the issue's timeline. If
  the issue was reopened after the decision's `decided_at`, set it acted and
  post nothing, so a close from before a hand reopen never closes the issue
  again.
- **`keep`**: comment once, then set `acted_at`. This replaces today's
  silent `keep`; update `test_keep_does_nothing_and_fix_says_so_once` in
  `tests/test_fleet_followups.py` to match (review of #1574, HIGH). Keep
  today's rule that the
  issue is re-triaged after its window (30 days). `keep` holds an issue only
  until then, and never for good (review of #1502, H3).
- **A failure** (the forge refuses, or times out) increments `act_attempts`
  and leaves `acted_at` null, so the next run tries again. At 3 failures, page
  once and stop retrying. A new event resets the count.
- **Work only from the stored row**, so an API decision is acted on exactly as
  a comment decision is (review of #1502, H1).
- A comment decision needs a triage comment (today's `pending_verb`), and
  the POST needs a current triage (D5), so no decision exists for an
  untriaged issue. A triage comment with no parsable items is acted on with
  a plain comment, never a crash (review of #1502, M).
- **The triage comment's reply instructions** (`render_triage`) say what
  each verb now does: `keep` comments and holds for 30 days, `fix` is
  recorded and filing a plan is not built yet. They stop citing plan 0084.

### D4. Every pull request is given as a Minos link

As plan 0220 D4: `https://minospr.app/pr/<owner>/<repo>/<number>`.

### D5. Three routes on `fleet-depsd`, all behind the attest token

`GET /api/v1/followups`, `POST /api/v1/followup-decisions` with `{repo,
issue, decision, request_id}`, and `GET /api/v1/followups/agreement`. All
three use the attest token and the same-host peer check of
`POST /api/v1/attestations`. This plan defines the shapes; plan 0220 D5 is
not the reference.
- **GET** returns one object per follow-up issue whose `issue_state` is
  `open` and which has `current` items, from the database alone, with no
  forge read: `repo`,
  `issue`, `reviewed_pr` and its Minos link, `triaged_at`, its `current` items (`severity`,
  `verdict`, `text`, `evidence`), and `decision` (verb, `source`,
  `decided_at`, `acted_at`, `act_attempts`) or null. Order: highest current
  severity (`high`, `medium`, `low`, `unknown`), then latest `triaged_at`.
- **`request_id` is required** (400 without it), so a retried POST is always
  the same event.
- **`request_id` reuse:** the same `request_id` with the same
  `(repo, issue, decision)` is the same event (200, no change). With any of
  them different it is refused, 409, and nothing is recorded. Lynceus sends
  a fresh id per tap.
- Read a request body exactly to its `Content-Length`, with a cap. A body
  over the cap, or with no usable `Content-Length`, is answered 413 with
  `Connection: close`, and the server closes the connection, so no unread
  bytes are left to be parsed as the next request. The attestation route
  leaves an over-cap body unread today; do not copy it (review of #1502, L;
  review of #1572).
- **Only a follow-up issue can be decided.** The POST refuses (404) a
  `(repo, issue)` that is not an open issue in a repository `fleet-followups`
  covers, whose title matches `TITLE_RE` and whose author is the implementer
  account, read from the forge at POST time with one issue read, and that
  has a current triage in the database (409 `not triaged` otherwise). A forge
  that cannot be read answers 503, never 404. A mistyped number must never close an unrelated issue
  or pull request (review of #1572).
- **Response shapes.** GET: `{"followups": [<issue>, ...]}`. POST: 201 with
  `{"followup": <issue>}` for a new event, 200 with the same body for a
  repeated `request_id`, and errors as `{"error": "<reason>"}`. An `<issue>`
  is the object above, with the Minos link in `reviewed_pr_url`. A decision
  carries its verb, source, `decided_at`, `acted_at` and `act_attempts`,
  read from the row, and nothing about filing. Agreement: the same object
  `fleet-followups agreement --json` prints.

`fleet-followups agreement [--repo R] [--json]` reports from
`followup_decision_change`, as plan 0220 defines it. It is read-only, and does
not create the database or a table when one is missing (review of #1502, L).

## 3. Boundaries

- **Do not file anything for `fix`, and add no filing columns,** because
  filing a plan PR is a later plan, and that half held most of 0220's and
  #1574's HIGHs. Recording it here is complete.
- **Never decide "new" from the verb or the row's state,** because every
  such rule in #1574 either re-applied an old comment or swallowed a
  deliberate re-decision. The event's identity decides.
- **Act from the stored current row, never from where the decision came
  from,** because 0220's build acted only on comment verbs, and an API
  decision then did nothing.
- **Never mark a decision acted before the forge write succeeds,** because a
  lost close would otherwise never be retried.
- **Do not let any route post as the owner,** because Lynceus never speaks as
  the owner. A decision is recorded, and the next run acts on it.
- **Do not serve finding text without the token,** because it can quote code
  from private repositories.
- **Reuse the attest token,** because a decision from Lynceus is the same kind
  of owner action as an attestation.
- **No actor columns on current-state rows,** because who decided lives in
  `followup_decision_change.principal` (the fleet's table conventions).
- **No Lynceus code,** because the screen is operator/lynceus's own plan.

## 4. Definition of done

- `python3 -m pytest tests/test_followup_decisions.py tests/test_fleet_depsd_followups.py tests/test_config_durability.py tests/test_fleet_followups.py -q`
  passes. With a fake forge:
  - Items are stored with severity and `current`. A dropped item becomes
    `current = 0`, and reaches no route.
  - The same comment read twice records one history row. An older comment does
    not override a newer API decision.
  - An acted `keep` or `close` comment, re-read on later runs, does nothing.
  - A new `keep` comment after an acted `keep` comments again. A new `fix`
    after a `fix` that failed 3 times resets the count.
  - Two POSTs with the same `request_id` record one event.
  - The same `request_id` with a different decision is refused with 409.
  - Two decisions with the same `decided_at` apply in history order.
  - A newer event arriving while an older one is being acted on is not
    marked acted by the older one's run.
  - A `fix` comment that already has its `fix-pending` note is not noted
    again on the first run; a `keep` posted just before deploy is acted on.
  - A comment posted, then an `acted_at` write that fails: the next run finds
    the marker and posts nothing.
  - A close that fails posts no comment; the retry closes and comments once.
  - A `keep` recorded after a `close` closed the issue is set acted, posts
    nothing, and the issue stays closed. No path reopens an issue.
  - A `close` comment from before a hand reopen does not close the issue
    again.
  - A marker in a comment by another account does not count as acted.
  - A POST without `request_id` is refused with 400; a POST for an untriaged
    follow-up with 409.
  - An API decision is acted on in a run where no repository's timer is due.
  - An issue triaged before deploy is backfilled on the first run without a
    model session, appears in the GET, and can be decided by POST.
  - An issue closed by hand leaves the GET on the next run, and a pending
    `keep` on it does not reopen it.
  - Every pair of events with the same `decided_at` has one order.
  - The triage comment's reply instructions no longer cite plan 0084.
  - A `fix` posts one `fix-pending` note and files nothing.
  - An **API** `close` closes the issue on the next run, as a comment `close`
    does. An API `keep` comments once.
  - A failed close is retried on the next run, and pages once at 3 failures. A
    new decision resets the count.
  - A `keep` issue is re-triaged after its window.
  - An API `close` on an issue with no triage comment closes it without an
    error.
  - Every PR in a comment or a route is a `minospr.app/pr/…` link.
  - All three routes refuse a missing or wrong token and a non-local peer. A
    POST whose body exceeds the cap is refused, and the next request on that
    connection is closed by the server. A POST for an issue that is not an
    open follow-up issue is refused with 404 and records nothing.
  - `agreement` gives the expected figures for a hand-built history, and on a
    missing database it creates nothing and exits non-zero.
- `docs/followups.md`, `docs/depsd.md` (with the routes' request and response
  shapes), `docs/fleet-db.md` and the two declared-behaviour files are
  updated.
- `python3 bin/fleet-plan lint plans/0241-a-followup-decision-is-recorded-and-acted-on-from-any-source.md`
  reports 0 problems.

## 5. Handoff

In the PR body: the routes' shapes (the contract for the Lynceus screen), and
how to read `agreement`.

## 6. Resources

- Plan 0220 (abandoned here) and #1502's five review rounds, the list of what
  not to repeat
- `bin/fleet-followups`, `docs/followups.md`; `bin/fleet-depsd`
  `POST /api/v1/attestations` (plan 0181); `bin/fleet-collect`
  `DURABLE_TABLES`
