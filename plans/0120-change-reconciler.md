---
id: 0120-change-reconciler
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: a new read-only checker that writes reports to operator/recordstore; no event type, lease or fleet.db table changes"
paths:
  - "bin/fleet-attest"
  - "tests/test_fleet_attest.py"
  - "docs/fleet-attest.md"
  - "plans/0120-change-reconciler.md"
depends_on:
  - "path:bin/fleet-record"
  - "path:config/change-record.schema.json"
  - "path:bin/fleet-merge"
  - "path:docs/change-management.md"
---

# Every commit on main is matched to a change record and checked against the controls, and each month gets an attestation

## 1. Goal

`bin/fleet-attest` tests every change record against checks A1–A8 in
`docs/change-management.md`. It reports every exception, and on the first
of each month writes an attestation for the previous month to
`operator/recordstore`. That builds a running history showing the
change process held, or where it did not.

## 2. Deliverables

- **D1. `bin/fleet-attest check`.** The period is a SHA range, never a
  date. **"The default branch" below is each repository's own
  `default_branch`, read from `GET /repos/<r>`. It is not always `main`:
  `operator/evalset` uses `master`, and `fleet-record` (plan 0126)
  records by default branch.** For each repository in `FLEET_WATCH_REPOS`,
  `check` starts from the default-branch tip SHA named in the latest
  report. A repository with no report yet starts from an owner-supplied
  `--from <repo>=<sha>`. A repository with neither is **skipped and
  reported** as `rule` (check A1, "no start SHA"). The run continues for
  the others, so adding a repository to the fleet never halts the weekly
  check. It runs these checks, with the ids from
  `docs/change-management.md`:
  - **A1 (C1).** Walk the default branch's first-parent history from the
    start SHA to the tip. Never use `--since` or any commit date: dates are set by
    whoever commits, so a backdated commit would hide itself.
    - Every commit must equal some record's `merge_sha`. Any that does not
      is `unrecorded`.
    - If the start SHA is not an ancestor of the tip, the class is
      `history-rewritten`.
    - Do not read the repository's merge-style settings. They are current
      forge state, which this tool must not judge by, and Forgejo's
      defaults allow rebase everywhere. Match by `merge_sha` only. A
      first-parent commit that matches no record is `unrecorded`, whatever
      merge style produced it.
  - **A2 (C2).** A record merged by the agent merger must have `plan` set,
    with `status_at_merge: ready` and `commit_merged_by` equal to the human
    merger.
  - **A3 (C3).** If the agent merger merged it, both of these accounts must
    have an `APPROVED` review on it:
    - the `reviewer` account;
    - the `second_reviewer` account.

    Each review must be not dismissed, not stale, have `commit_id ==
    head_sha`, and have a non-null `model`. A3 applies only to agent merges. For owner merges, the report
    counts how many had a reviewer approval at the head and how many did
    not. That is a count, not an exception (`docs/change-management.md`
    C3).
  - **A4 (C4).** No agent account approved or merged a change it authored:
    - if `merged_by` is the agent merger, `author` is not the agent merger
      and is not an approving reviewer account;
    - no approving `reviews[].account` equals `author`;
    - the recorder account appears in no role.

    The owner authoring and merging their own change is allowed, and is
    counted.
  - **A5 (C5).** Every context in `required_contexts` has a `statuses[]`
    entry at `success`. If not, the exception is `red-ci`.
  - **A6 (C6).** `merged_by` is one of:
    - the human merger;
    - the agent merger, on a repository that was autonomous at `merged_at`,
      within ADR-0019 §4's limits.

    The limits are checked from `files`, by path. eunomia has no PR-kind
    classifier on `main` yet. An agent merge is either a `src` PR or a
    `tests` PR.

    A `src` PR passes only if all of these hold:
    - it has no file under `docs/adr/**` or `tests/lane/**`;
    - it has no file in `ENFORCING`;
    - under `plans/**`, it has nothing but `plans/<plan.id>.md`;
    - it has nothing under `launchd/` or `.forgejo/`, which are `deploy`
      kind;
    - under `docs/`, it has nothing that ADR-0014's kind map names as a
      flow spec. Operational docs under `docs/` are `src` kind (ADR-0014
      §1–§2), and mergebot's own check 4 allows them. Flagging them would
      page the owner on every planned PR that ships its doc page. Until
      the kind map exists on `main`, only `docs/adr/**` is refused;
    - if it changes `plans/<plan.id>.md`, the base and head contents
      differ only in the `status:` line, `ready` to `done`. The record's
      `files` gives the path; the two contents are read from git at the
      record's SHAs, not from the forge.

    A `tests` PR passes only if every file is under `tests/lane/**`.
    Autonomy at `merged_at` comes from the ledger's `fleet-setting-changed`
    events for `autonomy`, never from the record's `autonomy` field, which
    is read at record time, and never from fleet.db's
    `repo_setting_change` table. `fleet-collect` does not rebuild that
    table from the ledger, so after a database rebuild it is empty and
    every mergebot merge would fail A6.
  - **A7 (C7).** List every `fleet-setting-changed` event for `autonomy`
    in the period. Snapshot each repository's default-branch protection
    rule into
    `protection/<owner>/<repo>.json` in the evidence repository. Any change
    since the last snapshot, and every autonomy change, is
    `control-change`.
  - **A8 (C8).** In the evidence repository's history since the
    evidence-repository SHA named in the latest report, any
    commit that modifies or deletes a file under `records/` is
    `record-edited`. Records with `source` `late` or `backfill` are counted
    separately in the report. They are not exceptions.

  Every other failed check is class `rule`, with the check id. There is no
  `owner-merge` class: ADR-0019 §2 requires the owner to merge most PR
  kinds, so the report counts merges by merger instead. Every
  exception gets a stable, slash-free id, used as the disposition file
  name: `<check>-<owner>--<repo>-<key>`. `<key>` is the commit's `sha12`
  for a per-commit exception. For a repository-level one
  (`history-rewritten`, "no start SHA", `control-change`), it is the
  `sha12` of the tip or snapshot that showed it.
