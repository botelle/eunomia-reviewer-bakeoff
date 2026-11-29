---
id: 0217-an-implementer-tests-within-its-budget
status: done
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "bin/implementer-preamble.md"
  - "tests/test_implementer_preamble_budget.py"
  - "plans/0217-an-implementer-tests-within-its-budget.md"
depends_on: []
---

# An implementer tests within its budget and leaves its neighbours alone

## 1. Goal

An implementer session spends its time limit on the plan rather than on the
full test suite, and cannot disturb another session running on the same
host. Plans that hit the 90-minute limit this way stop doing so.

## 2. Deliverables

### Why, measured 2026-11-07 from the implementer transcripts

- Three eunomia runs in a row ended "implementer timed out after 90 min;
  process group killed": 0181 (03:07Z), 0185 (14:04Z) and 0215 (14:07Z).
  None of them was stuck. Each ran the whole `tests/` suite over and over:
  24, 27 and 23 pytest calls. 0215 reached 19% of a full run after about
  nine minutes of a contended host.
- 0185 and 0215 ran at the same time on the same host. At 15:23:11Z 0185's
  session listed the running `pytest tests/` processes, decided they were
  "stray background pytest runs" and ran `kill -9 88853 88854`. Those were
  0215's run. 0215 then polled for an `EXIT:` line that never came until it
  was killed at 15:43Z.
- Both sessions, and 0181 before them, wrote their output to fixed names
  under `/tmp` (`/tmp/full_suite.out`, `/tmp/full_suite_v.out`,
  `/tmp/all_tests.txt`). Two sessions on one host read each other's results.
- 0185 had finished its work: #1422 appeared after the kill. The
  orchestrator was right not to accept it as a late success, but the work
  was already done.
- `bin/implementer-preamble.md` says nothing about which tests to run, the
  time limit, scratch files or other sessions. Nothing else tells the
  session either: `IMPLEMENTER_TEMPLATE` in `bin/orchestrator` carries only
  the RUN FACTS and the plan.

### D1. The preamble gains a section on testing within the time limit

Add one section to `bin/implementer-preamble.md`, after "You cannot wait,
and nothing unpushed survives you". It says, with the reason for each rule
(the incidents above, briefly):

1. **You have a hard time limit.** It is 90 minutes unless the repository
   sets another, and at the limit the wrapper kills your whole process
   group. Work done but not pushed by then is lost (the existing section
   already says why).
2. **Run the tests that cover what you changed, not the whole suite.** That
   means the test files the plan names in its Definition of done, the test
   files you added or edited, and the test files for the modules you
   changed. Running `pytest` with no path, or on the whole `tests/`
   directory, is not how you check your work. CI runs the full suite on
   your pull request, and a failure there comes back to the orchestrator
   as a fix round. Name the tests you ran in your final message.
3. **Write scratch files to a directory of your own.** Make one with
   `mktemp -d` and put every output file, log and temporary file in it.
   Never use a fixed name under `/tmp` or `$TMPDIR`: other sessions on this
   host use the same names. Never put scratch files in the worktree, because
   the worktree's contents are what gets committed.
4. **Never signal a process you did not start.** Other implementer sessions,
   test lanes and services run on this host as the same user. A process
   that looks stray is another session's work. Stop only the PIDs your own
   commands started, and only by those PIDs, never by `pkill` or a pattern
   match on the process list.

The section must stay true for every repository the fleet dispatches into:
the preamble is prepended to every implementer prompt, not only eunomia's.
Say "the tests" generically and give `pytest` only as an example.

### D2. A test holds the four rules in place

`tests/test_implementer_preamble_budget.py` reads
`bin/implementer-preamble.md` and asserts that the new section exists, and
that it contains each rule's load-bearing statement: the hard limit and the
process-group kill, the targeted-tests rule with CI named as the full run,
`mktemp -d` with the ban on fixed `/tmp` names, and the ban on signalling
processes the session did not start. Each assertion must fail if its rule
is deleted.

## 3. Boundaries

- **Do not touch `bin/orchestrator`.** It is in the lease of 0215, whose
  failed run holds it until 0215 is redispatched. 0215 needs this plan to
  finish in time, so leasing the orchestrator here would block both plans
  on each other. A per-dispatch `TMPDIR` set by `implementer_env` is the
  stronger fix for D1's rule 3, and it is a follow-up for after 0215 merges,
  not part of this plan.
- **Do not raise the 90-minute limit**, because the runs were not slow at
  the work. They spent the time on a suite CI runs anyway, and a longer
  limit buys more of the same.
- **Do not forbid running tests.** An implementer that runs nothing hands
  CI every mistake and turns each one into a fix round. The rule is to run
  the right tests, not none.
- **Do not edit the existing sections of the preamble**, because earlier
  plans (0010, 0073, 0161) and their tests depend on their wording. Add the new
  section; change nothing else in the file.
- **Keep the preamble generic across repositories.** It is shared by every
  repo the fleet dispatches into, including Swift and TypeScript repos. A
  eunomia-specific command or path in it would be wrong everywhere else.

## 4. Definition of done

- `bin/implementer-preamble.md` has the new section with all four rules,
  each with its reason, placed after "You cannot wait, and nothing unpushed
  survives you". `git diff origin/main -- bin/implementer-preamble.md`
  shows only additions.
- `python3 -m pytest tests/test_implementer_preamble_budget.py -q` passes.
- Deleting any one of the four rules from a scratch copy of the preamble
  makes the test fail. Show that in the pull request body for each rule.
- `python3 -m pytest tests/test_orchestrator_session.py
  tests/test_orchestrator_review.py
  tests/lane/test_0161_plan_question_contract.py -q` still passes. Those
  are the existing tests that read the preamble.

## 5. Handoff

In the pull request body, record:

- the four rules as they landed;
- the four failing-test demonstrations from §4;
- that 0181, 0185 and 0215 should be redispatched once this merges, one at
  a time, and that the per-dispatch `TMPDIR` follow-up waits for 0215.

## 6. Resources

- `bin/implementer-preamble.md`: the file this plan extends.
- `bin/orchestrator` `IMPLEMENTER_TEMPLATE` and `build_implementer_prompt`:
  read only, to see how the preamble reaches the session.
- Transcripts: `~/dev/.orchestrator-transcripts/branch--feat-0185-*-001.log`
  and `branch--feat-0215-*-001.log` on the dispatch host.
