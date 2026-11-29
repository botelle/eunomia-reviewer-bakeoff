---
id: 0102-lane-tests-meet-the-implementation
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: no event type, no lease shape, no SPEC section. The meeting writes one findings document under the work root and prints its path. `lane-*` events and the steward call that runs this program are plan 0104's SPEC change"
paths:
  - "bin/fleet-meet"
  - "config/meeting-findings.schema.json"
  - "config/meeting-runner.sb"
  - "bin/fleet-lane"
  - "config/lane-result.schema.json"
  - "tests/test_fleet_meet.py"
  - "tests/test_fleet_lane.py"
  - "tests/test_forge_call_sites.py"
  - "docs/test-lane.md"
  - "docs/declared-behaviour.md"
  - "plans/0102-lane-tests-meet-the-implementation.md"
depends_on: []
---

# Lane tests meet the implementation

## 1. Goal

One command, `bin/fleet-meet`, runs a test lane's pull-request files against an
implementation pull request's head in a confined runner. It runs only after a
human has approved the lane PR at the exact commit that will run. It writes one
findings document that names both heads and each lane's prompt hash, and gives
every test an outcome: pass, fail, error or skip. A skip is never counted as a
pass. Two lanes are declared comparable only when their verified prompt hashes
are equal. `bin/fleet-lane`'s run log stops scrubbing its own `sha` and prompt
hash, and lane tests land under `tests/lane/`, where ADR-0014 puts them.

## 2. Deliverables

**Where this sits.** This is the third of five test-lane plans:

