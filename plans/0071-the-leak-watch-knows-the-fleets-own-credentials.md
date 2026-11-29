---
id: 0071-the-leak-watch-knows-the-fleets-own-credentials
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No SPEC section moves, no event type, no lease shape. Principle 6 already binds every byte this watcher writes; this changes which shapes it recognises and where the list lives."
paths:
  - "bin/fleet-leak-watch"
  - "bin/fleetlib.py"
  - "config/secret-patterns.conf"
  - "tests/test_secret_guard.py"
  - "docs/secret-guard.md"
  - "plans/0071-the-leak-watch-knows-the-fleets-own-credentials.md"
depends_on: []
---

# The leak watch knows the fleet's own credentials

## 1. Goal

One versioned list of credential shapes feeds both the CR content gate and the
transcript watcher, it carries the families the fleet actually issues to itself,
and each new family has been seen paging exactly once against a live transcript.

## 2. Deliverables

### What is true on `main` today, measured 2026-09-22

`bin/fleet-leak-watch` runs from launchd on opshost every 120 s over new bytes of
`~/.claude/projects/**`, with `FLEET_NTFY_URL` set. Its always-on `FINDINGS`
list is six rows: `github-pat`, `slack-token`, `openai-key`
(`\bsk-[A-Za-z0-9_-]{20,}`), `jwt-or-tunnel`, `private-key`, `aws-key`.
`PARANOID_FINDINGS` (`assignment`, `long-hex`) is off by default.

`config/secret-patterns.conf` carries seven `content` rows. **They are not the
guard's.** `bin/fleet-secret-guard` reads `path` and `cmd` and ignores `content`
(its `_KINDS` comment says so); the only reader of the `content` rows is
`fleetlib._content_rules`, called by `validate_cr`. So the fleet has two
credential-shape lists with two separate parsers and two different consumers,
and they already disagree.

Measured divergence, 2026-09-22, by running each regex against a synthetic token
of the right shape:

| family | watcher `FINDINGS` | conf `content` |
|---|---|---|
| `sk-ant-api03-...`, `sk-ant-oat01-...` | matches | **does not match** |
| `gho_`, `ghu_`, `ghs_`, `ghr_` | matches | **does not match** |
| `hvs.` OpenBao service token | **no rule** | matches |

The conf's `openai-key` is `\bsk-(?:proj-)?[A-Za-z0-9_]{20,}`: the run after
`sk-` is dashless, so it stops at the hyphen in `sk-ant-` and never reaches 20
characters. The conf's `github-pat` is `ghp_|github_pat_` only. This matters for
the direction of the merge: unifying on the conf's rows as written would
**remove** Anthropic-key and `gho_` coverage from the watcher. Anthropic API
keys and Claude OAuth tokens are production credentials on this fleet
(owner, 2026-09-22), so a change that quietly drops them is a regression wearing
the shape of a cleanup.

Corpus baseline, `fleet-leak-watch --dry-run` on opshost, 2026-09-22:
**2133 files, 63 always-on shape hits, 23 synthetic suppressed**, 59 s wall.
The 855-file / ~10-hit figures in the module docstring were measured on
2026-09-10 and are stale; the docstring says so as of this plan.

### D1. One list, one parser, a tier column

Add a fourth tab-separated column to `content` rows: `always` or `paranoid`.
Teach `fleetlib._content_rules` to return it, and have `bin/fleet-leak-watch`
build `FINDINGS` and `PARANOID_FINDINGS` from that call instead of from two
literals. Rows with no fourth column read as `always`, so the file stays
parseable by an older reader and the existing seven rows need no edit to keep
working.

`fleetlib._content_rules` is the parser to extend, **not**
`fleet-secret-guard._rules`. The guard's parser raises `_ConfDefect` when the
conf has zero `path` or zero `cmd` rows, which is correct for a hook that fails
closed and wrong for a 120 s watcher: a conf defect would take the watcher out
of service on a condition that has nothing to do with the rows it reads.
`_content_rules` already fails loud on the defects that do concern it.

