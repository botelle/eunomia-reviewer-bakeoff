# A plan waits for what it needs

*Companion to `docs/feature-plans.md` (the format `depends_on` lives in) and
`docs/plan-triage.md` (why a plan's `status` is evidence, not proof — the
reason the `path:` form below is preferred). Implements plan 0039.*

## The forms

```yaml
depends_on: [0012-session-pid-binding, path:bin/fleet-bind, external:cihost-caddy]
```

| form | satisfied when |
|---|---|
| `0012-session-pid-binding` | that plan's `status` is `done` **on `main`** |
| `path:bin/fleet-bind` | that path exists **on `main`** |
| `path:<owner/repo>:<path>` | that path exists **on that repository's `main`**; the repository must be in `config/repos.conf` |
| `pin:<owner/repo>:<path>` | that path is **committed at the HEAD of that repository's pin** (`~/.local/share/pins/<repo>`); the repository must be in `config/repos.conf` |
| `owner:<script>.sh` | `~/.local/share/pins/hosttools/bin/<script>.sh --check` exits 0 |
| `external:<text>` | **never automatically** — a human attests, by deleting the entry |

`fleet-watch` checks every entry before dispatching a `ready` plan. The first
unmet entry, in the order written, is the one reported — not the whole set —
because SPEC asks for "blocked, and on what": one legible cause, not a dump of
every cause at once. An entry is checked at read time only; nothing infers a
dependency from overlapping `paths`, shared files, or plan ids mentioned in
prose. If it isn't in `depends_on`, it does not gate dispatch.

## Prefer `path:`

A plan's `status` is a claim about work; a path is the work. `docs/plan-triage.md`
documents plans that are `draft` on `main` with a merged, reviewed pull request
and deliverables their own handoff records as unimplemented, and plans marked
`done` that were built by hand outside the pipeline entirely. Depending on a
plan id trusts the claim; depending on a path checks the thing itself.

Use the plan-id form only when what you actually need is that a *specific plan's
own PR* has landed — for instance, a lease/branch-shape decision recorded only in
that plan's handoff, with no single file to point at. When there is a concrete
deliverable, name it: `path:bin/fleet-bind`, not `0012-session-pid-binding`.

## `path:` on another repository, and `owner:` scripts (plan 0159)

`path:operator/eunomia:bin/fleet-style` is met when that file exists on
`operator/eunomia`'s `main`. Without the `<owner/repo>:` prefix, `path:` means
this repository, as before. A repository not in `config/repos.conf` is a lint
error and, at runtime, unmet with a reason naming it.

`owner:<name>` is an owner step that a script can check. The script is
`bin/<name>` in `operator/hosttools` (name matching `^[a-z0-9][a-z0-9-]*\.sh$`),
reviewed and merged there first, and installed to `~/bin` by its `sync.sh`.
Each cycle, for an unmet edge only, `fleet-watch` runs the pin's copy with
`--check` and nothing else: no other argument, nothing from the plan, an
environment of `PATH`, `HOME` and `LANG`, and a 30-second timeout.

- Exit 0: met (remembered per plan until it dispatches).
- Exit 1: unmet; the page says `owner step: run ~/bin/<name> --apply`.
- Any other exit, a timeout, a missing pin or script, a name that is not a
  regular file inside the pin's `bin/`: unmet, with a reason. Never met.

`--check` is read-only. `--apply` does the step and is run by the owner; the
fleet never runs it. The pin is created by `fleet-pin-advance --create-missing`.

## What `external:` means

`external:` remains for a prerequisite no script can check. Some prerequisites are not plans and never will be: a service change in another
repo, an infra step applied by hand on a host, a decision recorded nowhere a
lint can read. `external:<text>` names one. It **blocks dispatch exactly like
the other two forms** — this is not merely a note for a human to notice, it is
enforced — and it can never be satisfied by anything automatic, because nothing
in this repo can observe whether it is true.

**The attestation is deleting the entry.** A human who has judged the
prerequisite met removes the `external:...` line in a reviewed pull request —
no flag file, no override command. The commit that removes it is the record of
who judged it satisfied and when; `git log -p` on the plan file is the audit
trail.

**Not for a step a script can check.** Write that as `owner:` and let the
fleet read it.

## `pin:` — wait for the code the fleet runs (plan 0167)

