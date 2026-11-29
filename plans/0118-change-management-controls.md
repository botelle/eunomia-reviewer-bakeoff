---
id: 0118-change-management-controls
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: a docs-kind control map; no code, event, lease or CLI changes"
paths:
  - "docs/change-management.md"
  - "plans/0118-change-management-controls.md"
depends_on:
  - "path:docs/adr/0020-a-merge-is-witnessed-by-an-account-that-did-not-make-it.md"
---

# The fleet's change controls are written down once, each with the record field that evidences it and the check that tests it

## 1. Goal

`docs/change-management.md` states every change control the fleet claims, in
the terms a SOC 2 auditor or a customer's security questionnaire uses. Each
control names the ADR clause that implements it, the change-record field
that evidences it, and the reconciler check that tests it.

## 2. Deliverables

- **D1. `docs/change-management.md`**, with these six sections in this order:
  1. **Scope.** Every repository in `FLEET_WATCH_REPOS`, autonomous or
     critical (ADR-0019 §1). 2026-09-29 is where the evidence window
     starts, not the date the controls came into force. Each control is in
     force from the date its own enforcing code merged to `main`, given in
     the table.
  2. **Limits.** State plainly:
     - The records bind the agent accounts.
     - They are not tamper-evidence against the forge administrator, who is
       also the owner and the human merger, because the evidence repository
       is on the same forge.
     - For the owner's own merges, a record is a dated statement made by a
       program on the owner's infrastructure. It is not an independent
       witness.
  3. **The control table.** One row per control, with the columns `id`,
     `control`, `implemented by`, `in force from`, `evidence fields` and
     `check`. The rows are exactly these. `in force from` is filled at
     build time from `git log` on `main`: it is the merge date of the code
     that enforces that row, or `not yet in force` if that code is not on
     `main`. It is never filled from an ADR's date. If something outside
     eunomia's code enforces a row (a Forgejo branch-protection rule, or
     another repository such as talos), the value names that source and
     when it was verified: `branch protection, verified <date>`, or
     `operator/talos <sha12>, <date>`. The table below omits
     the column, because its values do not exist yet:

     | id | control | implemented by | evidence fields | check |
     |---|---|---|---|---|
     | C1 | Every change to `main` arrives through a merged pull request | branch protection; ADR-0020 §4 | `merge_sha`, `pr` | A1 |
     | C2 | Planned work on an autonomous repo was authorised by the owner | ADR-0019 §2, §4 | `plan.id`, `plan.status_at_merge`, `plan.commit`, `plan.commit_merged_by` | A2 |
     | C3 | Code an agent merges was approved at its head by two reviewers on different models; for owner merges, the review each had is recorded | ADR-0019 §3; ADR-0004; ADR-0020 §1 | `reviews[]` | A3 |
     | C4 | No agent account approves or merges a change it authored; every owner merge is recorded | ADR-0019 §4; ADR-0020 §2 | `author`, `merged_by`, `reviews[].account` | A4 |
     | C5 | Changes pass required tests before merge | ADR-0019 §4; branch protection | `statuses[]`, `required_contexts` | A5 |
     | C6 | Only the authorised merger merges, within its limits | ADR-0019 §2, §4 | `merged_by`, `autonomy`, `files` | A6 |
     | C7 | Changes to the controls themselves are recorded | ADR-0019 §1; ADR-0020 §3 | autonomy change events; protection snapshots | A7 |
     | C8 | The record is complete and unedited | ADR-0020 §3, §5 | `source`, `supersedes`, the evidence repository's history | A8 |

  4. **The change record.** Name every field in the table above, with one
     line on what it holds:
     - `schema`, `repo`, `pr`, `title`, `base_ref`;
     - `head_sha`, `merge_sha`, `merged_at`, `merged_by`, `author`, `files`;
     - `plan` (`id`, `status_at_merge`, `commit`, `commit_merged_by`), or
       null;
     - `reviews[]` (`id`, `account`, `state`, `commit_id`, `submitted_at`,
       `dismissed`, `stale`, `model`, `session_uuid`);
     - `statuses[]` (`context`, `state`, `creator`, `created_at`);
     - `required_contexts`, `autonomy`;
     - `recorded_at`, `recorder_rev`, `source` (`observed`, `late` or
       `backfill`), `supersedes`.

     Plan 0119 writes the schema from this list.
  5. **Exceptions.** An exception is anything a check reports. Each one
     falls into one of these classes:
     - `unrecorded`: a **first-parent** commit on `main` with no record.
       Commits that arrive inside a merge are covered by the merge's
       record;
     - `history-rewritten`: the `main` tip attested last time is no longer
       an ancestor of `main`;
     - `red-ci`: a required context was not `success` at the head;
     - `control-change`: autonomy flipped, or a protection rule changed;
     - `record-edited`: an existing record was changed or removed;
     - `rule`: any other failed check.

     The owner gives each exception a disposition by pull request into
     `operator/recordstore`. An exception without one is open.
     An owner merge is not an exception. ADR-0019 §2 requires the owner
     to merge most PR kinds. The report counts merges by merger instead.
  6. **Attestation.** The monthly report names:
     - its period;
     - merges per repository, split by merger;
     - how many merges are fully evidenced;
     - exceptions by class, and which are open or disposed.

     Name where the report lives (ADR-0020 §3).

## 3. Boundaries

- **Do not add, drop or renumber a control or a check id.** *Why it
  matters:* plans 0119 and 0120 are written against these exact ids and
  field names. Plan 0120's test fails if the document and the code
  disagree. An id changed here breaks a sibling plan that has already been
  approved.
- **Do not claim a control the fleet does not run.** In particular, do not
  date a control from its ADR, and do not present the evidence window's
  start as the date the controls began. *Why it matters:* the document
  will go to customers. One claim the evidence cannot back discredits every
  row that it can.
- **Do not restate ADR-0019 or ADR-0020.** Cite the clause. *Why it
  matters:* ADR-0010 §1 says only an ADR binds. A paraphrase here becomes a
  second, drifting copy that a reader will quote as the rule.
- **Do not name SOC 2 criteria numbers (CC8.1 and so on) as if the fleet
  were audited.** Use the plain control wording above. *Why it matters:* no
  audit has happened. Citing criteria implies an attestation the owner does
  not hold.
- **Write it as a description of controls, not a policy with "must".**
  *Why it matters:* this is a `docs` kind document (ADR-0014 §1). The
  binding rules are the ADRs and the code that refuses.

## 4. Definition of done

- `docs/change-management.md` exists, with the six sections in order.
- Every `in force from` value is either a merge commit date on `main` whose
  SHA the handoff names, or `not yet in force`.
- The control table has exactly rows C1–C8, with the ids, evidence fields
  and checks above.
- Every ADR clause it cites exists on `main`:
  `grep -c "^\*\*[0-9]\." docs/adr/0019-*.md docs/adr/0020-*.md` names at
  least the clause numbers used.
- `python3 bin/fleet-plan lint plans/0118-change-management-controls.md` is
  clean.

## 5. Handoff

Record which controls you found hardest to word without implying an audit.
Those are the rows the owner should read twice before sending the document
to anyone.

## 6. Resources

- lease: branch `feat/0118-…`; the paths above
- ADR-0019, ADR-0020, ADR-0014 §1
