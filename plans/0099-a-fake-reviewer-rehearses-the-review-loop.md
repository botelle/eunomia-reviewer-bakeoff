---
id: 0099-a-fake-reviewer-rehearses-the-review-loop
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: test-only fakes and a scenario suite; no runtime behaviour changes"
paths:
  - "tests/fakes/forge.py"
  - "tests/fakes/review.py"
  - "tests/fakes/claude"
  - "tests/test_review_scenarios.py"
  - "docs/review-scenarios.md"
  - "plans/0099-a-fake-reviewer-rehearses-the-review-loop.md"
depends_on: []
---

# A fake reviewer rehearses the whole review loop, with no model and no forge

## 1. Goal

One test file drives the real `bin/orchestrator`, as a subprocess, through
every review outcome the fleet has hit. It uses a scripted fake reviewer, a
scripted fake implementer and an in-memory fake Forgejo. Each outcome is one
row in a table. A regression in how the loop reads, retries, fails or reports
a review goes red in CI, at no model cost.

## 2. Deliverables

Measured on `origin/main`, 2026-09-28:

- **Every piece of the loop is tested, but never the loop.**
  - `tests/test_orchestrator_review.py`'s `_loop()` (`:314`) monkeypatches
    `dispatch_review`, `run_implementer` and `review_bound`.
  - Its `_cmd()` (`:172`) spawns a fake reviewer, but that test never reads a
    verdict.
  - `test_mopsus_review_retry.py` stubs the dispatcher as bare `exit 0`/`75`/`1`
    scripts.

  No test runs orchestrator → spawned reviewer → a forge that received the
  review → the verdict read back.
- **The seams already exist, so no production code needs to change:**
  - `review_command()` reads `FLEET_REVIEW_CMD` (`bin/orchestrator:2029`);
  - the implementer is `claude`, found on `PATH` (`:721`, `harness_argv`
    `:1041`), and `test_orchestrator_session.py:121` already shims it;
  - the forge is `FLEET_FORGEJO_URL` (`:1604`), with tokens from
    `FLEET_*_TOKEN_CMD` (`:1628`);
  - the database is `FLEET_DB`.
- **The verdict is read from the forge, never from the reviewer's stdout.**
  `verdict_at` (`:2211`) takes the newest non-stale, non-dismissed review on
  the head sha. `review_loop` (`:2489`) waits for CI, then:
  - `APPROVED` is success;
  - HIGH findings trigger a fix round;
  - anything else not approved fails with `refusing to read an unparsed review
    as an approval`;
  - a missing review fails with `the verdict did not land`;
  - a failed dispatch fails with `round N: review dispatch failed: …`.

  Findings are parsed by `_FENCE`/`_SEV_LINE` (`:2238`).
- **mopsus learns of a usage limit from talos's `review_attempt` rows**
  (`outcome='quota'`), not from an exit code (`bin/mopsus` ~line 871). Nothing
  in eunomia writes that table, so the fake reviewer must.
