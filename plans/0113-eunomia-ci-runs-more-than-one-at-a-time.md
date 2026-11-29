---
id: 0113-eunomia-ci-runs-more-than-one-at-a-time
status: ready
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: CI scheduling only. No event type, lease shape or CLI changes."
paths:
  - ".forgejo/workflows/ci.yml"
  - ".forgejo/workflows/plans.yml"
  - ".forgejo/workflows/deploy-docsite.yml"
  - "tests/test_ci_workflow.py"
  - "docs/fleet-history.md"
  - "plans/0113-eunomia-ci-runs-more-than-one-at-a-time.md"
  - "docs/ci-evidence/0113/**"
depends_on:
  - "path:pyrightconfig.json"
  - "external:0113-d3-evidence-recorded"
---

# eunomia CI runs more than one at a time

## 1. Goal

Two eunomia pushes on different branches run CI at the same time. Before that
change lands, every piece of host state that two concurrent runs could share has
been named, made per-run, and measured under real overlap. A written trigger says
when to put the single lane back.

## 2. Deliverables

### D0. The problem, measured 2026-09-29. Re-measure before relying on it.

All three workflows (`ci.yml`, `plans.yml`, `deploy-docsite.yml`) pin
`concurrency: group: eunomia-cihost-workspace`, a literal. As a result every
eunomia run, on every branch and in every workflow, waits in one queue.

- On 2026-09-29 the head of #686 waited about 50 minutes behind `main`, plan 0071
  and an earlier 0102 commit. The orchestrator steward's 30-minute CI wait ran
  out first, and the review ended with 0 rounds.