`bin/fleet-secret-guard` is in this plan's lease for one reason only: if
extending the conf's column count breaks its `line.split("\t", 2)`, the guard
must be fixed in the same commit, because a conf the guard cannot parse blocks
every `Bash`, `Read` and `Grep` in the fleet. `split("\t", 2)` keeps a fourth
column inside the third field, which would make every regex fail to compile and
brick the guard, so this is a real edit and not a hypothetical. If the guard
needs no change after all, say so in the handoff and drop the file from the
lease before the work PR.

### D2. The rows, each with a measured hit count

Measured 2026-09-22 against the same 2133-file corpus, counting one hit per line
per rule and applying `_synthetic()` exactly as `_scan_file` does:

| proposed row | regex measured | hits | distinct | files | tier |
|---|---|---|---|---|---|
| `bao-token` | `\bhvs\.[A-Za-z0-9]{20,}` | 8 | 6 | 5 | always |
| `bao-legacy` | `\bs\.[A-Za-z0-9]{24,}` | 8 | 4 | 7 | always |
| `anthropic-key` | `\bsk-ant-(?:api\|oat\|admin)[0-9]{2}-[A-Za-z0-9_-]{20,}` | 2 | 2 | 2 | always |
| `cf-tunnel` | `\beyJ[A-Za-z0-9_-]{10,}={0,2}(?![A-Za-z0-9_.-])` | 15 | 7 | 12 | always |
| `forgejo-pat` (context) | `(?i)(?:authorization:\s*token\s+\|token=\|forgejo[^\n]{0,40}\|git\.operator\.org[^\n]{0,40})\b[0-9a-f]{40}\b` | 18 | 15 | 16 | always |
| `angelia-token` (context) | `(?i)"token"\s*:\s*"[A-Za-z0-9_-]{43}"\|ANGELIA_(?:APPS\|TOKEN)\s*[:=]\s*\S{8,}` | 48 | 10 | 35 | paranoid unless triage clears it |
| bare 40-hex, for comparison | `(?<![A-Fa-f0-9])[0-9a-f]{40}(?![A-Fa-f0-9])` | **2013** | 1237 | 932 | **not a row** |
| bare 43-char urlsafe, for comparison | `(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])` | **1222** | 209 | 482 | **not a row** |
| `twilio-sid` | `\bAC[0-9a-f]{32}\b` | 2 | 1 | 2 | **not a row** |

Four findings that decide the shape of this work:

1. **Cloudflare tunnel tokens are not covered today.** A `cloudflared` token is
   base64 of a JSON object with no `.` in it; `jwt-or-tunnel` requires a literal
   dot after the `eyJ` run and does not match. Verified 2026-09-22 by
   base64-encoding a JSON object of the right shape and running both the
   watcher's and the conf's `jwt-or-tunnel` against it: both false. This was
   assumed covered and is not.
2. **Anthropic keys are already covered in the watcher** by `openai-key`, and
   are not covered in the conf. The `anthropic-key` row is worth adding anyway,
   because a named row survives a future tightening of `openai-key` and because
   the alert then says which credential to rotate.
3. **A bare Forgejo PAT is unreachable.** 40 hex with no prefix is every git
   SHA: 2013 hits over 932 files. The conf header already records this as a
   deliberate non-rule, and that decision stands. A context-cued rule reaches 18
   hits and is the only version worth shipping. `long-hex` stays paranoid.
4. **A bare angelia token is unreachable.**
   `~/bin/seed-angelia-app.sh` mints it as `secrets.token_urlsafe(32)`, which is
   43 characters of `[A-Za-z0-9_-]` with no prefix and no structure. The bare
   shape costs 1222 hits; only a context cue is shippable, and the cue measured
   here is still 48 hits over 35 files, so triage it before choosing its tier.
5. **Twilio is out of scope and the plan says why rather than leaving a gap
   unexplained.** `AC...` and `SK...` are SIDs, not secrets. The auth token is 32
   hex with no prefix, which is the 40-hex problem one notch worse. Record this
   in `docs/secret-guard.md` as a known-unreachable family rather than shipping a
   row that pages on nothing.

