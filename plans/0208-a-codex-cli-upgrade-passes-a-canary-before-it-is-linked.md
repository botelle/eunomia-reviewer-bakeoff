---
id: 0208-a-codex-cli-upgrade-passes-a-canary-before-it-is-linked
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-cli-canary", "tests/test_fleet_cli_canary.py", "config/cli-canary.json", "docs/cli-upgrades.md", "docs/declared-behaviour.md", "plans/0208-a-codex-cli-upgrade-passes-a-canary-before-it-is-linked.md"]
depends_on: []
---

# A Codex CLI upgrade passes a canary before it is linked

## 1. Goal

A new codex-cli version is installed next to the current one and checked by
`bin/fleet-cli-canary` against everything the fleet asks of it: its flags, its
start-up inside every fleet sandbox profile, and one real test lane. It
becomes `/opt/homebrew/bin/codex` only after it passes and the owner relinks.

## 2. Deliverables

**D1. `bin/fleet-cli-canary codex --candidate <path>`.** `<path>` is an
executable codex binary that is not the one `CODEX_BIN` resolves to, for
example `/opt/homebrew/Caskroom/codex/0.166.0/bin/codex`. Steps, in order,
stopping at the first failure:

1. **Version.** Read `--version` from the candidate and from the linked
   CLI. Refuse with exit 2 if they are the same file or report the same
   version. The one exception is `--startup-only` (below).
2. **Flags.** The flags are the tokens that follow `CODEX_BIN` in each codex
   runner template (`RUNNERS` entries whose argv contains `CODEX_BIN`: the
   tester argv and `writer_argv`) and start with `-`. A bare `-` (stdin) is not
   a flag, and neither are `sandbox-exec`'s `-f`/`-D`. Each must appear as a
   whole token in `<candidate> exec --help`, never as a substring. Read the
   templates from the orchestrator module, never from a copied list. A
   missing flag fails, and the report names it.
3. **Start-up, in each profile.** Run the candidate with a one-line prompt
   ("Reply with the single word ok."). Use the tester argv's flags **minus
   `--output-schema <schema>` and `-o <out>`**: with a schema, codex's final
   message is a JSON document, never the bare `ok`. Step 4 exercises the
   schema. Run once inside each profile:
   - `config/codex-tester.sb` (lanes);
   - the installed reviewer profile `/usr/local/libexec/fleet/share/codex-review.sb`;
   - no outer profile, as the writer runs.

   Use the same `-D LANE=` (a fresh `mkdtemp`) and `-D CODEX_HOME=` parameters
   `fleet-lane` fills. Pass means the JSON stream has an `agent_message` whose
   text, stripped, is `ok`, and no `turn.failed` follows it. Fail records the
   first `error`/`turn.failed` line, cut to 240 characters and run through the
   orchestrator's `redact_transcript`.

   **The reviewer-profile run.** It runs as the operator (uid 501) with the
   operator's `~/.codex`, not as the reviewer uid. It proves the profile's
   rules admit the candidate. It does not prove a review as uid 502 starts:
   that check stays the owner's step in talos `reviewer-uid/README.md` §8.
   Before running, read the installed profile's parameter names and its write
   rules. Refuse that run (report it as `skipped`, with the reason) if the
   profile does not take `LANE` and `CODEX_HOME`, or does not allow writing
   `CODEX_HOME/auth.json`. Running a confined codex against the real login
   with `auth.json` read-only strands the owner's refresh token
   (`config/codex-tester.sb` header, `refresh_token_reused`). The call needs a
   call-site comment naming operator/talos, `reviewer-uid/codex-review.sb` and
   `dispatch-review.py` `REVIEWER_UID_PROFILES`, with the talos commit it was
   read at.

   **`--startup-only`.** Runs steps 2 and 3 alone, and is allowed on the
   linked CLI. That is the positive control: a known-good CLI must pass it.
4. **A real lane.** Build the prompt `fleet-lane` would build for the fixed
   plan and sha in `config/cli-canary.json`, using `build_bundle` and
   `build_prompt` from `bin/fleet-lane`, loaded the way its tests load it.
   Check out the sha with `git archive` into a `mkdtemp`, never a worktree.
   Spawn it through the sub-codex adapter with the candidate swapped for
   `CODEX_BIN`, with `spawn_lane` and the adapter's own `parse` and `usage`.
   Open no branch, PR or lease, and write no `fleet.db` row. Pass means the
   result parses, names at least one test file, and input tokens are within
   ±50% of the baseline in `config/cli-canary.json`.

Output: a JSON report at `<work root>/canary/codex/<version>.json` holding each
step's outcome, the usage, and the elapsed time, plus a one-line summary on
stdout. Exit 0 if every step passes, 1 if any fails, 2 on a usage error.
A pass or a fail sends one page through the orchestrator's `notify`, with the
version and the failed step.

The linked CLI is read from `CODEX_BIN`. Tests point it elsewhere with
`FLEET_CANARY_LINKED_CODEX`, an override the canary honours and nothing else
reads.

**D2. `config/cli-canary.json`.** The fixed lane input
(`plan: 0202-every-catalog-model-has-a-runner`, `sha:
9b8abe497917bca97ccfee91e274be9316babac3`) and the baseline measured on codex-cli 0.153.4,
gpt-6-astra, 2026-11-05: 46,623 input tokens, 898 output, one test file. The
implementer re-measures the baseline on the linked CLI and records that
instead if it differs.

