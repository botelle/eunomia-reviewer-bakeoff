---
id: 0070-a-test-lane-runs-once-from-a-bundle
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none — no SPEC section moves, no event type, no lease shape; the lane records to its run log and pages.jsonl, and a `lane-*` event type is deferred to the plan that integrates the lane with the orchestrator, because an event type is a SPEC change and this program is not yet what the fleet runs"
paths:
  - "bin/fleet-lane"
  - "bin/fleetforge.py"
  - "tests/test_fleetforge.py"
  - ".forgejo/workflows/ci.yml"
  - ".forgejo/workflows/plans.yml"
  - "tests/test_ci_workflow.py"
  - "tests/test_forge_call_sites.py"
  - "docs/forge.md"
  - "config/lane-result.schema.json"
  - "docs/test-lane.md"
  - "docs/adr/0006-blackbox-test-lanes.md"
  - "tests/test_fleet_lane.py"
  - "plans/0070-a-test-lane-runs-once-from-a-bundle.md"
depends_on:
  - 0066-a-test-lane-has-a-vendor-to-be
---

# A test lane runs once, from a bundle, and its output lands as a pull request

## 1. Goal

One command on opshost hands a vendor model the generated bundle for a plan at a
pinned commit, granting it nothing, and turns what comes back into a
`Tests-for: <plan>` pull request opened by a credentialed wrapper — so the
two runners plan 0066 registers have a call site, and every property their
reviews could only assert on literals is exercised by a spawn.

## 2. Deliverables

