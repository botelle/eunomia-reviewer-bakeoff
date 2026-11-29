---
id: 0069-a-red-build-arrives-with-its-log
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — no SPEC section moves, no event type, no lease shape; this changes what a fix session is handed"
paths:
  - "bin/orchestrator"
  - "bin/fleet-ci"
  - "docs/plan-dispatch.md"
  - "tests/test_orchestrator_ci.py"
  - "tests/test_fleet_ci.py"
  - "plans/0069-a-red-build-arrives-with-its-log.md"
depends_on:
  - 0045-ci-logs-ingested-and-served
  - path:tests/test_reviewer_runner.py
  - path:tests/test_vendor_runners.py
---

# A red build arrives with its log

## 1. Goal

When CI is red on a fleet pull request, the fix session receives the failing
job's stored log excerpt in its briefing, is told that the log is the authority
over a local run, and — when it still pushes nothing — leaves a stop reason that
names the failing tests and the `fleet-ci` task, so a person or a respawn can act
without an ssh to the runner.

## 2. Deliverables

**Measured 2026-09-21 on eunomia#487 (plan 0065).** The Plans/lint job's
full-suite step failed 6 tests in `tests/test_repo.py` while `ci.yml`'s tests job
passed the same SHA on the same runner five minutes earlier (an order-dependent
env leak under `pytest-randomly`). `CI_FIX_TEMPLATE` (`bin/orchestrator:2088`)
handed the fix session a single sentence naming the failing **check** —
`findings` there is a one-element list, and the failed-context list `await_ci`
collects is not passed to the CI-fix builder at all. The session ran `fleet-plan lint` locally, got 0 problems,
wrote "I could not reproduce the `Plans / lint` failure, so I made no change and
pushed nothing", and the orchestrator stopped:
`round 1: fix session left the head at 1fc44d10 — nothing was pushed`
(`:2270`). The log that named the six tests was already in `fleet.db`:
plan 0045 had merged that morning and `ci_task` 3311 carried a stored,
redacted body of 343 lines. Nothing read it.

- **D1. `fleet-ci excerpt REPO TASK_ID [--lines N]`** — a new subcommand and
  a library function `excerpt(body, lines=N)` beside it: from a stored body
  (already redacted at capture, `ci_log.redactions`), the lines that explain a
  failure — every line matching the failure shapes (`FAILED`, `Error`,
  `AssertionError`, `::error`, `Process completed with exit code`) with two
  lines of context each, plus the tail — bounded to `N` lines (default 120) and
  a byte ceiling, oldest cut first. Output states what was cut:
  `[excerpt: 96 of 343 lines; 3 redactions applied at capture]`.
- **D2. The CI-failure briefing carries the excerpt.** A failing check reaches
  the orchestrator as a Forgejo status **context** of the shape
  `<workflow> / <job> (<event>)` — measured on eunomia#487's head:
  `Plans / lint (push)`, `CI / tests (cihost) (push)`,
  `CI / probe-reach (cihost-linux) (push)` (`ci_status()` at
  `bin/orchestrator:1835`; `tests/test_orchestrator_review.py:611` pins the
  prefix only). A `ci_task.name` is the **job** alone (`lint`,
  `tests (cihost)`; plan 0045 D1). The rule, stated so it can be tested:
  strip one trailing ` (<event>)` group, split what remains on the **first**
  ` / `, and match `ci_task` rows on `head_sha` = the PR head and `name` =
  the part after the split — so `CI / tests (cihost) (push)` yields
  `tests (cihost)`, parentheses inside the job name intact. When several rows
  share `(head_sha, name)` (a rerun), the highest `id` wins. The builder
  receives the failed-context list `await_ci` already collects (today it is
  dropped), and for each match appends
  `--- BEGIN CI LOG (task 3311, Plans / lint (push)) ---` … to
  `CI_FIX_TEMPLATE` after the failing-checks block. The orchestrator's own
  `redact()` runs over the block before it enters the prompt: a hit is
  **replaced in place** by the redaction marker and the round proceeds (the
  stored body already passed `fleet-ci`'s rules; the prompt-side pass is a
  second net, not a tripwire), and the count of prompt-side hits is written
  to the run log. The comment at `bin/orchestrator:3266-3268` that only plan
  text enters the prompt becomes false and is rewritten to name the CI block
  as the second guarded input. The template text changes
  from "reproduce the failure locally first rather than guessing from the
  context name" to: reproduce locally; **when the local run passes and the log
  shows a failure, the log is the authority** — say so in the pull request as a
  comment naming the failing tests, and do not stop at "could not reproduce".