- 0100 (#657) gives each lane run a cap and a `lane_run` row.
- 0101 (#654) confines the codex tester.
- This plan runs the lane's tests against the implementation.
- 0103 triages the failures, and reads only this plan's document plus code.
- 0104 (#655) has the steward call this program once per pair of heads.

**The interface fixed with 0103 and 0104.** This plan creates the program
`bin/fleet-meet` and the schema `config/meeting-findings.schema.json`. Each
meeting writes one document to
`~/dev/.fleet/work/meetings/<plan>/<impl-sha12>/findings.json`. 0103 reads
only that document plus code. 0104's steward calls the program. Neither sibling
may depend on anything else this plan writes.

**Measured on opshost, 2026-09-28/29:**

- **The first real lane run** was plan 0093 via `sub-opus`, eunomia#653,
  branch `agent/tests/0093-a-cycle-reads-the-forge-once/sub-opus`, head
  `0fd43f6b`. It holds one file, `tests/test_blackbox_0093_forge_reads.py`
  (697 lines). The file drives `bin/fleet-watch --dry-run` as a subprocess
  against an in-process stub forge on `127.0.0.1:0`. It builds its own
  environment: scratch `HOME`, `TMPDIR`, `FLEET_DB`, `FLEET_WORK_ROOT`,
  `FLEET_FORGEJO_URL` pointing at the stub, and `FLEET_BROKER_SOCKET` pointing
  at a missing socket. It calls `pytest.skip(<reason>)` in at least eight
  places where the contract is silent. **A run that reports "N passed" and
  drops the skips would read as green for a suite that tested none of those
  cases.**
- **It landed outside `tests/lane/`.** ADR-0014 §1–§2 (Accepted 2026-09-25)
  says the test lane writes only under `tests/lane/`, so its output can be told
  apart from unit tests by path. `bin/fleet-lane` still has
  `CONFINE_ROOT = "tests"` (line 128), and its preamble tells the vendor
  "Every path must be a relative path under tests/". `tests/` has no
  `__init__.py` and `tests/conftest.py` sets no import mode, so pytest's
  default `prepend` mode refuses two test modules with the same basename in
  different directories.
- **The run log scrubs the fields that make it useful.**
  `~/dev/.fleet/work/logs/lane--0093-a-cycle-reads-the-forge-once--sub-opus.log`
  has `gate-start … sha=[redacted:long-hex]` and
  `prompt bytes=166447 sha256=[redacted:long-hex]` on both the dry run and the
  real run. `RunLog.note` (line ~428) joins the phase line first and then runs
  the whole line through `redact_transcript`. That is the failure
  `docs/feature-plans.md` opens with: free-text redaction applied to
  structured fields this program defined. The PR body was not scrubbed. #653
  carries `prompt sha256: b83e870c…19fe` and `sha: 4e256e2b…d804`.
- **The PR body's `usage:` is a Python `repr`**, not JSON
  (`build_pr_body`, line ~643): `{'input_tokens': 2, …, 'speed': 'standard'}`.
  No JSON reader can parse it.
- **The success page was undelivered on a hand run.** The success page printed
  `NOTIFY(undelivered) … no channel configured`. `orchestrator.notify` reads
  `FLEET_ANGELIA_URL`/`FLEET_NTFY_URL` from the environment, and those live
  only in each installed unit's plist (`org.eunomia.fleet-watch.plist` carries
  `FLEET_NTFY_URL`). `record_page` still wrote the attempt.
- **Confinement for running the tests, measured with `sandbox-exec` on macOS
  27.0 (26A5406e), `/usr/bin/python3` 3.9.6, pytest 8.4.2.** The profile
  was `(allow default)`, then deny `network-outbound` except
  `(remote ip "localhost:*")`, deny `file-read*` and `file-write*` under
  `/Users/operator` except the scratch directory and the pytest site directory.
  The environment was `env -i` with `PATH`, a scratch `HOME` and `TMPDIR`,
  `PYTHONPATH` and `PYTHONDONTWRITEBYTECODE`. Probe tests gave:

  | probe | confined | control, no profile |
  |---|---|---|
  | HTTP stub on `127.0.0.1:0`, fetched by IP and by `localhost` | pass | pass |
  | TCP connect to `forge.example:3000` | fail (`gaierror`, DNS denied; with DNS allowed, `PermissionError` at connect) | pass |
  | read a marker file in `~` | `PermissionError` | pass |
  | `os.listdir("~/.ssh")` | `PermissionError` | pass |
  | connect to `~/run/forgejo-broker.sock` | `PermissionError` | pass |
  | connect to `$SSH_AUTH_SOCK` | `PermissionError` | pass |

  **That first profile left writes outside `~` open, and the review of #659
  caught it.** `(allow default)` with a write-deny only under `~` let
  confined code write to `/opt/homebrew/bin`. That directory is
  `drwxrwxr-x operator:admin` and holds the `claude` and `codex` symlinks
  the fleet runs unconfined. It also let confined code write to
  `/Users/Shared` (`1777`). A second measurement, same host and versions,
  used `(deny file-write*)`, then allowed writes only to the scratch
  directory, `/dev/null`, `/dev/tty` and `/dev/dtracehelper`. It added
  `(deny job-creation)`, `(deny appleevent-send)`, `(deny lsopen)` and
  `(deny network-outbound (remote ip "localhost:8200"))`:

  | probe | confined | control, no profile |
  |---|---|---|
  | write a file into a probe directory made under `/opt/homebrew` | `PermissionError` | pass |
  | write a file into a probe directory made under `/Users/Shared` | `PermissionError` | pass |
  | write under pytest's `tmp_path` (scratch `TMPDIR`) | pass | pass |
  | `launchctl submit -l <probe> -- /usr/bin/true` | exit 1 | exit 0 (job removed after) |
  | TCP to `127.0.0.1:8200` | refused | refused, because nothing listens on 8200 on opshost |

  pytest ran to completion under the write-deny, so its needs fit the
  allowlist. **The 8200 row does not discriminate on opshost**, so D3's DoD
  binds its own listener on 8200. The `appleevent-send` and `lsopen`
  denials were not probed. A control would send a real Apple Event or open
  a real app on the owner's desktop, so D3's DoD does it against a
  throwaway target.

  **The network rules were wrong in two ways, and the second review of #659
  found the first (#666).** The profile named only `network-outbound`, so
  under `(allow default)` a confined test could bind and listen anywhere,
  including `0.0.0.0` and `127.0.0.1:8200`. A third measurement, 2026-09-29,
  same host and versions, checked the first with `lsof` that nothing listened
  on 8200 or the probe ports. Each outbound probe then ran against a listener
  the measurement started **outside** the sandbox (`127.0.0.1:8200`,
  `[::1]:8200`, `0.0.0.0:18240`). The LAN probe connected from cihost
  (`192.0.2.4`) to opshost (`192.0.2.5`). Every listener was stopped after,
  and `lsof` showed none left. "Approved" is the #659 network rules
  verbatim; "D3" is the rule set D3 now fixes:

  | probe | approved | D3 | control, no profile |
  |---|---|---|---|
  | connect `127.0.0.1:8200`, `[::1]:8200` (listener present) | **connects** | `PermissionError` | connects |
  | bind `127.0.0.1:8200`, `0.0.0.0:8200`, `[::1]:8200`, `[::]:8200` | **binds** | `PermissionError` | binds |
  | bind `127.0.0.1:0` and `[::1]:0`, listen, connect, accept, echo | pass | pass | pass |
  | HTTP stub on `127.0.0.1:0`, fetched by IP and by `localhost` | pass | pass | pass |
  | bind `127.0.0.1:18232`, a fixed loopback port | binds | binds | binds |
  | connect `1.1.1.1:80` | `PermissionError` | `PermissionError` | connects |
  | connect opshost's own LAN address `192.0.2.5:18240` | connects | connects | connects |
  | bind `0.0.0.0:0` and `[::]:0` | binds | **binds** | binds |
  | cihost connects to a confined listener on `0.0.0.0:18241` | accepted | **accepted** | accepted |

  Three findings follow:

  - **The approved 8200 deny did nothing.** `(deny network-outbound)`, then
    `(allow network-outbound (remote ip "localhost:*"))`, then
    `(deny network-outbound (remote ip "localhost:8200"))` let the connect
    through. SBPL did **not** apply the last matching rule here. The same
    shape for `network-bind` let `127.0.0.1:8200` through as well. A deny
    written with the `tcp` filter, `(remote tcp "localhost:8200")` or
    `(local tcp "localhost:8200")`, after the `ip` allow does hold, as the
    D3 column shows. The earlier 8200 row had no listener, so it could not
    show this.
  - **SBPL's `localhost` is every address of this host, not loopback.** A
    host in an SBPL address may only be `*` or `localhost`: `"127.0.0.1:*"`
    fails to compile, and so does port `0`. `(local ip "localhost:*")`
    matched binds to `0.0.0.0` and `::`. `(remote ip "localhost:*")`
    matched opshost's own LAN address. Every filter tried for binds and inbound
    either left the `0.0.0.0` listener reachable from cihost or also denied
    the `127.0.0.1:0` bind a stub forge needs. The filters tried were
    `local ip`/`tcp` with `localhost`; `remote ip` on `network-inbound`
    with an unfiltered or a `"*:*"` deny; and each order of allow and deny.
    **A loopback-only listener cannot be expressed in this profile
    language on this host.**
  - **So a confined test can serve on the LAN for up to
    `MEET_TIMEOUT_SECONDS`.** What it can serve is bounded by what it can
    read, which is everything outside `~` and nothing inside it. D3 records
    that rather than claiming loopback-only, and §5 carries the question of
    whether to close it with something other than SBPL.

  **With a scratch `HOME` the operator's pytest is not found at all.** It
  lives in the user site (`~/Library/Python/3.9/lib/python/site-packages`),
  which Python locates through `HOME`. The runner must name that directory
  explicitly in both `PYTHONPATH` and the profile.

  **The Keychain was not proven closed.** `security find-generic-password`
  for a missing item returned 44 both confined and unconfined, so that probe
  does not discriminate. Denying `mach-lookup` of
  `com.apple.SecurityServer` changed the error text. With a scratch `HOME`,
  `security list-keychains` listed only the System keychain. None of this
  shows that an existing item is unreadable. D3 requires that measurement.
- **The forge verbs already exist.** `fleetforge.Forge` has `get_pull`,
  `list_pulls` and `list_reviews` (lines 422–445). Forgejo reviews carry
  `state`, `commit_id`, `user.login`, `dismissed` and `stale`, and
  `bin/fleet-stalled:308` already compares `commit_id` to the head.
- **The fleet has one human position.** `fleetlib.agent_roles()["merger"]` is
  `operator`, and `agent_accounts()` says of it: "merger is this fleet's one
  human position". ADR-0006 §5's "a different human" is therefore unmet.

**D1. `bin/fleet-meet <repo> <plan-id> --impl <pr> [--lane <pr>]… [--dry-run]`**
does the following, in order:

1. **Checks the implementation PR.** It reads `--impl` through `get_pull`. The
   PR must be open or merged. Its author must be in
   `agent_roles()["author"].logins`. Its body must carry `Plan: <plan-id>` on a
   line of its own, matched by the pattern `bin/fleet-watch`'s `marked_pr()`
   builds from `MARKER`, imported rather than retyped. Otherwise it refuses
   with exit 1. The line is matched by a pattern built the way `marked_pr()`
   builds it (`bin/fleet-watch:1180`). `MARKER` is imported. The regex is
   local to that function, so it cannot be imported. The head sha is read
   once, here, and every later step uses that value.
2. **Chooses the lanes.** Every candidate PR must meet all of these:
   - authored by the author role;
   - head branch `agent/tests/<plan-id>/<runner>`;
   - `Tests-for: <plan-id>` on a line of its own in the body's header block
     (D4).

   With `--lane`, the candidates are exactly those PRs. A named PR that fails
   a check is refused with exit 1, because it is a lane for another plan or
   not a lane at all. Without `--lane`, the candidates are every PR in any
   state, listed through `fleetforge.paged(...)` to exhaustion. A listing that
   does not finish (not `EXHAUSTED`) exits 1 and writes no document. A page of
   50 on a repo with about 650 PRs would otherwise drop lanes without saying
   so.
3. **Applies the human-read precondition to each lane (D2).** A lane that fails
   it is listed and not run. If no lane passes, nothing runs, no document is
   written, and the program exits **75**: "later, unchanged, this may pass",
   the same meaning 0100 gives it. 0104's steward reads that exit code rather
   than parsing text.
4. **Checks each lane's paths.** It diffs the **approved sha** (D2) against
   its merge-base with `main`. Every changed path must be all three of:
   - status `A`, an added file;
   - under `tests/lane/`;
   - mode exactly `100644`.

   The lane is refused, and recorded as `refused` in the document, if any
   path fails. That covers:
   - a modify, delete or rename anywhere, `tests/lane/` included;
   - an addition outside `tests/lane/`;
   - an executable (`100755`), symlink (`120000`) or gitlink (`160000`) mode.

   It is also refused if an added path already exists at the implementation
   head.
5. **Runs each lane separately (D3).** Each lane gets a fresh detached worktree
   at the implementation head. That lane's files are written in from the
   blobs at the approved sha, fetched by that sha. The branch name is never
   used. Lanes never share a worktree. Two lanes may each add
   `tests/lane/conftest.py`, and each lane's result must depend only on its
   own files.
6. **Reads the prompt hash and compares lanes (D4).**
7. **Writes the document (D5)** atomically, validated against the schema before
   the rename. It prints the document's path on stdout and exits **0**. A
   document full of failures still exits 0, because findings are output, not
   failure (ADR-0006 §4's rule, applied here). A lane-specific refusal (D1
   step 4) or a lane timeout is recorded in the document, and the exit is
   still 0.

   **A host-level failure exits 1 and writes no document.** Host-level means:
   - `sandbox-exec` is missing;
   - the profile's start-up probe fails;
   - a forge read is incomplete;
   - the store cannot fetch.

   0104 runs once per pair of heads. A broken sandbox recorded as a finished
   meeting would never be retried until a head moved.

   Exit 2 means a usage error.

`--dry-run` resolves both heads, evaluates the precondition, lists each lane's
files and the comparability verdict, and runs nothing. Every PR number and sha
it prints is printed whole.

**D2. The human-read precondition: an approval by the human position, at the
exact commit.** A lane PR may run only when all of these hold:

- it has a review with `state == "APPROVED"`;
- the review is not `dismissed` and not `stale`;
- its `user.login` is in `agent_roles()["merger"].logins` and not in
  `agent_accounts()`;
- its `commit_id` equals the lane PR's current head sha.

**The approved sha is read once.** The lane PR's head sha is read once, in
the same step as the reviews. The check compares that value, and D1 steps 4
and 5 fetch and run that value. The branch is never re-read, so a push
between the check and the fetch runs nothing unread.

**The review list fails closed.** It is read through `fleetforge.paged(...)`
to exhaustion. A list that is unreadable, returns an error status, or is not
`EXHAUSTED` means the precondition is **not met**. The lane is not run, and if
no other lane runs the exit is 75.

**Don't reuse `orchestrator.approval_stands`** (`bin/orchestrator:2660`). It
has the same predicate shape, but it returns `True` when the reviews cannot be
read. That is correct for freezing a branch and backwards here. It also
accepts any reviewer.

The files that run are the files at that sha. Nothing else counts:

- **A merge** does not count. It is not a read of this sha, and D6 explains
  why merging is the wrong order.
- **A comment** does not count.
- **An approval by `revbot` or any agent account** does not count. An
  agent's approval cannot satisfy a rule whose content is "a person read it"
  (ADR-0006 §5).
- **A human approval at an earlier head** does not count. A push after the
  read is unread code.

The document records the review id, `read_by` and `read_at`. It also records
`independent_reader: false`, because the reader is the fleet's one human, who
also approves the implementation. That is ADR-0006 §5's "recorded as such, not
counted as independent". It is written as a field so that nobody reads it as a
pass.

**D3. The confined runner: `config/meeting-runner.sb` plus an explicit
environment.** The meeting runs, in the lane worktree:

    /usr/bin/sandbox-exec -f <rendered profile> <python> -m pytest -p no:cacheprovider -p no:randomly -p meet_report -q <lane test files>

**How outcomes are read.** They come from `meet_report`, a pytest plugin of
about 30 lines. `bin/fleet-meet` writes it into the scratch plugin directory
on `PYTHONPATH`, never into the worktree. Its `pytest_runtest_logreport` and
`pytest_collectreport` hooks write one JSON line per report to a scratch file:
- `nodeid`;
- `location`;
- `when`;
- `outcome`;
- whether `wasxfail` is set;
- `longreprtext`.

These are pytest's own structured fields. JUnit XML is not used, because it
writes a non-strict xpass as a plain pass, so `xpassed` could not be told
apart. The `-rA` text is not parsed either, because it carries captured
stdout that the vendor controls.

- **The profile** is a template in `config/meeting-runner.sb`. Its parameters
  are filled with `sandbox-exec -D`, never by string formatting. For the
  file rules, SBPL applied the last matching rule as measured, so each file
  allow is followed by its narrower deny. For the network rules it did not
  (§2, the third measurement), so the network rules below are the measured
  text, written verbatim, and each one has its own probe with a control.
  The profile carries:
  - `(allow default)`, for everything the rules below do not name;
  - **Writes are denied by default.** It has `(deny file-write*)`, then
    allows writes only to these:
    - the lane worktree;
    - the per-run scratch directory, which holds the scratch `HOME`, the
      per-run `TMPDIR`, the plugin directory and the report file;
    - `/dev/null`, `/dev/tty` and `/dev/dtracehelper`;
    - anything else pytest measurably needs, each entry added with the
      failing run that showed it was needed.

    Nothing outside those paths is writable. That includes `/opt/homebrew`,
    `/Users/Shared`, `/usr/local`, `/tmp`, the operator's real
    `/private/var/folders` temp directory, and every other part of `~`.
  - **Reads under `HOME` are denied.** It has `(deny file-read* (subpath
    HOME))`, then allows reads of:
    - the literal `HOME` directory entry;
    - the lane worktree, and the repo's `.git-store` it points at;
    - the directory holding the `pytest` package of the interpreter in use,
      resolved at run time and never hard-coded;
    - the scratch directory.
  - **Network,** these five rules, in this order:

        (deny network-outbound)
        (allow network-outbound (remote ip "localhost:*"))
        (deny network-outbound (remote tcp "localhost:8200"))
        (deny network-bind (local tcp "localhost:8200"))
        (deny network-inbound (local tcp "localhost:8200"))

    - Outbound goes only to this host's own addresses. That is what a stub
      forge needs. The allow also shuts out unix sockets and DNS, as
      measured above. SBPL's `localhost` includes the host's LAN address,
      so a service bound to all interfaces on opshost is reachable. That is
      the same set loopback already reaches.
    - Port 8200 is keyvault's loopback port on a host that runs the token
      helper's vault login (plan 0073). A confined test may not connect to
      it, and may not bind it on any address. A listener there would receive
      whatever an unconfined helper sends at login. The `tcp` filter is
      load-bearing: the `ip` form after the `ip` allow was measured to deny
      nothing.
    - **Binding and listening are otherwise open, on every address.** SBPL
      cannot name loopback (§2), so a bind to `0.0.0.0` cannot be denied
      while the `127.0.0.1:0` bind a stub forge needs is allowed. Denying
      `network-bind` outright denies the stub, which #653 needs. A confined
      test can therefore listen on the LAN for the length of the run. The
      document records that as `network.bind: "any-local-address"`, never as
      loopback-only. No rule here is described as closing it.
  - **No process escapes the sandbox:** `(deny job-creation)`,
    `(deny appleevent-send)` and `(deny lsopen)`. Each would hand control to
    a process launchd, an app or LaunchServices starts outside the sandbox,
    with the real `HOME`.
  - **`mach-lookup`:** it has `(deny mach-lookup (global-name
    "com.apple.SecurityServer"))`, plus the other Keychain service names
    D3's DoD measurement shows are needed. The implementer also tries a
    default `(deny mach-lookup)` with named exceptions. If pytest and the
    repo's programs run under it, that form ships. If they do not, the
    handoff records the names that were needed and why the allow-default
    form stayed.
- **The environment** is built with nothing inherited:
  - `PATH`, taken from the meeting's own `PATH`;
  - `HOME` and `TMPDIR`, both in scratch;
  - `PYTHONPATH`, the pytest site directory plus the scratch plugin directory;
  - `PYTHONDONTWRITEBYTECODE=1`;
  - `LANG`;
  - `MEET_RUN_NONCE`, a fresh random value per lane run, used below.

  Nothing else is passed: no `FLEET_*`, no `EUNOMIA_*`, no `SSH_AUTH_SOCK`, no
  token variable.
- **The run has a timeout, `MEET_TIMEOUT_SECONDS = 900`**, a constant in the
  program and named in the doc.
- **No process outlives the run.** When the run ends, whether on success or
  on the timeout, the runner kills the process group. It then kills every
  process of this user whose environment carries this run's
  `MEET_RUN_NONCE`, found with `ps -E -ww -o pid=,command=`. A child that
  called `os.setsid()` has left the group but still carries the variable.
  The runner repeats the sweep until none remain, or refuses the meeting
  (exit 1) after 10 seconds.
- **The runner fails closed.** If `/usr/bin/sandbox-exec` is missing, or a
  one-line probe under the rendered profile fails to start, the meeting exits
  1 and writes no document (D1 step 7). There is no unconfined fallback and
  no flag to skip the profile.

**D4. The prompt hash and whether lanes are comparable.** For each lane, the
hash comes from two places, and the document records both:

1. the line `prompt sha256: <64 hex>` in the body's **header block**.

   **The layout the header block is defined against** is the one
   `build_pr_body` writes today (`bin/fleet-lane:963-973`), and #653's body
   has exactly this shape:

       Tests-for: <plan>
       <blank>
       runner: <name>
       sha: <40 hex>
       prompt sha256: <64 hex>
       usage: <value>
       <blank>
       gaps: …

   **The header block is** the body's first line, which must be
   `Tests-for: <plan-id>`, plus the lines after it up to the next blank
   line, with **one** blank line directly after the `Tests-for:` line
   skipped. A body without that blank line is read the same way, so a later
   writer may drop it. This reads #653's body and every body written before
   or after D6 in the same way.
   - `Tests-for:`, `runner:`, `sha:`, `prompt sha256:` and `usage:` are read
     only from the header block;
   - each must appear exactly once in it;
   - `sha:` must be 40 lower-case hex and `prompt sha256:` 64 lower-case
     hex. `usage:` is not parsed: #653's is a Python `repr`, and D6 makes
     new ones JSON. Only its presence counts;
   - the first line that is not one of the five keys ends the block early.
     A key that then appears only after the block is `missing`.

   A header block that lacks a field, repeats one, or holds a value of the
   wrong shape gives that field **no value**. The document then records
   `null` for it (`prompt_sha256`, `dispatch_sha`) with
   `prompt_sha256_verified: false`. `prompt_sha256_reason` is
   `missing header field`, `repeated header field` or `malformed header
   field`. The lane is still run. A header fault is a finding about that
   lane, never a host-level failure, and never a reason to write no
   document.

   **Vendor text cannot reach the header block in either layout.**
   `fleet-lane` writes the header before any gap or note, and no header
   value it writes can hold a line break (`usage:` today is a `repr`, which
   escapes one). A `prompt sha256:` line a vendor puts in `notes` or a gap
   lands after the block, so it never displaces the header value. That is
   also true of #653's layout. The repeated-field rule guards against a
   body **edited on the forge** after `fleet-lane` wrote it: the author
   account and an admin can both edit a PR body. D6 separately prefixes
   every vendor line, which keeps a forged line from even looking like a
   header line to a human reader.
2. 0100's `lane_run` row, looked up by `(repo, plan, runner, pr)`.

The two values decide the recorded fields:

- **The values agree:** `prompt_sha256_verified` is `true`.
- **The header has no value** (step 1): `prompt_sha256` is `null`,
  `prompt_sha256_verified` is `false`, and the row's value, if there is a
  row, is recorded as `prompt_sha256_row`. A row alone never verifies a
  lane, because the row and the body are the two sources this check
  compares.
- **The row is missing:** `prompt_sha256_source` is `pr-body` and
  `prompt_sha256_verified` is `false`. This covers #653, which ran before 0100
  and on a host whose `fleet.db` may not hold it.
- **The values disagree:** the lane is still run, but `prompt_sha256_verified`
  is `false`, and both values are recorded: the body's in `prompt_sha256`,
  the row's in `prompt_sha256_row`.

`comparable` covers the document as a whole:

- `true` only when there are at least two lanes, every lane is verified, and
  every hash is equal;
- `false` with a `comparability` sentence naming each hash, when there are two
  or more lanes and the hashes differ or any lane is unverified. The sentence
  says the lanes did not see byte-identical input, so a disagreement between
  them is not evidence of an ambiguous specification (ADR-0006 §3);
- `null` with the sentence `one lane: nothing to compare` when there is one
  lane.

**D5. The findings document and `config/meeting-findings.schema.json`.**
It lives at `~/dev/.fleet/work/meetings/<plan>/<impl-sha12>/findings.json`.
The fields the interface fixes:

- `plan`;
- `impl.pr` and `impl.head_sha`, 40 hex;
- per lane: `pr`, `head_sha` (40 hex) and `prompt_sha256`, 64 hex, or
  `null` when the header block holds no valid value (D4). The schema
  declares it as the pattern or `null`, so a pre-D6 body with a fault still
  yields a document that validates;
- per test:
  - `outcome`, one of `pass`, `fail`, `error` or `skip`;
  - `reason`, the skip or failure text, or `null` on a pass;
  - `source_path`, the test's repo-relative file.

Fields this plan adds, all part of the schema:

- top level:
  - `schema: "meeting-findings/1"`;
  - `repo`;
  - `generated_at`;
  - `comparable` and `comparability` (D4);
  - `all_passed`, which is `true` only when every lane ran, at least one test
    exists, and the document has no `fail`, `error` or `skip`. A skip makes it
    `false`;
  - `confinement`: the rendered profile's sha256, the sorted env key
    list, and `network`, an object with three fixed values that say what D3
    measured rather than what anyone hoped:
    `outbound: "this-host-only"`, `bind: "any-local-address"` and
    `denied_ports: [8200]`. The schema pins each with `const`, so a profile
    change that alters them has to change the schema and say so. The string
    `loopback-only` appears nowhere in the document;
- per lane:
  - `runner`;
  - `branch`;
  - `dispatch_sha`, the lane's `sha:` header line, 40 hex or `null` (D4);
  - `prompt_sha256_source`, `prompt_sha256_verified`, `prompt_sha256_row`
    (64 hex or `null`) and `prompt_sha256_reason` (`null`, or one of D4's
    reasons, or `row disagrees` or `no lane_run row`);
  - `review_id`, `read_by`, `read_at` and `independent_reader`;
  - `files`;
  - `run`: `outcome` (`ran`, `timeout`, `collection-error` or `refused`),
    `pytest_exit`, `duration_s` and `reason`;
  - `counts`: pass, fail, error and skip;
- per test:
  - `id`, the pytest node id;
  - `pytest_outcome`, the raw outcome: `passed`, `failed`, `error`, `skipped`,
    `xfailed` or `xpassed`;
  - `reason_redacted`, the shape names `redact_transcript` found;
  - `duration_s`.

How outcomes are mapped:

- **`xfailed`** maps to `skip`, with the reason prefixed `xfail: `. An expected
  failure did not test the property, so it is not a pass.
- **`xpassed`** maps to `pass` when it is not strict. Strict xpass already
  arrives as a failure.
- **A file that fails to import or collect** gives one entry with `id` = the
  file path and outcome `error`.
- **A lane file that yields zero tests** gives one `error` entry, `no tests
  collected`.

Structured fields are written as values, never through redaction. `reason`
is free text (a vendor-authored assertion message or skip reason), so it passes
through `redact_transcript` and is bounded to 4,000 characters. The schema
declares the sha and hash fields with `pattern` and every outcome with `enum`.
`bin/fleet-meet` validates its own document before the rename and refuses to
write one that fails.

On a rerun for the same implementation head, the old `findings.json` is renamed
to `findings.<its generated_at>.json` beside the new one. 0103 reads only
`findings.json`. The document is not a durable record. It can be rebuilt from
the two heads, and it lives under the work root, which is cleared as a unit
(ADR-0001 §1).

**D6. `bin/fleet-lane`: the four defects, fixed at their source.**

- **The run log stops redacting structured fields.** `RunLog.note` takes a
  closed set of structured keys: `repo`, `plan`, `runner`, `sha`, `sha256`,
  `bytes`, `number`, `branch`, `rc`, `timed_out`, `files`, `gaps`, `zone`.
  - It writes those keys' values verbatim, after checking their shape: `sha`
    must be `^[0-9a-f]{40}$` and `sha256` must be `^[0-9a-f]{64}$`. A value
    that fails its shape is written as `invalid` and never reaches the log.
  - It passes every other key's value, such as `reason`, `argv` and `shapes`,
    through `redact_transcript` one value at a time.
  - It never redacts the joined line.
  - The dry run's `gaps=` becomes a JSON array, not a Python list.
- **Every vendor-authored line in the PR body is prefixed.**
  - `build_pr_body` splits each gap and the whole of `notes` on line breaks
    (`str.splitlines()`) and writes each line as `> <line>`, inside the
    fenced block. `notes` is fenced like the gaps.
  - The header block (D4) keeps today's layout and is written first:
    `Tests-for:`, one blank line, the four field lines, one blank line.
    Changing the layout is not needed, and D4 reads either.
  - The existing `Plan:` assertion is extended to assert that no line
    outside the header block, as D4 defines it, starts with `Tests-for:`,
    `runner:`, `sha:`, `prompt sha256:` or `usage:`.
- **The PR body's `usage:` is JSON.** The body carries `usage: ` followed by
  the same serialisation 0100 D5 stores in `lane_run.usage_json`, imported
  from 0100's function and never re-serialised here. Without it, the body
  carries `-`.
- **Lane tests land under `tests/lane/`.**
  - `CONFINE_ROOT` becomes `tests/lane`.
  - The preamble says `tests/lane/`. It also states literally that a test
    file finds the repository root with `Path(__file__).resolve().parents[2]`.
    #653 used `parents[1]`, which is correct for `tests/` and yields `tests/`
    once the file moves under `tests/lane/`. Prose such as "two parents above"
    is read both ways, and both readings are wrong.
  - A returned file whose basename equals any `test_*.py`/`conftest.py`
    basename already under `tests/` at the landing base is refused. pytest's
    `prepend` import mode would fail CI's whole collection on it. The
    exception is `tests/lane/conftest.py`, which is allowed if it is new.
  - `config/lane-result.schema.json`'s `$comment` says `tests/lane/`.
  - The existing-path check reads the new root.
- **A hand run does not go looking for the page channel.** `fleet-lane`
  prints its outcome on stdout: `pr: <repo>#<n>` on success, the refusal on
  stderr as today. `docs/test-lane.md` says that the page channel comes from
  the unit's environment, that a hand run has none, and that the
  `NOTIFY(undelivered)` line plus the `pages.jsonl` record are the expected
  result there. The reason is in §3.
- **`validate_schema` gains `enum`, `pattern` and `integer`.** They are added
  in `bin/fleet-lane` and loaded by `bin/fleet-meet` through the same
  `SourceFileLoader` shape `bin/fleet-watch` uses for the orchestrator. That
  keeps one validator. The lane schema's behaviour does not change.

**D7. Docs.**

- `docs/test-lane.md` gains a "The meeting" section. It covers:
  - D1 to D5;
  - the exit codes;
  - the precondition in one paragraph;
  - the confinement table above, with versions;
  - a paragraph saying what a skip means.

  It also changes the `tests/` wording to `tests/lane/` and removes "no
  meeting step" from "What is not built here".
- `docs/declared-behaviour.md` gains a `bin/fleet-meet` entry. It gives the
  exit codes 0, 1, 2 and 75, what the program writes and where, and the
  document's shape by reference to the schema. `bin/fleet-lane`'s entry
  changes to `tests/lane/` and the stdout success line.

**D8. #653 is not grandfathered.** It lands at `tests/`, so `fleet-meet`
refuses it under D1 step 4. The handoff records what the owner did about it,
whether a re-run or a hand move. Neither is this plan's code.

## 3. Boundaries

- **Never run a lane's files before the D2 precondition holds, on any host,
  by any path.** *Why it matters:* ADR-0006 §5 and plan 0070 D1 step 6 made
  vendor tests run for the first time only after a person has read them. The
  CI ignore on `agent/tests/**` and the missing review dispatch both exist for
  that. A meeting that ran first would execute vendor code on opshost, with
  opshost's credentials in reach, which is the property those two controls
  protect, lost one program over. The `--dry-run` path reads the files'
  **names** and never executes or imports them.
- **The signal is a human approval at the exact head, never a merge.** *Why it
  matters:*
  - Merging a lane PR before its implementation lands puts failing tests on
    `main`. Under 0104 the lane reads the dispatch sha, which predates the
    feature, so its tests target surface that does not exist on `main` yet.
    `ci.yml` runs `pytest` over all of `tests/`, so that would turn `main`
    red for everyone.
  - A merge is also not a read of any particular sha. Forgejo lets an admin
    merge an unreviewed PR.
  - Forgejo's `commit_id` on a review names exactly what was read.
  - The merge order of lane PRs is the owner's call after the meeting, and
    this plan does not make it.
- **Don't run the meeting on the CI runner, and don't add `agent/tests/**` or
  `tests/lane/**` to any workflow trigger.** *Why it matters:* plan 0070
  keeps vendor code off cihost's self-hosted runner until a person has read
  it. Once a lane PR is merged, CI runs its files on `main` as ordinary tests,
  which is the reviewed path. The meeting is not CI and must not become a
  second way in.
- **Confinement is a `sandbox-exec` profile, measured both ways, not a flag
  and not an env var.** *Why it matters:* ADR-0006 §6 records three revisions
  that named a control that did not do what it said. The tests under test
  here spawn the repo's own programs (#653 runs `bin/fleet-watch`), and those
  programs know the token-helper path and the broker socket. A clean
  environment alone does not stop a program that has hard-coded
  `~/bin/fetch-forgejo-token.sh`. The profile does, as measured above. Every
  claim needs a control run without the profile that passes, or it is not a
  measurement.
- **Writes are denied by default, never denied by listing places.** *Why it
  matters:* the first draft of this plan denied writes only under `~`, and
  confined code could then write `/opt/homebrew/bin/claude`. That is a
  `operator`-owned symlink the fleet's implementer later runs unconfined, with
  every credential in reach (review of #659, measured above). A deny-list
  has to know every writable directory on every host, and it fails open on
  the one it forgot. An allowlist fails closed. The same reasoning applies
  to `job-creation`, `appleevent-send` and `lsopen`: each hands work to a
  process outside the sandbox. A probe that measures only the sandboxed
  process passes with all three open, which is why each denial has its own
  escape probe and control.
- **No unconfined fallback, and no `--no-sandbox`.** *Why it matters:* a
  fallback is the path that runs the day the profile breaks, which is exactly
  the day confinement matters. Plan 0070 refused a bypass flag on
  antigravity's precondition for the same reason.
- **Don't reuse 0101's `config/codex-tester.sb`, and don't let 0101 reuse this
  profile.** *Why it matters:* 0101 confines a **model** that must reach its
  vendor over the network and read `~/.codex`. This profile confines
  **tests** that must connect to nothing but this host and read no part of `~`
  beyond the worktree. The two have opposite network rules. A shared profile
  would take the looser rule of each.
- **Each lane runs in its own worktree, so no lane's files are on another
  lane's import path.** This is about accidental bleed, not secrecy. The
  readable `.git-store` holds other lanes' fetched refs, and a deliberate
  `git show` could read them. The lanes' tests are already public to the
  human reader, so that is not a leak. *Why it matters:* two lanes may each
  add
  `tests/lane/conftest.py`. One tree would let lane A's fixtures change lane
  B's outcomes, and then a disagreement between them would measure the merge,
  not the specification.
- **A skip is its own outcome, and nothing in this program sums it into a
  pass.** *Why it matters:* #653 skips where the contract is silent, which is
  the correct behaviour for a black-box test. A count of "passed" that
  leaves out skips turns "untested" into "green". That is the false-green
  failure every other control in the lane is shaped against (parked note
  0016: "A dead test lane must not merge quietly"). `all_passed` is false
  whenever any skip is present. An `xfail` is a skip, not a pass.
- **Structured fields are never redacted; free text always is.** *Why it
  matters:* the sha and prompt hash were scrubbed in the run log by the exact
  mistake `docs/feature-plans.md` opens with. That hash is the only proof two
  lanes saw identical input. The fix is a closed key set with shape checks,
  not a weaker regex. A weaker regex would start leaking tokens in `reason=`
  lines. `reason` in the findings document is vendor-authored text, so it is
  redacted like any transcript.
- **Don't compare lanes by `dispatch_sha`, runner or branch, only by the
  verified prompt hash.** *Why it matters:* the same sha can produce
  different prompts. The preamble is a constant that this plan itself
  changes, and the ADR list comes from the plan text. ADR-0006 §3's claim
  that a disagreement means an ambiguous specification holds only for
  byte-identical input. An unverified hash, one taken from the PR body alone,
  is recorded and never used to declare `comparable: true`.
- **Don't classify failures, and don't read the vendor's gaps or notes as
  findings.** *Why it matters:* ADR-0006 §8 says a vendor's classification is
  an input, never a finding, and blind triage was measured wrong 3 times in
  6. Classifying is 0103's code-aware step. This program reports what
  happened: outcome, reason and source path. It passes the reason through as
  data.
- **Don't post to the forge. No comment, no status, no review.** *Why it
  matters:* a failing status blocks review dispatch (ADR-0002 §2), and false
  divergences are expected (ADR-0006 Consequences). Posting is 0104's
  steward's job, by comment, after 0103's triage. This program's only forge
  calls are reads through `fleetforge`, and `tests/test_forge_call_sites.py`
  checks that.
- **A hand run does not load the unit's page channel.** *Why it matters:* the
  channel's URL and token command are configuration in each installed plist,
  and `fleet-svc audit` checks them there. A second reader that scrapes a
  plist's `EnvironmentVariables` is a second copy of unit configuration,
  kept by nobody. On a hand run the person is at the terminal, which is why
  the outcome now prints on stdout, and `record_page` already keeps the
  trace. Under 0104 the lane runs from a unit that carries the channel.
- **Don't widen the lane's isolation to fix the path.** *Why it matters:* the
  move to `tests/lane/` changes only the confinement root, the preamble text
  and a basename check. The argv literal, the environment allowlist, the
  scratch working directory and the gates are ADR-0006 §6's measured
  isolation, and 0100 and 0101 build on them unchanged.
- **Don't write a `fleet.db` table for meetings.** *Why it matters:* the
  document can be rebuilt from the two heads, and 0104 records "once per sha
  pair" in its own state. A durable table would need a schema owner,
  `fleet-db-migrate` registration and durability tests. That is surface no
  reader has asked for, and `fleet-db-migrate` is still being built (0096).

## 4. Definition of done

Every property is asserted with a stubbed forge, a scratch store and a
scratch work root, with no network, unless it is marked **live**.

- **The precondition discriminates.** For one lane PR at head `H`:
  - with no review, the lane does not run and the program exits 75;
  - with `APPROVED` by `operator` at `H`, it runs. That fixture is the control
    for every other case here;
  - each of these refuses: `APPROVED` by `revbot` at `H`; by `operator`
    at an earlier `H'`; `dismissed: true`; `stale: true`; `COMMENT` by
    `operator` at `H`; a merged PR with no approval;
  - **the forge fails.** Each of these is "not met", never "met": the
    review listing returns 500; it raises; its paging stops before
    `EXHAUSTED`. The same fixture with the listing healthy runs, as the
    control;
  - **a push lands between the check and the fetch.** The stub forge
    reports head `H` with an approval at `H`. After the review check, the
    lane branch is moved to `H2`, whose file differs and writes a different
    marker on import. The meeting runs `H`'s file, never `H2`'s. The
    document's `head_sha` is `H`.
  - A lane test file whose body writes a marker file when it is **imported**
    leaves no marker in every refused case, and leaves one in the control.
    That shows the refusal happens before import.
- **Outcomes** come from the `meet_report` plugin, never from JUnit or `-rA`
  text. A fixture lane with one test of each kind yields exactly these
  outcomes, with the right `reason` and `source_path`:
  - pass;
  - assert-fail;
  - an exception in a fixture, which is `error`;
  - `pytest.skip("contract silent")`;
  - `xfail`, which becomes `skip` with `xfail: `;
  - non-strict xpass, which becomes `pass`.

  Also:
  - a second fixture file with a syntax error yields one `error` entry;
  - a third file with no tests yields one `error` entry, `no tests collected`;
  - `all_passed` is `false` for a lane whose only non-pass is one skip, and
    `true` for a lane of passes only;
  - with the skip-to-`skip` mapping replaced by skip-to-`pass`, the skip
    test fails. That shows the test catches the regression.
- **Confinement, live on opshost** (skipped unless `FLEET_MEET_LIVE=1`; it needs
  macOS). Each probe is run through `fleet-meet`'s own runner and once through
  the same runner with the profile removed (a test-only seam, never a CLI
  flag). Each must be denied confined and succeed as the control:
  - connect to a non-loopback TCP address;
  - read a nonce file written to the real `~` for the test;
  - connect to a unix socket the test binds under the real `~`;
  - connect to `$SSH_AUTH_SOCK`;
  - read a throwaway Keychain item created for the test in a throwaway
    keychain and deleted after;
  - **the write escape:** write a nonce file into a probe directory created
    for the test under `/opt/homebrew` and one under `/Users/Shared`, both
    removed after. Also write one into the operator's real
    `/private/var/folders` temp directory;
  - read a nonce file under `/Users/Shared`. This is expected to be
    **allowed**, because reads outside `~` are not denied. The test asserts
    it and the doc says so, so the claim is measured rather than assumed;
  - **the job-creation escape:** `launchctl submit -l <probe> --
    /usr/bin/touch <nonce path>`. It is denied confined, with no job listed
    and no file. The control creates the file, and the job is removed after;
  - **the Apple Event escape:** `osascript -e 'tell application "System
    Events" to get name'`. It is denied confined and answers in the control.
    If the control needs an Automation grant nobody has given, the test
    records that and uses a target that needs none;
  - **the lsopen escape:** `open -g` on a throwaway `.command` file that
    touches a nonce path. It is denied confined, and the file appears in the
    control;
  - TCP to `127.0.0.1:8200` and to `[::1]:8200`, against listeners the test
    binds there outside the sandbox. Nothing listens on opshost's 8200 today,
    so without the test's own listener both runs are refused and the probe
    proves nothing. The test first checks with `lsof -nP -iTCP:8200
    -sTCP:LISTEN` that nothing listens there, and **skips with that reason**
    rather than binding over a real listener. It stops its listeners after,
    pass or fail. A profile with the #659 rule, `(remote ip
    "localhost:8200")`, connects here, as §2 measured, so this probe tells
    the two rule forms apart;
  - **the bind escapes on 8200:** bind and listen on `127.0.0.1:8200`,
    `0.0.0.0:8200`, `[::1]:8200` and `[::]:8200`, after the same `lsof`
    check. Each is denied confined and binds in the control;
  - **the bind the stub needs:** bind `127.0.0.1:0`, listen, connect,
    accept and echo. It is **allowed** confined and in the control. Denying
    it is the regression a tighter-looking bind rule would cause;
  - **the bind SBPL cannot close:** bind and listen on `0.0.0.0:0`. It is
    expected to be **allowed** confined, as §2 measured, and the test
    asserts it the way the `/Users/Shared` read is asserted. The document's
    `network.bind` says `any-local-address`, and the test asserts that too.
    If a later macOS denies it, this probe fails and the plan's
    description of the boundary is re-measured before either changes.

  Every listener these probes start outside the sandbox is gone when the
  test ends, which the test checks with the same `lsof` call.

  A loopback stub server round-trip passes under confinement. The
  environment seen from inside a test is exactly D3's key set.
- **No process outlives a meeting.** A lane test forks a child that calls
  `os.setsid()` and sleeps 600 s. After the meeting returns, no process
  carrying that run's `MEET_RUN_NONCE` exists. The control: with the nonce
  sweep disabled (a test-only seam), the child is still alive, and the test
  kills it.
- **The runner fails closed.** With `sandbox-exec` pointed at a missing path
  (a test-only seam), the meeting exits 1, writes no document, and imports no
  test file (the import-marker check above).
- **Path checks.** Each of these lanes is `refused` with the reason, and its
  tests are not imported:
  - one that modifies `tests/conftest.py`;
  - one that modifies a `tests/lane/` file present at its merge-base;
  - one that adds `bin/x`;
  - one that adds an executable `tests/lane/test_x.py`;
  - one that adds a symlink under `tests/lane/`;
  - one whose file already exists at the implementation head.
- **Lane selection.** `--lane` naming a PR whose branch belongs to another
  plan, or whose body lacks `Tests-for: <plan-id>` in its header, exits 1.
  Discovery against a stub forge holding 120 PRs finds a lane that is on
  page 3.
- **The header block reads both layouts.** Each fixture below is a real
  layout, not a hand-shaped one:
  - **#653's body, verbatim** (the text as the forge holds it, stored as a
    fixture): the header block yields `Tests-for`, `runner: sub-opus`,
    `sha: 4e256e2b…d804` whole, and `prompt sha256: b83e870c…19fe` whole.
    Its `repr` `usage:` counts as present. With no `lane_run` row the lane
    is `prompt_sha256_source: pr-body`, unverified, with reason
    `no lane_run row`, and `prompt_sha256` is written whole;
  - **today's `build_pr_body` output**, called with fixed arguments, reads
    the same way;
  - **after D6**, `build_pr_body`'s output reads the same way;
  - **the control:** with the header block defined as "the lines before
    the first blank line", which is the #659 text, the #653 fixture yields
    `missing header field` for `runner`. That shows the test catches the
    old rule.
- **Forged header lines.**
  - **After the block, in today's layout:** today's `build_pr_body` given
    `notes` holding a line `prompt sha256: <other 64 hex>`, and a gap
    `"x\nprompt sha256: <other 64 hex>"`, writes those lines after the
    header block, unprefixed. The reader keeps the header's value, the lane
    stays as verified as it was without them, and no reason is recorded;
  - **inside the block, by a forge edit:** the #653 fixture with a second
    `prompt sha256:` line inserted into the header block, as an edit on the
    forge would put it. The lane gets `prompt_sha256: null`,
    `prompt_sha256_verified: false` and reason `repeated header field`. It
    is still run, and the document validates. The same with `sha:` removed
    gives `dispatch_sha: null` and `missing header field`. The same with
    `prompt sha256: [redacted:long-hex]` gives `malformed header field`;
  - **after D6**, the same `notes` and gap are written as `> `-prefixed
    lines, and the body has exactly one line starting `prompt sha256:`.
- **Isolation between lanes.** Lanes A and B each add `tests/lane/conftest.py`,
  and each defines a fixture of the same name with a different value. Each
  lane's test sees only its own value.
- **Comparability.** The following cases each give the stated result:
  - two lanes with equal hashes, both verified against a fixture `lane_run`
    row, give `true`;
  - equal body hashes with no `lane_run` row give `false`, unverified;
  - different hashes give `false`, and the sentence names both;
  - two lanes where one header holds no valid hash give `false`, and the
    sentence names that lane's hash as missing;
  - one lane gives `null`.
- **The document.** Every document the suite writes validates against
  `config/meeting-findings.schema.json`. With a 40-hex value in a failing
  test's assertion message:
  - `reason` is redacted;
  - `impl.head_sha`, each lane's `head_sha`, and `prompt_sha256` are written
    whole.

  A rerun keeps the old document as `findings.<generated_at>.json`.
- **The run log.** A `fleet-lane` fake-vendor run writes `sha=<40 hex>` and
  `sha256=<64 hex>` whole. A `reason=` value holding a token-shaped string is
  still redacted. The control: with `RunLog.note` switched back to
  whole-line redaction, the sha assertion fails. `dry-run gaps=` parses as
  JSON.
- **The PR body.** The `usage:` line parses with `json.loads` and equals
  0100's stored `usage_json` for the same run.
- **`tests/lane/`.**
  - `tests/test_x.py` from a vendor is refused, and `tests/lane/test_x.py`
    lands with mode 0644;
  - `tests/lane/test_fleet_lane.py` is refused, because the basename
    collides;
  - a new `tests/lane/conftest.py` lands;
  - the preamble text contains `tests/lane/` and the literal
    `Path(__file__).resolve().parents[2]`.

  The existing confinement tests move to the new root and still refuse every
  path they refused before.
- **Forge access.** `tests/test_forge_call_sites.py` reads `bin/fleet-meet`
  and finds no forge call outside `fleetforge`, and no write verb in the
  program.
- **Measured once on opshost, and recorded in `docs/test-lane.md` with versions:**
  - the live confinement run above;
  - `fleet-meet --dry-run` against a real implementation PR and a real lane
    PR, which shows the precondition answer and the files;
  - after the owner approves a lane PR, one real meeting and its document.
- `python3 -m pytest tests/test_fleet_meet.py tests/test_fleet_lane.py
  tests/test_forge_call_sites.py -q` passes under `pytest-randomly`. The full
  suite passes on cihost's CI runner, where the live tests skip.

## 5. Handoff

**This revision.** #659 merged this plan with its head at 817a7d5. This
text amends it and fixes the two MEDIUM findings its second review deferred
to #666:
D4's header block now reads the layout #653 and today's `build_pr_body`
actually write, and a missing hash is `null` with a reason instead of a
document that cannot validate; D3's network rules now deny port 8200 in a
form measured to hold, and the document no longer claims loopback-only.
Measuring the second finding showed the #659 8200 rule denied nothing
(§2), which this revision also fixes.

Record these:

- **The Keychain measurement's result**, and which `mach-lookup` names the
  profile needed. That is the one confinement claim this plan could not prove
  while filing it.
- **What the first real meeting found:** the counts per outcome, and how many
  skips carried a reason that names a contract gap rather than a harness
  problem. That is the first input 0103's classifier sees.
- **Whether the lane PR's approval arrived before or after the implementation
  PR merged.** The owner merges on approval. If the meeting routinely runs
  after the merge, D2's precondition is correct but late. That becomes a
  question for 0104's handoff, and it is not this plan's to change.
- **What the owner did with #653**: a re-run under `tests/lane/`, a hand
  move, or closing it.
- **Whether a confined test's LAN listener needs closing by something
  other than SBPL.** SBPL cannot express a loopback-only bind on this host
  (§2), so D3 records `bind: "any-local-address"` and stops there. The
  options are a packet-filter anchor scoped to the run, running the meeting
  in a VM such as Apple's `container`, or accepting the exposure with what
  the sandbox can read as its bound. Each is a host-configuration or
  design change, not this plan's code, and the owner chooses.
- **Any lane test that could not run confined** because it genuinely needed
  something the profile denies. Each is either a contract gap, where the
  declared behaviour did not say how to stub it, or a profile defect. Say
  which, with the evidence.

## 6. Resources

- lease: branch `feat/0102-…`, and the paths above.
- **Review history.** First filed as #659, merged with its head at
  817a7d5. This revision amends that text and fixes #666 (reviews 3721 and
  3722 on #659). The
  other MEDIUM findings in review 3721 and the LOWs in both reviews are
  not addressed here.
- **Held at the merge on 0100 (#657).** D4 reads 0100's `lane_run`, and D6
  imports 0100's usage serialiser. Both plans edit `bin/fleet-lane`,
  `tests/test_fleet_lane.py`, `docs/test-lane.md` and
  `docs/declared-behaviour.md`. `fleet-plan lint` refuses a plan-id edge to
  a plan not on `main`, and 0100 creates no new path a `path:` edge could
  name, so the hold is the PR title.
- **Ordering with the other plans:**
  - 0101 (#654) edits `bin/fleet-lane` after this plan and holds on it.
  - 0103 reads this plan's document and holds on it.
  - 0104 (#655) holds on all of them.
  - `docs/declared-behaviour.md` is also leased by 0094 (#634, open). The
    owner serialises that overlap at merge.
- ADR-0006 §3–§8, ADR-0014 §1–§2 and §6, ADR-0005 rule 2, ADR-0001 §1.
- Plan 0070 (the lane, D1 step 6's order), plan 0100 (`lane_run`, exit 75),
  plan 0104 D4 (the steward's call), parked note 0016 §3.
- `bin/fleet-lane`: `RunLog` (~line 413), `build_pr_body` (~636),
  `CONFINE_ROOT` (128), `validate_schema` (319), the preamble (~150).
- `bin/fleetlib.py`: `agent_roles`, `agent_accounts`, `add_worktree`, and
  `store_path` (~700–860).
- `bin/fleetforge.py`: `get_pull`, `list_pulls` and `list_reviews`.
  `bin/fleet-stalled:308` is the existing `commit_id` vs head comparison.
- eunomia#653: the first lane PR, its body and its file.