**Why this step and not the whole lane.** Plan 0066 went through four review
rounds, and each round's findings were things a tester *spawn* would do wrong:
nothing refuses a vendor runner for the implementer position, nobody has
measured which settings file antigravity reads, operator skills might reach a
lane, placeholders in the pinned argv have no filler. None can be tested by a
registry entry. The smallest unit that can test them is a wrapper that spawns
one lane once, standalone, with no orchestrator integration: `bin/orchestrator`
is leased by two `ready` plans (0066, 0069) and this plan does not touch it. The orchestrator calling the wrapper after an implementation PR is
verified, the second lane, the meeting step and the mediator (parked note
0016's remaining shape) are each their own plan, and each has this program to
build on.

- **D1. `bin/fleet-lane <repo> <plan-id> --sha <commit> --runner <name>
  [--schema <file>] [--dry-run]`** — the credentialed wrapper, as its own
  program. It:
  1. **gates**: refuses unless the plan file at `<sha>` says `zone: public`
     (ADR-0006 §7, allowlist polarity — absent or malformed refuses); refuses
     unless **eunomia's** `config/repos.conf` **on `main`**, read through
     `fleetforge.get_contents` at `ref=main`, carries `extlane` for `<repo>`
     (§1 — the consent record lives in this repository's `main`, not in the
     target repo and not at a pinned commit, so a `no-extlane` merged an hour
     ago is honoured and a repo with no `repos.conf` of its own still has an
     answer); refuses any runner without an entry in the lane's own **adapter
     table** (below) — a Claude runner is a legal `tester` per ADR-0009 §3,
     but a runner this program cannot feed and read is a hard stop, the
     `unwired` idea one level up;
  2. **builds the bundle** from a private, detached worktree at `<sha>`
     (`fleetlib.add_worktree`, the reader shape of ADR-0005 rule 2), by
     running `bin/fleet-bundle` there, and refuses to send a bundle whose
     `gaps` carry `docs/declared-behaviour.md` (plan 0019's mandatory gap:
     the lane could only test the contract);
  3. **composes the prompt**: a fixed preamble (`bin/lane-preamble.md` is
     *not* added — the preamble is a string constant in the program, so the
     bundle and the instructions ship together and a docs edit cannot change
     what a vendor is told), then the plan text, the text of every ADR the
     plan's §6 Resources names as a `docs/adr/NNNN-*.md` path (matched by
     that pattern at `<sha>`; a name without a path is not an ADR reference),
     and the bundle JSON; writes that **prompt text** to
     `~/dev/.fleet/work/lanes/<plan>/<runner>/prompt.txt` and records its
     sha256 — the byte-identical-input proof a second lane will need. The
     hash is of the prompt text, before any adapter wraps it (antigravity's
     NDJSON line, codex's raw stdin differ by construction); the adapter's
     wire bytes are written beside it as `stdin.bin` and are not what is
     compared;
  4. **spawns** the vendor CLI with the runner's argv tuple exactly as the
     registry pins it, with `<schema>` and (codex) `-o <out>` filled in; cwd a
     fresh empty directory under `~/dev/.fleet/work/lanes/…/cwd` that is
     inside no repository; env built explicitly — `PATH`, `HOME`, and the
     variables the runner's `extra_env` names (its `needs` is the credential
     kind, not an env list) — never `os.environ`; the prompt on stdin in the
     adapter's shape; a timeout that is a constant in this program (the
     tester row `config/impl-bounds.conf` will one day carry does not exist,
     and adding it is a plan of its own), named in the doc;
  5. **reads the result** through the adapter's reader, validates it against
     the schema — `config/lane-result.schema.json`, the default when
     `--schema` is not given and the file the vendor flags point at — and
     refuses on anything but a document of the shape
     `{"files":[{"path","content"}],"gaps":[…],"notes":…}` — files (ADR-0006
     §2: content the wrapper commits), gaps (§4: an output, not a failure),
     and notes; the three-field shape is this plan's, and that schema file
     is where it is declared;
  6. **confines, then lands it**: every returned `path` must be relative,
     normalise to a location under `tests/` — the one directory this plan
     admits; a repo with another test layout is a later amendment, not a
     field nobody has defined — contain no
     `..` segment, no leading `/`, no symlink component, and never resolve
     under `.forgejo/`, `.github/`, `.claude/`, `.git/` or `.githooks/`
     (the directories a forge or a hook executes from); content is written
     with mode `0644`, never
     executable. One offending path refuses the whole result and leaves no
     branch. **Confinement is not enough on its own**: `ci.yml` runs pytest
     on every push, so a test file landed under `tests/` would execute on
     the self-hosted cihost runner the moment the wrapper pushed it — vendor
     code on the CI host, before any person had read it. So both workflows
     gain `branches-ignore: ["agent/tests/**"]` under `on.push` — a
     namespace of its own, `agent/tests/<plan>/<runner>`, so no ordinary
     `agent/…` work branch can match it — pinned by
     a test in `tests/test_ci_workflow.py` that reads both files and asserts
     the pattern is present and identical in each (the existing
     "no path falls between the two workflows" test is the shape). Vendor
     tests run for the first time only after a human has read and merged
     them, on `main` — ADR-0006 §5's order, and the reason the wrapper
     marks the PR **draft**.
     Every returned path must also be **new on the landing base**: the
     landing branch is cut from `main`'s tip at landing time, so the check is
     against that tip (fetched then), not against `<sha>` — a test merged
     after `<sha>` must be just as unwritable. A path that exists there
     (`tests/conftest.py`, an existing suite file) refuses the whole result,
     because a vendor may add tests and may not rewrite the ones that gate
     the repo. Then it writes the files into a fresh worktree on
     `agent/tests/<plan>/<runner>` off `main`, commits as implbot, pushes,
     and opens the PR through a new `fleetforge.create_pull` verb (the one
     door to the forge, plan 0051; `docs/forge.md`'s verb inventory and the
     "only write verb" docstrings are updated with it; the token comes the
     way every fleet writer gets it, plan 0055, never from a shell helper
     with its own fetch) with the title prefixed `WIP: ` — Forgejo's
     create-pull API has no draft field; the prefix is what makes a PR a
     draft there. **No review is dispatched on it, by anyone automatic.**
     The fleet's reviewer holds `Bash` on purpose (ADR-0005 alternatives) and
     runs probes in a worktree at the PR head, so dispatching it would
     execute the vendor's files on opshost before a person had read them — the
     property the CI ignore exists for, lost one host over. The reader is a
     human (ADR-0006 §5), and until the second human exists it is the
     owner; the wrapper pages **once on success**, naming the PR and saying a
     human read is what happens next, and the doc says `fleet-stalled` will
     not page it as `unreviewed` (that state needs CI green at head, and no
     CI runs here). The body carries `Tests-for: <plan>` (never `Plan:` — the watcher's marker,
     whose presence would tell it the plan was dispatched), the runner and CLI
     version, the `<sha>`, the prompt's sha256, the usage the CLI reported,
     and the gaps **inside a fenced block with every line prefixed `> `**, so
     no vendor-authored line can stand at the start of a line in the body —
     asserted: the finished body matches `marked_pr()`'s regex nowhere;
  7. **cleans up**: the reader worktree at `<sha>` and the landing worktree
     are removed when the run ends, success or refusal (ADR-0005 rule 2:
     reader trees are detached, never written to, and deleting them loses
     nothing; the landing tree's commit is on the forge before removal), and
     the sweep of leftovers from a killed run is keyed on the run log's last
     line, never on a guess about the repo;
  8. **records**: a run log at `~/dev/.fleet/work/logs/lane--<plan>--<runner>.log`
     in the orchestrator's `key=value` phase style (`gate`, `bundle`,
     `spawn`, `result`, `pr`, `refused`), and one page through the shared
     recorder plan 0058 gave every unit — on refusal or failure with the
     reason, on success with the PR — because either way a person is the
     next actor.
