---
id: 0185-mediator-runs-the-selected-harness
status: abandoned
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-triage", "bin/fleet-models", "tests/test_vendor_mediation.py", "docs/declared-behaviour.md", "plans/0185-mediator-runs-the-selected-harness.md"]
depends_on: ["path:tests/test_muse_tester.py"]
---

# The existing Mediator seat can run supported non-Claude subscriptions.

*(Abandoned by the owner, 2026-11-10; it can be resurrected.)* Three rounds
(#1422, its retraction a8e2c38, and #1468) found the core deliverable cannot be
built inside this plan's paths: a non-Claude mediator needs a sandbox that
confines a tool-bearing CLI (codex, muse, antigravity) to reading one chosen
directory, and no such profile exists. That is the same blocker behind talos
0040's repo-access probe, eunomia 0207's codex `arg0` denial and muse's tester
login. Each `ready` round held `docs/declared-behaviour.md`'s lease and stalled
the plans queued on it. Re-file this once that sandbox exists.

## 1. Goal
The existing Mediator seat can run supported non-Claude subscriptions.

## 2. Deliverables
Replace the Opus-only adapter with measured harness adapters behind the existing mediator seat. Preserve structured findings validation and existing source-access policy. Surface eligible runners to the existing Lynceus Mediator row.

No HTTP route or screen changes in this plan.

## 3. Boundaries
Do not reuse coding permissions because mediation reads evidence and emits findings, and does not implement changes. Do not silently substitute Claude because the owner selects the seat.

## 4. Definition of done
Exercise each supported adapter with valid, invalid and quota-stop outputs. Prove a non-Claude mediation with Claude closed and record the selected model and result.

Prove the new regression check rejects the original defect before accepting the repaired result. Run the relevant suites and record observed results separately from fixture evidence.

## 5. Handoff

**What this plan attempted, and retracted on review (round 3).** An earlier
round of this plan widened `bin/fleet-triage`'s `ADAPTERS` table with a
`sub-codex` entry confined by `-s read-only`, run with no sandbox-exec
wrapper (one nests inside codex's own seatbelt and leaves it no shell — the
same fact plan 0101 found for the test lane). That shipped on the belief that
"stops writes, not reads" was an acceptable property for a mediator that is
*meant* to read real source. It is not: `-s read-only` stopping reads only
from *writing* means nothing stops the model's shell from reading anywhere
else the operator's account can — `~/.ssh`, `~/.codex/auth.json`, any other
checkout under `~/dev` including private-zone repos — and sending it to
OpenAI as part of its own reasoning. This is not a new fact: ADR-0006 §6
measured exactly this in 2026-09-07 ("Reachable from such a session: `~/dev`,
the CLI's own subscription token, and `~/bin/fetch-forgejo-token.sh`") and
says in so many words that codex "needs isolation the CLI cannot supply (a
container, a VM, or an account whose home holds only the bundle)". The round
that added `sub-codex` here measured only that writes were denied and that
reads *inside* the exported `impl/` tree worked — never that reads *outside*
it were denied — so the "an exported copy and no other tool" claim this plan
put in `docs/declared-behaviour.md` was false the moment it was written, and
review caught it.

The one confinement this repository has for codex (`sandbox-exec -f
config/codex-tester.sb`, plan 0101) does not fix this: it works by denying
codex's own per-command seatbelt the ability to start at all. Quoted verbatim
(Fact 3, `docs/measurements/adr-0006-blackbox-test-lanes.md`): "confirmed:
`sandbox-exec -f config/codex-tester.sb -D LANE=… -D CODEX_HOME=… /usr/bin/env
CODEX_HOME=<stand-in> /opt/homebrew/bin/codex sandbox -- /bin/echo hi` →
`sandbox-exec: sandbox_apply: Operation not permitted`; the same command with
no outer profile prints `hi`" — nested seatbelt start-up is refused by the OS,
not by the profile's specific rules.

This is not in tension with ADR-0006's own changelog line, "The runner was
wired on 2026-10-13, on that plan's live measurement"
(`docs/adr/0006-blackbox-test-lanes.md`), once what got wired is read
precisely rather than cited from memory. `docs/test-lane.md` (lines 144,
178-183) says what plan 0101 actually shipped: "`sub-codex` is confined by a
profile, and is wired (plan 0101, 2026-10-13)" — a tester whose own
per-command sandbox "cannot start inside the profile … so every shell command
the model requests fails before it runs. The model has no working shell;
that is the `claude` tester's `--tools ""` posture reached by a different
route." Plan 0101 wired a shell-less tester *on purpose*, because the
independent test lane's whole point (§6) is a runner that cannot read source.
That is the same fact as Fact 3, not a contradicting one: the confinement
that correctly serves a tester that must not read anything is exactly why it
cannot serve a mediator that must read real source. So this is exactly why
the `sub-codex` mediator round ran unwrapped instead — a wrapped codex here
would not read real source either. There is no CLI flag and no existing
sandbox profile in this repository that gives codex a working shell confined
to *reading* a chosen directory and nothing else. `--dangerously-bypass-
approvals-and-sandbox` would not need codex's own nested seatbelt, but this
repository's own rule is "No `--dangerously-*` flag, ever" (`bin/orchestrator`,
`_CODEX_TEMPLATE`'s comment), and even if it were tried, confirming it
actually avoids the nested-seatbelt failure needs a live measurement against
a real codex login that this plan cannot safely take: `~/dev/.fleet`'s own
memory already tracks that sandboxed codex currently fails to start at all on
this host for an unrelated reason (an `arg0`/`tmp` regression, open as its own
item), and the one documented way to corrupt the operator's stored login is
exactly a confined codex run against it with the network open
(`config/codex-tester.sb`'s own comment: `refresh_token_reused`, hit once
already building that file).

Real confinement for a mediator that reads real source needs isolation
outside codex entirely — a dedicated low-privilege account whose home holds
nothing but the bundle, or a container — which is new infrastructure in
`config/` and `bin/fleet-lane` or `bin/orchestrator`, outside this program's
own `paths:` and not attempted here. So this round reverted the operative
code in `bin/fleet-triage` to its pre-0185 behaviour (`ADAPTERS` is
`{"sub-opus"}` again, `TRIAGE_CODEX_ARGV`/`TRIAGE_CODEX_ENV`/`_mediator_scratch`
and the generic per-runner dispatch they justified are gone with it, since
nothing in the table needs them), deleted `tests/test_vendor_mediation.py`
(every test in it exercised the retracted adapter), and restored
`tests/test_fleet_triage.py`'s "not in the adapter table" test to its
original `sub-codex` example. `docs/declared-behaviour.md` and
`tests/test_fleet_triage.py` are now byte-identical to their pre-0185
revision (checked directly: `git diff 4851484 HEAD -- docs/declared-behaviour.md tests/test_fleet_triage.py` is empty). `bin/fleet-triage` is **not**
byte-identical to pre-0185 — it keeps a dated comment above `ADAPTERS`
recording why `sub-codex` was tried and retracted, which is new content, not
a revert, even though the table and every executable line around it match
pre-0185 exactly. `test_fleet_triage.py`'s suite (139 tests, one restored)
passes in full against the reverted tree — the same count and the same
content this plan's prior Handoff draft cited for the *pre*-0185 revision,
now true of `HEAD` again.

**The regression this plan was asked to fix is still open.** eunomia #1271's
entry — "`fleet-triage` mediator supports only sub-opus and invokes Claude; a
non-Claude implementation can still stall at mediation" — is not resolved:
`sub-opus` is still the only working adapter. The deliverable this plan asked
for needs a vendor whose CLI can be confined to reading a chosen directory
and nothing else, which, measured against what already exists in this
repository, none of codex, antigravity or muse currently are (see the
paragraph below for the latter two). Which isolation mechanism
(a dedicated account, a container, or something else) makes that possible is
an owner decision this plan does not make and is not positioned to guess at;
it is tracked as an open item on eunomia #1271, not filed through this
repository's `plan-question` mechanism (a fenced block an implementer session
ends its turn with), since no implementer session building toward this plan's
own deliverables is currently blocked on the answer.

