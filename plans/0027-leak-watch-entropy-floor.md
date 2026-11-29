---
id: 0027-leak-watch-entropy-floor
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves and no event type changes; this narrows one detector's alerting rule"
paths: ["bin/fleet-leak-watch", "tests/test_secret_guard.py", "plans/0027-leak-watch-entropy-floor.md"]
depends_on: [0006-secret-guard]
---

# The leak detector pages for our own test fixture


## 0. Marked done 2026-09-13, on capability evidence

`_synthetic()` is defined at `bin/fleet-leak-watch:74` and called at the alerting
site, `:226`. `--dry-run` tracks `suppressed` beside `total_hits` and
`new_alerts`, and `tests/test_secret_guard.py` covers the cases §4 asked for.

**Nothing in the tree cites this plan.** Its evidence is that the function exists
and runs — which is `path:`-shaped evidence, the form `docs/plan-dependencies.md`
says to prefer over a status. It is marked `done` for the record, not because
anything reads the field.

## 1. Goal

`fleet-leak-watch` stops alerting on placeholder credentials, so the operator's
`Fleet-ops` topic carries only findings worth reading — without weakening what
it catches.

## 2. Deliverables

- **`_synthetic(matched)`** in `bin/fleet-leak-watch`: a match is a placeholder
  when it is at least 16 characters and either has **five or fewer distinct
  characters**, or has **one character occupying 60% or more** of it. Both are
  statements about repetition, not about entropy in the information-theoretic
  sense, and a real credential of that length has neither property.
- **Applied where alerting is decided**, not inside `_scan_file`: the scan keeps
  reporting what the shapes matched, and `main` decides what is worth a page.
- **Suppressions are counted and printed** in both the armed and `--dry-run`
  lines. A suppression nobody can see is a second un-validated check hiding
  behind the first.
- **Tests**: the fixture shape produces no alert and is counted as suppressed; a
  varied token of the same length and prefix still alerts; a short match is never
  suppressed; and the existing "never leaks the value" assertions still hold.

## 3. Boundaries

- **Do not suppress on "the value appears in a committed file".** It is the
  obvious rule and it is exactly backwards: it would silence the single case most
  worth paging for — a real credential that reached the repository. The rule must
  look at the *shape of the value*, never at where else it appears.
- **Do not move this into `_scan_file`.** The scan's job is "what did the shapes
  match"; the alerting decision belongs to `main`, and `--dry-run` must keep being
  able to report both numbers. Filtering at the scan layer would make the
  suppression invisible to an audit, which is the failure this plan is fixing in
  a different guise.
- **Do not widen the thresholds to make some other alert go away.** They are
  calibrated against one real artefact — `ghp_` followed by 36 identical
  characters, in `tests/test_orchestrator.py` — and they must stay far from any
  real credential. If a future false positive is not a placeholder, it needs its
  own reasoning, not a looser number here.
- **Do not touch the `FINDINGS` or `PARANOID_FINDINGS` patterns.** The 855-file
  dry-run that calibrated them is not being re-run by this plan, and a pattern
  change would invalidate it.
- **Do not log or hash the matched value into the new counter path.** SPEC
  Principle 6 and this file's own header: offsets and shape names, never the text.

## 4. Definition of done

- A transcript containing `ghp_` + 36 identical characters produces **no** alert,
  and the run reports one suppression.
- A transcript containing `ghp_` + 36 varied characters still alerts.
- A match shorter than 16 characters is never suppressed, whatever its shape.
- The existing watcher test passes unchanged — the value still never reaches the
  alert, the log or the state file.
- `--dry-run` prints both the hit count and the suppressed count.

## 5. Handoff

Record the measured suppression count from the first armed run over the real
transcript corpus. If it is far above the number of fixture occurrences, the rule
is catching something unintended and wants looking at rather than tuning.

## 6. Resources

- lease: branch `fix/leak-watch-entropy-floor`; paths as in front matter.
