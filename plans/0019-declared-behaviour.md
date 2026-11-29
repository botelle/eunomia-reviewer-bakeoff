---
id: 0019-declared-behaviour
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "SPEC.md is unchanged in content and becomes AUTHORITATIVE over a second document: `docs/declared-behaviour.md` restates the event, lease and change-request records for an audience SPEC.md was not written for, and a test pins the restatements equal. Where they disagree SPEC.md wins and the other is edited — never the reverse."
paths: ["docs/declared-behaviour.md", "bin/fleet-bundle", "tests/test_fleet_bundle.py", "tests/test_declared_behaviour.py", "plans/0019-declared-behaviour.md"]
depends_on: [0018-fleet-bundle]
---

# The half that cannot be generated

## 1. Goal
eunomia declares what its commands *do* — exit codes, what they write, where, and
in what shape — in one file written to be sent, and `bin/fleet-bundle` carries it.
A lane holding the bundle can then assert, not merely invoke.

## 2. Deliverables

**Re-read against `main` @ `245fd0b` on 2026-09-22**, promoted from
`docs/plans-need-parsing/`. What changed since it was written: plan 0018 is
`done`, so `bin/fleet-bundle` exists and is uncontended; the `EVENT_TYPES`
disagreement this note used as its live example has been fixed and is pinned
by `tests/test_event_type_sync.py` (three tests, both CLI copies and SPEC); ADR-0006
is Accepted and its §2 requires this document; eunomia's CI has no `gitleaks`
step, so the leak gate below is in-lane rather than borrowed. Nothing of the
deliverable exists: no file matches `declared` outside this plan.

ADR-0006 §2's finding, kept here because it is the whole reason the file
exists: every artifact the builder emits is input-side. A lane receives
`fleet-emit`'s exact invocation and every legal `<type>`, and cannot learn that
the command appends one JSON object per line to `events.jsonl` with the fields
`ts actor type repo pr sha lease detail` — that record is a dict literal inside a
function body, as are all of its `sys.exit` calls. Reading function bodies to
decide what to send is the one thing the scheme forbids, so the output side is
written by hand or not at all.

