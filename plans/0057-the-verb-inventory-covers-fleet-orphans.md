---
id: 0057-the-verb-inventory-covers-fleet-orphans
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleetforge.py"
  - "bin/fleet-orphans"
  - "docs/forge.md"
  - "tests/test_fleetforge.py"
  - "tests/test_fleet_orphans.py"
  - "plans/0057-the-verb-inventory-covers-fleet-orphans.md"
depends_on:
  - "path:tests/test_forge_backends.py"
---

# The verb inventory covers the last open-coded tool

## 1. Goal

`bin/fleet-orphans` opens no forge connection of its own, which means
`bin/fleetforge.py` has gained the four verbs no tool could reach through it —
and `fleetforge` is then the *only* forge client in `bin/`, with no exceptions
left to document.

## 2. Deliverables

### The gap, and why it was left

Plan 0020 built `fleet-orphans` before the verb inventory could serve it, and
plan 0022 migrated everything else around it. Both wrote the reason down.
`docs/forge.md:195` and `tests/test_fleetforge.py:636` say the same thing, and
the test comment ends: *"Left as a documented gap for whichever plan next
extends fleetforge.py's verb inventory."* This is that plan.

Six reads, of which four have no verb:

| `bin/fleet-orphans` | path | today |
| --- | --- | --- |
| 221 | `/repos/search?limit=&page=` | **no verb** |
| 254 | `/repos/{repo}` (bare, for `default_branch`) | **no verb** |
| 265 | `/repos/{repo}/branches?limit=&page=` | **no verb** — `get_branch(name)` is singular |
| 279 | `/repos/{repo}/pulls?state=all&sort=oldest` | `list_pulls`, but see the pagination boundary below |
| 309 | `/repos/{repo}/commits?sha=&path=&limit=&page=` | **no verb** |
| 330 | `/repos/{repo}/contents/{path}?ref=` | `get_contents` |

**The pagination boundary is the design question, not the verbs.**
`docs/forge.md:203` records that this tool pages to a **confirmed empty page**
and never stops on a short one, which is *stricter* than `paged()`'s
short-page-ends-the-scan shortcut — so migrating its `list_pulls` read without
addressing that would either loosen the boundary or need the loop rebuilt around
the verb anyway. Resolve it explicitly: either `paged()` gains a strict mode, or
`fleet-orphans` keeps its own loop over the verbs. Say which and why.

**D1 — four verbs on `Forge`**: a repo search, a bare repo read, a paginated
branch list, and a commit list filtered by `sha` and `path`. Same
`(status, body)` contract, same never-raises guarantee, same `_quote`/`_split_repo`
handling as the existing twelve.

**D2 — the four verbs exist on both backends.** Plan 0052 split `Forge` into a
Forgejo backend and a GitHub one; a verb added to one only is a verb the port
silently loses. This is a real cost of adding these after 0052 rather than
before, and it is why §3 forbids the shortcut.

**D3 — the pagination decision, implemented and documented** in `docs/forge.md`
beside `Paged`/`paged()`.

**D4 — `bin/fleet-orphans` loses `_api` and `_get`**, with the same
`Forge`-shaped fake seam plan 0051 introduced for the watcher —
`tests/test_fleet_orphans.py`'s `_wire` monkeypatches `om._api` today, and
`test_every_request_is_a_get` (line 823) asserts on methods the fake `_api`
recorded, a value `Forge` verbs do not carry.

**D5 — the ledger empties.** `docs/forge.md`'s migration table and
`tests/test_fleetforge.py`'s hand-enumerated list keep only the five ntfy and
angelia `urlopen` sites, which are not forge calls and stay open-coded.

## 3. Boundaries

- **Do not add a verb to one backend only.** After plan 0052 there are two, and
  `tests/test_forge_backends.py` runs one parameterised body against both. A verb
  that exists only on Forgejo passes every test in this repository and fails on
  the port, which is the failure this whole sequence exists to prevent.
- **Do not weaken `fleet-orphans`' pagination to fit `paged()`.** Paging to a
  confirmed empty page rather than stopping on a short one is plan 0020 §3's
  boundary, and it is what makes an orphan scan's *absence* result trustworthy —
  a short page that ends the scan turns "no orphans" into "no orphans on the
  pages I happened to read". If the strict mode is more work, keep the local
  loop; do not trade the property for the shared helper.
- **Do not add a `request()` escape hatch.** `docs/forge.md` states there is no
  raw request verb on purpose. The four missing verbs are the reason someone
  would want one, and adding them is what makes it unnecessary — adding both
  would leave the hatch for the next tool.
- **Do not touch `bin/fleet-watch`.** Plan 0051 migrated it and holds that lane;
  its six sites are already on verbs and need nothing here.
- **Do not treat the surviving `urlopen` calls as missed work.** Five remain and
  none is a forge call: `bin/fleet-watch:1252`, `bin/fleet-orphans:594`,
  `bin/fleet-leak-watch:140` and `bin/orchestrator:563` are ntfy notifications,
  `bin/orchestrator:518` is angelia's `/api/v1/send`. They are already enumerated
  in `docs/forge.md` and `tests/test_fleetforge.py:631`.
- **Do not change `/repos/search`'s result shape to match the other verbs.**
  Forgejo returns the repository list under a `data` key while the plain list
  endpoints return a bare array — `bin/fleet-orphans:227` reads `body["data"]`
  and that is the shape to preserve. Normalising it inside the verb hides a real
  difference from the GitHub backend, whose search endpoint wraps its results
  under its own key; check what that key is and document both, rather than
  flattening one into the other.

## 4. Definition of done

- `grep -rn 'urllib.request' bin/` matches only the five non-forge sites named in
  §3, and `tests/test_fleetforge.py`'s hand-enumerated list contains only those.
- Each of the four new verbs is exercised against **both** backends by
  `tests/test_forge_backends.py`'s parameterised body.
- A test proves `fleet-orphans` still pages to a confirmed empty page: a stubbed
  forge returning a short page followed by a non-empty one must not end the scan.
  This is the property the boundary protects and it must fail if the behaviour
  is lost.
- `docs/forge.md`'s migration ledger has no rows left for `bin/fleet-orphans`.
- `python3 bin/fleet-orphans` against the real allowlist reports the same orphans
  as before the change.

## 5. Handoff

Record the pagination decision and its reasoning — strict mode on `paged()`, or a
local loop — because it is the one thing here a later reader will be tempted to
"simplify" back, and the property it protects (an absence result that means
absence) is invisible in the code.

Record what each of the four verbs returns on GitHub where it differs from
Forgejo, particularly the search result key. Plan 0052's handoff will already
have a divergence list; extend it rather than starting a second.

## 6. Resources

- lease: branch; paths as declared above
- `docs/forge.md` migration ledger, `tests/test_fleetforge.py:636` — the two
  places this gap has been recorded since plan 0020
- `plans/0020-fleet-orphans.md` §3 — the pagination boundary and why it is strict
- **Lease note:** `bin/fleetforge.py`, `docs/forge.md` and
  `tests/test_fleetforge.py` are shared with plans 0051 and 0052. The
  `path:tests/test_forge_backends.py` edge puts this after both.
