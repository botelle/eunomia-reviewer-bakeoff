---
id: 0051-one-door-to-the-forge
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-watch"
  - "docs/forge.md"
  - "tests/test_fleet_watch.py"
  - "tests/test_fleetforge.py"
  - "tests/test_repo.py"
  - "tests/test_forge_call_sites.py"
  - "plans/0051-one-door-to-the-forge.md"
depends_on: []
---

# The watcher's forge calls go through fleetforge

## 1. Goal

`bin/fleet-watch` — the one executable that has to run on the customer's box —
opens no forge connection of its own, so porting it to a second forge is a
`fleetforge` backend rather than an edit to the watcher.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

Plan 0022 routed most of the repository through `bin/fleetforge.py`.
`bin/fleet-watch` was deliberately excluded — `docs/forge.md:208` records why:
five `draft` plans listed it in `paths`, and a sixth lane on that file was judged
the 2026-08-17 failure class. Those plans are still `draft`; this one is `ready`
and holds the lane.

The watcher keeps its own `_api(method, path, body, token)` at line 415, called
from **six sites**, every one a GET, every one with a `Forge` verb that already
exists:

| `bin/fleet-watch` | path | verb |
| --- | --- | --- |
| 656 | `/repos/{repo}/branch_protections` | `get_branch_protections` |
| 881 | `/repos/{repo}/contents/plans?ref=main` | `list_contents` |
| 897 | `/repos/{repo}/contents/plans/<file>` | `get_contents` |
| 925 | `/repos/{repo}/pulls?state=all&limit=50&page=&sort=oldest` | `list_pulls(sort="oldest")` |
| 1741 | `/repos/{repo}/issues/{n}/comments[?since=]` | `list_issue_comments(since=)` |
| 1801 | `/repos/{repo}/contents/<path>?ref=main` | `get_contents` |

**`bin/fleet-orphans` is not in this plan.** Four of its six reads have no verb
at all — `/repos/search`, a bare repo GET, a paginated branches list, a
sha/path-filtered commits list — and `docs/forge.md:203` records that its
confirmed-empty-page pagination boundary is *stricter* than `paged()`'s
short-page-ends shortcut, so even `list_pulls` gains nothing there without
reimplementing pagination around it. That is verb-inventory work with its own
design question; it is plan 0057 and it retires no portability risk, because
`fleet-orphans` does not run on the customer's box.

**D1 — `bin/fleet-watch` loses `_api`.** The six sites call `Forge` verbs. The
module gets a `fleetforge` handle loaded the way it already loads `fleetlib`
(lines 96–100), not by `import` — see §3.

**D2 — the test seam moves, and the plan says where to.** `_api` is not only
production code, it is the injection point: `tests/test_fleet_watch.py`'s `_wire`
sets `mod._api`, roughly sixty tests go through `_api_factory` keyed on
`(method, path)`, and `tests/test_repo.py:50`'s `_watch_with` sets `w._api = api`
for nine tests. After D1 that attribute is dead and those tests reach the
network. The seam becomes a **`Forge`-shaped fake** injected the same way —
one object exposing the six verbs, recording calls — and `_api_factory` becomes
its builder. `tests/test_repo.py`'s `_watch_with` takes the fake instead.

**D3 — `docs/forge.md`'s migration ledger loses its `fleet-watch` rows** and
gains a line saying the watcher is migrated and `fleet-orphans` is not, naming
plan 0057.

**D4 — `tests/test_fleetforge.py`'s hand-enumerated call-site list loses its
`fleet-watch` entries.** `test_the_hand_enumerated_call_site_set_matches_bin_today`
(line 659) pins them by exact line text and goes stale on D1; its companion
counts per-file matches against the `docs/forge.md` table, so the two move
together or both fail.

**D5 — `tests/test_forge_call_sites.py`**, a new file, asserts `bin/fleet-watch`
constructs no forge URL and calls no `urllib.request` against one, and declares
**the companion-file set**: loading `bin/fleet-watch` by `SourceFileLoader` from
a directory containing only those files succeeds, and removing `fleetforge.py`
fails with an error naming the missing file rather than an opaque
`ModuleNotFoundError`. Plans 0052, 0053, 0054 and 0056 gate on this path.

## 3. Boundaries

- **Do not write `import fleetforge`.** `bin/fleet-watch` is loaded by
  `SourceFileLoader` from two directories that are not on `sys.path`:
  `~/.local/share/pins/eunomia/bin`, and keyvault's forgejo-broker deployment on
  vaulthost. The existing `fleetlib` load at lines 96–100 is the pattern that works in
  both. A plain import passes every test here and fails only on vaulthost, where it
  surfaces as every repository returning "could not determine" — the fleet stops
  dispatching and nothing names the cause.
