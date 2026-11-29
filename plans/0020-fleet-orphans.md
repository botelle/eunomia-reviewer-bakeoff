---
id: 0020-fleet-orphans
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none — GET-only CLI, no lease, no event type; the state file under ~/dev/.fleet/ holds only what §2 defines, none of it secret (Principle 6 holds)"
paths: ["bin/fleet-orphans", "tests/test_fleet_orphans.py", "launchd/org.eunomia.fleet-orphans.plist", "docs/feature-plans.md", "plans/0020-fleet-orphans.md"]
depends_on: [0013-fleet-repo-enable]
---

# A plan or ADR that exists only on a branch is not filed

## 1. Goal

A branch carrying work that is not on `main` and has no pull request is named
to the operator within a day of going quiet, so a plan or ADR can no longer sit
unapprovable while later work cites it as authority.

## 2. Deliverables

- **`bin/fleet-orphans`** (python3, stdlib): `fleet-orphans [--all] [--age HOURS]
  [--dry-run]`. For every repository — by default every repository with a row in
  `config/repos.conf`, whatever its flags, read from the local checkout the way
  `fleet-repo list` reads it; under `--all`, every repository `/repos/search`
  returns for the token — it lists branches other than the default and
  classifies each one that has no pull request. The first report line is the
  repository count and their names, so an empty set reads as empty, never as
  clean. Under `--all` the state file keeps the last run's visible set, and a
  repository that was visible and is not now is exit `2` with its name — loss
  of visibility is a finding, not silence.
  - **landed** is the test, and it is a question about `main`'s *history*, not its
    tip: a branch has landed when its tip is reachable from `main`, or when, for
    every path the branch touches, the branch's blob appears in `main`'s history
    of that path since the merge-base. Equality with the current tip is one
    shortcut that proves landing; inequality proves nothing, because `main`
    amends what it merges.
    - **The merge-base is walked, not asked for.** There is no merge-base
      endpoint to trust here: page `/commits?sha=<branch>` and
      `/commits?sha=<default>` and take the first SHA that appears in both.
      Either walk hitting its end without a shared SHA is exit `2` reason
      `compare` — an unrelated history is not "nothing landed".
    - **A path the branch deletes or renames is landed when it is absent from
      `main` too.** The blob test asks "does this content appear in `main`'s
      history of this path", and a deletion has no blob to find, so a branch
      that only removes or renames files would otherwise never land. Read it as:
      a path absent on both sides is satisfied; a rename is the delete and the
      add, each tested as itself.
  - **orphan** — not landed, **not covered** by a pull request in the sense the
    map below defines (which is not the same as "has no PR": a merged PR covers
    nothing, so a branch pushed after its own merge is uncovered), tip older
    than `--age` (default 24h).
  - **stale** — landed, and nothing left to approve; safe to delete. Printed on
    every run so a hand-run shows it; never paged. This covers two shapes and
    the report does not distinguish them: a branch that landed by another route
    with no pull request, and a branch whose own pull request **merged** and
    which was never deleted. The second is the common one on this fleet and §4
    tests it explicitly — without this sentence a merged, undeleted branch falls
    between the classes, since `orphan` requires *not landed* and the older
    wording of `stale` required *no pull request*.
  - `--age` gates both classes: a tip younger than it is not listed at all.
  - **quiet** — younger than `--age`; not reported. Work in progress is not a defect.
  A branch whose only PR was **closed without merge** is neither: a decision was
  recorded, and the tool does not second-guess it.
- **A `documents` column**: touched paths under `plans/`, `docs/adr/`, `adr/` or
  `runbooks/` are listed by name in the report line, because a design document that
  never reached `main` is the failure that prompted this plan, not a code branch.
- **The "has a PR" map** is keyed on `(head.repo.full_name, head.ref)`, built
  from `/pulls?state=all` paginated to the end; a PR whose `head.repo` is null
  (fork deleted) is an unknown repository and masks nothing. A branch is covered
  by an **open** PR outright. A **merged** PR covers nothing by itself — the
  landed test decides, and it already answers "were commits pushed after the
  merge" (they are not reachable from the default branch). A **closed-unmerged**
  PR covers the branch only if no commit on it is dated after the PR's
  `closed_at`; a push after the close is classified like any other tip. Do not
  key any of this on the PR's `head.sha`: Forgejo reports it from the live branch
  ref, so it equals the tip by construction and proves nothing.
