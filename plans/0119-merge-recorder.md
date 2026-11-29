---
id: 0119-merge-recorder
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: a new recorder program that writes to operator/recordstore; no event type, lease or fleet.db table changes"
paths:
  - "bin/fleet-record"
  - "config/change-record.schema.json"
  - "tests/test_fleet_record.py"
  - "docs/fleet-record.md"
  - "plans/0119-merge-recorder.md"
depends_on:
  - "path:docs/adr/0020-a-merge-is-witnessed-by-an-account-that-did-not-make-it.md"
  - "path:docs/change-management.md"
---

# Every merge to main of a fleet repo gets a change record, written by an account that took no part in it

## 1. Goal

`bin/fleet-record` writes one change record (ADR-0020) to
`operator/recordstore` for every PR merged to `main` on a fleet
repository. It runs as the recorder account. It can also backfill records
from 2026-09-29 onward.

## 2. Deliverables

- **D1. `config/change-record.schema.json`**, a JSON Schema for exactly the
  fields `docs/change-management.md` §3 lists. Every field is required.
  Nullable fields (`pr`, `plan`, `reviews[].model`,
  `reviews[].session_uuid`, `supersedes`) are required and allow `null`. No
  additional properties are allowed. `schema` is `1`.
- **D2. `bin/fleet-record once`**: one pass over `FLEET_WATCH_REPOS`. For
  each repository, it lists PRs merged into `main`. Each PR with no record
  yet gets one, built entirely from forge reads:
  - **The PR itself:** `pr`, `title`, `base_ref`, `head_sha`, `merge_sha`,
    `merged_at`, `merged_by`, `author`, and `files` (changed paths).
  - **`plan`:** found from the body's line-anchored `Plan: <id>`, matched
    as fleet-watch's `MARKER` is. Record the plan file's `status:` on
    `main` at the merge's first parent, the last commit that changed the
    plan file before the merge, and the login that merged the PR carrying
    that commit. `null` if there is no marker.
  - **`reviews[]`:** every review on the PR, with Forgejo's `dismissed` and
    `stale` flags as read. `model` and `session_uuid` are parsed from the
    `Review-provenance:` line with the same expressions `bin/fleet-reviews`
    uses (`_PROV`, `_PROV_LINE`, `_PROV_SESSION`). If they are absent, both
    are `null`.
  - **`statuses[]`:** the latest status per context at `head_sha`, with
    `creator.login`.
  - **`required_contexts`:** `status_check_contexts` from
    `GET /repos/<r>/branches/main` as read now, or `[]` when
    `enable_status_check` is false. Do not use the branch-protections
    endpoint, which needs admin. The branch endpoint answers a read-only
    token. Verified 2026-10-06: `operator/speakhush` returned its two
    contexts, and `operator/eunomia` returned checks disabled.
  - **`autonomy`:** `fleet-config get autonomy --repo <r>` as read now.
  - **The rest:** `recorded_at`, `recorder_rev` (the eunomia commit the
    recorder runs from), `source`, and `supersedes: null`.
  - **`source`:** `observed` when `recorded_at` is within
    `FLEET_RECORD_WINDOW` (default 15 minutes) of `merged_at`, and `late`
    otherwise (ADR-0020 §5).

  The record is validated against D1 before it is written. A record that
  fails validation is not written, and the run pages.
