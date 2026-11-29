---
id: 0055-one-way-to-get-a-token
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-reviews"
  - "bin/orchestrator"
  - "tests/test_fleet_reviews.py"
  - "tests/test_token_resolver.py"
  - "plans/0055-one-way-to-get-a-token.md"
depends_on: []
---

# Every executable gets its credential the same configurable way

## 1. Goal

No executable in `bin/` contains the path of a credential helper, so a
deployment whose secrets come from somewhere other than `~/bin/` changes
configuration rather than code.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

Most of this is already done and nobody wrote it down. Three executables read a
configurable command and fall back to the fleet's helper:

- `bin/fleet-watch:104` — `FLEET_TOKEN_CMD`, default `~/bin/fetch-forgejo-token.sh`
- `bin/fleet-orphans:79` — same
- `bin/fleet-candidate:62` — same

Two do not, and each hardcodes the path:

- `bin/fleet-reviews:135` — `subprocess.run([expanduser("~/bin/fetch-forgejo-token.sh")])`
- `bin/orchestrator:1400` — `helper = expanduser("~/bin/fetch-forgejo-token.sh")`,
  inside `_implbot_token()` (1393), whose docstring says **"The implbot helper
  DIRECTLY, never `FLEET_TOKEN_CMD`."**

That docstring is a real constraint, not an oversight, and it is the design
question this plan has to answer rather than delete. See §3.

**D1 — one resolver, taking a role.** `token_for(role)` where role is the
position the credential is being used *as* — the reading position the watcher
uses, and the authoring position the orchestrator pushes with. Configuration
names a command per role; both default to today's helper so this fleet's
behaviour is unchanged.

**D2 — `bin/fleet-reviews` and `bin/orchestrator` call it**, and no path literal
remains in either.

**D3 — `bin/fleet-watch`, `bin/fleet-orphans` and `bin/fleet-candidate` keep
`FLEET_TOKEN_CMD` working.** It becomes the reading role's configuration key, so
no installed unit's environment changes.

**D4 — `tests/test_token_resolver.py`** asserts a resolver miss is a named
failure, that the roles resolve independently, and that no executable in `bin/`
contains a credential-helper path literal.

## 3. Boundaries

- **Do not collapse `_implbot_token()` into `FLEET_TOKEN_CMD`.** Its docstring
  forbids exactly that, and the reason is visible two lines away: the orchestrator
  pushes and comments **as the author account**, and is graded on the reviewer
  approving. `FLEET_TOKEN_CMD` on an installed unit may be a reading credential;
  authoring with it would either fail or, worse, attribute work to the wrong
  account and break the coder ≠ reviewer ≠ merger split the whole pipeline rests
  on. The role argument in D1 is what makes one resolver safe here — a single
  undifferentiated value is not.
- **Do not add a secret-store client.** The credential arrives as a command's
  stdout, and which store that command reads is outside this repository on
  purpose: `bin/implementer-preamble.md` tells a session not to read keyvault, a
  Keychain, or any other credential store on the host. Importing a vault client
  moves a secret into this process that currently never enters it, and every
  session running this code inherits the capability.
- **Do not let a token reach `argv`, a log line, or an exception message.**
  `bin/fleetforge.py`'s `_request` discards the text of every exception it
  catches for this reason — `http.client.putheader()` raises with the token
  embedded in `str(e)`. A resolver that formats a failure as
  `f"{cmd} failed: {e}"` re-opens that hole one level up.
- **Do not touch `config/secret-patterns.conf` or `bin/fleet-secret-guard`.**
  They scan for secrets that have already leaked; this plan is about how one is
  fetched. Editing the patterns to accommodate a new shape would weaken the net
  that catches this plan's own mistakes.
- **Do not make the role names configurable.** `docs/` and `config/repos.conf`
  read "implbot" and "revbot" as this fleet's account names — plan 0056
  handles that. Here the roles are the fixed part and the commands are the
  variable part.

## 4. Definition of done

- `grep -rn 'fetch-forgejo-token' bin/` returns matches only in comments and in
  the resolver's documented default.
- A test asserts the reading and authoring roles resolve to independently
  configurable commands, and that configuring only one does not silently supply
  the other.
- A test asserts a failed resolution raises with the **role name and the
  configuration key** in the message and **no** captured stdout or stderr from
  the helper.
- `bin/fleet-reviews` and the orchestrator's push path behave identically with
  this fleet's current environment — no installed unit needs an environment
  change for the fleet to keep working.

## 5. Handoff

`_implbot_token()`'s constraint, read in full, was about identity rather than
privilege level: `_forge()` uses the token it returns for every forge call this
wrapper makes — not only the read-only verification the docstring named, but
also `create_issue_comment` and `edit_pull_body` (both writes, both performed
as implbot). `FLEET_TOKEN_CMD` is a *reading* position — configurable per
deployment for whatever fleet-watch/fleet-orphans/fleet-candidate need to read
with — and an authoring wrapper graded on the review its writes receive must
not silently inherit whatever an operator pointed that reading command at.
`token_for(role)` makes this safe by giving each position its own
configuration key rather than one undifferentiated value.

Two roles were enough. `bin/orchestrator:1769`'s "posts as revbot and
holds that token itself" turned out to be the second case in its own sentence,
not a third role: `review_command()` never touches this file's token at
all — it shells out to a separate command (`FLEET_REVIEW_CMD`, default
`~/agent/dispatch-review.py`) that authenticates itself, outside this process
entirely. The orchestrator never holds a revbot credential to resolve a
role for.

Configuration keys now in place, both defaulting to
`~/bin/fetch-forgejo-token.sh` (this fleet's behaviour is unchanged):

- **reading** — `FLEET_TOKEN_CMD`, in `bin/fleet-reviews`'s `_TOKEN_ROLES`
  (fleet-watch/fleet-orphans/fleet-candidate already read this key directly,
  unmodified by this plan; fleet-reviews now shares the same key rather than
  its own hardcoded path).
- **authoring** — `FLEET_AUTHOR_TOKEN_CMD`, in `bin/orchestrator`'s
  `_TOKEN_ROLES`. New key; nothing previously read it, so no installed unit's
  environment needs to change for the orchestrator to keep authoring as
  implbot.

Each file carries its own `_TOKEN_ROLES` dict and `token_for(role)` function
rather than a shared module — matching this codebase's existing pattern of
duplicating the token-fetch body across `fleet-orphans` and `fleet-candidate`
rather than factoring it out. Plan 0056 hanging account names off "the same
role table" will find two tables, one per file, not one shared structure.

## 6. Resources

- lease: branch; paths as declared above
- `bin/implementer-preamble.md` — why a session does not read a credential store
- `bin/fleetforge.py` `_request` — the never-log-the-exception-text rule
  this must not undo one level up