- **Pass `timeout=forge_timeout()` when constructing the `Forge`.** `_api` passes
  it today (60s); `Forge` defaults to 20s. `docs/forge.md` records a 22.6s pull
  listing that failed *every time* at 20s, and that the same fix applied to
  `bin/orchestrator` "did not reach" this file. `tests/test_fleet_watch.py:2553`
  greps the source for the literal `timeout=forge_timeout()`: that assertion is
  not a stale pin of the removed `_api`, it is the guard against reintroducing a
  measured outage, and it must still pass.
- **Do not change the `(status, body)` contract at any call site.**
  `Forge._request` already returns `(status, parsed-or-None)` and never raises,
  catching a superset of what `_api` catches. This is a substitution. Every
  non-200 branch you meet is a deliberate fail-closed decision (ADR-0003 §6:
  unknown is refusal, because degrading open means running code from an
  unauthenticated source). Rewriting them to catch exceptions inverts the
  ignition gate.
- **Do not touch `bin/fleet-orphans`, and do not migrate it opportunistically.**
  It is out of the lane on purpose (§2), and `tests/test_fleetforge.py:636` has
  carried the reasoning since plan 0020. A partial migration that takes only its
  two shaped-like-a-verb reads leaves the ledger describing a file that no longer
  matches it.
- **Do not add a `request()` escape hatch to `fleetforge`, and do not add verbs
  in this plan.** `bin/fleetforge.py` is not in the lane. The four missing verbs
  are plan 0057's work; an escape hatch is how the second backend gets bypassed
  one call at a time, which is the condition this seam exists to end.
- **Do not delete, rename or move `main_is_protected` out of `bin/fleet-watch`.**
  Nothing inside eunomia calls it — keyvault's broker `SourceFileLoader`s this
  file to get it, so the rule has one definition.
  `test_the_broker_imports_this_rule` is an *existence* tripwire: it asserts the
  function is still callable, so it passes after a move and the breakage appears
  only on vaulthost.
- **Do not treat the surviving `urlopen` calls as missed work.** Five remain and
  none is a forge call: `bin/fleet-watch:1252`, `bin/fleet-orphans:594`,
  `bin/fleet-leak-watch:140` and `bin/orchestrator:563` are ntfy notifications,
  and `bin/orchestrator:518` is angelia's `/api/v1/send` — a different service
  that happens to share the path prefix. `docs/forge.md` and
  `tests/test_fleetforge.py:631` already enumerate them; D5's test must agree
  with that list rather than write a second one.

## 4. Definition of done

- `bin/fleet-watch` defines no `_api`, proven by `tests/test_forge_call_sites.py`
  rather than by a grep in a commit message.
- `timeout=forge_timeout()` is still present in `bin/fleet-watch`, and
  `tests/test_fleet_watch.py:2553` passes unchanged.
- The companion-set test fails, with the missing filename in its message, when
  `fleetforge.py` is absent from the load directory.
- The whole suite is green, including `tests/test_repo.py`'s nine `_watch_with`
  tests and `tests/test_fleetforge.py`'s two ledger tests. **Fixture changes are
  expected and in scope** (D2); a change to an *assertion about behaviour* is
  not — if one is needed, say which and why in the handoff.
- `python3 bin/fleet-watch --dry-run` against the real allowlist produces the
  same per-repo decisions as before the change.

## 5. Handoff

Record what the `Forge`-shaped fake looks like and how `_api_factory`'s
`(method, path)` keying maps onto it, because `tests/test_repo.py` and
`tests/test_fleet_watch.py` now share that seam and plan 0057 will want the same
one for `fleet-orphans`.

Record which `Forge` verb replaced each of the six sites, and for any site where
the verb's query parameters did not match the hand-built URL exactly, what the
difference was and why it is safe. `list_pulls(sort="oldest")` is the one to
watch: the comment at line 925 records that `recentupdate` lets a pull request
slide between pages, and a missed marked PR dispatches a duplicate orchestrator.

## 6. Resources

- lease: branch; paths as declared above
- `docs/forge.md`, `plans/0022-forge-module.md` — the seam this extends, and the
  ledger that already documents what is left
- infra ADR-0003 §2 and §6 — why the broker holds the admin PAT, and the
  three-state verdict contract the fail-closed branches implement
- **Lease note:** `tests/test_fleetforge.py` and `docs/forge.md` are also leased
  by plan 0052, and `docs/forge.md` by 0057. Both gate on
  `path:tests/test_forge_call_sites.py`, which this plan creates, so the lease is
  never held twice.