- **D2. Dispositions.** For each exception, the owner can add
  `dispositions/<exception-id>.md` to the evidence repository by PR. The
  report shows an exception as disposed if that file exists, and open if
  not. Nothing in this plan writes a disposition.
- **D3. `bin/fleet-attest report --month YYYY-MM`** writes
  `reports/YYYY-MM.md` and `reports/YYYY-MM.json` to the evidence
  repository. Both contain the same facts:
  - the period;
  - per repository: merges, fully evidenced merges, and records by
    `source`;
  - exceptions by class, each with its id and whether it is open or
    disposed;
  - the eunomia commit the report was produced from.

  `--month previous` means the calendar month before today, in UTC.
  Each report also names, per repository, the default-branch tip SHA it attested
  through, and the evidence repository's SHA. The next `check` starts from
  those.

  A report for a month that already has one is refused. With `--rerun`, it
  writes `reports/YYYY-MM.rN.md` and `.rN.json`, using the next free `N`,
  and both name the report they follow.

  **fleet-attest never holds the recorder's key or token.** It writes its
  outputs to `FLEET_ATTEST_SPOOL` (default
  `~/dev/.fleet/recordstore-spool/`). That covers reports and the
  protection snapshots from A7. `fleet-record publish` commits only
  `reports/**` and `protection/**` from the spool, and refuses anything
  else. An amendment to plan 0119 adds `publish`.
- **D4. Paging.** `check` pages once per run through `fleet-watch notify`,
  only when there are exceptions not seen in an earlier run. The page gives the count and the class,
  not one page per exception.
- **D5. `docs/fleet-attest.md`**, covering:
  - the checks;
  - the exception classes;
  - dispositions;
  - how to read a report;
  - how to run `check` for an ad-hoc period.

## 3. Boundaries

- **Do not import `bin/fleet-merge`'s checks or call them.** Write A2–A6
  independently. *Why it matters:* this is the detective control for
  mergebot's preventive one. Shared code means a bug in mergebot is also a bug
  in the check meant to catch it. The one constant both need, `ENFORCING`,
  is held here as its own copy, and a test asserts it equals
  `bin/fleet-merge`'s.
- **Do not judge a merge by forge state read now.** Judge it only by its
  record, plus the autonomy history. *Why it matters:* reviews get
  dismissed and branches get deleted after a merge (ADR-0020 Context). A
  check that re-reads the forge passes or fails a merge based on what
  happened afterwards.