- **Every list this tool reads paginates to the end** — `/repos/search`,
  `/branches`, `/pulls`, and the `/commits?path=` walk — and a page that fails to
  parse or a response that is not a list is exit `2` for that repository, never
  an empty page. Forgejo's default page size is 30; none of these lists is
  assumed to fit in one.
  - **"The end" is a short page followed by an empty one**, and this tool fetches
    that empty page rather than inferring it. A page shorter than the requested
    `limit` is the usual last page, but it is also what a truncated response
    looks like, and truncation is the failure this plan is named for — the
    2026-09-07 audit read every open PR as "no PR" because one page was taken
    for the set. The cost is one extra request per list; the alternative is a
    silent under-read that classifies a covered branch as an orphan.
  - **A page that errors is exit `2` for that repository**, with the reason of
    the list being read. It is never treated as the end, and a repository that
    exits `2` prints no classification at all — a partial list cannot be
    partially believed.
- **The default branch is the repository's `default_branch`**, read from
  `/repos/{r}`; "`main`" in this plan means that branch. A deleted default or a
  404 on it is exit `2`, not "nothing landed".
- **Three exit codes**, as `fleet-repo check` has: `0` nothing to report, `1`
  orphans exist, `2` **not determinable** — a branch list, pull list or compare that
  could not be read completely. A partial read is never reported as "no PR".
- **`--dry-run` sends nothing and writes nothing**: the report goes to stdout and
  the exit code is the real one, but no ntfy is sent and the state file is not
  written — not the findings, not the visible set, not the exit-2 ledger. It is
  the flag for running the tool against the live fleet to see what it would say
  (§5 does exactly that) without consuming the first-sight dedupe, which would
  otherwise silence the real run that follows.
- **Paging**: on first sight of each `(repo, branch, tip sha)` an ntfy to
  `FLEET_NTFY_URL`, deduplicated through the state file. A new tip on the same
  branch is a new finding; a rescan of a known tip is silent. **Exit `2` pages
  too**, once per reason per calendar day, because on the timer a run nobody
  reads is the same as a run that did not happen — the "Watcher blind" lesson
  from `fleet-repo check` applies to this tool unchanged.
- **The state file**, `~/dev/.fleet/orphans.state.json`, holds exactly three
  collections and this is the one definition (the front matter defers to it):
  paged findings as `{repo, branch, sha, first_seen}` where `branch` is the name
  when it passes `_REF_RE` and otherwise the literal `<unprintable>` (dedupe then
  keys on `(repo, sha)`, which is enough — a SHA is a tip); the visible
  repository list from the last `--all` run; and the exit-2 ledger as
  `{reason, day}` where `reason` is one of a fixed enum the tool defines
  (`token`, `search`, `branches`, `pulls`, `compare`, `default-branch`,
  `visibility`, `conf`) — never an HTTP body, never an exception message, so no
  API-supplied text reaches the log, the phone or the state through it.
- **A `config/repos.conf` row that `read_conf` rejects is exit `2` reason
  `conf`**, not a row quietly dropped. The default run's repository set comes
  from that file, and a malformed row silently skipped means a repository is
  never scanned while the run still exits `0` — the "clean because we did not
  look" shape the first report line exists to prevent. Name the row's position,
  not its content.
- **`launchd/org.eunomia.fleet-orphans.plist`**: daily, on opshost, alongside the
  leak watcher; `--all`, so unenrolled repositories are covered.
- **`docs/feature-plans.md` §Lifecycle** gains one paragraph: a plan or ADR is
  filed when its pull request is open, and pushing the branch and opening the PR
  are one step. This tool is the backstop for the sessions that stop between them.
- **Tests** (`tests/test_fleet_orphans.py`): a fake API, in the style of
  `tests/test_repo.py`, covering each classification, each exit code, dedupe
  across runs, and that the state file holds nothing beyond what §2 defines.

## 3. Boundaries

- **Do not use `compare.total_commits` as the answer.** It counts commits absent
  from `main`, not content. On 2026-09-07 it reported eunomia
  `docs/adr-0003-adr-track` and infra `runbooks/forgejo-pr-hygiene` as "ahead"
  when both had landed, byte for byte, through another branch. And do not replace
  it with "blob equals current `main`": `docs/adr-0003-adr-track` landed at
  `87448c5` and `main` amended that ADR twice the same afternoon, so a tip
  comparison calls it an orphan too. The question is whether the content ever
  reached `main` — search `main`'s history of each touched path back to the
  merge-base for the branch's blob.