**D3. `docs/cli-upgrades.md`.** The procedure and the cadence:

- **Take codex out of Homebrew first, once.** Today brew holds a receipt for
  the codex cask (`Caskroom/codex/.metadata/`) that names 0.166.0. Any
  `brew upgrade`, including one run for an unrelated formula, would install
  the next codex, relink `/opt/homebrew/bin/codex` with no canary, and delete
  the version brew thinks is old, which is the rollback copy. The doc gives
  the one-time steps:
  1. copy the installed version directories aside;
  2. `brew uninstall --cask codex`;
  3. restore the directories to `/opt/homebrew/Caskroom/codex/<version>/`.
     Both sandbox profiles allow reads under that path, so it stays.
  4. recreate the symlink;
  5. check that `brew list --cask` does not list codex and that
     `codex --version` is unchanged.

  If brew ever lists codex again, the next `brew upgrade` will relink it, so
  the canary report records `brew list --cask` and warns when codex is there.
- Weekly, the owner checks for a new codex release on the GitHub releases
  page.
- Install it side by side: download the release tarball, check its sha256
  against the release, and unpack it to
  `/opt/homebrew/Caskroom/codex/<version>/`. 2026-11-05: `brew upgrade` linked
  0.166 straight in, and every confined Codex run failed at start-up.
- Run the canary, and relink only after a pass, by repointing the
  `/opt/homebrew/bin/codex` symlink.
- Roll back by pointing the symlink at the previous version, which stays
  installed until the next upgrade passes.
- Upgrade sooner for a model the fleet wants or a security fix. Otherwise, a
  week of no change is fine.

**D4. `docs/declared-behaviour.md`.** An entry for `fleet-cli-canary`
covering its arguments, exit codes, report path and the "never relinks"
property, so a test lane can test it from outside.

**D5. `tests/test_fleet_cli_canary.py`,** with a fake codex script and no
network. Cover:

- the same-version refusal (exit 2);
- a missing flag fails step 2 and names it;
- an `ok` stream passes step 3, and a `turn.failed` stream fails it with the
  redacted line;
- step 3's argv carries neither `--output-schema` nor `-o`, and a schema-shaped
  reply (a JSON object) does not count as `ok`;
- the reviewer-profile run is `skipped` when a fixture profile grants no
  write to `CODEX_HOME/auth.json`;
- `--startup-only` runs on the linked CLI without the step 1 refusal;
- the canary never writes outside its report directory and a `mkdtemp`;
- `/opt/homebrew/bin/codex` is never touched: run with `CODEX_BIN` pointed at
  a symlink in `tmp_path`, and assert the link target is unchanged.

## 3. Boundaries

- **Never relink, install, upgrade or download a CLI** because choosing the
  fleet's CLI is the owner's call. A download is also new code entering the
  host, so a person checks it against the release. The canary reads a binary
  that is already there and reports.
- **Never post, push or open a PR from the canary** because it measures the
  candidate. A real lane that opened a PR would put tests on the forge from an
  unlinked CLI.
- **Do not run a review through `dispatch-review.py`** because talos resolves
  the codex binary itself and cannot be pointed at an unlinked candidate
  without a talos change. The start-up step under the installed reviewer
  profile covers the failure that actually happened. A full review can be a
  talos plan later.
- **Do not add other CLIs (claude, antigravity, muse) yet**, because only
  codex's needs have been measured. Keep the first argument (`codex`) so
  another CLI is an addition, not a rewrite.
- **Do not schedule it.** A weekly LaunchAgent is a plist on the host, which
  is the owner's step. The doc states the cadence, and the owner runs the
  canary.
- **Spend per run is three one-line turns (step 3) and one Codex lane (about
  47,000 input tokens, step 4), and nothing more,** because those are what
  measure start-up and real work. Do not add another model call without
  saying what it measures that these do not.

## 4. Definition of done

- `python3 -m pytest tests/test_fleet_cli_canary.py` passes, and
  `tests/test_fleet_style.py` stays green.
- On opshost, `bin/fleet-cli-canary codex --candidate
  /opt/homebrew/Caskroom/codex/0.166.0/bin/codex` runs to a report. Before
  plan 0207 (and talos plan 0052, installed) it fails at step 3 with `Failed to
  synchronize managed preferences`. That is the failure it exists to catch.
  Paste the summary line into the PR body.
- `bin/fleet-cli-canary codex --startup-only --candidate /opt/homebrew/bin/codex`
  (the linked 0.153.4) passes step 3 in the tester and writer modes. This is
  the positive control. Without it, a step 3 that fails every CLI would look
  the same as one that works.
- `ls -l /opt/homebrew/bin/codex` names the same target before and after the
  run.

## 5. Handoff

In the PR body, say whether the baseline was re-measured, and paste the
report's step outcomes for 0.166.0.

## 6. Resources

- `bin/fleet-lane` (`build_bundle`, `build_prompt`, `spawn_lane`,
  `build_adapters`), `bin/orchestrator` (`RUNNERS`, `CODEX_BIN`, `notify`,
  `redact_transcript`).
- Plan 0207 and operator/talos plan 0052: the profile changes 0.166 needs.
- operator/talos `reviewer-uid/README.md` §8.1: where the reviewer profile is
  installed.
