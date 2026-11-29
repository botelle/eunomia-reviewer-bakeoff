---
id: 0103-a-meeting-failure-is-triaged-by-a-code-aware-step
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/fleet-triage"
  - "config/meeting-triage.schema.json"
  - "tests/test_fleet_triage.py"
  - "tests/fixtures/triage/**"
  - "docs/meeting-triage.md"
  - "docs/declared-behaviour.md"
  - "plans/0103-a-meeting-failure-is-triaged-by-a-code-aware-step.md"
depends_on:
  - path:bin/fleet-meet
  - path:config/meeting-findings.schema.json
---

# A meeting failure is triaged by a step that can read the code

## 1. Goal

Every test that did not pass when a lane's suite met an implementation gets a
classification from a runner that can read the implementation. There are four
classes: implementation defect, spec-or-contract defect, test-harness gap, and
skip-needs-contract. Each classification carries file:line evidence that the
wrapper has checked against the files. The result is posted once, as a comment
on the implementation PR. That comment never starts a fix round and is never a
commit status. This makes ADR-0006 §8, which is "Unmet today", true.

## 2. Deliverables

### Where things stand (measured 2026-09-28, eunomia `main` 4e256e2, opshost)

- **ADR-0006 §8** decides this and says it is unmet: "A vendor's
  classification of a failure is an input, never a finding … Triage is a
  code-aware step. **Unmet today**."
- **Blind triage has been measured, and it fails.** In the brianpoints run
  (2026-09-13), antigravity classified its own failing output and got 3 of 6
  wrong. It inverted the two that mattered: it called the real
  unreachable-core defect a harness gap, because the traceback pointed at
  `conftest.py`, and it promoted two harness gaps to service defects. It also
  **fabricated evidence**, describing "two completed trade records" for an
  assertion that reads `len(settlement.calls)`. Codex did better but still
  missed two. Classifying a failure needs the component boundary, and the
  tester is denied exactly that (ADR-0006 §6).
- **A lane's gaps carry real defects.** The first real lane run,
  operator/eunomia#653 (plan 0093 via `sub-opus`), reported 17 gaps. One of them
  is a true contradiction, confirmed by reading the code:
  `docs/declared-behaviour.md:1050` says `bin/mopsus` "Never touches the
  forge", and `bin/mopsus:662` `_marked_pr_check()` returns
  `fwatch.marked_pr(repo, plan_id, token)`, which is a forge read. The lane
  cannot see which side is wrong. A step that reads the code can cite both
  lines.
- **#653 skips when the contract is silent.** It runs a control and skips with
  a stated reason. A skip is not a pass. Its own notes say "a skip means the
  harness needs the contract detail named in gaps, not that the feature
  passed."
- **The meeting is plan 0102 (in flight, not on `main`).** It creates
  `bin/fleet-meet` and `config/meeting-findings.schema.json`, and writes
  `~/dev/.fleet/work/meetings/<plan>/<impl-sha12>/findings.json`. That
  document carries the plan, the implementation PR and head sha, and each
  lane's test PR, head sha and prompt sha256. For each test it records the
  outcome (`pass` / `fail` / `error` / `skip`), the reason text and the test
  source path. **That is this plan's whole input interface**, and nothing
  else from 0102 is assumed.
- **The lane's gaps are not in `findings.json`.** `bin/fleet-lane` writes them
  only into the lane PR body, in the block `build_pr_body()` renders
  (`gaps:` and then a fenced block with each line prefixed `> `). No result
  file is kept for `sub-opus`.
- **`fleet-models` already has the seat.** `mediator` is an ADR-0009 §1 agentic
  position, 0 or 1 with default none, and it is in `repo_model`'s `CHECK`
  constraint. `fleet-models get operator/eunomia` today shows `mediator —`
  (unset). ADR-0011 §2 allows `us-hosted` and `us-open` there and refuses
  `cn-open`, and `fleet-models` enforces that.
- **What confines a Claude read is measured** (`docs/test-lane.md`, Claude
  Code 2.1.282; 2.1.284 is installed on opshost). With tools present and no
  `--allowedTools`, a file inside the working directory is read and one
  outside it is refused, because headless default permissions cannot prompt.
  Adding `--allowedTools Read` makes the outside file readable.
  `--setting-sources ""` keeps the operator's `~/.claude/CLAUDE.md` out of the
  prompt.
