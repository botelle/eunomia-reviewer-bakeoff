---
id: 0224-the-ledger-reads-each-plans-filing-and-landing
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-plan", "tests/test_plan_ledger_filings.py", "tests/test_plan_ledger_stages.py", "tests/test_plan_ledger.py", "docs/plan-ledger.md", "docs/declared-behaviour.md", "docs/declared-behaviour/fleet-plan.md", "plans/0224-the-ledger-reads-each-plans-filing-and-landing.md"]
depends_on: ["path:bin/fleet-pulls"]
---

# The ledger reads each plan's filing and its landing, for every repository

## 1. Goal

`fleet-plan ledger --format json`, with no flag and no forge request, says
for every plan of every repository when it was submitted, how long it waited
for approval, when it reached `main`, and who filed it: `intakeapp` or `cli`,
and the person's id and name when hecate recorded one.

## 2. Deliverables

This is step 2 of four. Plan 0223 built the pull-request index in
`fleet.db`. Plans 0225 and 0226 change the stage model and add what a plan
waits on. Lynceus's Plans tab already has Submitted, Approved and User
columns, so they fill in when this reaches the eunomia pin, with no change
to Lynceus.

### What is true on `main` today (measured on opshost, 2026-11-15)

- `cmd_ledger` calls `ledger()` without `repo_root`, so it defaults to
  `REPO_ROOT`, eunomia's own checkout. `_approved_timestamps` therefore runs
  its `git log` in eunomia whatever repository the plan files belong to. In
  a sweep of all 567 plans, `approved` was `completed` on the 200 eunomia
  plans and `unknown` ("could not read git history") on all 367 plans of
  the 24 other repositories.
- `submitted` was `unknown` ("forge not read") on 567 of 567, and
  `submitted_by` was `null` on 567, because Lynceus cannot afford
  `--with-filings` (120 s for one repository, 2026-11-12).
- For all 567 plans, the first-parent commit that added the plan file on
  `origin/main` is a two-parent merge whose subject matches
  `^Merge pull request '.*' \(#(\d+)\) from \S+ into \S+$`. In one of them
  the first `(#N)` in the subject is a different pull request, quoted in
  the title.
- The forge's `merged_at` for that pull request differs from the landing
  commit's own time by a median of 2 s and at most 10 s (566 plans).
- The git author date is not a substitute for the filing time: it was
  within 10 minutes on 530 of 564 plans, and read 15 h 6 m against a true
  wait of 12 m in the worst case (lynceus 0051).
- The sweep Lynceus runs, one `fleet-plan ledger --format json --repo <r>
  <files>` per repository over its mirror, four at a time, took 29.3 s for
  the 25 repositories that have plans. eunomia alone took 9.1 s.
- `tests/test_plan_ledger.py` asserts that the ledger span of
  `bin/fleet-plan` holds exactly one `sqlite3.connect(`, opened `mode=ro`,
  and the word `subprocess` nowhere.
- `_filing_pr_lookup`'s `via_commit` asks the forge for the pull request of
  the commit `_filing_commit` returns. That is the commit on the filing
  branch, and the forge answered 404 for it on 68 of 68 plans probed, so
  the listing walk does all of that function's work.

### D1. The checkout comes from the plan files

- When `ledger` is given plan paths, `cmd_ledger` finds their checkout with
  `git rev-parse --show-toplevel` (through `_run_git`, in the first file's
  directory) and passes it to `ledger()` as `repo_root`. Every use of
  `repo_root` inside `ledger()` gets that value: the landing read below,
  `_probe_lookup` and `_filing_pr_lookup`.
- Plan paths under two different checkouts: exit 2, with a message naming
  both, and no output.
- No paths given: `REPO_ROOT`, as today.
- The stage cannot be read, so `approved` is `unknown` with one of these
  reasons, and the ledger still exits 0:
  - `the plan files are not in a git checkout`;
  - `origin/main does not resolve in this checkout`;
  - `shallow clone: landing commits cannot be read` (`_is_shallow`).

### D2. One git read gives the landing time and the filing pull request

`_approved_timestamps` becomes one read that returns, per plan file, the
landing commit's time and the pull request its subject names:
`git log <ref> --first-parent --diff-filter=A --name-only` with the commit
time and the subject in the format. The oldest adding commit wins, as today.

- The pull-request number is taken only from a subject that matches the
  anchored form above, in full. Any other subject gives no number.
- `stages.approved` is built from the landing time exactly as today. It now
  holds for every repository.

### D3. The index is read on the ledger's one connection

`_read_dispatches` also reads, for this repository:

- every `pull_request` row: `number`, `state`, `opened_at`, `closed_at`,
  `merged_at`, `author`, `plan_marker`, `intakebot_marker`, `filed_by_user`,
  `filed_by_name`;
- the `pull_request_sync` row.

