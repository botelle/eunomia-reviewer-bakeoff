---
id: 0054-the-verdict-has-more-than-one-source
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-watch"
  - "bin/fleet-repo"
  - "tests/test_fleet_watch.py"
  - "tests/test_repo.py"
  - "tests/test_verdict_sources.py"
  - "docs/plan-dispatch.md"
  - "plans/0054-the-verdict-has-more-than-one-source.md"
depends_on:
  - "path:bin/fleetjob.py"
  - "path:tests/test_forge_backends.py"
---

# The ignition verdict has a source, and keyvault is one of them

## 1. Goal

"Is `main` protected on this repository" is answered through a resolver with two
implementations — keyvault's forgejo-broker, and a direct forge read — so a
deployment with no broker can still ignite, without either implementation
changing what the three possible answers mean.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

Ignition is gated on this one question, and there is exactly one way to ask it.
`broker_verdict(repo)` (line 334) speaks to keyvault's forgejo-broker over
`FLEET_BROKER_SOCKET`; the broker answers by `SourceFileLoader`-ing this very
file for `main_is_protected` and `bin/fleet-repo` for `classify`. The live
broker's `rule` object names three fingerprints — `fleet-watch`, `fleet-repo`,
`fleetlib.py` — so the deployed set is already plural.

The **rule** is therefore portable; it lives here. What is not portable is the
**topology**: a second process, on a second host, holding an admin PAT, reached
over a unix socket. On a single-tenant VM there is no second host.

`broker_verdict`'s docstring names the thing that must not be built as the
obvious fix: *"Note what is NOT here: a fallback to calling `main_is_protected`
locally. That would need the admin PAT back in this process."*

**D1 — a verdict resolver** in `bin/fleet-watch`, returning the existing
`(code, detail, lane)` triple. `broker_verdict` becomes one implementation,
renamed but otherwise untouched.

**D2 — a direct implementation** that calls `main_is_protected` in-process with
a credential from a configured resolver, and passes the result through
`bin/fleet-repo`'s `classify` — the same function the broker calls, so both
paths share one mapping from evidence to exit code.

**D3 — selection is configuration, and the broker is the default.** An
unreachable broker does not fall back. See §3: silent failover is the defect.

**D4 — `tests/test_verdict_sources.py`** asserts both implementations produce
the *same triple* for each of: a protected repo, an unprotected repo, a repo
whose protections are unreadable, a 401, a 403, and no connection at all.

## 3. Boundaries

- **Do not collapse the three states into two.** ADR-0003 §6: HTTP 200 means a
  determination was made and `ok` can be trusted; **anything else, including no
  connection at all, is "could not determine"** — which is not a refusal of the
  repository. A broker that is down must never read as "every repo is
  unprotected". `broker_verdict` returns a code rather than `main_is_protected`'s
  bool for exactly this reason, and `bin/fleet-repo` has three exits to match.
  Two codes cannot carry three answers.
- **Do not make the direct implementation a fallback for the broker.** If an
  unreachable broker silently promotes the direct path, then every broker outage
  puts the admin credential into the watcher's process — the exact condition
  ADR-0003 §2 removed, arriving at the moment nobody is watching. Selection is
  configured ahead of time; an unreachable broker stays "could not determine",
  and the `all-repos-unreadable` page at line 2342 stays the alarm.
- **Do not make the direct implementation this fleet's default.** This fleet is
  multi-host, and the separation buys something real here. The direct path exists
  for a deployment where the watcher, the forge credential and the repository are
  already inside one trust boundary. Whether that is a legitimate configuration
  at all is an ADR-0003 §2 question and it is being answered separately — see the
  merge hold on this plan's pull request.
- **Do not move, rename or delete `main_is_protected`, and do not move
  `classify` out of `bin/fleet-repo`.** Both are `SourceFileLoader`-ed by the
  broker from a different repository, and
  `test_the_broker_imports_this_rule` is an existence tripwire that passes after
  a move. Plan 0051 carries the same boundary; it has not expired.
- **Do not let the direct implementation re-derive the protection rule.**
  `_rule_matches_main` and the `matching` filter are the rule, and the whole
  point of the broker importing this file is that there is one definition. A
  second copy that agrees today is a second copy that drifts.
- **Do not widen `main_is_protected`'s 401/403 message.** The prefix
  `"branch protections rejected the token"` is matched by keyvault's `LANES`
  table and `classify()`; the comment at 673 says only the parenthetical may
  change. The direct implementation's failure text must classify the same way or
  the two alarm chains — "the token was rejected" and "the watcher is blind" —
  merge back into one.

## 4. Definition of done

- Both implementations return an identical `(code, detail, lane)` for all six
  cases in D4, proven by one parameterised test body run twice rather than two
  tests that could drift.
- A test asserts that an unreachable broker yields "could not determine" and
  **does not** invoke the direct implementation.
- `bin/fleet-repo`'s three exits are reachable from the direct path, proven by
  test, not by inspection.
- `python3 bin/fleet-watch --dry-run` against the real allowlist, with the broker
  configured, produces the same per-repo decisions as before this plan.
- `docs/plan-dispatch.md` states which implementation a deployment should choose
  and what it gives up.

## 5. Handoff

Record what the direct implementation does about the admin scope.
`main_is_protected` reads `/repos/{repo}/branch_protections`, which is behind
`reqAdmin()` on Forgejo — the comment at 657 records that the default
`FLEET_TOKEN_CMD` helper mints a write-collaborator PAT that 403s on every
repository. If the direct path needs a stronger credential than the watcher
otherwise holds, say so plainly: that is the cost of removing the broker, and it
is the finding, not a footnote.

Record whether GitHub's per-branch protection read (plan 0052, D2) can express
"no rule matches main" the same way Forgejo's rule list does. If it cannot, the
direct implementation is not portable either, and the next reader needs to know
that before designing around it.

## 6. Resources

- lease: branch; paths as declared above
- infra ADR-0003 §2 (why the broker holds the PAT) and §6 (the three-state
  contract)
- `plans/0015-ignition-gate.md` — what this gate is for
- **Lease note:** `bin/fleet-watch` is held by 0051 and 0053 as well. The
  `path:bin/fleetjob.py` edge puts this plan after both.
