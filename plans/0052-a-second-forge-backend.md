---
id: 0052-a-second-forge-backend
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleetforge.py"
  - "docs/forge.md"
  - "tests/test_fleetforge.py"
  - "tests/test_forge_backends.py"
  - "plans/0052-a-second-forge-backend.md"
depends_on:
  - "path:tests/test_forge_call_sites.py"
---

# The forge flavour is a backend, not a stored string

## 1. Goal

`Forge(base_url, token, kind="github")` returns an object that answers the same
eleven verbs against GitHub that `kind="forgejo"` answers against Forgejo, so a
deployment on someone else's forge needs configuration rather than a patch.

## 2. Deliverables

### The gap, measured on `main` @ `6d6aab6`

The seam is **declared and empty**. `Forge.__init__` takes `kind="forgejo"` and
stores it in `__slots__`; `grep -n _kind bin/fleetforge.py` returns four lines,
and the only read is inside `__repr__`. Nothing branches on it.

`/api/v1` is built into `_request` at line 164, below the point where a flavour
could change it. After plan 0051 that is the **only** hardcoded API path left in
`bin/` — `bin/fleet-watch:417` and `bin/fleet-orphans:165` are gone, and
`bin/fleet-reviews:85`'s normalisation of a trailing `/api/v1` on the legacy
`FORGEJO_API` variable is a fallback that no longer has a second URL shape to
reconcile.

**D1 — the path prefix moves into the backend.** `_request` asks the backend for
the URL rather than building `f"{base}/api/v1{path}"`. Forgejo's prefix stays
`/api/v1`; GitHub's is the bare host with no version segment.

**D2 — a `github` backend implementing the eleven verbs**, each mapping to the
shape GitHub actually serves. The verbs whose shapes diverge past the prefix,
which is the whole content of this plan:

| verb | the divergence to resolve |
| --- | --- |
| `get_branch_protections` | Forgejo lists rules on the repo; GitHub reads protection per branch |
| `post_status` | GitHub has both the statuses API and check runs; pick one and say why |
| `get_contents` / `list_contents` | both base64-encode, but differ on what a directory returns |
| `list_reviews`, `list_issue_comments` | pagination is `Link` headers, not `page`/`limit` echoes |
| `edit_pull_body` | `PATCH /pulls/{n}` on both, different accepted field set |

**D3 — an unknown `kind` is refused at construction**, naming the value and the
kinds that exist. Not defaulted to Forgejo: a typo that silently picks a backend
produces 404s at every call site and looks like an outage.

**D4 — `tests/test_forge_backends.py`**, a new file rather than an addition to
`tests/test_fleetforge.py`, exercises both backends against recorded response
shapes and asserts the `(status, body)` contract is identical across them — same
return shape, same never-raises guarantee, same `(0, None)` for a transport
failure. Separate because it is the *cross-backend* contract, and because plans
0054 and 0056 gate on this path existing: an edge pointed at a file that already
exists on `main` is satisfied the moment it is written and gates nothing.

## 3. Boundaries

- **Do not change any verb's signature or return contract to accommodate
  GitHub.** Every caller in `bin/` was folded onto these exact eleven shapes by
  plan 0051 on the strength of them being stable. A backend that needs a
  different signature is a backend that has leaked into its callers, which is
  the coupling this seam exists to prevent. If a shape genuinely cannot be
  served, return `(status, None)` and say so in `docs/forge.md` rather than
  widening the interface.
- **Do not let a `kind` branch reach outside `bin/fleetforge.py`.** The point of
  the backend is that `bin/fleet-watch` never learns which forge it is talking
  to. A single `if kind == "github"` in a caller re-creates the eleven-file
  sweep in a new place, and it will be added one call at a time.
- **Do not narrow `_request`'s except clauses while moving the URL
  construction.** The breadth is deliberate and documented in place: it reaches
  `urlopen()` because `http.client.putheader()` raises `ValueError` with the
  **token embedded in `str(e)`**, and that text must never be kept. Review 2146
  records that the previous comment pointed at the wrong line and invited exactly
  this narrowing.
- **Do not add a GitHub-specific authentication scheme without checking the
  header.** `_request` sends `Authorization: token <t>`, which GitHub still
  accepts; if you change it to `Bearer`, the Forgejo backend must keep the old
  one, because this fleet's token is a Forgejo PAT.
- **Do not test against the live GitHub API.** The suite runs on the cihost
  runner with no outbound credential for it, and a test that reaches the network
  fails for a reason unrelated to the code under test. Recorded shapes, checked
  in, with the capture date beside them.

## 4. Definition of done

- `Forge(base, tok, kind="github")` and `kind="forgejo"` both answer all eleven
  verbs, and a test asserts the two return contracts are the same shape for
  success, for a 404, and for a transport failure.
- `grep -n 'api/v1' bin/fleetforge.py` shows the string only inside the Forgejo
  backend.
- An unrecognised `kind` raises at construction with the bad value in the
  message, proven by a test.
- `docs/forge.md`'s verb table gains a column per backend, and the divergences in
  D2 are resolved in writing — including which one `post_status` chose.
- The full suite passes with no edit to `tests/test_forge_call_sites.py`.
- `tests/test_forge_backends.py` exists and runs the same parameterised body
  against both backends, so the two cannot drift apart silently.

## 5. Handoff

Record, per verb, what GitHub actually returns where it differs from Forgejo, and
which of those differences a caller could observe. The `get_branch_protections`
answer is the one the next plan depends on: `bin/fleet-watch`'s
`main_is_protected` decides ignition from that response's shape, and if GitHub's
per-branch read cannot express "no rule matches main" the same way, say so
plainly rather than approximating it.

Record whether pagination stayed inside the backend. `Paged`/`paged()` at line
356 assumes page-number paging; if the GitHub backend had to satisfy it by
parsing `Link` headers, that is a fact the next reader needs.

## 6. Resources

- lease: branch; paths as declared above
- `docs/forge.md` — the verb inventory this extends
- **Lease note:** this plan and 0051 both touch `docs/forge.md`. They are
  serialised by the `path:tests/test_forge_call_sites.py` edge, so the lease is
  never held twice; that edge is load-bearing, not decoration.