A database without those tables is not an error. The JSON gains a top-level
`pull_index` object, `{"state", "succeeded_at", "complete_through",
"error"}`, where `state` is `absent` (no tables), `unread` (the first walk
has not finished) or `ok`.

### D4. `submitted` and who filed, from the index

When neither `--verdict` nor `--with-filings` is given:

- With a landing pull request `#N` whose index row is `merged` and whose
  `merged_at` is within 60 s of the landing commit's time, `submitted` is
  one finished attempt built by `_combine_stage`: `started_at` is the row's
  `opened_at`, `completed_at` its `merged_at`, `seconds` the difference,
  `attempts` 1.
- `submitted_by` is `intakeapp` when the row's `intakebot_marker` is 1, else
  `cli`.
- Two new row keys, `submitted_by_user` and `submitted_by_name`, carry the
  row's `filed_by_user` and `filed_by_name`. They are present on every row,
  `null` when there is nothing to carry, and JSON only.
- Otherwise `submitted` is `unknown`, `submitted_by` and the two new keys
  are `null`, and `reason` is exactly one of:
  - `no pull-request index in this fleet.db`;
  - `the pull-request index has not finished its first read`;
  - `the landing commit names no pull request`;
  - `the pull-request index has not read this far yet`, when there is no
    row and `complete_through` is earlier than the landing;
  - `pull request #N is not in the pull-request index`, when there is no
    row although `complete_through` is later than the landing;
  - `pull request #N does not match the landing commit`, when the row is
    not `merged` or its `merged_at` is more than 60 s from the landing.

### D5. The forge path keeps its behaviour and gains the two keys

Under `--verdict` or `--with-filings`, `submitted` and `submitted_by` are
computed exactly as today, refiled attempts included. The two new keys come
from `bin/fleet-pulls`' `parse_body(body, author)`, called on the same pull
request `_submitted_by` reads. `_in_review_row` carries them too. Load
`bin/fleet-pulls` by path, the way `_load_collect` loads the collector.

### D6. Specs

- `docs/plan-ledger.md`: the stage timeline section says that `submitted`
  now answers by default from the index, lists the six reasons, the two new
  keys and `pull_index`, and says that `approved` is read in the plan
  files' own checkout. The paragraph "Bounded, optional, and off by
  default" is rewritten to match.
- The `bin/fleet-plan` entry of the declared-behaviour document: the new
  exit 2, the two keys, and that `ledger` reads the git history of the
  checkout its plan files are in.

No HTTP route or screen changes. Lynceus plan 0054 reads the new keys.

## 3. Boundaries

- **The ledger still writes nothing, opens the database once and read-only,
  and has no `subprocess` in its span**, because
  `tests/test_plan_ledger.py` pins all three and a report that can write is
  a second control plane (plan 0196). Read the index inside
  `_read_dispatches`, and call git only through `_run_git`.
- **No forge request without a flag**, because Lynceus runs this for every
  repository on every sweep with a 60 s limit. When it used the forge path
  the four largest repositories timed out and the Plans tab showed 9 plans.
- **Take the pull-request number only from the anchored subject**, because
  a title can quote another pull request, and the first `(#N)` in the
  subject was the wrong one for 1 of 567 plans.
- **Never use an index row that fails the 60 s merge-time check**, because
  a wrong join shows another pull request's wait and another person's name
  under this plan. `unknown` with its reason is the honest answer.
- **Do not estimate the filing time from git**, because the author date
  was 15 hours off in the worst measured case, and an estimate drawn like a
  recorded time is the kind of wrong nobody checks.
- **Never fall back to the process's directory, `REPO_ROOT` or `HEAD`**,
  because that fallback is the defect: every other repository read
  eunomia's history. A shared checkout also sits on whatever branch its
  last session left.
- **`submitted_by` keeps exactly `intakeapp`, `cli` and `null`**, because
  Lynceus's shipped build shows that field and plan 0196 set the rule that
  the intakebot marker is the only classifier. The person goes in the two new
  keys.
- **Do not parse a pull request body here**, because `parse_body` holds the
  trust rule (the `intakebot` author and the marker), and a second parser is
  where that rule would be forgotten.
- **Do not change `--with-filings`' walk, its attempt counting or
  `via_commit`**, because plan 0196 D2 requires refiled attempts and that
  path has its own tests. File the 404 finding as an issue instead.
- **Do not edit `bin/fleet-collect`, `bin/fleet-pulls` or the two tables**,
  because plan 0223 owns them. If the index lacks a fact this plan needs,
  stop and say so in the handoff.
- **Do not add the new keys to the table format or `LEDGER_COLUMNS`**,
  because `tests/test_plan_ledger.py` parses both formats and asserts they
  agree, and the timeline is JSON only by plan 0196's design.