- **D3. The body may not be there yet, and the orchestrator waits — it does
  not fetch.** `fleet-collect` ingests CI on a 120 s `StartInterval` with a
  90 s budget; a failure resolved seconds ago has no `ci_task` row at all until
  the next task-list sweep, and then `log_state = pending` until the log sweep.
  The orchestrator polls `fleet.db` **read-only** — the `mode=ro` connector
  `fleet-ci` already uses — every 15 s for at most one collector interval plus
  its budget (210 s) for a row whose body is `stored`, and **exits the poll
  early** on a terminal `log_state` (`over-cap`, or `absent` / `unreadable`
  once the collector's retry is exhausted — the states 0045 D1 defines as
  "no body by design" or "no body coming"), then builds the prompt with
  whatever it has. If there is no row, the block reads
  `no ci_task row for <sha> after 210 s — fleet-collect has not swept this
  failure yet`; if a row exists without a body, `log not yet stored:
  <log_state> — <log_detail>`. Absence must be legible, not silent (plan
  0045's own rule), and it must not be cured by a second fetcher (§3).
- **D4. The stop reason names what failed, after the sentence mopsus reads.**
  When a fix round pushes nothing, the `review-stopped` detail and the
  `Orchestrator stopped` page keep the existing sentence
  `round N: fix session left the head at <sha> — nothing was pushed`
  **verbatim** — `bin/mopsus` `CLASS_RULES` (`:255`) classifies on it and
  `tests/test_mopsus_classify.py:25` pins it — and **append** the failing test
  ids (the `FAILED tests/...::name` lines, deduplicated, at most ten) and the
  `fleet-ci` task id, so mopsus's brief (0064) and a person on the phone see
  *which* tests, not only that CI was red.
- **D5. `docs/plan-dispatch.md`** — the "Part 2b" paragraph under
  `## The orchestrator` (line ~490) gains a subsection stating that a red
  build is briefed with its stored log excerpt, where the log comes from, and
  how long the orchestrator waits for it.

## 3. Boundaries

- **Do not fetch the log from Forgejo or the runner in the orchestrator — and
  do not call `fleet_ci.sync()` either.** `fleet-ci` is "a source inside
  `fleet-collect`, not a second writer" (plan 0045 §3, its own docstring, and
  `bin/orchestrator:448`: a second writer to `fleet.db` "would need its own
  decision"). `sync()` fetches the task list from Forgejo with a token and
  dials cihost for `actions_log`; `_sync_logs` (`bin/fleet-ci:541`) ignores
  `repos=` and sweeps every pending task fleet-wide under a 90 s budget. The
  2026-08 incident 0045 cites was ~90,000 dials. The orchestrator opens
  `fleet.db` read-only and waits for the collector; wanting an on-demand sync
  is the "different change" 0045 named and needs a plan that amends that
  boundary explicitly.
- **Do not paste the whole body.** The stored body is capped at 2 MB and an
  implementer prompt is not. The excerpt is the deliverable; a briefing that
  grows with the log is a briefing whose cost is set by the failure.
- **Do not let the excerpt carry anything the capture redacted.** The body in
  `ci_log` is post-redaction; the excerpt must not re-read the raw runner file.
  `excerpt()` takes the stored text only — its signature has no path argument.
- **Do not add a rerun.** There is no rerun verb in `fleetforge` and the
  Forgejo API for it is not part of the backend contract (plan 0052). A rerun
  is the answer to a flake, and a flake should be fixed in the suite, not
  retried around; the order-dependent leak that produced this measurement is a
  suite bug. If a rerun is ever wanted it is its own plan against `fleetforge`.
- **Do not weaken "nothing was pushed" into a retry loop.** The bound on
  rounds exists so a session that cannot fix a build cannot spend forever. D4
  changes what the stop *says*, not whether it stops.
- **Do not touch `tests/test_reviewer_runner.py` or the runner registry.** This
  plan waits on 0065 and 0066 for `bin/orchestrator`; it edits the CI-fix
  path only and must leave the registry-wide assertions those plans added
  untouched.

## 4. Definition of done

- `excerpt()` on the stored body of a 343-line pytest failure returns every
  `FAILED`/`AssertionError`/`::error` line with context and the summary tail,
  under the line and byte bounds, and its header states the counts; on a body
  with no failure shapes it returns the tail alone; on an empty body it returns
  the header only.
- The briefing built for a red PR contains the `BEGIN CI LOG` block with the
  matching task id, and the template's authority sentence; a red PR whose task
  row stays `log_state = pending` for the whole poll window produces the
  `log not yet stored` line instead; a row that turns `over-cap` mid-poll ends
  the poll at once with that state in the line. All asserted on the prompt
  text against a fixture `fleet.db` opened read-only, with the poll clock
  injected; no `fleet-ci` sync or network function exists in the call path.
- A fix round that leaves the head unchanged produces a `review-stopped` detail
  that still begins with the pinned sentence and then carries the failing test
  ids and the task id; the page body carries the same; `bin/mopsus` still
  classifies it `work-exists-unverified`. Asserted through the existing
  `nothing was pushed` path in `tests/test_orchestrator_review.py`'s fixture
  style, in a new `tests/test_orchestrator_ci.py`, plus one case in the mopsus
  classifier's own test style.
- The context→task match: `Plans / lint (push)` finds the row named `lint` at
  the head SHA and not `tests (cihost)`; `CI / tests (cihost) (push)` finds
  `tests (cihost)`; two rows for `(sha, lint)` resolve to the higher `id`.
  The fixture contexts carry the ` (push)` suffix exactly as the forge emits
  them and the fixture rows are shaped exactly as `fleet-collect` writes them
  (`ci_task.name` is the job, never the context), so both an exact-match
  implementation and a split-without-strip implementation fail the test.
- A fixture body containing a string the orchestrator's `redact()` matches
  reaches the prompt with the marker in its place, the round proceeds, and the
  run log records one prompt-side hit.
- With no `ci_task` row for the head SHA, the briefing carries the
  `no ci_task row … after 210 s` line and the poll opened the database
  read-only (asserted: the connection's `mode=ro`, and no `fleet-ci` sync or
  network function was called).
- `excerpt()` is proven never to add a redaction hit: run every rule in
  `fleet-ci`'s redaction set over the excerpt of each fixture body and assert
  zero matches.
- `python3 -m pytest tests/test_fleet_ci.py tests/test_orchestrator_ci.py -q`
  passes under `pytest-randomly`.

## 5. Handoff

Record the failure shapes the excerpt matches and why each was chosen
(pytest, Forgejo runner, shell), so a repo whose CI is not pytest knows what to
add. Record whether a live red PR was briefed on opshost or the proof is test-only.

## 6. Resources

- lease: branch `feat/0069-…`; paths above
- `bin/orchestrator:2088-2131` (`CI_FIX_TEMPLATE`, `build_ci_fix_prompt`), `:2270`
- `bin/fleet-ci` `sync`, `cmd_show`, `redact`; `ci_task`, `ci_log` in `bin/fleet-collect:126-170`
- `launchd/org.eunomia.fleet-collect.plist` — `StartInterval` 120
- eunomia#487, `fleet.db` `ci_task` 3311 — the measurement
