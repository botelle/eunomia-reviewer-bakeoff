---
id: 0042-the-implementer-bound-is-per-repo
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/orchestrator", "config/impl-bounds.conf", "tests/test_impl_bounds.py", "tests/test_orchestrator*.py", "docs/plan-dispatch.md", "plans/0042-the-implementer-bound-is-per-repo.md"]
depends_on: []
---

# The implementer bound is per repo

## 1. Goal

A repo whose build and tests are slow gets an implementer bound that fits it,
without raising the bound for every other repo — and every message quoting the
bound quotes the one the run actually used.

## 2. Deliverables

**Why.** `implementer_timeout_minutes()` reads one global knob,
`EUNOMIA_IMPL_TIMEOUT`, defaulting to 90. The only route to a dispatched job is
`bin/fleet-watch`, which stamps every `EUNOMIA_`-prefixed variable from its own
environment into every job, so that knob is fleet-wide by construction. Measured
2026-09-12: `operator/ares` 0001 was killed at exactly the bound (`rc=143`,
`seconds=5400`) part-way through a simulator build, while this fleet's eunomia
plans finish well inside it.

- **`config/impl-bounds.conf`** — per-repo minutes and a `default` (90), in the
  shape of `config/review-bounds.conf`, and **committed like it**.
- **A missing or unreadable conf is a `Stop`, not a quiet 90.** This mirrors
  `review_bound`, which stops rather than reverting (`bin/orchestrator:1609-1611`)
  on the reasoning that silent reversion spends what the operator did not set.
  The same reasoning applies here once the file is committed: its absence means a
  broken checkout, not a fleet that never configured itself, and a repo
  deliberately bounded *below* 90 would otherwise silently run 90. So the
  built-in 90 lives in the conf's `default` line, and nowhere else.
- **The ceiling stays in code**, beside `REVIEW_BOUND_CEILING`, at 240 minutes.
  The conf is hand-edited and is the thing being guarded; a ceiling declared
  inside it clamps nothing when the line is mistyped or missing.
- **`EUNOMIA_IMPL_TIMEOUT` is removed, not demoted.** A watcher spawn *is*
  distinguishable — `job_env` stamps `EUNOMIA_FLEET_DIR` on every job
  (`bin/fleet-watch:1565`) and a launchd job carries its label — so "except for
  manual runs" could be built. This is a policy choice not to: an escape hatch
  that only unprivileged-looking runs may use is one that gets used, and it
  leaves no record. A one-off longer run is a one-line conf edit, which is
  reviewable. Do not cite this bullet as a technical constraint.
- **One bound per run, computed once.** Today `implementer_timeout_minutes()` is
  called again in the `plan-failed` reason (`bin/orchestrator:3193`) and at three
  comment sites (`:2107`, `:2664`, `:2746`), so a conf edited mid-run makes a
  message quote a bound no run used — and the pin advancing mid-run is a concrete
  way that happens, since the watcher runs the orchestrator from the pinned
  worktree. Resolve once at the start.
- **Threading or a module-level value, your call — but the lane covers both.**
  Passing it means new parameters on `review_loop`, `steward` or
  `run_implementer`, and the suite pins those signatures: the `run_implementer`
  stub at `tests/test_orchestrator_freeze.py:179` takes an explicit parameter
  list with no `**kwargs`, so a new keyword raises `TypeError`, and
  `review_loop`/`steward` are called positionally across
  `tests/test_orchestrator_{review,freeze,steward}.py`. The lane is therefore
  `tests/test_orchestrator*.py`, the glob plans 0031 and 0032 used when they
  changed these same functions. A value resolved in `main()` and held
  module-wide avoids the signature churn entirely and is the cheaper shape —
  either is in lane, so choose on merit rather than on what the lease allows.
- **`implementer-start` logs the effective minutes and the source**
  (`repo-entry` / `conf-default`).
- **`tests/test_impl_bounds.py`** — §4's rows.

## 3. Boundaries

- **A bound is not a fix for scope.** ares 0001 did not fail because 90 minutes
  is wrong; it failed re-running a full simulator build nineteen times to debug a
  determinism trace that belongs in `swift test`. *Why:* raising a bound on a
  loop that costs minutes per iteration buys more iterations, not a finished
  plan, and the fleet pays for each one.
- **Keep the ceiling low enough to notice.** *Why:* `CAP=1` means one lane. A
  typo of `9000` in a hand-edited file would hold the entire fleet for six days.
- **Per repo, not per plan.** *Why:* plan front matter is the contract for what
  gets built, not a scheduling surface. A plan needing four hours needs
  splitting, and making the ask expressible hides that.
- **Do not read the conf from the watcher.** *Why:* the watcher stamps a job's
  environment once at spawn; two readers of one file disagree the moment it
  changes mid-run.
- **The default stays 90.** *Why:* every repo that has ever finished has
  finished inside it.
- **One home for the default, and it is the conf — including when the `default`
  line itself is missing.** *Why:* `review_bound` diverges here, falling back to
  a constant; following it would restore by the back door the second answer this
  boundary exists to remove, and a conf whose `default` line was lost to a bad
  edit is the same broken-checkout evidence a missing file is.

## 4. Definition of done

`python3 -m pytest tests/test_impl_bounds.py` passes, and so does the suite.

| case | expected |
|---|---|
| no conf file, or unreadable | `Stop`, naming the file — never a quiet 90 |
| conf present, no entry for the repo | the conf's `default` (90), source `conf-default` |
| conf present, no `default` line, no repo entry | `Stop`, naming the file — this is where the mirrored shape is deliberately *not* followed: `review_bound` falls back to `DEFAULT_REVIEW_BOUND` (`bin/orchestrator:1629`), and §3 says the default has one home |
| entry for `operator/ares` | that value, source `repo-entry` |
| entry above 240 | clamped to 240, and the clamp is logged |
| malformed entry | `Stop`, naming the file and the offending line |
| `EUNOMIA_IMPL_TIMEOUT` set in the environment | ignored; the run log says the conf decided |
| a timed-out run, conf edited mid-run | the failure reason and every comment quote the value resolved at start |

## 5. Handoff

Record the value chosen for ares and why; whether the ceiling was ever hit;
whether removing the built-in fallback broke any test that relied on running
with no conf on disk, because that is the shape this change deliberately ends;
whether any repo other than ares needed an entry — if none did, say so, because
that is evidence the default is right; and confirm the mid-run edit test failed
before the threading change.

## 6. Resources

- `bin/orchestrator` — `implementer_timeout_minutes()`, `run_implementer()`, the
  `implementer-start` note, the `plan-failed` reason, and the three comment sites
  that quote the bound; `REVIEW_BOUND_CEILING` for where the ceiling belongs.
- `bin/orchestrator:3010` — `--ready`, where the watcher refuses to arm a broken
  orchestrator. Checking the conf is readable there would fail once at arm time
  rather than once per dispatch after a lease and a worktree already exist.
  Optional; say in the handoff whether you took it.
- `config/review-bounds.conf` — the file shape to mirror, and the precedent for
  being committed; `review_bound` at `bin/orchestrator:1609-1611` for stopping
  rather than reverting when it cannot be read.
- `bin/fleet-watch` — `JOB_ENV_PREFIXES`, which is why the env knob is
  fleet-wide and therefore going away.
- The ares 0001 run of 2026-09-12.