- Measured again on 2026-10-06, while the fleet was busy: plans 0114 (#751)
  and 0115 (#753) both ended with "CI did not resolve within 30 minutes", and
  #752's 6-second `Plans / lint` job sat at "Waiting to run" for over two
  hours on two successive heads while later pushes from other branches ran
  ahead of it. Three `dispatch-review` attempts on it timed out.
- The runner is not what serialises this. There is one root LaunchDaemon
  `org.eunomia.forgejo-runner` on cihost, with `capacity: 4` and labels
  `cihost` (host) and `cihost-linux` (docker via Colima). Four concurrent jobs
  were measured on it on 2026-09-07. The group is the bottleneck.

**Why the group exists, and why the reason is unsettled.** The `ci.yml` comment
above `concurrency:` cites run 21. That run failed on tree `19c4bb0b`, which is
byte-identical to 4347177 and ea57062, and both of those had passed. The comment
attributes the failure to "this runner's workspace is per-repository, so two
eunomia jobs at once share a checkout and a .venv". A tiphys probe on 2026-09-07
contradicts that mechanism. Three runs got three different
`~/.cache/act/<hash>/hostexecutor` directories, two of them for the same ref,
and no run could see a marker file another run had written. (infra
`runbooks/forgejo-runner-capacity.md`, "What the workspace actually is".) So the
checkout is probably per-run. The probe does not rule out interference from
something else. Candidates still live: the Colima daemon, the shared pip cache,
pytest's base temp dir, `/tmp`, and act's action cache. The probe also ran at
`capacity: 1`, so its runs were sequential. No two eunomia runs have ever been
observed overlapping.

### D1. An inventory of what two concurrent runs share, measured

Add a subsection to `docs/fleet-history.md` under "CI lanes":
**"What two eunomia runs share (plan 0113)"**. It is a table. Each row is one
piece of host state, the jobs that touch it, and its status: *shared*,
*per-run*, or *made per-run by D2*. Every status cites the evidence, meaning the
command and its output from a CI log, not a reading of the runner docs. At
minimum:

| state | touched by |
|---|---|
| the checkout, `$GITHUB_WORKSPACE` (`pwd -P`) | every job |
| act's action cache under `~/.cache/act/` (the `actions/checkout@v4` clone) | every `uses:` step |
| the pip cache (`pip cache dir`, or `$PIP_CACHE_DIR`) | `tests`, `talos-contract`, and `plans.yml`'s `lint` install steps |
| pytest's base temp (`$TMPDIR/pytest-of-operator/` on `cihost`; `pytest-of-root` inside the `cihost-linux` container), numbered dirs that each new session prunes to the last 3) | `tests`, `talos-contract`, `plans.yml`'s `lint` (it runs the **full suite**, `pytest -q -rs` with `pytest-randomly`) |
| `/tmp` and `$TMPDIR`: the `/tmp/ci-timing-start-*` fallback in `ci.yml`, and anything the suite writes outside `tmp_path` (for example `bin/fleet-bundle` runs children with `cwd=tempfile.gettempdir()`) | `tests`, `plans.yml`'s `lint` |
| the `.venv` each full-suite job creates in its checkout | `ci.yml`'s `tests`, `plans.yml`'s `lint` |
| `$RUNNER_TEMP`: whether it is set on the host executor, and whether it is per-job | every job that uses it |
| `$HOME`-derived paths the suite could *write* (`~/dev/.fleet`, `~/.local/share/pins`, the default `FLEET_DB`, `~/dev/.orchestrator-transcripts`) | `tests`, `plans.yml`'s `lint` |
| the Colima Docker daemon and image pulls (`force_pull: true`) | `cihost-linux` jobs |
| the talos `file://` clone from `/opt/homebrew/var/forgejo/data/forgejo-repositories` (read-only, into `$RUNNER_TEMP`) | `talos-contract` |
| whatever plan 0110's pyright step installs or caches (0110 is on `main`; read the step there) | the 0110 step |

Print the facts the table needs from inside the jobs themselves. That means
adding a small diagnostic step that prints paths and never file contents (the
same rule `probe-reach` follows). Keep that step if it costs under a second.
Drop it before the final commit if it costs more.

### D2. Make each shared item per-run, in the workflow files only

For each row D1 marks *shared*, redirect it to a per-run location from the
workflow, in **every** job that touches it, `plans.yml`'s full-suite `lint`
job included: `PIP_CACHE_DIR`, `pytest --basetemp`, `TMPDIR` for the test step, all
under the run's own temp dir. If the host executor leaves `$RUNNER_TEMP` unset or
shares it between runs, key the directory by `$GITHUB_RUN_ID` and the job name,
and remove it in an `if: always()` step. Three rows cannot be redirected this way:
the Colima daemon (there is one VM), act's action cache under `~/.cache/act/`
(the runner owns it, not the workflow), and anything the suite writes that no
environment variable redirects. Leave those as they are and record them as
*shared, not redirectable*. D3 then decides whether they matter.

If D1 finds a test that writes to a shared host path and no environment variable
can move it, stop at D3's control round. That test is a finding for its own plan
(§3).

### D3. Measure concurrency on scratch branches before changing `main`'s lane

*(Amended by the owner, 2026-10-06: **the implementer does not run D3's
rounds.** The first dispatch (lease `…-001`) ran isolated rounds 1 and 2,
which were 36 jobs, all green, and was killed at the 90-minute implementer
bound partway through round 3. The rounds are mostly time spent waiting on
CI, and a session spends its whole bound polling. From now on the operator
runs the rounds outside the fleet, with the same procedure as steps 1–6
below, and commits each round's record to `docs/ci-evidence/0113/round-<k>.json`.
A record holds the kind (`iso`/`ctl`), the scratch sha and tree, and every
task's id, name, branch, result, `run_started_at` and `updated_at`. The
`external:0113-d3-evidence-recorded` hold is removed by a reviewed PR once
3 isolated and 3 control rounds are recorded and each meets step 4's
cross-branch overlap rule. **The implementer reads those records, applies
the Gate to them, and builds D1, D2, D4 and D5.** It pushes no `ci-stress/*`
branch. The surviving `feat/0113-…` branch (`3d8e319d`) holds the first
dispatch's D1/D2 work, and the implementer may resume from it.)*

1. On a scratch commit on top of the D2 commit, change the group to
   `eunomia-${{ github.ref }}` in all three files, **and apply D4's
   `tests/test_ci_workflow.py` change in the same commit**. Without the test
   change, `test_the_group_is_not_narrowed_per_ref_or_commit` and
   `test_every_workflow_shares_one_literal_lane` fail on every scratch run
   by construction, so no round could ever be green. The workflow that runs is
   the one in the pushed commit, so the scratch runs can overlap each other
   while `main` and every real branch stay in the literal lane. **The scratch
   commit must also touch a path under `plans/`** (a whitespace-only edit to
   this plan's own file is enough). Otherwise `plans.yml` never triggers on the
   scratch branches, and its full-suite `lint` job, which D1 and D2 name, is
   never measured under overlap.
2. In one `git push`, push that one commit to three new branches:
   `ci-stress/0113-r<round>-{a,b,c}`. That gives three runs of the **same
   tree**, queued together. A first push is filtered on its tip commit
   (`ci.yml`, FIRST PUSH (a)), and the tip changes `ci.yml`, so every run
   executes the whole suite.
3. **Isolated rounds:** 3 rounds of the D2 tree, which is 9 runs.
   **Control rounds:** 3 rounds of a tree with the group change and the test
   change and *without* D2, which is another 9 runs.
4. For each run, record the run id, head sha, `git rev-parse <sha>^{tree}`, and
   every job's result. From the actions tasks API
   (`/api/v1/repos/operator/eunomia/actions/tasks`), record each job's
   interval as `run_started_at` to `updated_at`. The API has no stop field,
   and `updated_at` is the last write on a finished task, which can lag its
   real end. Two intervals A and B **overlap** only if **both**
   `A.start + 60 s < B.updated_at` **and** `B.start + 60 s < A.updated_at`.
   **A round counts only if two full-suite jobs from *different scratch
   branches* overlap** (full-suite jobs are `tests (cihost)`,
   `tests (cihost-linux)` and `plans.yml`'s `lint`). One run's own
   `tests (cihost)` and `tests (cihost-linux)` matrix pair always runs side
   by side, so it proves nothing about two runs, and it never counts.
   Record which pair satisfied the rule. Rerun a round that did not overlap.
   Do not count it.
5. Start each round only when the queue is empty. **The tasks API cannot show
   that:** a task row exists only once a job starts. Read queued work from
   commit statuses instead. A run queued for a **superseded** head stays
   queued after its branch moves on, so branch heads alone are not enough. For
   `main` and every branch (`/api/v1/repos/operator/eunomia/branches`), read the
   statuses of its last 10 commits (`/commits?sha=<branch>&limit=10`, then
   `/commits/<sha>/status` for each). The queue is empty when none of those is
   `pending`. Re-check right before the push.
6. Delete every `ci-stress/0113-*` branch afterwards. Open no PR for them.

**Gate.** Go on to D4 only if all 9 isolated runs are green in every job,
`plans.yml`'s `lint` included, and every counted round met step 4's
cross-branch overlap rule. The
control rounds do not gate. They show what D2 bought:

- control red and isolated green: the mechanism is found, and D1 names it;
- both green: nothing was reproduced in 18 overlapping runs, and run 21 is still
  unexplained. Say that in the docs. Do not claim it was explained.

**If any isolated run is red,** stop here. Leave the group on `main` literal and
leave `tests/test_ci_workflow.py`'s lane tests unchanged. Ship D1, D2 and the
evidence, including the red run's id, tree and failing test. Name the failure in
the handoff. Loosening then becomes a new plan against the named state.

### D4. Change the group to per-ref in all three workflows

In `ci.yml`, `plans.yml` and `deploy-docsite.yml`:

```yaml
concurrency:
  group: eunomia-${{ github.ref }}
  cancel-in-progress: false
```

The same string goes in all three files. One branch's CI, Plans and deploy-docsite
runs still queue together, and successive pushes to one branch still queue behind
each other. Different branches no longer wait on each other.

Rewrite the long comment above `ci.yml`'s `concurrency:`. Keep correction 2
(cancel-in-progress) as written. Rewrite correction 1 to say that ref-keying
grouped nothing *because a `pull_request` trigger existed then*. That trigger
was removed (push only, `test_only_one_trigger_fires_per_commit`), so the
objection no longer applies. Without that change, a reader will take the
comment as proof that per-ref was tried and failed. Replace the
"per-repository workspace" claim with D1's measured result and D3's round
count, and add the revert trigger (D5). Update the short comments in
`plans.yml` and `deploy-docsite.yml` ("Never narrowed per ref") to match, and
the `talos-contract` comment in `ci.yml` that still says it runs in "the
runner's shared per-repo workspace". Keep that job's `needs: tests` (§3) and
give D1's measured reason instead.

In `tests/test_ci_workflow.py`, replace `test_the_group_is_not_narrowed_per_ref_or_commit`
and `test_every_workflow_shares_one_literal_lane` with tests of the new
property:

- every workflow's group is exactly `eunomia-${{ github.ref }}` (globbed
  `WORKFLOWS`, as now, so a fourth workflow cannot escape);
- no group mentions `github.sha`, `github.head_ref`, `github.run_id`,
  `github.workflow` or `matrix.`;
- `cancel-in-progress` is `false` in **every** workflow, not only `ci.yml`
  (the existing test reads `ci.yml` alone).

Carry the docstrings' reasoning over. Update the module docstring so that it
still describes what the file guards.

### D5. A revert trigger, written where the next reader looks

Put this in the `ci.yml` concurrency comment and in the D1 docs section:

> **Revert to `group: eunomia-cihost-workspace` in all three files** (one PR
> against main that reverts D4's commit and its test change) when any eunomia CI
> job goes red on a tree that already has a green run elsewhere (compare
> `git rev-parse <sha>^{tree}`, the run-21 signature) **and** the failure does
> not reproduce locally under the same `pytest-randomly` seed
> (`-p randomly --randomly-seed=<seed from the log>`; `-p` takes a plugin
> module name, so the seed is never passed through it). A failure that
> reproduces under its seed is an order-dependent test, not concurrency. Also
> revert if a red log names one of D1's *shared, not redirectable* paths.

The trigger does not expire, because the signature means the same thing whenever
it appears.

## 3. Boundaries

- **Do not change the group on `main` until D3's isolated rounds are all green
  with proven overlap.** Run 21 is unexplained. The probe disproved one
  mechanism, not all interference. If a flake lands on a shared lane it becomes
  a red commit status, and `dispatch-review` refuses red. Today's queue delays
  reviews. A concurrency flake would give reviews a wrong verdict, which is
  worse than waiting.

- **Do not count a round whose runs did not overlap.** At `capacity: 4`, one
  eunomia run already occupies all four slots (`tests` ×2 and `probe-reach` ×2),
  so three queued runs can still execute one after another. Serial greens are
  what the 2026-09-07 measurement had, and that commit stated this was its
  limit. Overlap is the thing being tested, so a round without it proves
  nothing.

- **Never set `cancel-in-progress: true`.** A cancelled run reports `failure` on
  the commit status (measured on 0a46e6f), and the review dispatcher refuses a
  red build. A scheduling artifact then blocks real work. The same re-push
  instinct also makes the queue worse: the old head's run finishes anyway and
  the new head goes to the back (measured 2026-09-29).

- **Key on `github.ref` with the shared literal prefix. Do not use
  `${{ github.workflow }}`, a sha, `head_ref`, `run_id` or `matrix.`.** Keying
  on the workflow name splits Plans and CI into two lanes on one ref. The
  measurement did not cover that, and it is exactly what the unmerged
  2026-09-07 branch did. A sha or run id lets two pushes to one branch overlap,
  which D3 did not measure either (D3 measured one tree across refs). The step
  this plan takes is *different branches in parallel*, and nothing wider.

- **Do not build on `origin/ci/per-branch-concurrency`.** It is an orphan from
  2026-09-07 with no PR. It loosened the group with no concurrent measurement
  (capacity was 1, and its commit says so), it keyed on `github.workflow`, and it
  predates `talos-contract`, `deploy-docsite` and the tests that now pin the
  lane. Read its commit message for the reasoning, then branch from `main`.

- **Do not touch the runner.** That covers `capacity`, `~/agent/runner/config.yaml`
  and the LaunchDaemon. They belong to operator/infra, not this repo. A restart
  kills in-flight jobs, which then report `failure`. Capacity 4 is measured and
  is not the bottleneck. On 2026-09-07 a second supervisor started "to fix"
  the runner failed seven eunomia runs. This plan needs no service lease because
  it changes no supervised process.

- **Do not raise the steward's or `dispatch-review`'s CI wait, and do not edit
  talos.** Those are in another repo and they treat the symptom.
  `DISPATCH_REVIEW_CI_WAIT` already exists for a one-off long wait.

- **Do not edit `bin/` or any test other than `tests/test_ci_workflow.py`.** If
  the suite writes shared host state that no environment variable can redirect,
  that belongs in a separate plan with its own lease. Fixing it here would widen
  this lease into `tests/**` and race every other lane working there. Record it
  in D1, stop at D3, and name it in the handoff.

- **Keep `talos-contract`'s `needs: tests`.** The group serialises runs, not
  jobs. The tiphys probe measured separate *runs*, not whether two jobs in one
  run share a directory, so the reason for that edge still stands.

- **Run the stress only on an empty queue, and delete its branches.** Scratch
  runs in per-ref lanes run alongside real runs in the literal lane. If
  interference is real, a real PR's status goes red during the experiment.
  Leftover branches with no PR are what `fleet-orphans` pages about. Task ids
  are assigned when a job starts, not when it is queued, so judge queue order by
  the queue itself, not by id order. The same applies to the implementation
  branch's own pushes after the D4 commit: that branch then runs in its own
  per-ref lane alongside real runs. Push it only on an empty queue (D3 step 5),
  and treat a red real-PR status during that window as D5's revert signature.

- **Plan 0110 has landed (#750, 2026-10-06), so `depends_on:
  path:pyrightconfig.json` is satisfied.** It still matters for D1: 0110's
  pyright step is in `ci.yml` now, and whatever it installs or caches belongs
  in the inventory. Plan 0117 leases only test files and does not touch
  `ci.yml`, so it does not collide.

## 4. Definition of done

- `docs/fleet-history.md` has the D1 table. Every row carries its evidence.
- `docs/fleet-history.md` records D3: for each round, the tree hash, run ids,
  per-job results, and the `tests (cihost)` intervals showing overlap. That is
  3 isolated and 3 control rounds, and the section states the control result's
  meaning in one sentence.
- If the gate passed: all three workflows carry `group: eunomia-${{ github.ref }}`
  and `cancel-in-progress: false`, and the rewritten tests in
  `tests/test_ci_workflow.py` pass. **Prove each alarm** by breaking it
  and watching it fail, and record each break in the PR body:
  - `deploy-docsite.yml`'s group set back to the literal fails a test;
  - `plans.yml`'s group set to `${{ github.workflow }}-${{ github.ref }}` fails
    a test;
  - `ci.yml`'s group set to `eunomia-${{ github.sha }}` fails a test;
  - `plans.yml`'s `cancel-in-progress` set to `true` fails a test.
- If the gate failed: the group and its tests are unchanged on the branch, and
  the red run is recorded.
- The D5 trigger text is in both the `ci.yml` comment and the docs section.
- The full suite passes, and the implementation PR's own CI is green.
  `python3 bin/fleet-plan lint plans/0113-eunomia-ci-runs-more-than-one-at-a-time.md`
  reports no problems.
- `git ls-remote origin 'refs/heads/ci-stress/0113-*'` prints nothing.

## 5. Handoff

In the D1 docs section, record:

- which state was actually shared and which was already per-run. This is the
  answer to the question the infra runbook left open on purpose.
- whether the control rounds reproduced anything, and therefore whether run 21
  is now explained or still open.
- the revert trigger (D5).
- that infra `runbooks/forgejo-runner-capacity.md` ("Narrowing a repo's own
  concurrency group is not settled") is now out of date. It needs a separate
  operator/infra PR citing this one. Do not edit it from here, because it is
  another repo.

If the gate failed, the handoff names the failing state and the test that
touched it. That is the scope of the follow-up plan.

## 6. Resources

- **Paths:** the three workflow files, `tests/test_ci_workflow.py`,
  `docs/fleet-history.md`, and this plan's own file.
- **Branches:** the implementation branch, plus scratch refs
  `ci-stress/0113-*`, created and deleted within the session.
- **Service:** none. The runner is used and never modified.
- **Forge reads:** the actions tasks API, with the implbot token, for job
  intervals.