- **D2. The adapter table**, one entry per vendor runner, naming the
  **functions plan 0066 pins in the orchestrator module** for that runner —
  the stdin wrapper (antigravity: the NDJSON `user` line; codex: raw text)
  and the result reader (antigravity: the `result` event's `response`;
  codex: the `-o` file) — imported through the same lazy load as `RUNNERS`,
  never re-declared here, so one measured shape has one definition. The
  **spawn precondition** is not duplicated here either: the lane reads `settings_must_not_grant` from the
  runner's registry entry (0066's field) and enforces it — one declaration,
  in the registry, and a test asserting the lane refuses when the registry
  entry names a file that grants. The table lives in this program; the
  registry stays 0066's.
- **D3. `--dry-run`** does everything up to the spawn, prints the prompt's
  size, sha256 and the bundle's `gaps`, and sends nothing. The first run
  against any repo is a dry run, and the doc says the human egress read of
  `prompt.txt` happens there (ADR-0006 §2, plan 0019 §3).
- **D4. `docs/adr/0006-blackbox-test-lanes.md` §6 is amended in place**: "the
  wrapper pins the settings source and forbids the flag" becomes "the wrapper
  pins the settings source where the CLI has a flag for it (codex:
  `--ignore-user-config`), and where it has none (antigravity) it refuses to
  spawn while the operator's settings grant anything, and re-measures the
  default deny on the installed version — a check, not a pin, and named as
  such". One sentence, plus a dated amendment line in the header.
- **D5. `docs/test-lane.md`**: what the command does, the adapter table, the
  gates and what each refusal says, where the artefacts land, the manual
  measurements and their results, and what is *not* built (second lane,
  meeting step, mediator, orchestrator integration).
- **D6. `tests/test_fleet_lane.py`**, with a **fake vendor**: a fixture
  executable that reads stdin, checks the shape the adapter should have sent,
  and emits a canned result in the vendor's output shape. The suite never
  spawns a real vendor.

## 3. Boundaries

- **Do not edit `bin/orchestrator`, `bin/fleet-models`, `bin/fleet-bundle`
  or `bin/fleet-watch`.** The first two are leased by 0066 and 0069, both
  `ready`; the last two are not leased today but are not this plan's subject,
  and the lane needs nothing changed in them. The lane *imports* the
  orchestrator module the way `bin/fleet-watch` does —
  `_orchestrator_module()` at `bin/fleet-watch:1759-1770`, a lazy
  `spec_from_loader` of the file, read-only — for `RUNNERS`, `harness_argv`
  and `redact_transcript`, and calls `fleet-bundle` as a subprocess. No
  `lane-*` event type here: an event type is a SPEC change, and this
  program is not yet what the fleet runs; the plan that has the orchestrator
  call it adds the events with the integration.