Any row not listed as `always` above ships `paranoid`. A row whose triaged
false-hit count is above roughly five goes `paranoid` or gains a context cue;
record the count and the decision in the same commit.

### D3. A fixture per family in `tests/test_secret_guard.py`

For each family added in D2, a synthetic token of the correct shape that
`_synthetic()` does **not** suppress, asserting the watcher alerts on first
sight and does not alert on a second run over the same file.

`_synthetic()` suppresses a value of 16 or more characters when it has five or
fewer distinct characters, or when one character is 60 % or more of its length.
Measured 2026-09-22: `"s." + "A" * 30` is suppressed, and a random-alphabet
token of each proposed shape is not. Generate fixtures with a mixed alphabet and
assert `_synthetic(fixture) is False` in the test itself, so a future tightening
of `_synthetic` fails the test instead of silently muting a family.

### D4. `docs/secret-guard.md` gains a families table

Family, regex name, tier, and for the two unreachable families the reason.
Correct two statements in that file at the same time: the watcher's shape list
is no longer a literal in `bin/fleet-leak-watch`, and the stale corpus figures.

## 3. Boundaries

- **Never quote a transcript, or any matched value, into an alert, the log, the
  page ledger or the state file.** `FLEET_NTFY_URL` is an ntfy.sh topic, which is
  a public relay: anyone who learns the topic reads every message. The existing
  code already carries this (`_alert` sends rule plus location, `_finding_key`
  hashes the match), and the temptation this plan creates is new, because the
  obvious way to triage 48 angelia-cue hits is to print them. Triage by counts,
  by distinct-value counts and by file path, never by value. The measurement
  script for D2 must print no matched text either.
- **Do not promote `long-hex` or `assignment` to the always-on tier.** Measured
  2026-09-22, a bare 40-hex rule is 2013 hits over 932 files. A monitor that
  pages a thousand times gets muted, and a muted monitor is exactly the
  un-validated check PROVENANCE §8.3 forbids relying on. The same reasoning
  applies to every new row: the tier is a measurement result, not a preference.
- **Do not unify the two lists by making the conf's regexes authoritative
  as written.** Measured above: the conf's `openai-key` misses `sk-ant-` and its
  `github-pat` misses `gho_`. The watcher's rows are the wider ones. Widen the
  conf rows to the union in the same commit, and assert the union in a test, or
  this change reduces coverage while every signal says it consolidated it.
- **Do not scan `path` or `cmd` rows as content shapes.** They are regexes over
  a filesystem path and a shell command string. `(^|/)[A-Za-z0-9._-]*\.env$`
  applied to transcript prose matches ordinary sentences, and the guard's rules
  are written on the assumption that only a path or a command is ever fed to
  them. The tier column belongs to `content` rows only.
- **Do not change the 120 s cadence, and do not change the state-file format
  without a migration.** Losing the state file is safe: keys are content-derived
  (`_finding_key` hashes the match), so a rescan re-reads without re-paging. A
  format change that invalidates the `alerted` list is not safe, because the next
  tick would page once per pre-existing finding across 2133 files. If the format
  must change, carry the old `alerted` list forward in the same commit.
- **Keep the names `FINDINGS` and `PARANOID_FINDINGS` and their
  `(name, compiled_regex)` tuple shape.** `bin/orchestrator._redaction_patterns`
  and `._transcript_patterns` load this module by `SourceFileLoader` and read
  those two attributes by name, and `redact()` runs on every byte written to a
  pull request thread. Renaming them, or making them a function, breaks PR
  comments fleet-wide. For the same reason the module must not raise at import
  time when the conf is unreadable: `_redaction_patterns` has no error path.
  Resolve the conf lazily, or fall back to the current literals and say loudly
  that it did.