- **Do not build the "has a PR" map from a single page of `/pulls`.** The same audit
  saw `/repos/{r}/pulls?state=all` come back truncated for exactly the repositories
  with open PRs, so every open PR read as "no PR". Paginate to the end and treat a
  page that fails to parse as exit `2`, never as an empty page. Two codes cannot
  carry three answers — that is the `fleet-repo check` finding, and it applies here
  unchanged.
- **Do not delete, close, or comment on anything.** A branch is someone's work and
  the deletion is the owner's call; a tool that prunes on a heuristic is the
  wrong-kill that plan 0014 exists to prevent. Report, page once, stop.
- **Do not scan only enrolled repositories on the timer, and do not read
  "enrolled" as "carries `dispatch`".** The orphans found on 2026-09-07 were in
  infra, loyalty and pr-proxy, none of which have a row; and at this commit no row
  carries `dispatch` at all, so a flag-filtered default would scan nothing and
  exit 0. Enrolled here means any row in `config/repos.conf`, read from the local
  checkout — `bin/fleet-watch` does not read that file yet, so there is no API
  reader to copy and none is needed for an opshost-local tool. The timer passes
  `--all`.
- **Do not use the admin token, and do not call the token this tool holds
  read-only.** `FLEET_TOKEN_CMD` mints the write-scoped implbot PAT
  (`docs/plan-dispatch.md`), and that is the only credential this tool reads.
  **There is no read-only token variable to reach for.** `FLEET_ADMIN_TOKEN_CMD`
  — the read-only side of the #50 split, which lacked `read:issue` and could not
  list PRs anyway (measured 2026-09-07) — was **retired** by #97: no tool in
  `bin/` reads it, and `fleet-watch` pops it out of the environment it hands a
  child. What replaced it is not another token but the keyvault `forgejo-broker`
  verdict (infra ADR-0003 §2), and a broker that answers "is `main` protected"
  cannot answer "list this repository's branches" — so it is not a substitute
  here and this tool does not call it.
  So this tool holds more scope than it needs, and the boundary is behavioural:
  it issues GET and nothing else, a test asserts that every request the fake API
  sees is a GET, and the excess is recorded here as the thing infra
  `adr/0003-forgejo-credential-broker.md` retires — the Forgejo verdict broker,
  not this repository's ADR-0003, which is about who writes tests. Reaching for
  `~/bin/fetch-forgejo-admin-token.sh` directly is ruled out by the 2026-09-06
  postmortem, not by scope.
- **Do not interpolate or render a repository name unless both components match
  `_REPO_COMP_RE` in `bin/fleetlib.py`.** Match the regex directly rather than
  calling `validate_repo`, which `sys.exit`s on the first bad name — one hostile
  name from `/repos/search` must not end the run. `full_name` goes into every
  later URL and every report line; a name that fails is skipped and counted as
  exit `2` reason `search`.
- **Do not render a branch name or a touched path anywhere — stdout, log, alert,
  state — unless it matches this tool's own `_REF_RE`:
  `^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}\Z` with no `..` segment.** Model it on
  `_SID_RE` in `bin/fleetlib.py` (the validator for attacker-shaped input that
  becomes a path) but do not reuse it: `_SID_RE` has no `/`, and every branch on
  this fleet — `docs/adr-0003-adr-track`, `feat/fleet-bundle` — has one, so
  reusing it would render the whole report as `<unprintable>`. Names and paths
  arrive from the API and can carry terminal escapes; the report goes to a
  terminal, a log under `~/dev/.fleet/`, and a phone. A value that fails is
  rendered as `<unprintable>` next to the repo and SHA in every one of those
  places. (`validate_lease_id` is the wrong tool too: it is the lease-id grammar
  and it exits on mismatch.)
- **`_REF_RE` gates URL interpolation, not only rendering.** A branch name and a
  touched path are both substituted into later request paths (`/commits?sha=…`,
  `/commits?path=…`), so a name that fails the regex must not reach a URL either
  — percent-encoding it and carrying on would send an attacker-shaped ref to the
  API and classify on the answer. A branch whose name fails is reported as
  `<unprintable>` and **not classified**: it counts toward exit `2` reason
  `branches` for that repository. This is the same rule as the repository-name
  gate two bullets up, and it is stated separately because the earlier wording
  said only "render", which a reader could satisfy while still building the
  URL.
- **Do not put the token, a commit message, or a diff line in the state file or the
  log.** Principle 6 — repo, branch, SHA and timestamp are the whole record.
- **Do not fold this into `fleet-leak-watch` or `fleet-watch`.** The leak watcher
  reads transcripts and pages in minutes; the watcher dispatches. This reads
  Forgejo daily and pages nobody about code. Sharing a timer or a state file would
  couple three cadences that have nothing in common.

