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
  id, so a retried POST is the same event; one is generated when absent).
- **An event already in `followup_decision_change` is never applied again.**
  Re-reading an old comment on every run does nothing. Nothing about the
  verb or the row's state decides this.
- **A new event becomes the current decision if its `decided_at` is newer
  than the current row's**, whatever its verb, and resets `acted_at` and
  `act_attempts`. An older one is recorded in the history only. So deciding
  again on purpose (a new comment, a new tap) always acts again, and nothing
  else does (reviews of #1574, rounds 1 to 3).
- The comment rule is unchanged: a whole line, from `FLEET_OPERATOR_UID`,
  newer than the latest triage.
- All three tables go in `bin/fleet-collect`'s `DURABLE_TABLES`.

### D3. `close` and `keep` are acted on, whatever their source, and retried

Each run, for every current decision with `acted_at` null, in every covered
repository whether or not it is due for triage. `followup_triage_batch = 0`
still pauses the whole run, acting included.
- **`close`**: close the issue with a comment naming the decision, its source
  and the time. Then set `acted_at`.
- **`fix`**: post today's one `fix-pending` note, with its text saying that
  filing a plan is not built yet (it names the abandoned plan 0084 today).
  Then set `acted_at`. Nothing is filed.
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
- **An issue with no triage comment** (an API `close` on an issue never
  triaged) is closed with a plain comment, never a crash (review of #1502, M).

### D4. Every pull request is given as a Minos link

As plan 0220 D4: `https://minospr.app/pr/<owner>/<repo>/<number>`.

### D5. Three routes on `fleet-depsd`, all behind the attest token

As plan 0220 D5: `GET /api/v1/followups` (ordered by highest current
severity, then newest), `POST /api/v1/followup-decisions` with `{repo, issue,
decision, request_id?}`, and `GET /api/v1/followups/agreement`. All three use the attest
token and the same-host peer check of `POST /api/v1/attestations`.
- Read a request body exactly to its `Content-Length`, with a cap. A body
  over the cap, or with no usable `Content-Length`, is answered 413 with
  `Connection: close`, and the server closes the connection, so no unread
  bytes are left to be parsed as the next request. The attestation route
  leaves an over-cap body unread today; do not copy it (review of #1502, L;
  review of #1572).
- **Only a follow-up issue can be decided.** The POST refuses (404) a
  `(repo, issue)` that is not an open issue in a repository `fleet-followups`
  covers, whose title matches `TITLE_RE` and whose author is the implementer
  account, as `matching_issues` decides, read from the forge at POST time. A mistyped number must never close an unrelated issue
  or pull request (review of #1572).
- The POST returns the issue in the GET's shape. A decision carries its
  verb, source, `decided_at`, `acted_at` and `act_attempts`, read from the
  row, and nothing about filing.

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
