---
id: 0152-fleet-holds-readiness
status: abandoned
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-holds"
  - "tests/test_fleet_holds.py"
  - "docs/fleet-holds.md"
  - "plans/0152-fleet-holds-readiness.md"
depends_on: []
---

# One read-only command answers "which HOLD PRs are ready to merge now?"

*(Abandoned 2026-10-25 by the owner, before merge. Its implementation (#1060)
ran five review rounds and each found another way free-written hold prose
parses to a false READY. Holds are now `depends_on` edges the watcher
enforces, including another repository's file and an owner script (plan
0159), so nothing needs to parse a title or a `Merge after:` line.)*

## 1. Goal

`fleet-holds` lists every open HOLD pull request across the dispatch repositories
and, for each, reports **READY** / **WAIT** / **UNKNOWN** by mechanical checks
alone — no model, no agent, no shell execution of anything a PR says. The owner
stops opening each held PR, re-reading its `Merge after:` line, and hand-checking
whether the named artifacts are built and on the pin.

## 2. Deliverables

### Why this is needed, verified 2026-10-23

The fleet runs many PRs held on a prerequisite — the body carries a
`Merge after: … — done when <condition>` line and/or the title ends `(HOLD until
…)`. Two live examples:

- **scanhost#1** — `(HOLD until scanhost is enrolled in fleet-watch and the box answers
  ssh)`. Both are now satisfied, but nothing says so without checking by hand.
- **talos#186** — `Merge after: eunomia plans 0150 and 0151 are built and on the
  eunomia pin — done when the pinned eunomia has bin/fleet-style and
  bin/fleet-style-evidence`. Checking it today means `ls
  ~/.local/share/pins/eunomia/bin/fleet-style` by hand.

There is no view for this: `deskapp`, `lynceus` and `atlas` have no pin-status or
hold code (grepped 2026-10-23); `fleet-pin-watch` only pages on pin drift. So the
owner answers "is this hold clear yet?" one PR at a time.

### D1 — `bin/fleet-holds`

A Python 3 (stdlib only) CLI, same shape and forge/pin helpers as `bin/fleet-watch`
and `bin/fleet-pin-advance`.

- **Repo set.** The `dispatch` repositories from `config/repos.conf` (the reader
  `fleet-watch` already uses), narrowable with `--repo <owner/name>` (repeatable).
- **Find held PRs.** For each repo, list **open** PRs (implbot token, the same
  forge client the other tools use). A PR is held when its title contains `(HOLD`
  **or** its body has a line beginning `Merge after:`. Read the PR list once per
  repo (memoise, as `fleet-watch` does).
- **Extract the condition.** Prefer a body line beginning `Done when:` (the token
  form below); else the body's `done when <…>` clause; else the parenthetical
  after `HOLD` in the title. Keep the verbatim text for reporting.
- **Evaluate, mechanically, against a FIXED predicate grammar** — never by
  executing or interpolating the text:
  - **`Done when:` token line (preferred, unambiguous).** A comma-separated list of
    predicates the tool evaluates directly:
    - `pin:<repo>:<path>` — `~/.local/share/pins/<repo>/<path>` exists **and
      realpath-resolves inside that pin's root** (traversal and absolute paths are
      refused, see Boundaries).
    - `main:<repo>:<path>` — `<path>` exists on `<repo>`'s `main` (forge
      `get_contents` at the branch tip). This is the documented hold-template
      phrasing "`<path>` is on main".
    - `merged:<owner/repo>#<n>` — that PR is merged (forge).
    - `plan-pinned:<repo>:<NNNN>` — plan `NNNN` reads `status: done` on the
      `<repo>` pin (D2) — the fleet's own "built" marker, not a path heuristic.
    - `enrolled:<repo>` — `<repo>` is a `dispatch` row in `config/repos.conf`.
  - **Prose fallback** (for holds written before the token form), a small set of
    anchored regexes, each mapping to the predicates above:
    - `pinned <repo> has <pathA>[ and <pathB>…]` → `pin:` checks.
    - `<path> is on main` → `main:` check.
    - `plan(s) <NNNN>[ and <MMMM>…] … (built and )?on the <repo> pin` →
      `plan-pinned:` checks (each via that plan's `status: done` on the pin).
    - `<owner/repo>#<n> … merged` / `<repo>#<n> is merged` → `merged:` check.
  - **Anything else → UNKNOWN**, carrying the verbatim condition. UNKNOWN is a
    first-class result; it is never treated as READY (Boundaries). In particular a
    **liveness clause such as "the box answers ssh" is UNKNOWN by design** — the
    tool must never run `ssh` (or any network probe) against a host named in a PR
    body, so it cannot and does not assert that, and a PR carrying such a clause is
    UNKNOWN even when its other checks pass (e.g. scanhost#1: `enrolled:` is met but
    the ssh clause is out of grammar, so the PR is UNKNOWN, and the owner confirms
    ssh with one command).
- **Pin resolution.** Pin paths come from the same reader `fleet-watch`/
  `fleet-pin-advance` use (`~/.local/share/pins/<name>`, plus `FLEET_PINS`). A
  `pin:`/`plan-pinned:` check whose repo **has no local pin on this host** resolves
  to `NO-PIN` for that check (most repos have no pin on opshost; that is not the same
  as the artifact being absent, and not the same as WAIT). A pin that exists but is
  **stale** is still read as-is and noted `(pin stale)` — `fleet-holds` never
  advances it.
- **Verdict per PR.** `READY` only when the condition parsed **in full** and every
  check passed. `WAIT` when all clauses parsed but ≥1 is unmet (list the unmet
  checks). `UNKNOWN` when any clause did not parse, or any check is `NO-PIN`
  (undeterminable on this host), or the condition mixes a parsed clause with an
  out-of-grammar one (e.g. a liveness clause). READY requires every clause parsed
  and met — never a subset.
- **Output.** One aligned line per held PR — `READY|WAIT|UNKNOWN  <repo>#<n>
  <title>` and, for WAIT/UNKNOWN, the unmet checks or verbatim text — then a
  summary count. `--json` emits the same as a list of objects. Exit `0` always
  (it is a report); `--strict` exits non-zero if any PR is WAIT or UNKNOWN, for a
  scripted gate.

### D2 — "plan built and on the pin" = `status: done` on the pin

For `plan-pinned:<repo>:<NNNN>`: read `plans/<NNNN>-*.md` from the `<repo>` pin
(or, if that repo has no local pin, `NO-PIN`), parse its front matter, and pass
**iff its `status:` reads `done`**. That is the fleet's own marker that the plan
was produced, and it is already at the pinned commit by virtue of being read from
the pin — so one field answers both "built" and "on the pin".

Do **not** infer "built" from the plan's `paths:` existing. A plan that edits
files which pre-date it (its leased paths exist before it is built), or whose only
concrete path is the plan file itself, would read as built when it is not — a
false READY, the one failure this tool must never produce. If the plan file is not
on the pin → `WAIT` (not yet pinned); if present but `status:` is anything other
than `done` → `WAIT`, naming the current status; a malformed or absent `status:` →
`UNKNOWN`.

### D3 — `docs/fleet-holds.md`

Document the predicate grammar, the preferred `Done when:` token line (with the
three predicates), the prose patterns recognised as a fallback, and the rule that
an unrecognised condition is reported UNKNOWN and never assumed met. State that
new holds should carry a `Done when:` line so they are machine-checkable, and
cross-reference the hold-writing guidance in `plan-a-feature`/`file-a-plan`.

## 3. Boundaries

- **Mechanical only — never spawn a model/agent, and never execute, `eval`, or
  interpolate any text from a PR.** A PR body is author-influenceable; a condition
  that reads `done when $(…)` or names a path with shell metacharacters must be
  treated as opaque data and matched against the fixed grammar, never run. This is
  the whole safety premise of the tool: the owner asked whether it needs an agent,
  and the answer is no *because* the evaluation is a closed set of lookups. A
  predicate the grammar does not cover is UNKNOWN, not an excuse to get clever.
  **This includes network liveness** — the tool never runs `ssh`, opens a socket,
  or otherwise probes a host named in a PR; a "box answers ssh"-style clause is
  UNKNOWN by design and left to the owner.
- **A `pin:`/`main:` path must resolve inside its root.** The path comes from PR
  text, so before any filesystem read, join it to the pin root (or treat it as a
  repo-relative forge path for `main:`) and reject it unless its realpath is a
  descendant of that root. `..`, an absolute path, or a symlink escaping the pin is
  refused and the check is `UNKNOWN`, never a read outside the pin. A hold must not
  be able to make `fleet-holds` stat `/etc/passwd`.
- **UNKNOWN is never READY.** A false READY tells the owner to merge a PR whose
  prerequisites are not met — the exact mistake this tool exists to prevent. When
  the condition cannot be parsed, or a check is `NO-PIN` (undeterminable on this
  host), the PR is UNKNOWN. Only an all-checks-passed PR is READY.
- **Read-only. It moves nothing.** It lists PRs and reads pin files and plan front
  matter. It must not advance or create a pin (that is `fleet-pin-advance`, and a
  pin is deployment-owned or dirty for reasons this tool cannot see), must not
  merge, comment, label, or write any file outside its own output. Acting on the
  answer is the owner's, in Minos.
- **Pin reads go through the shared pin reader**, so `fleet-holds` and
  `fleet-pin-advance`/`fleet-watch` never disagree about where a pin is or whether
  it exists. Do not reimplement pin-path discovery.
- **A stale or missing pin is reported, not treated as absence.** `NO-PIN` (repo
  not pinned here) and `(pin stale)` are distinct from WAIT (artifact genuinely
  missing at the pinned commit). Collapsing them would make a hold look ready on a
  host that simply does not pin that repo, or unready because the pin lags.
- **The forge read goes through the existing shared client** (the same token the
  other read-tools resolve via `FLEET_TOKEN_CMD`); `fleet-holds` does not select or
  override the token. It only ever reads (lists PRs, `get_contents`) and never
  authors or writes, so it is safe whichever read token is configured — the
  tool does not claim to forbid a token it cannot control. A repo whose PRs cannot
  be read is reported `unreadable`, once, not silently skipped.
- **Do not change how holds are written, dispatched, or merged.** This plan adds a
  reader and a recommended `Done when:` convention; it does not touch
  `fleet-watch`, `fleet-pin-advance`, the orchestrator, or any protection rule.

## 4. Definition of done

- **The hard assertions are the fixture tests below**, which are deterministic.
  The live run is a sanity check only: `python3 bin/fleet-holds` on opshost lists the
  real open HOLD PRs without error and its verdicts are internally consistent (every
  READY's clauses all parsed+met; every WAIT names an unmet check). It must **not**
  assert a specific verdict for a specific live PR, because the fleet moves: by lane
  time talos#186 may be merged and scanhost#1 may be gone. (Illustrative only, at
  filing: talos#186 → WAIT on the two `fleet-style` files; scanhost#1 → UNKNOWN,
  because its "box answers ssh" clause is out of grammar even though `enrolled:` is
  met.)
- `tests/test_fleet_holds.py` proves each predicate **by planting its defect**
  (`prove-the-alarm`), against local fixtures and a stubbed forge — never the live
  fleet:
  - a `pin:` path present → pass, absent → WAIT; a `main:` path present on the
    stub's main → pass, absent → WAIT; a `merged:` PR merged → pass, open → WAIT.
  - a `plan-pinned:` plan whose pinned file reads `status: done` → pass; `status:
    ready` → WAIT naming the status; **a plan whose leased paths all pre-exist but
    whose status is not `done` → WAIT, not READY** (the D2 false-positive the review
    caught); plan file absent from the pin → WAIT; malformed status → UNKNOWN.
  - each prose pattern maps to the same verdict as its `Done when:` equivalent,
    including `<path> is on main` → `main:`.
  - an unparseable condition → UNKNOWN; a repo with no local pin → NO-PIN →
    UNKNOWN; a condition mixing a met clause with an out-of-grammar one (the ssh
    case) → UNKNOWN, never READY.
  - **a `pin:`/`main:` path of `../…`, an absolute path, or an escaping symlink is
    refused (UNKNOWN) and no file outside the pin root is stat-ed** — assert the
    read target stays within the root.
  - **a condition containing `$(…)`, backticks, or `;rm` is reported UNKNOWN and no
    subprocess/eval is invoked** — assert no shell execution occurs (e.g. a spy on
    `subprocess`/`os.system`), proving the safety boundary.
  - `--strict` exits non-zero when any PR is WAIT/UNKNOWN and zero when all READY.
- Runs on the pinned interpreter (`/usr/bin/python3`, stdlib only); `python3 -m
  py_compile bin/fleet-holds` and the test file are clean.
- `python3 bin/fleet-plan lint plans/0152-fleet-holds-readiness.md` passes.

## 5. Handoff

Record: the predicate grammar and the preferred `Done when:` token line; that
UNKNOWN (including NO-PIN) is never READY; that the tool executes nothing from a
PR and moves no pin; and that pin discovery is shared with `fleet-watch`/
`fleet-pin-advance`. Note that holds should start carrying a `Done when:` line so
readiness is unambiguous, and that the prose fallback exists only for the holds
already written.

## 6. Resources

Branch and the path lease in the front matter: `bin/fleet-holds`,
`tests/test_fleet_holds.py`, `docs/fleet-holds.md`, this plan. Disjoint from every
other plan's lease. No cross-repo **code** call: `fleet-holds` reads other repos'
pull requests through the Forgejo API and reads files under
`~/.local/share/pins/<repo>/`, which are data reads, not calls into another
repository's code — so no contract file and no call-site comment are required
(eunomia ADR-0022). Reuses the existing forge client and pin reader in `bin/`; no
new dependency, no service, nothing resident.
