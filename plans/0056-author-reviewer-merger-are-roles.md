---
id: 0056-author-reviewer-merger-are-roles
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "bin/orchestrator"
  - "bin/fleetlib.py"
  - "tests/test_agent_roles.py"
  - "tests/test_orchestrator_session.py"
  - "docs/operating.md"
  - "plans/0056-author-reviewer-merger-are-roles.md"
depends_on:
  - "path:tests/test_verdict_sources.py"
  - "path:tests/test_token_resolver.py"
---

# The author/reviewer/merger split is the design; the account names are not

## 1. Goal

A deployment whose forge accounts are not called `implbot` and `revbot`
runs this pipeline by configuring them, so the three-position split survives a
port while the names stay this fleet's own.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

104 case-insensitive matches for the two names across `bin/`, `tests/`,
`config/` and `.forgejo/`, plus 61 more in `docs/` and `plans/`. The
distribution is the finding: **40 are in `tests/test_fleet_watch.py`** and most
of the rest are comments. Indirection already exists and mostly works —
`FLEET_AGENT_ACCOUNTS` (fleet-watch:174), `FLEET_IMPLEMENTER_LOGINS` (185),
`FLEET_COMMIT_IDENTITY` (orchestrator:242) — each with a operator default.

What is actually hardcoded, in code, is small:

- `bin/orchestrator:1462` — `return uids, logins | {"implbot"}`
- `bin/orchestrator:1393` — `_implbot_token()`, renamed by plan 0055 but
  whatever remains of its naming
- `bin/fleetlib.py:686` — default `"ssh://implbot@forge.example:2222"`
- `bin/fleet-watch:174–185` — the default sets, which are values not mechanism

**D1 — one role table**, extending the configuration plan 0055 introduced rather
than sitting beside it: for each of author, reviewer and merger, the forge
account name, the login(s) that count as that role, and the commit identity.
This fleet's defaults stay exactly what they are today.

**D2 — the four code sites read it.** `FLEET_AGENT_ACCOUNTS`,
`FLEET_IMPLEMENTER_LOGINS` and `FLEET_COMMIT_IDENTITY` keep working as the
table's per-key overrides, so no installed unit's environment changes.

**D3 — the implementer's login is in the login set by construction.** Not by a
caller remembering to union it in. See §3.

**D4 — `tests/test_agent_roles.py`** proves the table resolves, that the
defaults reproduce today's values exactly, and that no executable in `bin/`
compares against a literal account name.

**D5 — `docs/operating.md`** gains the role-to-account mapping for this fleet,
so the names in the rest of the documentation stay meaningful.

## 3. Boundaries

- **Do not rename the accounts in prose.** 61 of the matches are in `docs/` and
  `plans/`, describing a fleet whose accounts really are called `implbot` and
  `revbot`. Rewriting them to "author" and "reviewer" makes the
  documentation stop describing the running system, which is the failure ADR-0010
  exists to name: a document binds only if something holds it true. The names are
  true here. The mapping in D5 is what makes them portable.
- **Do not remove the `{"implbot"}` union at `orchestrator:1462` without
  keeping its property.** The comment records the measured failure: taking the
  implementer's uid and forgetting its login made every login-authored pull
  request invisible to the scan. A role table that merely *lets* a caller add the
  implementer login reproduces that bug the first time a caller forgets.
  Guarantee it in the table's construction and test that a table built without it
  is refused.
- **Do not rewrite `tests/test_fleet_watch.py`'s 40 literals wholesale.** Many
  are fixture data standing in for a real account, and some are assertions about
  *this fleet's configuration* rather than about the mechanism. Change the ones
  the table's surface requires; leave a test that is genuinely asserting "the
  implementer here is implbot" alone, because after this plan that is a
  configuration fact worth pinning.
- **Do not make the role names configurable.** Author, reviewer and merger are
  the design — coder ≠ reviewer ≠ merger, two approvals, never self-merge. A
  deployment that renames the *roles* is a deployment that can collapse two of
  them into one account, and nothing downstream would notice.
- **Do not change `bin/fleetlib.py:686`'s default to something generic.** It is
  a working ssh URL for this fleet; a placeholder there fails at push time with a
  DNS error rather than a configuration error, and the push is the step that
  happens after the expensive part.
- **Do not touch `config/repos.conf` or the `.forgejo/` workflows.** Their
  account references are deployment records for this fleet, and a workflow that
  stops naming a real account stops being checkable.

## 4. Definition of done

- A test asserts the default table reproduces, value for value, what
  `FLEET_AGENT_ACCOUNTS`, `FLEET_IMPLEMENTER_LOGINS` and `FLEET_COMMIT_IDENTITY`
  produce on `main` today.
- A test asserts a role table that omits the implementer login from the login set
  is **refused at construction**, with the role named.
- `grep -rniE 'implbot|revbot' bin/` returns matches only in comments,
  docstrings and documented defaults — no comparison, no set membership, no
  string built from one.
- The full suite passes, and the handoff names every `tests/` literal that had to
  change and why.

## 5. Handoff

Record which of the 40 literals in `tests/test_fleet_watch.py` changed and which
were left, with the reason for the split. The next person to read that file needs
to know whether a name in it is an arbitrary fixture or a pinned fact about this
deployment — that distinction is the deliverable here, more than the table is.

Record whether the role table extended plan 0055's configuration or sits beside
it. If it sits beside it, say why, because two places to configure one agent is
the shape this plan was supposed to remove.

## 6. Resources

- lease: branch; paths as declared above
- `docs/adr/0010-a-document-binds-only-if-something-holds-it-true.md` — why the
  prose keeps the names
- **Lease note:** this plan holds `bin/fleet-watch` (also 0051, 0053, 0054) and
  `bin/orchestrator` (also 0055). Both `depends_on` edges are what serialise it;
  it is deliberately last because every earlier plan edits the same two files,
  and renaming once at the end beats renaming under each of them.