- **Do not keep the split between `redact()` and `redact_transcript()` in mind
  only as trivia.** `redact()` deliberately excludes the paranoid tier because
  `long-hex` is every git SHA and a head SHA is the fact an approval binds to
  (SPEC §4.6). Every row this plan adds to the always-on tier therefore also
  starts redacting PR comments. Check each new row against that: a row that
  would redact a legitimate field in a PR comment belongs in the paranoid tier
  whatever its transcript hit count says.
- **Do not claim the merge makes the guard's new rows live.** Measured in
  `docs/secret-guard.md` and re-read 2026-09-22: the enforcing guard is a
  root-owned copy at `/usr/local/libexec/fleet/`, reinstalled by hand, and the
  watcher runs from `~/.local/share/pins/eunomia`, advanced by
  `fleet-pin-advance`. A merged conf change reaches neither at merge time. Write
  the owner step into the handoff; do not attempt it from a session, and do not
  write a unit that does it, which is the capability #222 exists to deny.
- **Do not add an environment knob to make the corpus, the cadence or the tier
  overridable for a test's convenience.** `--dry-run` and `--paranoid` already
  exist and are the sanctioned audit surface. A permanent production flag added
  for a test is a surface the spec never asked for.

## 4. Definition of done

1. `python3 bin/fleet-leak-watch --dry-run` recorded before and after, on opshost,
   with the date and the file count in the commit message. The before number is
   2133 files / 63 hits / 23 suppressed, 2026-09-22. The after number names each
   row's contribution.
2. `pytest tests/test_secret_guard.py` passes, and it proves, per family added:
   the synthetic fixture is shape-valid, `_synthetic()` does not suppress it,
   the first scan alerts exactly once, and a second scan over the same unchanged
   file alerts zero times.
3. A test asserts the union property: every shape the watcher matched before
   this change is still matched after it. Construct it from the literals as they
   stand on `main` at this plan's merge commit, so the assertion cannot drift
   with the conf.
4. A test asserts `fleet-secret-guard` still parses the extended conf and still
   exits 2 on the three historical leak commands in
   `test_three_historical_leaks_are_blocked`.
5. **Prove the alarm.** Write one shape-valid synthetic token per new family
   into a scratch file under `~/.claude/projects/<a test slug>/`, with the file
   named so it is obviously a test. Wait for the next 120 s tick and record the
   timestamp of the page. Wait for the following tick and record that it did not
   page. Delete the scratch file. Record both timestamps and the family name in
   the work pull request. A family that cannot be shown paging is not done, and
   the two most likely reasons it will not page are the ones this plan already
   names: `_synthetic()` suppression, and the watcher running from a pin that
   has not been advanced.

## 5. Handoff

Record which rows landed `always` and which landed `paranoid`, with the triaged
hit count that decided each, so the next session widening this list argues with
a number rather than a preference. Record whether `bin/fleet-secret-guard`
needed a change for the fourth column, and if not, that its
`line.split("\t", 2)` is why. Record the two families deliberately left
unreachable, Twilio auth tokens and bare angelia tokens, and that the reason is
the absence of a prefix rather than an oversight, so nobody files them again as
a gap. Name the owner step: the conf change is live for the guard only after a
root reinstall of `/usr/local/libexec/fleet`, and the watcher picks up the code
change only when the eunomia pin advances.

## 6. Resources

- lease: branch `feat/0071-*`; paths `bin/fleet-leak-watch`, `bin/fleetlib.py`,
  `bin/fleet-secret-guard`, `config/secret-patterns.conf`,
  `tests/test_secret_guard.py`, `docs/secret-guard.md`
- read-only: `bin/orchestrator` (`_redaction_patterns`, `_transcript_patterns`),
  which reads this module's two list attributes and is leased by plans 0066,
  0069 and 0073. This plan must not edit it.
- corpus: `~/.claude/projects/**` on opshost, read-only, counts only
- prior art: plan 0006 (the two layers), plan 0027 (`_synthetic`), plan 0058
  (`record_page`), `docs/secret-guard.md`, SPEC Principle 6, PROVENANCE §8.3
