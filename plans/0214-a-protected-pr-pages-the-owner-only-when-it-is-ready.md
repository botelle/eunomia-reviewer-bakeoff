---
id: 0214-a-protected-pr-pages-the-owner-only-when-it-is-ready
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-merge"
  - "tests/test_fleet_merge_owner_ready.py"
  - "docs/fleet-merge.md"
  - "docs/declared-behaviour.md"
  - "plans/0214-a-protected-pr-pages-the-owner-only-when-it-is-ready.md"
depends_on: []
---

# A PR that only the owner may merge pages him once, when everything else holds

## 1. Goal

When mergebot refuses a `src` PR only because it touches a protected path, and
every other check holds at that head, the owner gets one page saying the PR
is ready for his merge. He gets no page while reviews, CI, the findings
document or anything else is still outstanding.

## 2. Deliverables

### Why, verified 2026-11-07 against origin/main

- `decide_src` raises `Refuse("4 protected paths", …)` as soon as a changed
  file is under `docs/adr/`, under the lane prefix, or in `ENFORCING`. The
  remaining checks (author, reviews, `eunomia/deps`, CI, integration-test
  findings, mergeable) are never evaluated for that PR.
- `_handle` logs that refusal once per head (`_first_report`) and returns.
  Per the module docstring, "Only an undecidable read or an identity failure
  pages."
- The result is that the owner learns about a protected PR only by watching
  Minos or `merge.log`. On 2026-11-06 #1404 (plan 0177, touches
  `bin/fleet-deps`) sat approved and green while five plans waited behind it
  on lease overlap, and nothing told the owner it was ready.
- The owner decided on 2026-11-07 that `ENFORCING` stays as it is (ADR-0019
  §4). What changes is when he is asked.

### D1. Check 4 records, and the rest still run

In `decide_src`, a protected-path hit no longer raises at once. It records
the reason (the first protected name, as today's message gives it) and
evaluates every later check in the same order as today. Then:

- **A later check fails.** That refusal is the one raised and logged, exactly
  as if check 4 had not been hit. No page is sent.
- **Every later check holds.** Raise a refusal whose check is still
  `4 protected paths` and that is marked as the owner's merge: a `Refuse`
  subclass or an attribute, whichever is simpler. The log line keeps today's
  form, `not merged at check 4 protected paths: touches <name>`, so log
  readers keep working.

Checks 1–3 keep running first and keep stopping the evaluation as they do
today. A plan-diff violation (check 3) is the implementer's to fix, never a
reason to page.

If plan 0201's `4b critical paths` check is on main when this is built, it
is an owner's-merge refusal too and gets the same treatment. If it is not,
leave the mechanism general enough that 0201 can mark its refusal the same
way, and say so in the handoff.

### D2. One page per PR head

When `_handle` gets the owner's-merge refusal, it pages through the existing
`watch.notify`, with a one-shot marker keyed on repository, PR number and
head SHA:

- **Title:** `Ready for your merge`
- **Body:** `<owner/repo>#<n> (plan <id>) at <head12>: touches <name>. Every
  other check holds.` followed by the PR's web URL.

The rules:

- A later pass at the same head sends nothing.
- A new head is a new page, but only once that head has also cleared every
  other check.
- A failed delivery removes the marker, as `_page_once` does today, so the
  next pass retries.
- Merged or closed PRs have their markers cleaned up by the existing
  `_forget_closed` / `_clear_stale` path.
- The marker must survive `_clear_stale` while the PR stays open at that
  head. Today `once()` keeps only the `Undecidable` keys, so an owner-ready
  key needs adding to `keep`, or the page repeats every pass.

### D3. Docs

- `docs/fleet-merge.md`: say that check 4 no longer stops evaluation, and
  describe the owner-ready page with an example. Update the module docstring
  sentence about what pages.
- `docs/declared-behaviour.md`: add rows for the new behaviour. A protected
  PR with every other check holding pages once per head, and a protected PR
  with any other check failing does not page.

## 3. Boundaries

- **Never merge a protected PR, whatever the other checks say.** ADR-0019 §4
  makes it the owner's merge, and this plan changes only when he is told.
  An implementer who reasons "everything else passed, so merging is safe"
  has removed the guard this plan exists to serve.
- **Do not shrink or reorder `ENFORCING`, the ADR prefix or the lane prefix.**
  The owner reviewed the list on 2026-11-07 and kept it whole, including
  `fleetforge.py`, `fleet-watch` and `fleetlib.py`, because the merger reads
  the forge through the first and the deps status is computed by the second.
- **Do not page while anything else is outstanding.** That covers reviews
  running, a red or pending status, a missing findings document, or a
  conflict. The point of the page is that the owner's tap is the only step
  left, so a page sent early teaches him to ignore it.
- **Do not page for check 3 (plan diff) or any refusal other than an
  owner's-merge one.** Those are defects for the fleet to fix. Paging them
  turns the owner into the triage queue, which this plan exists to avoid.
- **Do not touch a critical repository.** Per the docstring, fleet-merge
  never reads or comments on one, and this plan adds no exception.
- **Do not add a forge comment, a label, an auto-merge or a model call.**
  The page is the only new output. fleet-merge stays a program whose every
  decision is re-derived from forge and file state (ADR-0019 §4).
- **Do not change `tests` PR handling (`decide_tests`).** A lane PR cannot
  touch an enforcing file by its own rule t3, so it never reaches this path.
- **Put the tests in `tests/test_fleet_merge_owner_ready.py`.** Plan 0201
  leases `tests/test_fleet_merge_critical_paths.py`, and keeping the files
  apart lets the two plans run one after the other without a test-file
  conflict.

## 4. Definition of done

- `python3 -m pytest tests/test_fleet_merge_owner_ready.py tests/test_fleet_merge.py -q`
  passes. The new file covers each of these with a fake forge, reusing the
  doubles `tests/test_fleet_merge.py` already has:
  - a protected PR with every other check holding pages once, and a second
    pass at the same head sends nothing;
  - the same PR at a new head that holds pages again;
  - a protected PR with reviews missing, CI red, no findings document, or
    not mergeable is refused at that check, and nothing pages;
  - a protected PR that fails check 3 is refused at check 3, and nothing
    pages;
  - a failed delivery leaves no marker, and the next pass pages;
  - a protected PR is never merged in any of these cases (`merge_pull` is
    never called).
- **Prove the alarm.** In a scratch copy, make check 4 raise at once again
  (today's code) and show the page test failing. Then make the page fire on
  any refusal and show the "reviews missing → nothing pages" test failing.
  Record both in the handoff.
- `python3 bin/fleet-plan lint plans/0214-a-protected-pr-pages-the-owner-only-when-it-is-ready.md`
  passes.

## 5. Handoff

- Name the marker key format and where it is kept across passes.
- Say whether plan 0201's `4b` check was on main and, if so, how it is marked
  as an owner's merge. If it was not, say what 0201 must do to join.
- Give the two prove-the-alarm runs.

## 6. Resources

- `bin/fleet-merge`: `decide_src`, `_handle`, `_first_report`, `_page_once`,
  `_clear_stale`, `_forget_closed`, `ENFORCING`.
- `bin/fleet-watch` `notify` (read-only; the page channel, angelia first).
- `tests/test_fleet_merge.py` (its forge doubles).
- ADR-0019 §4, plans 0108 and 0201, `docs/fleet-merge.md`.