**Measured, the entry set — a snapshot, not the contract.** On 2026-09-22
`fleet-bundle` run against eunomia reported **21** CLIs in `clis` — `fleet-bundle fleet-candidate fleet-ci fleet-claim
fleet-cr fleet-db-snapshot fleet-emit fleet-events fleet-leak-watch
fleet-models fleet-orphans fleet-pin-advance fleet-plan fleet-release
fleet-repo fleet-reviews fleet-snapshot fleet-stalled fleet-status fleet-watch
mopsus` — and **18** entries in `gaps`: 17 programs with no argparse surface
(`fleet-bind fleet-collect fleet-heartbeat fleet-install-hooks fleet-pkill
fleet-prepush fleet-secret-guard fleet-sim fleet-svc`, the three library modules
`fleetlib.py fleetforge.py fleetjob.py`, `orchestrator`, the diagram scripts
and `tools/ctr-bench.py`) plus `openapi` (no document on disk). The number
moves with every merge that adds a script (#499 added one between this
plan's two review rounds), which is why no count appears in the definition
of done: the contract is *equality with the builder's live output*, whatever
it reports on the day.

- **D1. `docs/declared-behaviour.md`** — a new file, not SPEC.md, at a fixed
  path. It carries one entry per name above, and each entry is one of:
  - **declared**: every exit code the program produces and what each means;
    what it writes and where (path, stream, forge object); the shape of what
    it writes. Required for every program in `clis`, for `mopsus`, for
    `orchestrator`, and for the non-argparse commands a lane could invoke
    (`fleet-collect fleet-install-hooks fleet-pkill fleet-sim fleet-svc`).
  - **undeclared — <class>**, with the class one of `library module`
    (`fleetlib.py`, `fleetforge.py`, `fleetjob.py`), `diagram tool`, `hook`
    (invoked by git or by Claude Code, never by a lane — `fleet-prepush`,
    `fleet-bind`, `fleet-heartbeat`, `fleet-secret-guard`; how each is
    installed is not the lane's business and is not stated), `bench`
    (`tools/ctr-bench.py`), or `absent artifact` (the `openapi` gap: eunomia is
    not a service and has no OpenAPI document, stated so the gap reads as a
    decision). A name may not simply be absent: ADR-0006 §1's rule about the enrolment flag applied one level
    down — a silent absence cannot be told from an oversight, and this list
    is where a lane looks.
  The three record shapes — event, lease, change-request — are restated once
  each in a `## Records` section as a fenced table of `field | type | meaning`
  rows, from SPEC.md §Event record, §Lease record and §Change-request record,
  with the closed `EVENT_TYPES` set copied verbatim and **no example values**
  (SPEC's examples carry host names; D5 would refuse them, and a lane needs
  the shape, not a sample).
- **D2. The pin, both directions.** `tests/test_declared_behaviour.py` asserts
  the document's name set equals the union of `fleet-bundle`'s `clis` and
  `gaps` targets, failing when the code has a program the document lacks and
  when the document names a program the code lacks; and asserts the `Records`
  section equals SPEC.md's three records and `bin/fleet-emit`'s `EVENT_TYPES`.
  The reader is defined, because SPEC's record blocks are JSON with `//`
  trailing comments (JSONC), not plain JSON: it takes each fenced `json` block
  under the three record headings, strips `//` comments to end of line,
  `json.loads` the result, and collects the top-level keys (and, for the lease
  record, the keys of `resource`) as the field set; from the document it takes
  the first column of each table. It compares the two sets per record, plus
  `EVENT_TYPES` as a set against the backticked names under "Event types" in
  SPEC and against `bin/fleet-emit`. Types and meanings are prose and are not compared;
  a field present on one side and absent on the other fails. A one-directional
  pin passes forever once the document is a superset.
- **D3. The builder carries it.** `fleet-bundle` gains a `declared_behaviour`
  section holding the file's text from its fixed path — an allowlist of
  exactly one file — and when the file is absent emits a `gaps` entry
  `{"target": "docs/declared-behaviour.md", "reason": "no declared-behaviour document"}`,
  which under ADR-0006 §4 is the mandatory spec gap. eunomia is already
  enrolled (`config/repos.conf` carries `extlane`); nothing today reads that
  flag to dispatch, and nothing refuses to send a bundle carrying this gap.
  The refusal belongs to the wrapper plan 0066 leads to, and this plan
  supplies the gap it will refuse on — it does not build the refusal.
- **D4. The prose test narrows deliberately and re-tightens.**
  `tests/test_fleet_bundle.py` today asserts that no prose from any source file
  appears in the bundle — a corpus test: strings harvested from docstrings,
  comments and `help=` fields must not occur in the emitted document. This
  plan puts a hand-written file in the bundle on purpose, so the test changes
  without becoming a licence, and the change is stated precisely because
  "every prose string in the bundle" is not a defined set (gap reasons and
  harness `run:` lines are already free text). Two assertions: (a) the
  `declared_behaviour` section's text is **byte-identical** to the file at the
  fixed path, and (b) the existing source-derived corpus check runs unchanged
  over the bundle **with that one section removed**, so the file cannot serve
  as cover for a docstring that appears anywhere else. One file may cross;
  nothing may cross under it.
- **D5. The egress gate, in-lane.** `tests/test_declared_behaviour.py` also
  runs **every rule kind** in `config/secret-patterns.conf` — `path`, `cmd`
  and `content` (the content rules are the ones a pasted live token trips) —
  over the document's text, line by line, and asserts zero matches; the test
  reads the conf at test time so the rule set is the guard's, never a copy.
  It further asserts no host name appears, with the host set read from
  `config/services.conf` (the `<host>:` prefix of each `service:` line) plus
  the three hosts that run no fleet service and so are absent from it
  (`nashost`, `tunnelhost`, `gpuhost` — named in the test with that reason), no
  `example.org`, no `192.168.` or `10.0.` address, no `~/bin/` or `~/agent/`
  path, and no absolute home path (`/Users/` or `/home/`). Vocabulary — a
  caller's name, a personal reference — is not mechanically checkable and is
  the human egress read's job (§3), which this test does not claim to do.

## 3. Boundaries

- **This file is a new disclosure surface, and ADR-0006 §2's safety argument
  does not cover it.** Every other artifact is generated, so the guarantee is
  "nothing is present unless code deliberately put it there". A hand-written
  document has no such guarantee — it is the one place in the bundle where the
  `bin/fleet-watch` docstring could be reproduced by hand. So it names no
  credential path, no token helper, no host, no internal URL, no personal or
  caller vocabulary, and does not describe the security model. It is written
  knowing its reader is a third-party vendor. D5 is the mechanical half of
  that promise (paths, hosts, addresses, token shapes); vocabulary is the
  human egress read's half, before the first bundle is sent, and it is cheap
  because the path is fixed and the file is one.
- **Do not send SPEC.md instead.** It is operator-shaped — Principles,
  Enforcement points, postmortem references, reasoning addressed to someone
  inside the fleet. Sending it is the `--help` mistake at document scale.
- **Do not generate this document from the source.** A session that finds
  itself writing an extractor over dict literals and `sys.exit` calls has
  reopened ADR-0006 §2's central finding. The output side is hand-written
  *because* reading bodies to decide what to send is the hole. Reading the
  code to *learn* what to write is the job; emitting it by program is not.
- **When the pin fails, do not regenerate the document.** The failing test
  asks "which side is wrong", and that question is the §4 spec gap, answered
  by a person. Regenerating always makes the document agree with the
  implementation and destroys the only signal it carries. The `EVENT_TYPES`
  case is the precedent: the two CLI copies disagreed by three values until
  the builder printed them side by side, and the fix was a decision about
  which events must be readable, not a copy.
- **Authority is SPEC.md, one direction only.** On disagreement SPEC.md is
  right and `docs/declared-behaviour.md` is edited, never the reverse —
  otherwise the egress-shaped restatement quietly becomes the specification,
  and it is the copy nobody inside the fleet reads.
- **Do not wire dispatch, and do not build the gap refusal.** ADR-0006 §1's
  flag is read by `fleet-repo`, not by the watcher (plan 0013's second half);
  the vendor runners are plan 0066's, and the wrapper that refuses a bundle
  carrying a gap is theirs to build. This plan makes the bundle complete; it
  sends nothing and refuses nothing.
- **Do not add `gitleaks` to CI here.** `.forgejo/workflows/ci.yml` is outside
  the lane, and the fleet's leak scanning lives in `publish-guard`
  (`LEAK_RULES_TOML`), which eunomia has not adopted. D5 is the gate this plan
  owns; wiring publish-guard into eunomia is its own plan.
- **Do not declare behaviour the code does not have, and do not fix the code
  to match a declaration.** Where writing an entry reveals an exit code or an
  output shape nobody decided, record it as `undecided:` in the entry and in
  §5 — that count is the plan's finding. Changing `bin/` to resolve it is out
  of lane except for `bin/fleet-bundle` (D3).

## 4. Definition of done
- `docs/declared-behaviour.md` carries every name `fleet-bundle` reports in
  `clis` and `gaps` on the day the test runs, each declared or
  undeclared-with-class, asserted against the builder's live output and never
  against a number written in this plan.
- The pin fails in both directions, asserted by removing a name from each
  side in turn on a synthetic tree.
- The `Records` section equals SPEC.md's three records and `fleet-emit`'s
  `EVENT_TYPES`, asserted by parsing both sides.
- `fleet-bundle` emits the `declared_behaviour` section from the fixed path,
  and emits the gap when the file is absent — the absent case asserted on a
  synthetic tree, since silence is the failure that must not happen.
- Every prose string in the bundle is byte-identical to a line of that one
  file; the source-derived prose and function-body corpora remain disjoint from
  the bundle.
- D5's egress assertions pass, and are shown to fail on three fixture lines:
  one carrying a host name read from `services.conf`, one matching a `path`
  rule, and one matching a `content` rule (a token-shaped string the conf's
  content rules catch) — the last is the case gitleaks would have covered.
- `python3 -m pytest tests/test_fleet_bundle.py tests/test_declared_behaviour.py -q`
  passes under `pytest-randomly`.

## 5. Handoff
Record how much of the document was transcription and how much was
**discovery**: how many exit codes and output shapes were undecided until
someone had to write them down. That number measures how much of eunomia's
observable behaviour existed only as implementation, and answers whether
ADR-0006's §2 is a documentation chore or the thing that was missing. Record
the first time the pin failed and which side was wrong: if the document is
always the wrong side the pin is a lint; if the code is ever the wrong side it
is a test.

## 6. Resources
- lease: the `paths` above; disjoint from every plan on `main` and on an open
  PR on 2026-09-22 (0063, 0065, 0066, 0068, 0069 on main; 0062 on #463).
- `bin/fleet-bundle` (plan 0018, done); `tests/test_event_type_sync.py` (the precedent, now pinned)
- SPEC.md §Event record (line 141), §Lease record (77), §Change-request record (231)
- `config/secret-patterns.conf` (path, cmd, content rules); `config/services.conf` (the host set)
- Supersedes eunomia#504 and #506, both approved; their findings are folded in (a frozen branch cannot take them)
- ADR-0006 §2 and §4; `config/secret-patterns.conf`