- **D3. Storage.** A record is one file:
  `records/<owner>/<repo>/<YYYY>/<MM>/<merge_sha>.json`, keyed on
  `merged_at` **normalised to UTC** (Forgejo returns the server's offset), in a local clone of `operator/recordstore`. Write a
  record only if that path does not exist on the clone's `origin/main`;
  never overwrite one. Commit the pass's new records in one commit, as the
  recorder identity, and push over ssh. On a rejected push, fetch, drop any
  record now present upstream, and retry once. If it is still rejected,
  page.
- **D4. `bin/fleet-record backfill --since 2026-09-29`.** It builds the same
  records for merges since that date that have none, with
  `source: backfill`. It is idempotent: a second run writes nothing. When
  it finishes a repository, it writes `backfill/<owner>/<repo>.json`,
  naming the time the backfill ran. **`once` skips a repository that has
  no backfill file**, logging it once, and considers only merges after
  that time. So `once` never sweeps history and labels it `late`.
- **D4b. `bin/fleet-record publish`** commits what `fleet-attest` (plan
  0120) leaves in `FLEET_ATTEST_SPOOL`, as the recorder, through the D3
  push path:
  - only files under `reports/**` and `protection/**`. Any other path in
    the spool is refused and pages;
  - a path that already exists upstream is refused. Reports are never
    overwritten.

  Published files are removed from the spool only after the push
  succeeds. `once` runs `publish` at the end of each pass.
- **D5. Identity.** The token comes from `FLEET_RECORD_TOKEN_CMD`. `GET /user`
  must return `FLEET_RECORDER_ACCOUNT` (default `recordbot`), and that
  account must not be any account in `agent_roles()`. Either failure means
  the run writes nothing and pages.
- **D6. Paging** goes through `fleet-watch notify`, only for:
  - an identity failure;
  - a repository the recorder cannot read;
  - a record that fails validation;
  - a push still rejected after its retry.

  A normal pass logs one line per record written, and nothing else.
- **D7. `docs/fleet-record.md`**, covering:
  - what is recorded, and where;
  - why the recorder is separate from the merger (ADR-0020 §2);
  - `observed`, `late` and `backfill`;
  - running a backfill, and why `once` waits for it;
  - `publish`, and why the checker never holds this key;
  - the owner steps listed in §5.

## 3. Boundaries

- **Do not decide whether a merge was allowed.** Record what the forge
  shows, including approvals that are dismissed, stale or at an old SHA.
  *Why it matters:* ADR-0020 §1 keeps judging in plan 0120. A recorder that
  filters out "bad" reviews erases the evidence a failed check needs.
- **Do not import or call `bin/fleet-merge`'s checks, and do not change
  `bin/fleet-merge`, `bin/fleetlib.py` or `bin/fleet-watch`.** *Why it
  matters:* the merger may not witness itself (ADR-0020 §2). Sharing its
  code makes the record agree with the merger by construction. Those files
  are also in ADR-0019's enforcing set and under other plans' leases (0106,
  0108). Reading `agent_roles()` and calling `notify` is fine. Editing them
  is not.
- **Never modify or delete an existing record file, and never force-push.**
  *Why it matters:* ADR-0020 §3. Plan 0120 reports any change to a record as
  `record-edited`, so a recorder that "fixes" a record raises a false alarm
  against itself.
- **Do not mark a record `observed` because it was written by `once`.**
  `source` depends only on the time between merge and record. *Why it
  matters:* ADR-0020 §5. After an outage, `once` catches up on old merges,
  and those records were not taken at merge time.
- **Do not use the Forgejo contents API to write records.** Use a git clone
  and an ssh push. *Why it matters:* contents-API writes have silently
  dropped files in this fleet (plan 0004). A record that is lost
  silently is the failure this plan exists to prevent.
- **Do not use implbot's, revbot's or the owner's token for any
  read.** *Why it matters:* the witness has to be independent (ADR-0020
  §2). Borrowing an author or reviewer credential also hides whether the
  recorder itself can read each repository, which the owner has to grant
  explicitly.
- **Do not call a model.** *Why it matters:* ADR-0020 §2. A record has to
  be reproducible from forge reads.
- **Do not add the launchd unit in this PR.** *Why it matters:* a unit is
  the `deploy` kind (ADR-0014 §1), and plan 0121 adds it.

## 4. Definition of done

`tests/test_fleet_record.py`, against a fake forge and a local bare git
remote, proves:

- a merged PR produces one record that validates against the schema, at the
  documented path;
- a second `once` writes nothing;
- an existing record file is never rewritten, even when the forge state
  changed (for example, a review was dismissed after the merge);
- `source` is `observed` inside the window, `late` outside it, and
  `backfill` from `backfill`;
- `Plan: 0105` does not match a plan id `0105-a-…`, and the reverse;
- a review without a `Review-provenance:` line records `null` model and
  session;
- a `GET /user` mismatch, or an account in `agent_roles()`, writes nothing
  and pages;
- an upstream record that appears between fetch and push is dropped, and
  the retry succeeds;
- a record missing a required field is refused before any write.
- a merge at `2026-10-01T00:30:00+02:00` lands under `2026/09`;
- `once` writes nothing for a repository with no backfill file, and after
  backfill records only later merges;
- `required_contexts` is read from the branch endpoint, and is `[]` when
  `enable_status_check` is false;
- `publish` commits a spooled `reports/` file, refuses a spooled `records/`
  file, and refuses to overwrite an existing report.

Also: `python3 -m pytest tests/test_fleet_record.py -q` passes.

## 5. Handoff

Merge this PR only once the owner steps from ADR-0020's Consequences are
done:

- the `recordbot` account exists;
- `operator/recordstore` exists, with its protection;
- `recordbot` has read access on each fleet repository;
- `recordbot` has an ssh key on opshost;
- `recordbot`'s token is in keyvault.

Run `backfill --since 2026-09-29` once by hand after merge. Record how many
merges it found per repository, and any merge it could not read.

## 6. Resources

- lease: branch `feat/0119-…`; the paths above
- ADR-0020; `docs/change-management.md` §3 (the field list)
- `bin/fleet-reviews` (provenance parse); `bin/fleetforge.py` (`paged`)
