---
id: 0220-a-triaged-followup-is-decided-and-fixed-from-one-place
status: abandoned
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
  - "docs/followups.md"
  - "docs/depsd.md"
  - "docs/fleet-db.md"
  - "docs/declared-behaviour.md"
  - "plans/0220-a-triaged-followup-is-decided-and-fixed-from-one-place.md"
depends_on:
  - "0186-followup-triage-has-its-own-seat"
  - "path:tests/test_followups_claude_token.py"
---

# A triaged follow-up is decided, and fixed, from one place

> **Abandoned (owner, 2026-11-16).** Its build, #1502, failed five review rounds on
> its size. Re-landed as plan 0241 (decisions recorded and acted on, and the
> API). A `fix` filing a plan PR is a later plan.

## 1. Goal

The owner decides each triaged follow-up issue as `close`, `keep` or `fix`,
from an issue comment as today or from an authenticated API the Lynceus app
will call. The API gives each finding its severity and gives every pull
request as a Minos link. A `fix` files one plan PR, titled `triage: …`,
covering the findings the triage marked `holds`. Every decision is recorded
beside the triage's verdicts, so how often the owner agrees with the triage
is a query.

## 2. Deliverables

### Why now (2026-11-10)

- Plan 0084 (`fix` becomes a plan PR) was abandoned on 2026-11-07 (#1411): it
  waited six weeks on an accuracy measurement nobody took, and the owner asked
  for it to be re-planned on plan 0186's seat.
- The owner chose, in chat on 2026-11-10, to drop that gate. A `fix` files a
  **plan PR**, which is reviewed and then merged by the owner before anything
  is built, so a wrong verdict costs one plan review and is caught at merge.
  The agreement record (D2) replaces the measurement.
- The owner wants to decide from the Lynceus app, sorted by severity, with
  every PR opened through Minos. Lynceus never posts as the owner, so the app
  needs a decision route, as plan 0181's `POST /api/v1/attestations` gave it
  for attesting. The Lynceus screen is its own plan in operator/lynceus, built
  against D5's contract.
- This text re-lands #1461 with its review's findings and the owner's two
  additions (severity, Minos links).

### D1. Triage items are stored with their severity

`fleet-followups` owns `followup_item` (`SCHEMA`, created by
`fleet-db-migrate`): `repo`, `issue`, `item_key`, `item_text`, `severity`
(`high`/`medium`/`low`, parsed from the issue line's `**HIGH**`,
`**MEDIUM**` or `**LOW**` marker; `unknown` when there is none), `verdict`
(`holds`/`gone`/`unclear`), `evidence` (at most 500 characters),
`triage_sha`, `runner`, `current` (1 for items in the issue's latest triage,
0 otherwise), `created_at`, `updated_at`. Primary key
`(repo, issue, item_key)`.

- `item_key` is the SHA-256 of the item line's text after its checkbox and
  severity marker, so the same finding keeps its key across triages.
- A triage writes every item it judged with `current = 1` and sets
  `current = 0` on that issue's other rows, in one transaction, through one
  stamping helper. Every reader (D3, D5, `agreement`) uses `current = 1`
  rows only, so a finding a later triage dropped never reaches a `fix` draft.

### D2. A decision has one current row and a history

- `followup_decision`: `repo`, `issue` (primary key), `decision`
  (`close`/`keep`/`fix`), `source` (`comment`/`api`), `decided_at` (the
  comment's `created_at`, or the API request's time), `plan_pr` (null until
  D3 files one), `fix_attempts` (integer, D3), `created_at`, `updated_at`.
- `followup_decision_change`: one row per decision: `repo`, `issue`,
  `decision`, `source`, `source_ref` (the comment id, or a UUID for an API
  call), `principal` (`owner-comment` or `lynceus`), `decided_at`, the
  `current` verdict counts at that moment (`holds`, `gone`, `unclear`),
  `created_at`, `updated_at`. Unique on `(source, source_ref)`, so re-reading
  the same comment every run records nothing new.
- **Which decision wins:** the latest `decided_at`, whichever source. A verb
  comment older than the current decision is recorded in the history and does
  not change the current row. The comment rule itself is unchanged: a whole
  line, from `FLEET_OPERATOR_UID`, newer than the latest triage.
- All three tables are in `bin/fleet-collect`'s `DURABLE_TABLES`;
  `tests/test_config_durability.py` passes.

### D3. `fix` files one `triage:` plan PR

When an issue's current decision is `fix` and its `plan_pr` is null, the next
run, carrying 0084's rules over:

1. **Refuses** with one comment on the issue, and files nothing, when the
   issue's repo is not dispatchable: the broker's protection verdict is not
   `ok`, or the repo is not in `config/repos.conf`. A plan there would never
   ignite.
2. **Recovers before drafting**: if an open PR by the implementer account
   already names this issue in its body (`Follow-ups of <repo>#<N>`), records
   its number in `plan_pr` and stops. A crash between opening the PR and
   recording it therefore never files a second one.
3. **Picks the plan id** by sweeping `plans/` on every branch of the repo.
4. **Drafts** in one session on the triage seat (plan 0186), with the triage's
   read-only tools and checkout, from the `current` items whose verdict is
   `holds`, with their severity and evidence, in `docs/feature-plans.md`
   format. `paths` names only files the evidence names. `gone` and `unclear`
   items are not included.
5. **Lints** the draft at `status: ready`. If lint fails, comments the lint
   output on the issue, files nothing, and increments `fix_attempts`. At 2
   failed attempts it stops retrying and the comment says so; a new `fix`
   decision resets the count. Each drafting session counts against
   `followup_triage_batch`.
6. **Opens** the PR with `~/bin/forgejo-open-pr.sh` (operator/hosttools
   `bin/forgejo-open-pr.sh`, at bb7b638: `<owner/repo> <head> <base> <title>
   [body-file]`, authoring as the implementer account) titled
   `triage: <plan title> (follow-ups of #N)`, with no `Plan:` marker, and a
   body naming the issue as `Follow-ups of <repo>#<N>` and the triage SHA.
   The call site carries a comment naming that repository, script and commit.
7. **Reviews** it with `dispatch-review.py --post --no-followups` (talos,
   `args.no_followups`), so the plan PR's own deferred findings stay on the PR
   instead of feeding a new follow-up issue back into this loop.
8. **Records** `plan_pr` and comments the PR on the issue as a Minos link
   (D4).

**One plan PR per issue.** While `plan_pr` is open, the issue is skipped by
triage and by `fix`. When the plan PR merges, the issue gets a comment naming
the plan and is closed: the owner's merge is the decision. A plan PR closed
without a merge clears `plan_pr`, and the issue returns to triage.

`close` and `keep` behave as today.

### D4. Every pull request is given as a Minos link

Anywhere this plan shows a pull request (an issue comment, an API field), it
is `https://minospr.app/pr/<owner>/<repo>/<number>`, the universal link Minos
claims (`applinks:minospr.app`, path `/pr/*`), so a tap opens Minos, not the
forge.

### D5. Three routes on `fleet-depsd`, all behind the attest token

All three use the attest token and the same-host peer check of
`POST /api/v1/attestations` (plan 0181), because they return finding text and
quoted code from private repositories.

- `GET /api/v1/followups`: every follow-up issue with a triage, ordered by
  its highest `current` severity (high, medium, low), then newest. Each issue:
  repo, number, title, the reviewed PR's number and Minos link, triage SHA and
  time, counts by severity and by verdict, the current decision, `plan_pr` and
  its Minos link, and its `current` items (severity, verdict, text,
  evidence).
- `POST /api/v1/followup-decisions` with `{repo, issue, decision}`: writes D2
  with `source = api`, `principal = lynceus`, `decided_at` = now, and returns
  the issue in the same shape as one entry of the GET.
- `GET /api/v1/followups/agreement`: the agreement figures below.

`fleet-followups agreement [--repo R] [--json]` reports the same thing from
`followup_decision_change`: a decision **agrees** when `close` was made on
counts with `gone > holds`, or `fix`/`keep` with `holds >= gone`; `unclear`
is not counted. It prints decisions, agreements and the rate.

## 3. Boundaries

- **Do not merge or dispatch anything from `fix`,** because the owner's merge
  of a plan PR is the only ignition (ADR-0004; ADR-0019 for autonomous
  repos), and that merge is what makes dropping the accuracy gate safe.
- **Do not let any route post as the owner,** because Lynceus never speaks as
  the owner. A decision is recorded in `fleet.db` and the next run acts on it.
- **Do not include `gone`, `unclear` or non-`current` items in a `fix`
  draft,** because a plan built on findings the triage could not confirm, or
  no longer listed, sends an implementer to fix what may not exist.
- **Do not serve finding text without the token,** because it can quote code
  from private repositories, unlike the plan metadata `GET /api/v1/holds`
  returns.
- **Reuse the attest token,** because a decision from Lynceus is the same kind
  of owner action as an attestation, from the same client, and a second token
  is a second thing to seed and rotate.
- **Do not add `created_by`/`updated_by` to current-state rows,** because who
  decided lives in `followup_decision_change.principal`, per the fleet's
  table conventions.
- **No Lynceus code here,** because the screen is operator/lynceus's own plan;
  D5's shapes are the contract, documented in `docs/depsd.md`.

## 4. Definition of done

- `python3 -m pytest tests/test_followup_decisions.py tests/test_fleet_depsd_followups.py tests/test_config_durability.py -q`
  passes. With a fake forge, a fake seat, a fake `forgejo-open-pr.sh` and a
  fake `dispatch-review.py`:
  - a triage stores items with severity and `current`; a later triage that
    drops an item leaves it `current = 0`, and it reaches no draft or route;
  - the same verb comment read twice records one history row; a comment older
    than an API decision does not override it; the newer one wins either way;
  - `fix` files exactly one `triage:` PR with only `current` `holds` items, a
    second run files nothing, and an open PR naming the issue is recovered
    instead of re-filed;
  - a non-dispatchable repo is refused with one comment;
  - lint failure files nothing, comments, and stops after 2 attempts;
  - a merged plan PR closes the issue; a closed-unmerged one clears `plan_pr`;
  - every PR in a comment or a route is a `minospr.app/pr/…` link;
  - all three routes refuse a missing or wrong token and a non-local peer;
  - the GET orders by severity, and `agreement` gives the expected figures for
    a hand-built history.
- `docs/followups.md`, `docs/depsd.md` (with the three routes' request and
  response shapes), `docs/fleet-db.md` and `docs/declared-behaviour.md` are
  updated.
- Live, after merge, the owner's step, written in the PR body: one `fix` from
  the API on a real triaged issue files one `triage:` plan PR, linked from the
  issue through Minos.

## 5. Handoff

In the pull request body, record:

- the three routes' request and response shapes, for the Lynceus plan;
- the owner's live `fix` step;
- that `fix` has no accuracy gate, by the owner's choice of 2026-11-10, and how
  to read `agreement`.

## 6. Resources

- `bin/fleet-followups`, `docs/followups.md` (plan 0083, the triage).
- `plans/0084-a-fix-reply-becomes-a-plan-pr.md` (abandoned; D3 carries its
  rules), `plans/0186-followup-triage-has-its-own-seat.md`, plan 0219 (the
  triage's token), #1461 and its review (the first filing of this plan).
- `bin/fleet-depsd`: `POST /api/v1/attestations` (plan 0181), the pattern for
  D5.
- `bin/fleet-collect` `DURABLE_TABLES`; the `design-a-table` conventions.
- Minos's link format: operator/pr-proxy `site/` (`minospr.app/pr/owner/repo/N`).
