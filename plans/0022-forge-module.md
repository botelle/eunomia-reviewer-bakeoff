---
id: 0022-forge-module
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: none
paths: ["bin/fleetforge.py", "bin/fleet-reviews", "bin/fleet-candidate", "docs/forge.md", "tests/test_fleetforge.py", "tests/test_fleet_reviews.py", "tests/test_fleet_candidate.py", "plans/0022-forge-module.md"]
depends_on: []
---

# One door to the forge

## 1. Goal
Every forge call the repository makes goes through one module with a named verb
per API shape, so that adding a second forge is a second backend class and not
a sweep across six files — and so that the "never raises, never echoes the
token, `0` means could-not-tell" contract three tools each re-implement today
is written once and tested once.

## 2. Deliverables

### Why now, and why not later
As of `main` at this plan's filing, forge calls are open-coded in six files:
`fleet-watch` (5 sites: `branch_protections` :398, `contents/plans` :555 and :571,
`pulls?state=all&sort=oldest` paged :599-604, `issues/{n}/comments?since=` :944-947),
`fleet-candidate` (3: `pulls/{n}`, `branches/{b}`, `statuses/{sha}`) — the live
`urlopen` calls at `orchestrator:169`, `fleet-leak-watch:127` and
`fleet-watch:682` are **ntfy** notifications, not forge calls: they stay
open-coded, the ledger lists them as non-forge, and the implementer does not
route them through the module —
`fleet-reviews` (2: `pulls?state=all` paged, `pulls/{n}/reviews`), plus
`fleet-repo` through `fleet-watch`'s functions, and docstring references in
`fleet-prepush`, `fleet-leak-watch` and `orchestrator`. Rows 17, 20 and 21 of
the ROADMAP each add more. The cost of this seam compounds per row; the cost of
closing it is fixed.

### `bin/fleetforge.py` — stdlib only
- `Forge(base_url, token, kind="forgejo")`. One backend, `forgejo`. The
  constructor is the only place `kind` is looked at; a second backend is a
  second class behind the same verbs.
- Verbs, and only the verbs in use today, with the parameters today's callers
  actually send:
  `get_pull(repo, n)`, `list_pulls(repo, state, page, limit, sort=None)` —
  `fleet-watch:604` sends `sort=oldest` and its r2 M2 records that as
  correctness-critical for dedupe, so the parameter exists from day one;
  `list_reviews(repo, n)`, `list_issue_comments(repo, n, since=None)`
  (`fleet-watch:945`); `get_branch(repo, name)`, `get_branch_protections(repo)`,
  `get_contents(repo, path, ref)`, `list_contents(repo, dir, ref)`,
  `post_status(repo, sha, state, description, context)`. **No raw `request()`**:
  every call site on `main` maps to one of these, and an escape hatch invites
  the next open-coded path.
- **Every path segment the module interpolates is percent-encoded** (`get_branch`,
  `get_contents`, `list_contents`, and the `owner/repo` split). `urlopen` raises
  `UnicodeEncodeError` on a non-ASCII unquoted segment; `fleet-watch:566-568`
  documents that escape and `fleet-candidate:163` still has it (a non-ASCII base
  branch out of PR JSON).