- **Do not treat a missing `model` as a match or a mismatch.** A3 fails it
  as unprovable. *Why it matters:* a review records the model that wrote it
  (ADR-0024 §4), and a null shows the provenance line broke.
  *(Amended 2026-10-21 by ADR-0024: A3 read "The two `model` values must
  differ", and this boundary cited ADR-0019 §3's different-models rule. Two
  reviewers may run one model; A3 checks both accounts approved at the head.)*
- **Do not read the recorder's key or token, and do not push to the
  evidence repository.** *Why it matters:* A8 checks that records were not
  edited. If the checker held the credential that can edit them, it would
  be auditing its own writes.
- **Do not write records, fix records or write dispositions.** *Why it
  matters:* records are plan 0119's, and only the recorder writes them
  (ADR-0020 §2–§3). A disposition is the owner's judgment. The attestation
  is worth nothing if the tool that reports an exception can also clear
  it.
- **Do not page per exception, and do not turn owner merges into
  exceptions.** *Why it matters:* ADR-0019 §2 requires owner merges, so
  they are counted, not alarmed on.
  Repeated pages for expected events train the owner to ignore the page
  that matters.
- **Do not call a model.** *Why it matters:* an attestation has to be
  reproducible from the records by re-running the program.
- **Do not add the launchd unit here.** *Why it matters:* it is the
  `deploy` kind (ADR-0014 §1), and plan 0121 adds it.

## 4. Definition of done

`tests/test_fleet_attest.py`, against fixture records, a fake forge and a
local evidence repository, proves:

- each of A1–A8 fails alone on a fixture built to fail it, and the
  exception names that check and class;
- **the planted case:** a commit pushed directly to a fixture `main` with
  no record is reported as `unrecorded`. A run with that commit's record
  present reports nothing for it;
- an mergebot merge with both approvals at the head passes A3, whether the
  two reviews carry one model or two. The same merge with one approval at an
  older SHA, or with a null `model`, fails;
- an owner merge on an autonomous repository, and an owner-authored,
  owner-merged change on a critical one, raise no exception and no page.
  Both are counted;
- a commit on `main` dated before the start SHA's date, but not reachable
  from the start SHA, is still walked and reported as `unrecorded`;
- a start SHA that is no longer an ancestor of `main` is
  `history-rewritten`;
- `check` with no prior report and no `--from` refuses;
- an agent-merged `src` PR that also adds a second plan file, a
  `tests/lane/` file or a `launchd/` file fails A6. One that ships
  `docs/fleet-x.md` passes. One that edits its own plan's body, not only
  `status:`, fails;
- a fixture repository whose default branch is `master` is walked on
  `master`, and a direct push there is `unrecorded`;
- a repository with no start SHA is skipped and reported, and the other
  repositories are still checked;
- with an empty `repo_setting_change` table and the ledger events present,
  autonomy at `merged_at` still resolves;
- an exception id contains no `/`;
- `--rerun` writes `.r2.md` and `.r2.json`, both naming the first report;
- nothing in `bin/fleet-attest` reads `FLEET_RECORD_TOKEN_CMD`, the
  recorder's ssh key path, or pushes to any remote;
- autonomy is resolved at `merged_at`: a repository made autonomous after
  the merge is judged as critical;
- a commit that modifies an existing file under `records/` is
  `record-edited`;
- a second `report` for the same month is refused;
- `ENFORCING` here equals `ENFORCING` in `bin/fleet-merge`;
- every check id and evidence field named in `docs/change-management.md`'s
  control table exists in this tool's check table and in
  `config/change-record.schema.json`, and the reverse. This test is what
  holds the document true (ADR-0010 §3).

Also: `python3 -m pytest tests/test_fleet_attest.py -q` passes.

## 5. Handoff

Ask the owner for each repository's default-branch SHA as of 2026-09-29. Run
`check --from …` by hand after merge, and give the owner the exception
count by class. Expect `late` or `backfill` records from the time before
the recorder ran. Say so, so nobody reads them as failures.

Record which check fails most often. If it is A3 on a null `model`, the
provenance line needs fixing upstream in the review dispatcher, not here.

## 6. Resources

- lease: branch `feat/0120-…`; the paths above
- ADR-0019 §2–§4; ADR-0020; `docs/change-management.md`
- `SPEC.md` (`fleet-setting-changed`); `bin/fleet-record publish` (the spool's only reader; on `main` since plan 0119)