- **The lane holds nothing, and the wrapper holds everything — keep the
  seam where it is.** The vendor process gets an empty cwd outside every
  repository, an explicit environment, and content on stdin; it gets no
  `--add-dir`, no token, no path into `~/dev`. The wrapper alone clones,
  commits, pushes and opens the PR, with the implbot PAT fetched by the
  sanctioned helper and never placed in the vendor's environment. ADR-0003
  §4 and ADR-0006 §6; the reason is that "cannot see it" was a prompt line
  until the lane was given nothing.
- **A runner the adapter table does not know is refused, whatever position
  it holds.** ADR-0009 §3 lets any registry runner fill `tester`; this program
  can only feed the runners it has measured. Refusing is `local-qwen`'s
  `unwired` rule applied at the call site, and it is what keeps a Claude
  runner from being handed a bundle through a shape nobody measured.
- **Argv comes from the registry, verbatim, with only the two placeholders
  filled.** 0066 pins each vendor's argv as a tuple asserted by equality so
  that no flag outside it exists; this program must not append flags of its
  own. If a measurement here shows a flag is needed (D7 below asks about
  operator skills), the answer is an amendment to 0066's tuple, not a
  wrapper-side addition that the registry test cannot see.
- **No loop, no retry, one lane per invocation.** These runners spend the
  owner's personal subscriptions (#483): a looping tester bills a person and
  the first symptom is a refusal from the vendor during whatever he is doing
  next. A failed run is recorded and paged; a person runs it again.
- **`--dry-run` is not a test mode; it is the disclosure control.** The
  prompt is a new egress surface every time a repo's bundle changes; the
  human read of `prompt.txt` before the first real run is the half of the
  promise no test can make (plan 0019 §3).
- **Never `Plan: <id>` in anything this program writes.** `marked_pr()` treats
  a implbot PR carrying it, in any state, as "this plan is dispatched or
  done"; a test PR with the marker would suppress or fake the real dispatch.
  `Tests-for:` is the marker, and it is unknown to the watcher on purpose.
- **Do not build the meeting step, the mediator, or a second lane here.** One
  runner, one PR. Two lanes on one bundle and the disagreement between them
  is the next plan; it needs this one's prompt hash to prove the inputs were
  identical.

## 4. Definition of done

- With the fake vendor as the runner (a test-only adapter entry), a dry run
  writes `prompt.txt`, prints its sha256 and the gaps, and spawns nothing; a
  real run spawns the fake, whose stdin equals the adapter's documented shape
  byte for byte, and lands its canned files on `agent/tests/<plan>/<runner>`
  with a body carrying `Tests-for:` and not `Plan:` — asserted against a
  stubbed forge and a scratch store, no network.
- Each gate refuses with the reason named: `zone: private`, `zone` absent,
  a repo without `extlane` on eunomia `main` (the forge stubbed to return a
  `repos.conf` with and without the token, and a 404), a bundle carrying the
  declared-behaviour gap, a runner outside the adapter table, a runner whose
  registry entry is `unwired`, and (antigravity adapter, fixture
  `settings.json`) a `permissions.allow` entry and a `hooks` block.
- Both worktrees are gone after a successful run and after each refusal
  (asserted on the scratch store), and a landing tree left by a simulated
  kill is removed by the next invocation's sweep.
- Path confinement refuses, with no branch left behind, each of: `../x`,
  `/etc/x`, `tests/../.forgejo/workflows/x.yml`, `.forgejo/workflows/x.yml`,
  `.claude/settings.json`, a path through a symlink placed in the fixture
  worktree, and a file the vendor marked executable; `tests/test_x.py`
  lands with mode `0644`.
- The finished PR body, built from a fixture result whose `gaps` contain the
  line `Plan: <id>`, does not match `marked_pr()`'s regex — asserted by
  running that regex from `bin/fleet-watch` over the body.
- `fleetforge.create_pull` exists on every backend the module carries, is
  covered in `tests/test_fleetforge.py` the way `create_issue_comment` is,
  and the extended `tests/test_forge_call_sites.py` finds no forge call
  outside the module in either program.
- The vendor process's environment is asserted from inside the fake: it sees
  `PATH`, `HOME` and the variables the runner's `extra_env` names, and
  nothing else — no `FLEET_*`, no token variable, no `EUNOMIA_*`.