- **The recent failures a harness would have rehearsed**, each hit live in the
  last two weeks:
  - 2026-09-28: `review dispatch failed: PermissionError` (plan 0095);
  - 2026-09-28: `verdict COMMENT … with no parseable blocking finding` (plan
    0090's #627);
  - 2026-09-28: the usage limit hit twice in a day (plan 0094);
  - 2026-09-07: "APPROVE" read from terminal output while nothing was posted.
- **Six test files each define their own fake Forgejo HTTP server**
  (`test_fleetforge.py:40`, `test_forge_backends.py:45`,
  `test_fleet_reviews.py:57`, `test_fleet_lane.py:127`,
  `test_fleet_candidate.py:92`, `test_fleet_deploy.py:66`). None is wired to
  the review loop.

**D1. `tests/fakes/forge.py`, a shared fake Forgejo.**
- A threaded `http.server` on `127.0.0.1`, port 0. State is in memory: repos,
  pulls, reviews, issue comments and commit statuses.
- It serves the `/api/v1` paths that `bin/fleetforge.py`'s Forgejo backend
  builds for the methods the loop uses:
  - `get_pull` and `list_pulls`;
  - `list_reviews`, plus review creation;
  - `list_issue_comments` and `create_issue_comment`;
  - `get_commit_status` and `post_status`;
  - `get_contents` and `edit_pull_body`.
- Any other path returns 501 and is recorded. A scenario that caused one
  fails, naming the path, so the fake cannot silently answer something it does
  not model.
- It records every request, so a row can assert what the loop posted.
- It also accepts the ntfy POST at `/ntfy`, so pages are captured rather than
  sent.

**D2. `tests/fakes/review.py`, the fake dispatcher.**
- It is run as `FLEET_REVIEW_CMD` with the real argv (`<repo> <pr> --post
  --no-followups`). It reads a per-round script from a JSON file named by
  `FAKE_REVIEW_SCRIPT`, and counts its rounds in a sidecar file.
- Per round, one action:
  - `approve`: posts an `APPROVED` review on the PR's current head sha.
  - `comment` with `findings`: posts a `COMMENT` review whose body carries a
    findings block, built from `(severity, text)` pairs in talos's
    `MACHINE-READABLE FINDINGS` form. The builder is checked against the
    orchestrator's own `_FENCE`/`_SEV_LINE`, so the fake cannot drift from
    the parser.
  - `request_changes` with `findings`: the same, as `REQUEST_CHANGES`.
  - `unparseable`: posts a `COMMENT` with prose and no findings block.
  - `post_nothing`: prints `VERDICT: APPROVE`, posts nothing and exits 0.
  - `stale`: posts `APPROVED` on the previous head sha.
  - `exit` with `code` and `stderr`: posts nothing and exits. For example,
    code 1 with `PermissionError: [Errno 13] Permission denied:
    '/Users/x/.local/share/pins/eunomia/bin/fleet-config'`.
  - `quota`: inserts a `review_attempt` row with `outcome='quota'` into
    `FLEET_DB`, using the columns `_HELD_QUERY` reads, then exits 75.
  - `probe` with `code`: answers `--probe-limit` with the given exit code, for
    mopsus's `run_probe`.
- Reviews are posted as the reviewer role's account (`revbot` by
  default, from `lib.agent_roles()`), through the fake forge's HTTP API, the
  way the real dispatcher posts.

**D3. `tests/fakes/claude`, the fake implementer.**
- Committed executable. It follows the session contract that
  `test_orchestrator_session.py:121`'s `_fake_claude` already satisfies, and
  reuses that shape.
- Per invocation it reads its script from `FAKE_CLAUDE_SCRIPT`, and either
  commits a file and pushes to the scenario's bare remote, or exits with the
  scripted code.
- A fix round is simply its next invocation.

**D4. `tests/test_review_scenarios.py`, the table.**
- Each row sets up four things:
  - a bare git remote with one ready plan;
  - the fake forge, holding that repo and its protection;
  - a temp `FLEET_DB`;
  - the scripts.

  It then runs `bin/orchestrator` as a subprocess, as `fleet-watch` would spawn
  it, with the env seams above pointed at the fakes.
- Each row then asserts the outcome:
  - the orchestrator's final outcome, and its `failure_reason` against a regex;
  - the number of review rounds, and of implementer runs;
  - what reached the fake forge (reviews, comments, statuses);
  - the pages captured at `/ntfy`;
  - where it applies, the class mopsus's `sweep(dry_run=True)` gives the
    failure.