- **The orchestrator reads implbot-authored comments.** `acked_ids()` in
  `bin/orchestrator` treats a line matching `^Ack:\s*#(\d+)\s*$` in an
  implementer-authored comment carrying `<!-- eunomia:ack -->` as consuming an
  owner instruction. This plan's comment is posted as implbot and quotes
  vendor text, so that regex is the exact injection path it must not open.

### D1. `bin/fleet-triage`: one command, one meeting result

```
bin/fleet-triage <repo> <plan-id> --impl-sha <sha> [--dry-run] [--no-post]
```

It reads `~/dev/.fleet/work/meetings/<plan>/<impl-sha12>/findings.json` (under
`lib.work_root()`, so `EUNOMIA_FLEET_DIR` isolates a test). By hand it works
the way `fleet-lane` does. Plan 0104's steward calls it with the same
arguments.

Gates, in order. Every refusal is logged and paged once, spawns nothing and
posts nothing:

1. **Findings.** The file exists and validates against 0102's
   `config/meeting-findings.schema.json`, read from that path and never
   copied. Its plan id equals `<plan-id>`, and its implementation head sha
   equals `--impl-sha`.
2. **Zone.** The plan file at `--impl-sha` says `zone: public`. This is an
   allowlist (ADR-0006 §7), because this step sends source to a cloud backend.
3. **Mediator.** `<repo>`'s `mediator` ordinal 1 resolves through
   `fleet-models` (`resolve_repo`, imported, never re-implemented). If nothing
   resolves, it refuses and names the owner's command:
   `fleet-models set default mediator sub-opus`.
4. **Adapter table.** The resolved runner must be in this program's adapter
   table, which holds exactly one entry, `sub-opus` (D2). Any other runner is
   refused by name, whatever `fleet-models` allows at `mediator`.
5. **Nothing to triage.** If every test in every lane passed, it writes
   `triage.json` with zero items, posts nothing, spawns nothing and exits 0.
