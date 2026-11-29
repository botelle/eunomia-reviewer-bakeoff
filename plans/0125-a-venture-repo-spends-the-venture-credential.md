---
id: 0125-a-venture-repo-spends-the-venture-credential
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/orchestrator"
  - "bin/mopsus"
  - "bin/fleet-quota"
  - "config/principals.conf"
  - "tests/test_principal_credential.py"
  - "docs/plan-dispatch.md"
  - "docs/quota-gate.md"
  - "plans/0125-a-venture-repo-spends-the-venture-credential.md"
depends_on: []
---

# A venture's repository spends the venture's Claude credential, never the operator's

## 1. Goal

A repository can be assigned to a principal other than the operator. Every
implementer run on it fetches that principal's Claude credential, and a rejected
credential stops that principal's runs without stopping anyone else's.

## 2. Deliverables

Deployplane ADR-0001 §4 (operator/deployplane, 2026-10-08): a venture may use homefleet
for `dev`, and its work spends the venture's own Claude credential, never the
owner's. Measured on `main` 2026-10-08: `_INITIATOR_CREDENTIALS` holds one row,
`"operator": "oauth_token"` (plan 0116). `resolve_credential` reads
`EUNOMIA_INITIATOR`, which `bin/fleet-watch` never sets, so every run resolves to
the operator. `claude_token()` runs one fleet-wide `FLEET_CLAUDE_TOKEN_CMD`.

- **D1. `config/principals.conf`**, reviewed configuration in the narrow-reader
  idiom of `config/repos.conf` (known keys, `#` comments, no nesting):
  ```
  principal: <name>  kind: oauth_token|api_key  cmd: <token helper path>
  repo: <owner/repo>  principal: <name>
  ```
  A repository with no `repo:` line belongs to the operator, as today. A
  `repo:` line naming an undeclared principal is a parse error.
- **D2. Resolution by repository.** `resolve_credential` takes the plan's repository.
  `EUNOMIA_INITIATOR` still wins when set, then the repository's principal, then the
  operator. The returned `Credential` names the principal.
- **D3. The token for that principal.** `claude_token(principal)` runs that
  principal's `cmd`. The operator's `cmd` stays `FLEET_CLAUDE_TOKEN_CMD`, or its
  default, so nothing changes for any existing repository. `kind: api_key` puts
  the value in `ANTHROPIC_API_KEY` for the child and runs a runner whose `needs`
  is `api_key`. `kind: oauth_token` puts it in `CLAUDE_CODE_OAUTH_TOKEN`, as now.
- **D4. A rejected credential closes that principal's gate.** The `Stop` reason
  carries the principal. mopsus closes a `credential:<principal>` gate, and the
  watcher holds dispatch only for repositories of that principal. The operator's
  rejection keeps closing the fleet-wide `credential` gate, exactly as plan 0116
  built it.
- **D5. Docs.** `docs/plan-dispatch.md` (which credential a run spends) and
  `docs/quota-gate.md` (the per-principal scope).

## 3. Boundaries

- **Don't fall back to the operator's credential** when a venture's helper fails,
  because a venture's run spent on the owner's login is one person's usage routed
  through another's credential, which Anthropic's terms do not allow and which
  plan 0116's docstring already refuses for the Keychain. Fail the run and close
  that principal's gate.
- **Don't let one partner's seat token stand in for another partner's work.** A
  `setup-token` belongs to one seat, so a principal is a venture using an API key,
  or one person using their own seat. `principals.conf` says which, in `kind`.
- **Don't put a credential, a vault path's contents or a helper's output in
  `principals.conf`, an event or a log** — eunomia Principle 6: nothing in the log
  is secret. The file names a helper; the helper holds the reach.
- **Don't write the helper or seed the vault.** The fetch helper is a host tool in
  `operator/hosttools` (as `fetch-claude-oauth-token.sh` is), and the vault path and
  its AppRole are keyvault work. Both are owner steps, named in the PR body.
- **Don't close the fleet-wide gate for a venture's rejection**, since one
  venture's dead token would then stop the operator's whole fleet, which is the
  blast radius plan 0116 exists to shrink.
- **Don't change the reviewer or the tester here.** `dispatch-review.py` (talos) and
  `fleet-lane` spend the operator's token today. Each needs the same principal
  lookup, as its own plan in its own lane, and this plan's `principals.conf` is
  what they will read.

## 4. Definition of done

1. With no `principals.conf`, every existing repository resolves to the operator
   and runs the same helper as before, byte for byte.
2. A repository mapped to principal `v` with `kind: oauth_token` runs `v`'s helper,
   and the child's environment holds `CLAUDE_CODE_OAUTH_TOKEN` from it and no
   variable from the operator's helper.
3. `kind: api_key` resolves only a runner whose `needs` is `api_key`, and the child
   holds `ANTHROPIC_API_KEY` and not `CLAUDE_CODE_OAUTH_TOKEN`.
4. A failing helper for `v` closes `credential:v`; a second plan on `v` is held and a
   plan on an operator repository still dispatches. Prove the test fails when the
   gate scope is changed back to fleet-wide.
5. The full suite passes.

## 5. Handoff

Record the `principals.conf` grammar as built, and the owner steps for the first
venture: the vault path and AppRole, the hosttools helper, and the two lines in
`principals.conf`.

## 6. Resources

The `paths` lease above. Plans 0072, 0073, 0101 and 0104 also lease
`bin/orchestrator`. All four sit behind 0072, whose `depends_on` names
`launchd/org.eunomia.fleet-snapshot.plist`, which is not on `main`, so none can
dispatch today.