- The rows, at the repo's default `high` bar:
  1. `approve` → success, 1 round, 1 implementer run.
  2. `comment[HIGH]`, then `approve` → success, 2 rounds, 2 implementer runs.
  3. `request_changes[HIGH]`, then `approve` → success, 2 rounds.
  4. `comment[HIGH]` every round → fails at `review_bound`, with its reason.
  5. `comment[MEDIUM, LOW]` → whatever `review_loop` does today (it reads
     only HIGH as blocking). The row pins the current behaviour; §3 covers
     rows that look wrong.
  6. `unparseable` → fails `refusing to read an unparsed review as an
     approval`, which is #627's reason.
  7. `post_nothing` → fails `the verdict did not land`. This is the
     2026-09-07 terminal-only "APPROVE".
  8. `stale` → the stale review is not read as the verdict.
  9. `exit` with 2026-09-28's `PermissionError` → fails `round 1: review
     dispatch failed: PermissionError`. mopsus gives `unclassified` today;
     the row notes that plan 0095 changes it to `review-path`.
  10. `quota`, then `probe 0`, then `approve` → the attempt is held, and
      mopsus's review-retry path resumes it after the probe.
  11. A red commit status on the head → blocked before any review is
      dispatched: 0 rounds, and a blocker reason.
- **Budget.** The whole file runs in under 60 s on `cihost`, and passes on both
  CI matrix labels.

**D5. `docs/review-scenarios.md`.** What each fake does. How to add a row.
Which production seams the fakes use. That the suite pins current behaviour.

## 3. Boundaries

- **No model, no real forge, no token, no network beyond loopback.** *Why it
  matters:* the point is to exercise every outcome for free, and on every
  push. A real dispatch costs a review round (about 0.65M tokens), and one
  real call makes the suite depend on quota and credentials.
- **Run the real `bin/orchestrator` as a subprocess.** *Why it matters:* every
  existing test calls the loop's functions with a neighbour stubbed, and the
  seams between them are exactly what failed on 2026-09-28. Only a subprocess
  crosses env, argv, `PATH`, exit codes and the forge the way production does.
- **The fake reviewer posts to the fake forge. Its stdout means nothing.**
  *Why it matters:* the orchestrator reads the verdict from the forge. A fake
  that "approved" on stdout would reproduce the 2026-09-07 failure inside the
  test that exists to catch it.
- **No production code changes.** *Why it matters:* the seams exist, and
  `bin/orchestrator` is leased by plans 0072 and 0073. A behaviour this plan
  wants to test but cannot reach without a new seam is named in the handoff.
  The first is a reviewer that hangs: `dispatch_review`'s `timeout=2400` has
  no env override.
- **Pin today's behaviour; do not fix it here.** *Why it matters:* a regression
  suite asserts what the code does, so that a change to it is deliberate. A
  row whose current behaviour looks wrong (row 5 may be one) is asserted as it
  is today and listed in the handoff for its own plan. Changing the loop to
  make a row read better would hide the finding inside a test PR.
- **Fakes model only what they serve, and fail loudly on anything else.**
  *Why it matters:* a fake forge that answered unknown paths with `{}` would
  let a new forge call pass with no model of it. The 501 plus a failed row is
  what keeps the fake honest as the loop grows.
- **Do not migrate the six existing fake servers.** *Why it matters:* each
  belongs to a file other plans may lease, and moving them is a refactor with
  no new coverage. The handoff names them as candidates for the shared fake.
- **Keep the findings format generated, never hand-written.** *Why it
  matters:* `_FENCE` and `_SEV_LINE` accept a bold fallback and specific
  dashes. A hand-typed body in a row could parse differently from what talos
  emits. The builder is checked against the orchestrator's own regexes.

## 4. Definition of done

- All eleven D4 rows pass on both CI labels, and the file runs in under 60 s
  on `cihost` (recorded in the handoff).
- **The harness catches a real regression.** In a scratch run (not
  committed), change `review_loop`'s success check from `== "APPROVED"` to
  `in ("APPROVED", "COMMENT")`. Rows 5 and 6 must fail. Also change
  `blocking_findings` to count MEDIUM: row 5 must change outcome and fail.
  Record both.
- **The fakes cannot pass vacuously:**
  - a row whose script is empty fails;
  - a request to an unmodelled forge path fails its row, naming the path;
  - a findings body the builder produces round-trips through `_FENCE` and
    `_SEV_LINE` to the same `(severity, text)` pairs.
- **No outbound traffic:** the suite passes with the conftest network guards
  on, and every forge and ntfy URL in the subprocess env is `127.0.0.1`.
- `tests/fakes/claude` is committed `100755`.
- `python3 -m pytest tests/` passes.

## 5. Handoff

- Record the measured runtime.
- Record each row whose pinned behaviour looked wrong, with the row number and
  the reason.
- Name the seams that were missing: the review timeout, and any others found.
- Name the six per-file fake servers as candidates for `tests/fakes/forge.py`.
- Name `fleet-watch`'s respawn path (a `respawn` comment → a successor
  spawn) as the next loop to rehearse. It needs `FLEET_ORCHESTRATOR` pointed
  at the real orchestrator, and the same fakes.

## 6. Resources

- `bin/orchestrator`:
  - `review_command` `:2021`, `dispatch_review` `:2178`, `verdict_at` `:2211`;
  - `_FENCE`/`_SEV_LINE` `:2238`, `review_loop` `:2489`;
  - `_CLAUDE` `:721`, `harness_argv` `:1041`;
  - `FLEET_FORGEJO_URL` `:1604`, token commands `:1628`.
- `bin/mopsus`: `_HELD_QUERY` ~line 871, `run_probe` ~line 1096, `sweep`
  ~line 788.
- `bin/fleetforge.py`: the Forgejo backend's method set, which D1 serves.
- `tests/test_orchestrator_review.py` (`FakeForge` `:52`, `_cmd` `:172`,
  `_loop` `:314`), `tests/test_orchestrator_session.py:121`,
  `tests/test_mopsus_review_retry.py:63`, and `tests/conftest.py`'s guards
  `:112`–`:177`.
- talos `dispatch-review.py`'s `MACHINE-READABLE FINDINGS` section (~line 1397),
  the form D2's builder emits.