`pin:<owner/repo>:<path>` is met when `git -C <pin> cat-file -e HEAD:<path>`
succeeds. It reads the pin's committed HEAD, never its working tree, and never
fetches or advances anything: moving a pin is `fleet-pin-advance`'s job.

Use `pin:` when the dependent **runs** the other repository's code (a runtime
call through `~/.local/share/pins/…`). Use `path:<owner/repo>:<path>` when it
only needs the code to exist (tests against `main`, a file copied at build time).

| reason | meaning |
|---|---|
| `refused` | malformed entry, a `..` segment, or a leading `/` in the path |
| `no pin` | the repository has no pin in `pins()` |
| `pin unreadable` | the pin directory is missing or not a git checkout, or git failed or took over 10 s |
| `not on pin` | the path is not at the pin's HEAD |

Nothing unreadable is ever treated as met. `fleet-plan lint` errors on a
malformed entry or a repository not in `config/repos.conf`, and warns when the
repository has no pin today.

## Overlapping plans wait (plan 0171)

Nothing goes in `depends_on` for this. Before dispatching a plan, `fleet-watch`
holds it while another plan in the same repository is **in flight** and the two
**overlap**, so the second branches from a `main` that already holds the first.

- **In flight:** a dispatch of that plan is not terminal, or a pull request
  carrying `Plan: <id>` is open (a re-land counts). It stops being in flight
  when its last such pull request is merged or closed and no dispatch is running.
- **Overlap:** some entry of one plan's `paths:` and some entry of the other's,
  leaving out each plan's own `plans/<id>.md`, can name the same file: equal,
  matching as a glob either way, or one a directory prefix of the other.
- **Reported** as `plan-blocked` with `form` `overlap` and `dependency`
  `overlap:<id>`; the detail names the first shared path and the pull request.
  One page per plan, as for any block. The hold clears by itself.
- Two `ready` plans that overlap: the lower id dispatches, the other is held.
- Only `paths:` is read; a plan already running is never stopped.

## Reading what is blocked

`fleet-watch --dry-run` prints every plan it would skip this cycle and why,
without assigning a lease, spawning anything, or paging. For the durable
record, a blocked `ready` plan produces a `plan-blocked` event **on
transition** — the first cycle it becomes blocked, or when the reported reason
changes (SPEC.md "Event record"):

```
fleet-events --type plan-blocked
```

`detail` carries `plan`, `dependency` (the exact `depends_on` entry), `form`
(`plan` / `path` / `external`), and `reason`:

| reason | means |
|---|---|
| `unmet` | not yet true — the dependency plan isn't `done`, or the path doesn't exist yet |
| `abandoned` | the dependency plan is `status: abandoned` — this edge will never resolve; edit it |
| `external` | a human attestation is outstanding — see above |
| `dangling` | the plan id in `depends_on` matches no plan in this repo — a `fleet-plan lint` error, not just a dispatch block |

There is no `plan-unblocked` event: a plan that clears its block dispatches
normally, which already produces `plan-dispatched` — that is the exit signal.

A blocked plan also pages once, through the same one-shot discipline as every
other stalled-dispatch condition in this module — not once per cycle, and not
once per reason: one page per plan, cleared when the plan actually dispatches.

## `fleet-plan lint`

- A `depends_on` entry naming a plan id that exists nowhere in the repo is a
  lint **error** (a dangling id), regardless of the dependent's own status.
- A cycle in the plan-id dependency graph is a lint **error**, naming every id
  in the cycle.
- A `depends_on` entry naming a plan that is `status: abandoned` is a lint
  **error** when the dependent can still dispatch (`ready` or `draft` — it
  never will resolve, and a session reading the plan would be told to wait for
  something that isn't coming) and a **warning** when the dependent is itself
  `done` or `abandoned` (the edge is history the plan carried before its
  dependency was abandoned, not a live hazard — failing lint on it would break
  every already-shipped plan that happens to depend on later-abandoned work).
- `path:` and `external:` entries carry no plan status, so neither the cycle
  check nor the abandoned check applies to them; the dangling-id check applies
  only to plan-id entries.

`fleet-plan lint` reads `depends_on` in both the inline (`[a, b]`) and block
(`depends_on:` / `- a` / `- b`) shapes that front matter is written in — a
reader that understood only one silently treated the other as an empty list,
which is a dependency dropped, not merely unenforced.
