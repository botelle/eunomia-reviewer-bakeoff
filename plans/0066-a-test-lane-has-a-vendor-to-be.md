---
id: 0066-a-test-lane-has-a-vendor-to-be
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/orchestrator"
  - "bin/fleet-models"
  - "docs/per-repo-models.md"
  - "tests/test_vendor_runners.py"
  - "tests/test_orchestrator_session.py"
  - "plans/0066-a-test-lane-has-a-vendor-to-be.md"
depends_on:
  - "path:tests/test_reviewer_runner.py"
---

# Antigravity and Codex become runners a repo can name for its testers

## 1. Goal

`fleet-models set <repo> tester sub-antigravity` and
`fleet-models set <repo> tester 2 sub-codex` both work, and the runners they name
are constrained so a test lane cannot read the code it is testing.

## 2. Deliverables

**Amended 2026-09-22** against the four MEDIUMs review 2026-09-21 deferred to
#486 and the findings of the amendment's own two reviews (#512, #514), with
what was measured on opshost — antigravity 1.2.7 at the first measurement and
**1.2.8** an hour later (the binary auto-updates; ADR-0006 measured 1.1.27,
and the manual check records whatever version it ran on), codex-cli 0.153.4:

- `antigravity --print` refuses a prompt not attached to the flag
  (`Error: --print took "--output-format" as its prompt`), and `--print=`
  with text piped on stdin refuses too (`Error: empty prompt`). The only stdin
  path is `--input-format stream-json`, which **requires**
  `--output-format stream-json` (`Error: --input-format stream-json requires
  --output-format stream-json`).
- The stdin message shape, measured with a real request: one line,
  `{"event":"user","message":{"role":"user","content":"<prompt>"}}`. Other
  events are ignored with a warning; a `user` event without `message` is an
  error. The reply is the line whose `event` is `result`, with `status`,
  `response`, `num_turns` and `usage`; `--json-schema` applies to that final
  result.
- `HOME` redirected to an empty directory yields `Error: authentication
  required`, so antigravity's config directory follows `HOME`. That proves
  auth follows it; whether `settings.json` (where `permissions.allow` lives)
  does is **not yet measured** and is the first item of the manual check.
- `codex exec`: `--output-schema <FILE>` is the **input** — "a JSON Schema
  file describing the model's final response shape"; the result lands where
  `-o, --output-last-message <FILE>` says. `--ignore-user-config` means "do
  not load `$CODEX_HOME/config.toml`; auth still uses `CODEX_HOME`", which is
  exactly the split wanted. `--strict-config` only checks a loaded
  `config.toml` and is a no-op beside `--ignore-user-config`. Its argv surface
  carries more ways to widen a run than any list here would stay ahead of
  (`--dangerously-bypass-*`, `-s`, `-c`, `--enable/--disable`, `--profile`,
  `--add-dir`, `-C`, …), which is why D4b does not enumerate them.

### All three CLIs are installed and authenticated. None is reachable.

Measured 2026-09-21, corrected 2026-09-22:

| cli | path | non-interactive | prompt on stdin | constraint | structured output | config dir | auth on this machine |
|---|---|---|---|---|---|---|---|
| **`antigravity`** 1.2.7 | `/opt/homebrew/bin/antigravity` | `--print=` | `--input-format stream-json` + `--output-format stream-json`, one `{"event":"user","message":{…}}` line; text mode cannot read stdin | `--mode plan`, `--sandbox` | `--json-schema` (final result) | `$HOME/.gemini/` | `~/.gemini/oauth_creds.json`, `google_accounts.json` |
| **`codex`** 0.153.4 | `/opt/homebrew/bin/codex` | `exec` | yes ("instructions are read from stdin") | `-s read-only`, `--skip-git-repo-check`, `--ignore-user-config` | `--output-schema <FILE>` (input) + `-o <FILE>` (where the last message lands) | `$CODEX_HOME` (default `~/.codex/`) | `~/.codex/auth.json` |
| `gemini` | `/opt/homebrew/bin/gemini` | `-p/--prompt` | — | `--approval-mode plan` | — | `~/.gemini/` | `google_accounts.json` |

**Antigravity and Codex are the two the owner actually ran** in the 2026-09-07
session that produced executable tests, three real service defects and a
four-disagreement convergence. `antigravity` is Google's replacement for
`gemini`, so `gemini` is the legacy entry, not the forward one.

`RUNNERS` holds four entries, all Claude or unwired, so ADR-0006's two named
vendors exist on the machine and cannot be selected. The `tester` position takes
any runner in the registry and the registry has none of them.

**D1 — `sub-antigravity` and `sub-codex` in `RUNNERS`**, with **absolute
paths**.