- Every verb returns `(status, body)`. Transport failure — `URLError`,
  `OSError`, `http.client.HTTPException`, `ValueError` (which includes
  `UnicodeEncodeError` and the header-injection guard's "Invalid header value"),
  timeout — returns `(0, None)` **with the exception's text discarded**. HTTP
  errors return `(code, None)`. Nothing raises. `fleet-watch:216-219` and
  `:684-687` document three `ValueError` escapes from `urlopen`, and the
  header-injection one carries the token verbatim in its message — so the text
  is never formatted, never logged, never re-raised. `fleet-reviews:116` already
  catches `ValueError`; the module must not regress that consumer.
- `paged(verb, ..., cap)` — a generator over pages that stops at the cap and
  **reports cap-hit as a distinct outcome from end-of-list**. Both
  `fleet-reviews` and `fleet-watch` paginate by hand; `docs/plan-dispatch.md`
  is explicit that hitting the bound must read as *unreadable*, never as "no
  more results", because a truncated scan must not authorise a duplicate
  dispatch.
- The token is passed in by the caller, placed in the `Authorization` header,
  and appears in no URL, no log line, no exception text, no `repr`. The module
  reads no environment variable and runs no token command — which token a
  caller holds (admin vs implbot, per `feat/split-fleet-tokens`) is the
  caller's business.
- `repo` is always `owner/repo`, validated with the existing
  `fleetlib.validate_repo`. The module never supplies an owner.

### First consumers: `fleet-reviews` and `fleet-candidate`
- Both migrate fully. Behaviour, exit codes and output are unchanged; their
  tests move onto a stub HTTP server (`http.server` in a thread) and assert the
  same paths and methods are hit as before.
- `fleet-reviews` today hardcodes the owner in **three** places, not one: the
  request paths (`:144`, `:151`), the stored row (`:175`) and the `--report
  --repo` filter (`:197`). All three take the same owner from `FLEET_FORGE_OWNER`
  (default `operator`, read in the CLI, never in the module), or `--report` under
  a non-default owner reports "no reviews recorded" against rows the backfill
  just wrote. A bare repo name at the CLI edge is prefixed; a full `owner/repo`
  passes unchanged.
- `fleet-reviews` reads `FORGEJO_API`; the other tools read
  `FLEET_FORGEJO_URL`. **The two knobs have different shapes**: `FORGEJO_API`
  is `<origin>/api/v1` (`fleet-reviews:39`, paths concatenated at `:108`) and
  `FLEET_FORGEJO_URL` is the bare origin with `/api/v1` appended inside `_api`.
  `fleet-reviews` learns `FLEET_FORGEJO_URL` and keeps `FORGEJO_API` as a
  fallback that is **normalised** — a trailing `/api/v1` is stripped before the
  value becomes `base_url` — with no default of its own (the default is
  `FLEET_FORGEJO_URL`'s). When only the old knob is set, one stderr line per
  invocation names the new one; when both are set the new one wins. Fed
  un-normalised, the literal implementation requests `/api/v1/api/v1/...`,
  every call 404s, and the backfill exits 1 on exactly the host the fallback
  was written for.
- **`fleetlib.validate_repo` calls `sys.exit`** (`fleetlib.py:335-339`), and
  `SystemExit` is not an `Exception`. It runs once, at the CLI edge or in the
  `Forge` constructor, where an exit is the existing convention — **never inside
  a verb**, where it would be the crash-loop class §3 cites. A malformed repo
  reaching a verb yields today's outcome for each consumer: a `_FAILURES` entry
  and continue for `fleet-reviews` (`:116`), exit 2 with its own message for
  `fleet-candidate` (`:256-258`). Note `_REPO_COMP_RE` (`fleetlib.py:325`) is
  lowercase-only by design, stricter than what Forgejo accepts. A launchd unit is
  edited by a human after a pull, never before, and the code must survive the
  gap (the 2026-08-27 ordering trap).
- `fleet-reviews:120` pages with no cap until a short page. Under `paged` its
  cap is **unbounded for this caller** — a backfill that stops early and reports
  "complete" is worse than one that runs long — and if a cap is ever set,
  cap-hit feeds `_FAILURES` and the existing non-zero exit.

### `docs/forge.md`
- The verb inventory, the `(status, body)` and `0` contract, the cap-hit rule,
  and the **migration ledger**: every remaining open-coded call site by
  `file:line` at the landing commit, and which plan's lane owns each. This is
  the debt made visible, not paid here.

## 3. Boundaries

- **Don't migrate `bin/fleet-watch`, even though it has the most call sites.**
  Plans 0004, 0009, 0013, 0015 and 0016 all list it in `paths`. All five are
  `draft`, so per `docs/feature-plans.md` this is a disjointness argument at
  plan review rather than a live lease — and the conclusion is the same: a
  sixth lane on that file is the 2026-08-17 failure class. The migration ledger in `docs/forge.md` is how the
  debt is handed to those lanes; `fleet-repo` follows `fleet-watch` because it
  calls into it.
- **Don't raise.** Every caller today relies on `(status, body)` never raising;
  `fleet-watch` r4 found that one uncaught exception killed a whole watcher
  cycle. An exception-based API would be a cleaner design and a regression.
- **Don't collapse 401, 403, `0` and 5xx into "not found".** `fleet-repo` exits
  2 (NOT DETERMINABLE) on them and plan 0015 pages on them; a gate that reads
  "could not tell" as "no" fails closed in a way that looks like a policy
  decision. The module returns the code and lets the caller decide.
- **Don't add a GitHub backend.** There is no consumer and nothing to test it
  against. An untested backend is the "test that could not fail" shape
  ADR-0003 describes. What this plan buys is that adding one is a class, not a
  sweep — that claim is proven by the interface, not by a stub second backend.
  (The "test that could not fail" phrase is plan 0015 §2(c), line 176, not
  ADR-0003; ADR-0003 is the principle it descends from.)
- **Don't take a dependency.** SPEC §CLI surface: *bash or python3, stdlib
  only*. `requests` would be nicer and would make the installers stop working
  on any host that has only the system python.
- **Don't let the module read `FLEET_TOKEN_CMD` or any env knob.** Two token
  classes exist; `fleet-candidate:116` records that `fleet-watch`'s `_child_env()`
  pops `FLEET_TOKEN_CMD` and that `fleet-candidate`'s own child list is an
  allowlist that simply omits it. A module that fetches its own
  token would re-open exactly the "which token did this process run with"
  question `feat/split-fleet-tokens` closed.
- **Don't put the token anywhere but the header, and don't let it be
  printable from the instance.** The three credential leaks
  `fleet-secret-guard`'s docstring records were each a secret reaching a place
  that gets printed. A token in a URL reaches logs; a token in an exception
  message reaches transcripts; a token in a plain attribute reaches any
  traceback local or `print(forge)`. Hold it in a closure or a `__slots__`
  field excluded from `__repr__`, and assert `repr`/`vars` of the instance are
  clean.
- **Don't validate `owner/repo` with a new regex.** `fleetlib.validate_repo`
  exists; a second, subtly different one is how `_ID_RE` allowed `/` (review
  round 1 of PR #9).
- **Don't rename `FLEET_FORGEJO_URL`.** It is set in a launchd unit off this
  repo. The knob that changes is `fleet-reviews`' odd one out, and only with a
  fallback.
- **Don't write `operator` into `fleetforge.py`.** The default owner lives at
  one CLI edge as a documented knob. The module is the thing that has to make
  sense in a repository that is not ours.

## 4. Definition of done
- Against the stub server: every verb issues the exact method and path its
  open-coded predecessor did (the list in §2 is the assertion table).
- `paged` at cap: yields the pages it fetched and reports cap-hit; at
  end-of-list: reports exhaustion; the two are distinguishable by the caller
  without inspecting page contents.
- Stub returns 401, 403, 500, a closed socket, a malformed status line, and a
  body that is not JSON: each yields `(code, None)` or `(0, None)`, none
  raises, and the token string appears nowhere in stderr, in the return value,
  in `repr` of the exception the module swallowed, or in `repr(forge)` /
  `vars(forge)`.
- A token containing `\n` → `(0, None)`, nothing raised, token absent from
  stderr. A non-ASCII branch name and a non-ASCII contents path → the request
  is issued percent-encoded and succeeds against the stub; the same inputs
  through today's `_api` are shown (in a test comment, not a live assertion)
  to raise `UnicodeEncodeError`.
- `list_pulls(..., sort="oldest")` and `list_issue_comments(..., since=...)`
  put exactly those query parameters on the wire.
- `fleet-reviews` and `fleet-candidate`: their existing tests pass with the
  same exit codes and outputs against the stub; `grep -n "api/v1"` on both
  files finds nothing outside comments.
- `fleet-reviews repo-name` and `fleet-reviews owner/repo-name` hit the same
  path; `FORGEJO_API=<stub>/api/v1` alone — the suffix is the point of the test,
  and the existing fixture at `tests/test_fleet_reviews.py:17-30` sets the bare
  origin, which would pass for the wrong reason — still works and warns once.
  The `api/v1` grep line above applies to `fleet-candidate` only; `fleet-reviews`
  legitimately contains the string in its normaliser.
- A malformed repo string given to a verb: `fleet-reviews` records one
  `_FAILURES` entry and continues with the remaining repos, exit 1 at the end;
  `fleet-candidate` exits 2 with its own message. Neither process dies inside a
  verb.
- `docs/forge.md`'s migration ledger names every remaining call site with a
  `file:line` that resolves at the landing commit. The test does **not** grep
  `api/v1` — that string occurs once per file, in each `_api` definition, and
  never at a call site, so such a test passes with one line per file. It greps
  `_api(`, `_get(`, `urlopen(` and `http.client` across `bin/` outside
  `fleetforge.py`, and asserts the hit set equals a hand-enumerated set written
  in the test itself; a new open-coded call fails it, and so does a stale
  ledger line.

## 5. Handoff
Record which verbs the two consumers needed that the inventory did not list,
and which failure modes the stub could not produce (a Forgejo that answers 200
with an HTML sign-in page instead of JSON is the known one; a status-only
check reads it as healthy).
Record whether `request()` was used at all after migration; if it was not, the
next lane should remove it rather than keep an escape hatch.

## 6. Resources
- lease: the `paths` above. Nothing in it is leased by an in-flight plan
  (`bin/fleet-candidate` and `bin/fleet-reviews` belong to no open plan;
  `feat/fleet-candidate` and `feat/fleet-reviews` are merged).
- SPEC Principle 7, which names this module as the only path to the forge, is
  written by `plans/0021-event-schema.md` (PR #79, not on `main` at filing) and
  not here; that is why `spec_impact` is `none` and `SPEC.md` is not in
  `paths`. Not blocked on 0021: the principle can land on either side of the
  module it names. Plan 0023 (PR #81) is the other sibling; the knob-fallback
  shape is described inline above rather than by citation, because an unfiled
  plan is not a reference.