- Both workflows carry `branches-ignore: ["agent/tests/**"]` under
  `on.push`, asserted identical by the new test; a push to a branch named
  that way triggers neither (asserted on the parsed trigger, the way
  `test_only_one_trigger_fires_per_commit` reads it).
- The PR is created with a `WIP: ` title prefix, on a branch under
  `agent/tests/`, and **no** review dispatch happens — asserted against the
  stubbed forge and a `review_command()` stub that fails the test if called.
- A returned path that already exists at `<sha>` (`tests/conftest.py` in the
  fixture) refuses the whole result.
- `tests/test_forge_call_sites.py` reads `bin/fleet-lane` as well as
  `bin/fleet-watch`, and still finds no forge call outside the module.
- The vendor's cwd is asserted empty and outside every git repository
  (`git rev-parse` from it fails).
- A result that is not the expected document shape, or fails the schema,
  refuses and leaves no branch behind.
- The run log carries the phase lines in order; a refusal writes one page
  record naming the reason and a success writes one naming the PR
  (`tests/test_page_record.py`'s fixture style).
- ADR-0006 §6 carries the amended sentence and the header carries the
  amendment line; `tests/test_adr_status.py` passes.
- **D7, manual, on opshost, recorded in `docs/test-lane.md` with the CLI
  versions**: (1) a dry run against eunomia at `main`, and the egress read of
  `prompt.txt`; (2) one real **antigravity** run of that prompt, its result
  read by the adapter, its PR opened — and for **codex, the hard stop**:
  `sub-codex` is `unwired` in plan 0066 because ADR-0006 §6's isolation for
  it does not exist, so the lane must refuse to spawn it and this check
  records that refusal, never a run; the codex adapter is exercised only by
  the fake vendor until the isolation plan lands; (3) with
  `permissions.allow: ["read_file"]` placed in the operator's
  `~/.gemini/settings.json`, first the precondition refuses, then with the
  precondition bypassed for the measurement a headless read of a marker
  file **succeeds** — which proves that file is the one antigravity reads —
  and with the entry removed the same read is denied — the "bypass" is a
  by-hand `antigravity` invocation from a terminal, outside the wrapper,
  which has no bypass flag and must not gain one; (4) a probe skill
  installed in the operator's antigravity skills directory, and the lane
  asked whether it is available: the answer decides whether 0066's tuple
  needs a flag, and is recorded either way.
- `python3 -m pytest tests/test_fleet_lane.py tests/test_fleetforge.py
  tests/test_forge_call_sites.py -q` passes under `pytest-randomly`.

## 5. Handoff

Record D7's four results with versions. Record the prompt's size for eunomia
and what the human egress read found — the first time a bundle with the
declared-behaviour document is read as a vendor would read it. Record what
each vendor returned for the same prompt: the shapes of the two results, and
whether either produced a runnable test file at all. That is the input to the
second-lane plan, and to whether service credentials (#483) are needed
before lanes run unattended.

## 6. Resources

- lease: branch `feat/0070-…`; paths above — disjoint from 0066 and 0069
  (`bin/orchestrator`), 0066 (`bin/fleet-models`, `docs/per-repo-models.md`,
  `tests/test_orchestrator_session.py`), 0062 on #463; 0065, 0019 and 0068
  are `done` on `main` as of this revision
- ADR-0006 §1–§7, ADR-0009 §3, ADR-0005 rule 2, ADR-0003 §4
- plan 0066 (the runners, the measured stdin/result shapes), plan 0019 (the
  bundle's declared-behaviour section and gap), plan 0058 (the page recorder)
- `docs/plans-need-parsing/0016-independent-test-lane.md` — the shelved plan
  whose first third this is
- `bin/fleet-watch:1759-1770` (`_orchestrator_module`) — the lazy load of the orchestrator module
- `bin/fleetforge.py` and `docs/forge.md` — the one door and its verb inventory; `create_issue_comment` is the shape `create_pull` copies
- issue #483 — personal logins, no per-run cap; issue #516's follow-ups —
  the five findings this plan takes as boundaries