- **If plan 0221 has split the declared-behaviour document, edit
  `docs/declared-behaviour/fleet-plan.md`**, because 0221's reader reports
  a gap when both layouts exist. Never create the layout that is not on
  `main`.
- **No test may call the real forge or the real token helper**, because the
  suite runs on opshost, where both exist and answer.

## 4. Definition of done

**Tests** (`tests/test_plan_ledger_filings.py`: temporary git repositories
with merge commits, and a temporary database holding index rows) prove:

- a plan in a second repository gets `approved` from that repository's
  history when the ledger is run from another directory;
- plan files from two checkouts exit 2 and print no rows;
- files outside a checkout, a checkout without `origin/main`, and a shallow
  clone each read `unknown` with their own reason, and none reads `HEAD`;
- `submitted` from the index: times, `seconds`, `attempts` 1; `intakeapp`
  for a marked row and `cli` for an unmarked one; the user and name pass
  through; both keys are `null` when the row has neither;
- a merge subject whose title quotes `(#12)` joins to the anchored number;
- each of the six reasons in D4, from its own setup, and none of them
  reads `empty`;
- a squash-style subject gives `the landing commit names no pull request`;
- with `--with-filings`, a refiled plan still reads `attempts` 2, and its
  row now carries the two keys from `parse_body`;
- with every forge request made to raise, the default run still fills
  `submitted`, and `forge.asked` is `false`.

Remove, one at a time, the checkout resolution, the anchored match and the
60 s check, and show a test fails for each.

**Shared suites.** `tests/test_plan_ledger.py`,
`tests/test_plan_ledger_stages.py` (its "no forge flag" case now expects the
`no pull-request index` reason, still `unknown`) and
`tests/test_declared_behaviour.py` pass.

**On opshost, against the live `fleet.db` (read-only) and the Lynceus mirror.**
For each `repo:` line of `config/repos.conf` whose mirror
`~/.local/share/lynceus/plans-mirror/<name>/plans/` holds plan files, run
this worktree's `bin/fleet-plan ledger --format json --repo <owner/name>
<those files>`, four at a time, as Lynceus does.

First check that the index is there: `~/.local/share/pins/eunomia/bin/fleet-pulls
status` shows a `succeeded_at` and a `NULL` `backfill_page`. The pin on opshost
advances within minutes of plan 0223's merge and the collector fills the
index on its next sweeps. If it is not there yet, wait and check again. If
it is still absent after 30 minutes, stop and say so in the handoff: do not
close the plan on a ledger that reads `no pull-request index`. Then:

- `pull_index.state` is `ok` in every answer and `forge.asked` is `false`;
- `approved` is `completed` on every plan of every repository (it was 200
  of 567);
- `submitted` is `completed` on every plan (it was 0 of 567), and each row
  that is not gives its reason in the handoff;
- `submitted_by` is `cli` on every plan filed by a session. If the rabbits
  dry run has filed a plan through hecate by then, that row reads
  `intakeapp`: name it in the handoff;
- run the same sweep at `origin/main` straight after: this one's wall time
  is no more than 5 s longer (29.3 s measured on 2026-11-15).

## 5. Handoff

- The live counts, the two wall times, and every row that stayed `unknown`
  with its reason.
- The issue filed for `via_commit` (the forge answers 404 for the branch
  commit it asks about), with its number.
- For Lynceus: its `_NO_FORGE_NOTE` ("Submitted and User are not shown")
  is untrue once this is on the pin. Lynceus plan 0053 makes that note
  conditional. Say whether 0053 had merged by then, and if it had not, that
  the note is wrong until it does.
- Whether any plan landed by a commit that is not a merge.

## 6. Resources

- `bin/fleet-plan`: `cmd_ledger`, `ledger`, `_approved_timestamps`,
  `_plan_stages`, `_read_dispatches`, `_stage_sources_from_con`,
  `_combine_stage`, `_submitted_by`, `_in_review_row`, `_run_git`,
  `_is_shallow`, `_load_collect`.
- `bin/fleet-pulls` (plan 0223): `parse_body`, and the two tables in
  `docs/fleet-db.md`. The edge is `path:bin/fleet-pulls`, so this plan can
  start as soon as plan 0223 is on `main`; the live check waits for the
  pinned collector to fill the index, as section 4 says. A `pin:` edge
  would say that exactly, but `tests/test_plan_graph.py` still refuses any
  edge form in eunomia's own plans other than `plan`, `path` and
  `external`.
- Lynceus `api/lynceus/plans.py` (`_ledger_cmd`, `_stage_list`) and
  `ios/Lynceus/Plan.swift` are the consumers. Both ignore keys they do not
  know. A cross-repo read: no call is made into Lynceus.
- Shared with in-flight plans: `docs/declared-behaviour.md` is leased by
  plan 0220 (PR #1502, open), and plan 0221 will split it. fleet-watch's
  overlap check orders these; no edge is declared for them.