**Not done: "surface eligible runners to the existing Lynceus Mediator row."**
No discoverable mechanism in this repository tells a UI which runners are
valid for a given `repo_model` position. `fleet-models`' only per-position
eligibility gate is `validate_runner`, whose docstring says: "Called with the
position at BOTH write and read: the write refuses, and the read refuses a
row that got in some other way" (`bin/fleet-models:484-486`) — i.e.
restricting it for `mediator` would not just *offer* fewer choices, it would
make today's `fleet-models set <repo> mediator <runner>` for anything outside
`fleet-triage`'s `ADAPTERS` refuse outright. Concretely: `tests/test_fleet_arena.py`
(outside this plan's `paths:`, so not a file this plan may edit) calls
`fm.set_runner(con, "default", "mediator", "sub-sonnet", actor="cli:t")`
(`:501`) to seed the arena's own recording, and asserts
`assignment["mediator"] == (1, "sub-sonnet", "default", 0)` (`:515`) —
`sub-sonnet` is a runner `fleet-triage` has never been able to run as
mediator at all, and `set_runner` reaches `validate_runner` on every call
(`bin/fleet-models:681`), so restricting `validate_runner` this way breaks
that test today, not hypothetically; read directly, not run. `fleet-models`
itself documents that lynceus reads `fleet.db` directly, not through this
CLI's output — `_enable_wal`'s docstring: "WAL is what lets the lynceus API
read `fleet.db` while `fleet-collect` writes it" (`bin/fleet-models:533-534`)
— and `known_runners()` ("return sorted(_load_orchestrator().RUNNERS)",
`bin/fleet-models:270-271`) is the one function shaped like a "what are the
choices" read, but a repository-wide search (`grep -rn known_runners`) finds
no caller of it outside its own definition and this plan's own prose.
Changing shared validation behaviour on an unverified guess about a
different repository's contract is exactly the kind of guess the Mediator
preamble says not to make, so `bin/fleet-models` carries no change from this
plan. This is also an open owner decision — not filed as a formal
`plan-question` for the same reason as above — tracked on eunomia #1271:
decide the actual contract (a new read-only `fleet-models` surface Lynceus's
backend is wired to call, a `repo_model`-adjacent view it already queries, or
something in `operator/lynceus` this repository cannot see) and route it to a
follow-up plan once eunomia #1271's broader-vendor-neutrality checklist is
re-read against it.

**Not done: `sub-codex`, `sub-antigravity`, `sub-muse`.** All three are left
out of `ADAPTERS`. The table's own comment in `bin/fleet-triage` explains why
only for `sub-codex`: no CLI flag or existing sandbox profile confines its
shell to reading a chosen directory without also killing the shell outright
(above). The antigravity and muse rationale lives only here, in this plan,
not in that comment: antigravity's default read-deny in headless mode
(ADR-0006 §6) and whether muse's tools can read without a shell are both
still unmeasured for this read-granting, write-denying shape. `tests/test_fleet_triage.py`'s own
adapter-table test uses `sub-codex` as its "not in the table" example, as it
did before this plan.

Work is tracked in eunomia #1271.

## 6. Resources
Claim the listed paths. Read ADR-0006, the existing runner and seat contracts, and the phase-scoped dispatch changes in eunomia #1269.