*Not a style preference.* launchd gives `/usr/bin:/bin:/usr/sbin:/sbin` — no
`/opt/homebrew/bin` — and this fleet has already recorded the failure:
`runner 'sub-sonnet' needs 'claude', which is not on PATH on this host —
refusing to spawn`. A bare `gemini` in the registry fails the same way, at
dispatch, on a repo nobody is watching.

**D2 — each carries its vendor's own prompt contract, on stdin, verified per
runner.** `run_implementer`'s invariant is that the prompt goes in on stdin,
verbatim, never in argv — argv is world-readable in `ps` and the prompt is the
whole bundle. `codex exec` reads it from stdin natively. `antigravity --print`
does **not**: the prompt must be attached to the flag, which puts it in argv,
so `sub-antigravity`'s argv is `--print= --input-format stream-json
--output-format stream-json …` and the prompt is written to stdin as the
measured line `{"event":"user","message":{"role":"user","content":<prompt>}}`.
The reply is the `result` event line, not plain text, so the wrapper that
reads a lane's output has two shapes to read — the file codex writes at
`-o <FILE>` (shaped by `--output-schema`) and the `response` field of
antigravity's `result` event — and the plan names that now rather than
pretending one flag makes them alike. `tests/test_vendor_runners.py` pins the
wrapping function against the measured line and the `result` reader against
a recorded sample that includes an interleaved non-JSON stderr line (the CLI
prints warnings there; a reader that assumes every line is JSON breaks on the
first one). A runner that spawns and does something else is
worse than one that refuses; `local-qwen` is `unwired` for exactly this
reason.

**D3 — `family` per vendor** (`google`, `openai`), the field plan 0065 adds, so
policy can be expressed against a vendor rather than a name. `sub-antigravity`
and a future `sub-gemini` share `google`: they are one vendor's quota and one
account, and a rule that lets a repo run both as "two vendors" would defeat
ADR-0006 §3's disagreement argument.

**D4 — each runner pins its constraint flags**: `codex exec -s read-only
--skip-git-repo-check`, `antigravity --mode plan --sandbox`. Not optional, not
configurable per repo.

`--skip-git-repo-check` is required because D5 puts the cwd outside every
repository and `codex exec` refuses to start there without it — the constraint
and the invocation have to agree, or the lane never runs.

**D4b — the argv is an allowlist, and the operator's config is kept out by
the one mechanism each CLI actually has.** Two revisions of this plan tried
to enumerate each CLI's escape hatches and each review found more; a denylist
of flags is the wrong shape for a surface the vendor grows. So the rule is:
**a vendor runner's argv is a pinned literal tuple, and the test asserts
equality with that tuple** — not the presence of good flags or the absence of
bad ones. Anything not in the tuple is absent by construction, which is the
same property ADR-0006 §2 gives the bundle. The registry never carries
`--dangerously-skip-permissions`, and the existing code-wide assertion in
`test_no_runner_may_skip_permissions_and_every_one_names_its_mode` keeps
saying so.

- *codex*: `--ignore-user-config` keeps `~/.codex/config.toml` out while auth
  still resolves under `CODEX_HOME`, which is the split wanted; nothing is
  copied or relocated. `--strict-config` is not pinned: it inspects a
  `config.toml` that is not loaded.
- *antigravity* has no flag that ignores its settings, and relocating its
  config directory means relocating its auth (measured: `HOME` redirected →
  `authentication required`). An earlier revision proposed a fleet-owned
  `HOME` with symlinks to the operator's auth files; that puts a credential
  path in the fleet's hands and breaks silently the first time the CLI
  rewrites a token file atomically, replacing the symlink with a copy. So no
  relocation. The control is a **spawn precondition**: `sub-antigravity`
  declares `settings_must_not_grant=("~/.gemini/settings.json",)`, and the
  spawn refuses when that file carries a `permissions.allow` entry or a
  `hooks` block — the two ways an operator setting could widen a headless
  run. The check is a read of one JSON file before the process starts; it is
  a check, not a pin, and the plan says so. Headless default-deny plus
  `--sandbox` remain the controls the run stands on, re-measured by the
  manual check on the installed version.

**D4a — both lanes return schema-enforced output, in two shapes.**
`antigravity --json-schema` applies to the final `result` event of a
stream-json run; `codex exec --output-schema <FILE>` takes the schema and
`-o <FILE>` says where the last message lands (the first revision said codex
had no equivalent, and the second read the schema file as the output; both
from `--help` reads). One schema for both, two readers in the wrapper: the
`result` line for antigravity, the `-o` file for codex. A test lane returns
file content, and a schema-enforced result is the difference between parsing
a model's prose and reading a field.

**D5 — blindness comes from the workspace, not the flag.** A tester runs with
**no repository on disk and a cwd outside every work root** — see §3.

**D6 — `docs/per-repo-models.md`** and **D7 — `tests/test_vendor_runners.py`**.

**D8 — the registry-wide Claude-flag assertions are scoped to the Claude CLI.**
`tests/test_orchestrator_session.py::test_no_runner_may_skip_permissions_and_every_one_names_its_mode`
asserts every runner with an argv carries `--permission-mode` and
`--allowedTools`, which are Claude flags. With two non-Claude runners in the
registry that loop fails, so the file is in this plan's lane: the
`--permission-mode` / `--allowedTools` / `WebFetch` / `Task` assertions apply
to runners whose `argv[0]` basename is `claude` — the property the flags
belong to; plan 0065's family values are `claude`, `fable` and `qwen`, and
scoping on a family name would silently assert on nothing if a value moved —
while the escape-hatch absence (D4b's full set) stays registry-wide and
code-wide. The test keeps its name, because its docstring is still true.

## 3. Boundaries

**`read-only` is not blind, and this is the boundary the whole plan turns on.**
*Why it matters:* `codex -s read-only` and `gemini --approval-mode plan` stop a
lane *writing*. They do nothing to stop it **reading the implementation it is
supposed to be testing** — which is the entire property ADR-0006 exists to
protect. It is not hypothetical: in the 2026-09-07 run, *"Antigravity tried to
`read_file` — because the pytest output contains absolute repo paths, which
tempted it to open the source. The denial actually protected blindness."*
Blindness is achieved by **not giving the lane the repository**, and the sandbox
flag is the second line, not the first.

**A tester is spawned with no `--add-dir` and a cwd outside every work root —
and for Codex that is still not enough.** *Why it matters:* ADR-0006 §6 is
explicit that the Codex lane needs isolation **outside the CLI**, because
`-s read-only` confines writes and not reads, and a cwd is a starting point
rather than a boundary. §6 records this as a repeated mistake: *"a guarantee
inherited from a gateway that structurally had no shell, then `--allowed-tools`,
which is a permission allowlist, then a read-only sandbox mode that does not
confine reads. Each read as architectural and none was."*

So `sub-codex` ships with a non-empty `unwired=` naming the missing isolation,
exactly as `local-qwen` does: registered, selectable in configuration, and a hard
stop at spawn until that isolation exists. The 2026-09-07 run also had to scrub
absolute paths out of pytest output before handing it back, because the paths
alone were enough to tempt a read.

**These runners spend the owner's personal subscriptions.** *Why it matters:*
`~/.codex/auth.json` and `~/.gemini/google_accounts.json` are his logins, not
service credentials — so a looping tester bills a human's quota, on a plan with
no per-run cap, and the failure mode is a quota exhausted rather than an error.
`fleet-secret`'s rule that credentials ride pipes does not cover this: nothing
is being passed, the CLI already holds it.

**ADR-0006 §7 still gates them.** *Why it matters:* both are cloud backends, so
only a `zone: public` plan may reach them, and anything else resolves local or
refuses. Adding a vendor does not widen that; the DoD asserts a `zone: private`
plan cannot select either.

**`gemini` is not added, and the reason is that it does not work.** *Why it
matters:* ADR-0006 §6 measured it — *"`gemini-cli` 0.58.0 authenticates and then
refuses with `reasonCode: 'UNSUPPORTED_CLIENT'`, `tierName: 'Gemini Code Assist
for individuals'` — Google has withdrawn that client for individuals and directs
them to Antigravity."* There is no subscription path through it, and the
alternative is an API key, which §1's premise rejects.