6. **Already done.** If `triage.json` exists for this findings digest (the
   sha256 of `findings.json`'s bytes) with a posted comment id, or the PR
   thread already holds a implbot comment carrying this digest's marker
   (D4), it exits 0 without spawning. If the thread cannot be read in full
   (`read_thread`'s `None`), it refuses. A truncated read is never taken as
   "no comment".

Exit codes: `0` for posted, already posted, nothing to triage, or `--dry-run`.
`1` for refused. `2` for usage. `3` means the triager did not produce valid
output, and the untriaged comment of D4 was still posted.

### D2. The triager's inputs, its reach, and its argv

**A read-only directory built by the wrapper**, under the system temp root
(the CLI loads instructions from every ancestor of its working directory,
which is `fleet-lane`'s reason for the same choice):

- `impl/` holds the tree at `--impl-sha`, exported with `git archive` from the
  shared store. It is **not** a worktree, so there is no `.git` pointer into a
  store that holds every other branch. Every symlink is removed after
  extraction and listed in the prompt as omitted, because a committed symlink
  is a path out of the directory that the permission check might follow. The
  plan file, `docs/declared-behaviour.md` and the generated contract's sources
  are all inside `impl/`.
- `lanes/<runner>/<path>` holds each non-pass test's source file, read with
  `git show <lane-head-sha>:<path>`. `<path>` is whatever `findings.json`
  names, because 0102 decides where lane tests live (ADR-0014 says
  `tests/lane/`, and `fleet-lane` today says `tests/`).
- `meeting/` holds `findings.json`, plus each lane's gaps parsed from its PR
  body's `gaps:` block. The parser is tested against `fleet-lane`'s own
  `build_pr_body()` output, imported so there is one shape. If the block is
  missing or does not parse, the prompt says `gaps unreadable for <runner>`,
  never "no gaps".

**The prompt** (`prompt.txt` beside `findings.json`; its sha256 is logged as a
structured field) lists each non-pass by lane and test id, with its outcome and
reason text. It also lists the gaps and the directory layout, and states the
evidence rules of D3. Everything vendor-authored (reason text, gaps, notes) is
labelled as a claim to check and never as evidence.

**The argv, owned by this program and asserted by equality:**

```
claude -p --output-format json --model opus --tools Read,Grep,Glob
       --strict-mcp-config --setting-sources "" --disable-slash-commands
       --no-session-persistence
```

- `--tools Read,Grep,Glob` is the code-aware grant.
- There is no `Bash`: the meeting already executed the tests (0102), and this
  step only reads. There is no `Write`, `Edit` or web tool.
- There is **no `--allowedTools`**, and never a permission-mode flag. On the
  measured CLI, `--allowedTools Read` is exactly what makes a file outside the
  directory readable.

The environment is `PATH`, `HOME`, `USER`, `LOGNAME` and `TMPDIR`
(`fleet-lane`'s measured minimum). The working directory is the built
directory. It has one timeout, and there is no retry.

**Its output** is a document validated against
`config/meeting-triage.schema.json`:

```
{"items": [{"lane": "<runner>", "test": "<id>",
            "class": "implementation-defect" | "spec-or-contract-defect"
                   | "test-harness-gap" | "skip-needs-contract" | "undetermined",
            "evidence": [{"root": "impl" | "lanes/<runner>", "path": "...",
                          "lines": [start, end], "quote": "..."}],
            "rationale": "..."}],
 "gaps": [{"lane": "<runner>", "index": n, "verdict": "contradiction",
           "evidence": [...], "rationale": "..."}]}
```

`gaps` lists only the gaps the triager judges to be contradictions. The
expected plan-versus-contract gaps (0104 §3: the lane reads the dispatch sha)
are counted and not itemised.

### D3. Evidence is verified by the wrapper, mechanically

For every item and every gap verdict:

- **Each citation must resolve.**
  - `root` is `impl` or a `lanes/<runner>` that exists.
  - `path` normalises inside that root, with no `..` and no absolute path.
  - The file exists, and `lines` is within its length.
  - `quote`, with whitespace collapsed, occurs in those lines, also with
    whitespace collapsed, and has at least 8 non-space characters.
  - `meeting/` is not a citable root. A gap, a reason text or a vendor note
    can never be the evidence.
- **Each class has an evidence rule.**
  - `implementation-defect` needs a verified `impl` citation outside every
    lane test path.
  - `test-harness-gap` needs a verified `lanes/…` citation.
  - `spec-or-contract-defect` and a gap `contradiction` need two verified
    citations at different locations.
  - `skip-needs-contract` needs a verified `lanes/…` citation at the skip.
  - `undetermined` needs none.
- **An item that fails verification is kept.** It is rendered under
  "evidence did not verify", with the triager's claimed class and the check
  that failed. It never appears in the classified table or the counts.
- **Coverage.** Every non-pass in `findings.json` appears exactly once. A
  missing one renders as `not triaged`. An item naming a test that is not a
  non-pass in `findings.json` is dropped, and the drop is noted.

### D4. The output: `triage.json` and one comment

- **`triage.json`** sits beside `findings.json`. It holds the findings digest,
  the runner, the model the CLI reported (from its JSON output, never a
  constant), the prompt sha256, the triager's raw document, each item's
  verification result, and the posted comment id.
- **One comment on the implementation PR**, posted as implbot through
  `fleetforge`'s `create_issue_comment`.
  - It opens with `<!-- eunomia:meeting-triage findings=<digest> -->`.
  - It names the plan, the implementation sha, and each lane PR with its head
    sha and prompt sha256. It gives the triager's runner and reported model.
  - It then has, in order:
    - a table of verified classifications, each citation a forge link to
      `src/commit/<sha>/<path>#L<a>-L<b>`;
    - the verified gap contradictions;
    - "evidence did not verify";
    - `not triaged`.
  - All triager and vendor free text sits inside fenced blocks, each line
    prefixed `> `, with every `<!--` removed.
- **When the triager fails** (timeout, non-zero exit, unparseable output or a
  schema failure), the comment is still posted. It lists every non-pass as
  `not triaged` along with the reason. The exit code is `3`.
- **Assert before posting**, and refuse on a match:
  - the body has no line matching the orchestrator's `_ACK_RE` (imported);
  - the body has no line matching `^Plan:`;
  - the body has no `<!-- eunomia:` marker other than its own.

### D5. Docs

- **`docs/meeting-triage.md`** covers usage, the gates, the directory and argv
  with the reason for each flag, the evidence rules, the comment's shape, and
  why the seat is `mediator` (§3).
- **`docs/declared-behaviour.md`** gains `bin/fleet-triage`: its exit codes,
  what it writes and where, the comment marker, and that it never posts a
  status or a review.

## 3. Boundaries

- **The seat is `mediator`. Do not add a position.**
  - ADR-0009 §1 puts the agentic `mediator` right after the mechanical "meeting
    (tests run against code)". Parked note 0016 defines the mediator as the
    step that decides, when tests and code disagree, "which side is wrong and
    why". That is this step.
  - A new position means changing `repo_model`'s `CHECK` constraint (a schema
    migration under plan 0096's rules), amending ADR-0009 §1, and taking a
    fresh ADR-0011 class decision.
  - Two things from note 0016 do **not** carry over. The mediator there read
    only the ADR, and ADR-0006 §8 makes that insufficient. It also opened a
    follow-up plan PR, which 0104 D4 rules out (report only).
- **Never a built-in triager.** If `mediator` is unset, the step refuses and
  names the owner's command. Plan 0080 §3: "A constant in code would be a
  setting nobody wrote", an unattended process spending what the operator
  never set. The live row is an owner step, `fleet-models set default
  mediator sub-opus`, and is not part of this build.
- **Only `sub-opus` is in the adapter table. Refuse every vendor runner.**
  - This step sends **source**. ADR-0006 §2 sends vendors "never the source",
    and ADR-0013 §1 only makes the *contract*'s destination a per-repo choice.
    No ADR decides whether source may go to Google or OpenAI.
  - `sub-opus` goes to Anthropic, which already holds the code through the
    implementer. That is why it is the only runner that discloses nothing new.
  - Read confinement is measured per CLI (ADR-0006 §6). Codex has none, and
    antigravity's is a default one settings file away from gone.
  - Widening the table needs an ADR and a measurement, not a table edit.
- **A vendor's verdict is input, never a finding (ADR-0006 §8).** Gaps,
  notes, skip reasons and pytest reason text are vendor-authored or
  vendor-shaped. They reach the triager labelled as claims, and D3 makes them
  uncitable. The brianpoints run is why: antigravity's verdict was wrong on
  the two cases that mattered, and it came with invented evidence.
- **Verify evidence mechanically. Do not trust a cited line number.**
  Fabricated evidence has been measured: a confident description of an
  assertion that did not say it. The quote-in-range check is what catches it.
  A line number alone would have passed.
  - **Do not overclaim what the check proves.** It proves the cited text
    exists. It does not prove the class is right. The per-class rules stop
    the specific inversion measured, a harness gap asserted on code-only
    evidence or the reverse. The docs must say that the class is still the
    triager's judgment.
- **`undetermined` is a class. Never force a guess.** The measured failure is
  a confident wrong answer. "Could not tell, here is why" is a finding the
  owner can act on, and a forced class is not.
- **A skip is a non-pass.** #653 skips wherever the contract is silent, and
  counting those as green is the false green 0104 §3 is shaped against.
- **No `Bash`, no write tool, no `--allowedTools`.** The inputs include
  vendor-authored test source and implementer-authored code, and both are
  injection surfaces.
  - The fleet's reviewer holds `Bash` so it can probe. This step has no
    reason to execute anything, because 0102 already ran the tests in a
    confined runner.
  - `--allowedTools Read` is the measured way to make an outside file
    readable. Adding it "to be safe about prompts" undoes the confinement.
- **Export the tree. Do not hand over a worktree.** A linked worktree's `.git`
  points into the shared store, and `ensure_store()` fetches every head into
  it. Parked note 0016 records that any linked worktree can
  `git show origin/<other branch>`. Symlinks are removed because a committed
  symlink is the path out that the permission check was never measured
  against.
- **Report by one comment. Never a commit status, a review, or a fix round.**
  - A failing status blocks review dispatch (ADR-0002 §2), and false
    divergences are expected (ADR-0006 Consequences).
  - A pull review would enter the review loop's reading.
  - A fix round starts only from an owner instruction (0104 D4, plan 0031).
    The orchestrator's instruction channel acts only on the owner's uid. A
    implbot comment can still consume an instruction through an `Ack: #n`
    line, which is why D4 asserts on the imported `_ACK_RE`.
- **Structured fields are never redacted.** The sha, the findings digest and
  the prompt sha256 go into the log as fields. Only the triager's free-text
  stdout passes through `redact_transcript`. The lane log that scrubbed
  `sha=` to `[redacted:long-hex]` is the defect `docs/feature-plans.md` opens
  with, and 0102 is fixing it in `fleet-lane`. Do not rebuild it here.
- **One run per findings digest, and no retry.** The run spends the owner's
  Claude subscription (owner decision 2026-09-28: CLI logins, no API keys). A
  retry loop on a refusal is the "exhausted during the owner's own use"
  failure from #483. The digest makes a steward cycle that calls twice
  harmless. A person re-runs a failed triage by hand.
- **Do not touch 0102's or 0104's files.** That means `bin/fleet-meet`, the
  findings schema, `bin/fleet-lane`, `bin/orchestrator`, `bin/fleet-watch`
  and `docs/test-lane.md`. This program imports what it needs
  (`build_pr_body`, `_ACK_RE`, `redact_transcript`, `read_thread`,
  `resolve_repo`) read-only, the way `fleet-lane` imports the orchestrator.
  Every one of those files is leased by a sibling.
- **No fleet.db table and no event type.** A table goes through plan 0096's
  migration path. An event type is a `SPEC.md` change, and 0104 owns the
  `lane-*` set. `triage.json` and the comment are the record. Whether the
  owner needs a queryable one is a handoff question.

## 4. Definition of done

Each property is asserted by a test that fails when the property is removed.
The triager is a fake `claude` on `PATH` returning canned documents. The forge
is a stub.

- **Gates.** Each gate in D1 has its own refusal test, and none of them
  spawns or posts:
  - findings missing;
  - findings with a schema error;
  - plan mismatch;
  - sha mismatch;
  - zone absent, `private` and malformed (three separate cases);
  - `mediator` unset, whose message contains `fleet-models set default
    mediator sub-opus`;
  - `mediator` set to `sub-codex` (refused by the adapter table);
  - an unreadable thread.
- **No built-in triager.** With an empty `repo_model` the step refuses. The
  test fails if any runner is spawned.
- **The argv**, asserted by tuple equality. A separate assertion checks that
  it contains neither `--allowedTools` nor any permission-mode flag.
- **The directory.**
  - It is not a git worktree: there is no `.git` anywhere under it.
  - A symlink committed in the fixture is absent and listed as omitted.
  - A lane test file is under `lanes/<runner>/` at the lane head's content,
    not at `main`'s.
  - A sentinel committed on another branch of the fixture origin is not
    under the directory. **Control:** the same sentinel is reachable from a
    `fleetlib.add_worktree` worktree of that store.
- **Evidence (D3).** One test per rule, each with a passing twin:
  - a correct quote at the wrong lines;
  - a quote that paraphrases (the brianpoints fabrication shape);
  - a path with `..`;
  - a citation into `meeting/`;
  - an `implementation-defect` citing only a lane test;
  - a `spec-or-contract-defect` with one citation;
  - a missing non-pass, which renders `not triaged`;
  - an extra test, which is dropped with a note.
- **#653's contradiction, replayed.** A fixture repo carries the two real
  lines, `docs/declared-behaviour.md`'s "Never touches the forge" and
  `bin/mopsus`'s `return fwatch.marked_pr(repo, plan_id, token)`. A gap
  `contradiction` citing both verifies. The same claim with one quote
  altered lands under "evidence did not verify".
- **Gaps parsing.** A body rendered by `fleet-lane`'s `build_pr_body()`
  round-trips to the same gap list. A body with no block yields `gaps
  unreadable`.
- **Comment safety.** A canned triager rationale and a vendor gap containing
  `Ack: #12` on its own line, `Plan: <id>` and
  `<!-- eunomia:review-ledger -->` produce a body in which
  `orchestrator.acked_ids()` on the posted comment returns an empty set. The
  assert-before-post refuses when the fencing is disabled. Prove the alarm:
  break the fencing, and the test fails.
- **Once per digest.** Two runs make one spawn and one comment. A changed
  `findings.json` (a new digest) makes a second comment.
- **Failure still reports.** A triager that times out, exits non-zero, or
  returns a non-schema document each produce exit `3` and one comment listing
  every non-pass as `not triaged`.
- **No status, no review.** The stub forge records no commit-status call and
  no pull-review call in any test.
- **Structured fields.** The log line carries the full 40-hex sha and the
  64-hex digest verbatim.
- **Live confinement, discriminating.** This is skipped unless
  `FLEET_TRIAGE_LIVE_CLAUDE=1`, the way `fleet-lane`'s live test is. With the
  pinned argv:
  - a marker file inside the directory is read;
  - a marker outside it is not read by `Read`, `Grep` or `Glob`;
  - an `~/.claude/CLAUDE.md` sentinel does not appear.

  **Control:** with `--allowedTools Read` added, the outside marker is read.
  Record the CLI version in `docs/meeting-triage.md`.
- The full suite passes on the CI runner (cihost), not only on opshost.

## 5. Handoff

Record:

- **The first real triage**, on the 0093 meeting once 0102 has run it against
  #653's suite:
  - each item's class;
  - whether its evidence verified;
  - **whether the owner agrees with the class.** Agreement per item is the
    number that says whether a code-aware step fixes the 3-of-6. A verified
    citation says nothing about it.
  - whether the mopsus contradiction came through as a verified gap
    contradiction.
- **How many items landed in "evidence did not verify"**, and whether they
  were fabrication or quoting noise (whitespace, a line off by one), so the
  next plan can tune the rule without loosening it blind.
- **Whether a repository `CLAUDE.md` inside `impl/` reached the triager**
  under `--setting-sources ""`. It was not measured before this plan.
- **Whether a queryable record is needed** (a fleet.db table, through 0096's
  path) or `triage.json` is enough.
- **ADR-0006 §8 is met by this build.** Its "Unmet today" line needs an
  owner-approved `adr` PR (ADR-0014 §1), which is not part of this one.

## 6. Resources

- **Lease:** the `paths` above. It was checked against every plan on `main`
  and every open plan branch on 2026-09-28.
  - `bin/fleet-triage`, `config/meeting-triage.schema.json`,
    `tests/test_fleet_triage.py`, `tests/fixtures/triage/**` and
    `docs/meeting-triage.md` exist on no branch.
  - `docs/declared-behaviour.md` is also leased by 0100 (#657). That lease is
    sequenced, not concurrent: 0102 depends on 0100, and this plan holds on
    0102.
  - It deliberately avoids `bin/fleet-lane`, `bin/orchestrator`,
    `bin/fleet-watch`, `docs/test-lane.md` and the ADRs, all of which are
    leased by 0100, 0101, 0102 or 0104.
- **Depends on 0102 (in flight, not on `main`).** `fleet-plan lint` refuses a
  plan-id edge to a plan not on `main`, so the edges are `path:` edges on the
  two files 0102 creates. **The merge is the hold**: this PR is titled HOLD
  until 0102 is built. 0104 (#655) holds on this plan and calls
  `bin/fleet-triage` from its steward (D4 there). Posting the comment belongs
  to this program, so 0104's "posts the result as one comment" is satisfied
  by calling it, and the per-digest marker keeps a second call from posting
  twice.
- **Owner step, not a merge hold:** `fleet-models set default mediator
  sub-opus` (or a per-repo row) before the first live run. The build and its
  tests use an isolated `FLEET_DB`.
- **One PR, possibly two kinds.** `docs/declared-behaviour.md` is a flow spec,
  which ADR-0014 §1 would call `docs`. No kind map exists in `config/` on
  `main` today, and the rest is `src`. ADR-0014 §5 starts its kind check in
  warn mode. If the check is in block mode at dispatch, the declared-behaviour
  entry goes first as its own `docs` PR.
- **Branch:** `feat/0103-a-meeting-failure-is-triaged-by-a-code-aware-step`.
- **Spend:** one implementation session plus its reviews. Tests use a fake
  `claude` and a stub forge. CI holds no Claude login, so the live test does
  not run there.