## 4. Definition of done

- Against the fake API: a branch with a differing blob and an old tip → `orphan`,
  exit `1`; every blob equal → `stale`, exit `0`; young tip → not listed; a branch
  with an **open** PR or a **closed-unmerged** PR → not listed; a `/pulls` page
  that fails to parse → exit `2` and **no** classification printed for that repo.
- A branch whose own PR **merged**, with no commit after the merge and the branch
  never deleted, is `stale` and exit `0` — listed, not silent. It is the shape
  this fleet produces most and the one the earlier draft left unclassified.
- Running twice over the same fixture pages once; bumping the tip SHA pages again;
  a `stale` branch is printed on both runs.
- A branch with commits after its merged PR is classified by the landed test
  (they are not reachable from the default branch, so it is `orphan` once old
  enough); a closed-unmerged PR with a later push does not cover the branch; a
  PR with a null `head.repo` masks nothing.
- Every list endpoint in the fake API serves two pages; a tool that reads one
  misses a fixture on page two and the test fails. A repository whose
  `default_branch` is `master` is compared against `master`.
- A list whose second page is exactly `limit` long and whose third is empty is
  read to the end: the fake API records three requests for it. A list that stops
  at the first short page is the bug this asserts against — a fixture whose only
  page is short still costs one confirming request.
- A page that errors mid-walk is exit `2` with that list's reason, and the
  repository prints no classification.
- A `/pulls` page that fails to parse pages an exit-2 alert; the same failure the
  same day does not page twice.
- A branch name containing `/` renders as itself; one containing an escape byte
  or a `..` segment renders as `<unprintable>`, in stdout, the log and the alert.
- With an empty `config/repos.conf`, the first report line says 0 repositories and
  nothing else is printed as clean.
- The state file, read back, contains nothing beyond the three collections §2
  defines; every `reason` is a member of the enum; a finding for an unprintable
  branch stores `<unprintable>` and dedupes on `(repo, sha)`.
- A branch named with a shell metacharacter is reported as `<unprintable>`.
- A branch whose only change **deletes** a file that is also absent from the
  default branch is `landed`, not `orphan`; a branch that renames a file is
  landed when the delete and the add are each satisfied. A branch that only
  deletes must not be classifiable as an orphan for want of a blob to find.
- The merge-base is found by walking `/commits` on both refs to the first shared
  SHA; two refs with no shared SHA are exit `2` reason `compare`, never
  "nothing landed".
- `--dry-run` over a fixture that would page: nothing is sent, the state file is
  byte-identical afterwards, and the exit code is the same as the real run's.
  A second, non-dry run over the same fixture still pages — the dry run did not
  consume the first sight.
- A `config/repos.conf` row `read_conf` rejects is exit `2` reason `conf`; the
  run does not exit `0` with that repository silently unscanned.
- A branch name that fails `_REF_RE` never reaches a request URL: the fake API
  records no `/commits` call carrying it, the branch is not classified, and the
  repository's exit is `2` reason `branches`.
- Against the fake API: a branch whose blob equals a *historical* `main` blob of
  the path, but not the tip's, is `stale`; a fork PR with the same head ref as a
  branch in this repo does not mask that branch; every request the fake API
  received was a GET; a repository present in the previous run's visible set and
  absent now is exit `2` naming it.
- `python3 -m pytest tests/` passes; `bin/fleet-plan lint` passes on this file.

## 5. Handoff

Run `fleet-orphans --all --dry-run` against the live fleet once and record what
it says about the two branches the 2026-09-07 audit named — infra
`docs/private-lab-terminology` (expected `orphan`) and eunomia
`docs/adr-0003-adr-track` (expected `stale`) — as an observation, not a test:
both can be deleted or amended before this plan is built.

Record the first `--all` run's counts by class and which repositories the
`stale` branches were in. If the orphan list is long, that is evidence about how
often sessions stop between push and PR-open — write the number into
`docs/fleet-history.md` rather than tuning `--age` to make it shorter. Note any
repository that returned exit `2` and why, since that is the token's scope
talking, not the repository.

## 6. Resources

- lease: branch `feat/fleet-orphans`; paths as in front matter.
- token: `FLEET_TOKEN_CMD` — write-scoped by what it mints, GET-only by what
  this tool does; the excess is named in §3.
- timer: opshost `launchd`, daily; the ntfy topic is the one `fleet-leak-watch` uses.