*An earlier revision of this plan said gemini "works and its flags are
equivalent", citing a measurement dated 2026-09-21.* **That measurement was a
`--help` read.** §6 demands a measurement rather than a flag for exactly this
reason, and lists three prior revisions of itself that named something which did
not do what it appeared to. A flag table proves flags exist; it proves nothing
about an authenticated run.

Were it ever to work it would share `family = google` with `antigravity` — one
account, one quota — and two lanes on one account can agree for reasons that
have nothing to do with the specification.

*An earlier revision of this plan excluded `antigravity` instead*, calling its
CLI "workspace-shaped" — read from the first six lines of its `--help`, which
list `--add-dir` and `--continue` and stop before `--print`. It has
prompt-and-exit, a plan mode, a sandbox and schema-enforced output: it is the
better-suited of the two, and it is the one that was actually used.

**A `tester` row is recorded and not yet read.** *Why it matters:* nothing
dispatches a test lane today — ADR-0006 §1's read path is plan 0013's unbuilt
half. Configuring two testers will change nothing about what runs, and the docs
must say so or the first person to set one waits for a lane that was never
coming.

## 4. Definition of done

- `fleet-models set operator/eunomia tester sub-antigravity` then
  `… tester 2 sub-codex` both succeed and read back in ordinal order.
  **One `[ordinal] runner` pair per call** — the usage string reads as repeatable
  and the parser is not, which an earlier revision of this plan got wrong in its
  own Goal.
- Every runner's argv[0] is an **absolute path**, asserted across the whole
  registry so the next entry cannot reintroduce the bare-name failure.
  **Existence is asserted only on a host that has the binary** — `cihost-linux`
  has neither, and a suite requiring them turns a missing CLI on a runner into a
  red build about something else.
- **Resolution, not spawning.** Each runner's argv[0] resolves under an
  environment whose `PATH` is `/usr/bin:/bin:/usr/sbin:/sbin` — the launchd case
  that has already failed here — **without executing it**. A test that really
  spawned would bill the owner's personal subscription on every run and fail on
  the CI runners, which have neither binary.
- A **manual** check, run once on opshost and recorded in the handoff with the
  CLI versions it ran on: (1) each runner answers a trivial prompt through
  its stdin path and its result is read by the wrapper's reader; (2)
  antigravity's headless default-deny is re-measured on the installed version
  with and without `--sandbox`, control run included; (3) with a
  `permissions.allow` entry placed in the operator's `settings.json`, the
  spawn precondition refuses, and with it removed the run proceeds. It is
  deliberately not part of the suite.
- Each vendor runner's argv **equals** its pinned literal tuple — for
  `sub-codex`: `exec -s read-only --skip-git-repo-check --ignore-user-config
  --output-schema <schema> -o <out>`; for `sub-antigravity`: `--print=
  --input-format stream-json --output-format stream-json --mode plan --sandbox
  --json-schema <schema>` — asserted by equality, so no flag outside the tuple
  can be present. The two placeholders are filled by the spawn, never by
  configuration.
- `sub-antigravity` declares `settings_must_not_grant`, and a spawn against a
  fixture `settings.json` carrying `permissions.allow` (and, separately, a
  `hooks` block) is refused with the file and key named; a fixture without
  either passes the check. Every other runner's is empty.
- The stdin line for `sub-antigravity` is pinned by a test on the wrapping
  function against `{"event":"user","message":{"role":"user","content":…}}`,
  and the `result`-event reader is pinned against a recorded sample line.
- `tests/test_orchestrator_session.py` passes with the two vendor runners
  present: the Claude-flag assertions are family-scoped, the
  `--dangerously-skip-permissions` assertions are not.
- A runner **that declares constraint flags** and is missing one is refused at
  read. The rule is per runner, not per position — `sub-fable` from plan 0065
  declares none and must not be refused by a literal reading of this bullet.
- `sub-codex` carries a non-empty `unwired=` naming the outside-CLI isolation
  ADR-0006 §6 requires, and reaching it is a hard stop — asserted.
- No runner's argv contains `--dangerously-skip-permissions`, asserted across the
  whole registry.
- A `zone: private` plan cannot resolve either runner — asserted, ADR-0006 §7.
- `sub-antigravity`'s argv carries **no `--add-dir`**, asserted on the registry
  entry. *The cwd rule is stated in `docs/per-repo-models.md` and asserted only
  once a tester spawn path exists* — there is no tester spawn constructor today,
  and a definition-of-done bullet about a call site this plan does not build is
  one that cannot be satisfied.
- `docs/per-repo-models.md` states that `tester` rows are recorded and not yet
  read, and names plan 0013's unbuilt half as what would change that.
- `python3 -m pytest tests/test_vendor_runners.py -q` passes.

## 5. Handoff

Record what each vendor's CLI actually does when handed a prompt and no
repository. The 2026-09-07 run gave them a bundle as content and they wrote
executable tests from it; whether they do that from a bare prompt through these
argv shapes is the thing this plan assumes and does not prove.

Record whether the subscription held. Two vendors on the owner's personal logins
is the first time this fleet spends outside the Anthropic quota, and the shape
of that bill is the input to whether service credentials are needed before the
lanes actually dispatch.

## 6. Resources

- [ADR-0006](../docs/adr/0006-blackbox-test-lanes.md) §3 (one or more vendors),
  §5–6 (the models hold nothing), §7 (the zone allowlist)
- `docs/plans-need-parsing/0016-independent-test-lane.md` — the shelved plan
  whose vendors these are
- `plans/0065-a-reviewer-is-configurable-and-always-fable.md` — `Runner.family`,
  which D3 uses
- `bin/orchestrator` `RUNNERS`, and `local-qwen`'s `unwired=` — the precedent for
  declaring a runner that exists and cannot be reached
