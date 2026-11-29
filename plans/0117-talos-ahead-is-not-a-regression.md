---
id: 0117-talos-ahead-is-not-a-regression
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: changes how one CI test judges a failing call; no fleet behaviour, event type or CLI changes"
paths:
  - "tests/test_talos_contract_live.py"
  - "tests/test_talos_contract_baseline.py"
  - "plans/0117-talos-ahead-is-not-a-regression.md"
depends_on: []
repairs: [0097-ci-runs-talos-calls:sequencing]
---

# A talos call eunomia does not support yet fails talos, not every eunomia branch

## 1. Goal

`talos-contract` goes red only when the change under test breaks a call talos
makes. A call that the commit the change started from cannot answer either
passes, with a warning that shows in the job log.

## 2. Deliverables

### What happened

Plan 0097's `talos-contract` job clones **talos's current `main`** and runs
every call in `contracts/eunomia-calls.json` against this commit's `bin/`.

- talos `67fad31` (committed 2026-09-29 21:04 EDT, on talos `main` that night;
  plan 0115 §D0 dates the merge 21:33) added `fleet-config-autonomy`
  (`fleet-config get autonomy --repo {repo} --json`).
- eunomia gained the `autonomy` setting only in #713 (plan 0105), merged
  2026-09-30 at 15:54.
- For those 18–19 hours, every eunomia push failed `talos-contract` with
  `'autonomy' is not a known setting`, whatever it changed.
- Seven open PRs last pushed in that window (#739, #727, #726, #720, #740,
  #735 and #693) stayed red for six days on that failure, which none of them
  caused. A re-run could not clear it, because those commits really do lack
  `autonomy`. Only a rebase could, and #740 and #735 were approved, so they
  were frozen.

The job asks "does this commit satisfy talos?". The question 0097 set it
(§3: "whether the change being merged breaks talos") is narrower: "did **this
change** break a call talos makes?". The two differ whenever talos is ahead of
eunomia, and talos is ahead every time it merges a call before eunomia ships it.

### D1. Judge a failing call against the baseline (`tests/test_talos_contract_live.py`)

A case at head fails in one of two ways, and they are judged differently:

- **Head runs the call and gets the wrong answer**: exit 0, but the `accept`
  rule rejects the output. **Always a failure, never tolerated.** eunomia
  provides the call and provides it wrongly. This is the case of the PR that
  first implements a talos call (a #713 with the wrong values or shape), which
  is the drift 0097 exists for. The baseline is not consulted.
- **Head cannot answer the call**: a non-zero exit. Run the **same argv**
  against the **baseline** commit's `bin/`, against the **baseline's own
  database** (below), and judge:
  - **The baseline cannot answer it either** (a non-zero exit, or
    `bin/<program>` does not exist at the baseline). This change did not cause
    the gap, so the case passes and the job log shows (D1 output):
    `::warning::talos-contract: <entry id> fails at baseline <baseline sha> as well (talos <talos sha>); this change did not cause it. Either talos is ahead of eunomia, or eunomia main already fails this call.`
    A missing program at the baseline counts as "cannot answer". It is the
    same evidence as an unknown setting, for the variant where talos calls a
    program eunomia has not shipped yet.
  - **The baseline answers it** (exit 0 and the `accept` rule passes). This
    change broke it, so the case fails with the existing `where` message plus
    the baseline sha.
  - **The baseline cannot be determined, cloned, checked out or seeded.** The
    case fails and names which step failed (fail closed, §3).

A case that passes at head never touches the baseline. That keeps the common
path the same cost it is today.

**The baseline's own database.** Seed a **separate** `FLEET_DB` for the
baseline in a temporary path, using the **baseline's** `bin/fleet-db-migrate`
and the baseline's `bin/fleet-models set default code_reviewer|plan_reviewer
"$SEED_RUNNER"`, run as programs. This mirrors what the job's
`seed a fresh fleet.db` step does for head. Never point the baseline at head's
database. Head's schema can differ, and a change that renames a table a talos
call reads would then make the baseline fail too and excuse itself.

**Choosing the baseline.** Make a **full-history** clone of eunomia
(not `--depth 1`) from `file://$FORGEJO_REPOS_ROOT/operator/eunomia.git`, the
same credential-free source the job uses for talos. Then:

- baseline = `git merge-base main $GITHUB_SHA`, the commit the change started
  from;
- if that equals `$GITHUB_SHA` (a push to `main`, or a branch with nothing of
  its own), the baseline is `$GITHUB_SHA^1`, the commit before the change landed.

After `git remote remove origin` the remote-tracking refs are gone, but
`$GITHUB_SHA` is still an object in the clone, so `merge-base` and a detached
checkout still work. Resolve the baseline before removing `origin`, or keep a
local ref to it. Clone, check out and seed the baseline once per run, not once
per case.

**D1 output, under the job's exact flags.** The job runs
`pytest -q -rs -p no:randomly`, and pytest captures what a **passing** test
prints. A bare `print()` would never reach the log. Write each tolerated
case's `::warning::` line from inside `with capsys.disabled():` so it reaches
the job log at the start of a line, where the runner turns it into an
annotation. Write one closing summary line the same way, counting tolerated
entries.

### D2. Unit tests for the judgement (`tests/test_talos_contract_baseline.py`)

These need no forge and no talos. Use a throwaway git repo whose `bin/` holds
stub programs, including a stub `fleet-db-migrate` that creates a table the
stub caller reads, and a hand-written contract. Each of these must hold:

1. head exits non-zero, baseline exits non-zero → passes, and the warning
   names the entry and both shas;
2. head exits non-zero, baseline answers → fails;
3. head exits 0 but fails the `accept` rule, baseline exits non-zero →
   **fails** (a wrong first implementation is not excused);
4. head exits non-zero, `bin/<program>` absent at the baseline → passes with
   the warning;
5. head renames the table its stub `fleet-db-migrate` creates and its stub
   caller reads, breaking the call; the baseline's stub caller reads the old
   name → **fails**. The baseline ran against its own seeded database, so it
   answered;
6. passes at head → passes, and the baseline is never cloned;
7. the baseline cannot be resolved (no such sha, clone fails, seed fails) →
   fails;
8. baseline selection: a branch commit gets its merge-base; a commit on
   `main` gets its first parent.

### D3. The module docstring

Rewrite it to say what the job now asks, and why: "did this change break a
talos call?", with the 2026-09-29 incident as the reason. Also say what it no
longer catches (§3, "a call `main` already fails").

## 3. Boundaries

- **Don't touch `.forgejo/workflows/ci.yml`.** *Why it matters:* everything this
  needs is already in the test step's environment. `FORGEJO_REPOS_ROOT` and
  `SEED_RUNNER` are set at job level, and `GITHUB_SHA` is set by the runner.
  Plan 0113 also leases `ci.yml` and `tests/test_ci_workflow.py`, so keeping out
  of both lets the two dispatch without waiting on each other. It also rules out
  adding `-s` to the pytest line, which is why D1 names `capsys.disabled()`.
- **Never report a tolerated case as a skip or an xfail.** *Why it matters:*
  `ci.yml` fails the job on `skipped` or `no tests ran`, which is 0097's guard
  against a green that checked nothing. A tolerated case has checked something:
  it ran the call twice. Report it as a pass with the warning line.
- **Never tolerate a call that exits 0 with the wrong answer.** *Why it
  matters:* at the PR that first implements a call, the baseline always fails,
  so a pass/fail-only comparison would excuse a wrong implementation. That PR is
  where the seam check matters most. Tolerance needs "head cannot answer", not
  merely "head is wrong".
- **The baseline gets its own database, seeded by its own CLIs.** *Why it
  matters:* evidence that a failure predates the change must not be produced by
  the change. Head's migrate builds head's schema, and the baseline's
  hard-coded queries (`resolve_repo_setting`, `bin/fleet-config`) raise
  `ReadFailed` on it. 0097 §3 already requires seeding through the CLIs, never
  raw SQL.
- **Fail closed when the baseline is unknown.** *Why it matters:* the tolerance
  is granted only on evidence that the failure predates the change. With no
  baseline there is no evidence. Passing in that case would turn every
  forge-side hiccup into a silent green on a real regression.
- **Use the merge-base, not the tip of `main`.** *Why it matters:* comparing
  against the tip of `main` brings the incident back for every stale branch.
  Once #713 merged, `main` passed the `autonomy` call, so a branch cut before it
  would still read as "passes on main, fails here", a regression it did not
  cause. A stale branch merges into `main`, so it does not remove what `main`
  has gained.
- **A call `main` already fails is no longer caught by this job, so say so.**
  *Why it matters:* once `main` cannot answer an entry, every later push and
  branch has a failing baseline and stays green with the warning. That is the
  price of not blaming every branch for one bad merge. The warning is worded
  neutrally ("this change did not cause it"), not "talos is ahead", so a
  reader does not wait on talos when eunomia is the one broken. Catching an
  already-broken `main` belongs to the running-pin probe (plan 0095), not this
  job. The docstring (D3) states the gap.
- **Leave talos's contract format alone, and add no `pending` field.** *Why it
  matters:* a flag that talos sets and later has to clear is a second step that
  can be forgotten. A forgotten flag either leaves the call unchecked forever or
  turns eunomia red again. The baseline comparison needs nothing from talos.
  Plan 0095's review-path probe also pins the v1 contract shape this would
  change.
- **Exec the baseline's programs the same way as head's.** *Why it matters:*
  0097 §3, "run the programs, never import them". Mode, shebang, interpreter
  and argv parsing must all be compared, or a baseline that "passes" in-process
  hides a real exec failure.
- **No git writes against `$FORGEJO_REPOS_ROOT`.** *Why it matters:* 0097 §3.
  The job runs as the forge's own OS user, and `clone` is the only operation
  that keeps it read-only by construction. Remove the clone's `origin`, as the
  talos clone does.

## 4. Definition of done

1. `tests/test_talos_contract_baseline.py` passes locally, with all eight D2
   cases.
2. **Replay the incident, with the job's exact pytest flags**
   (`-q -rs -p no:randomly`, no `-s`). Point `EUNOMIA_TALOS_CONTRACT` at talos
   `67fad31`'s `contracts/eunomia-calls.json`. Set `GITHUB_SHA` to `1a3dd0b^1`,
   the `main` commit just before #713, so its baseline is also pre-#713. Point
   `FORGEJO_REPOS_ROOT` at a local bare clone of eunomia.
   `fleet-config-autonomy` must pass, the `::warning::` line must appear in the
   captured output, and every other entry must pass outright. Record the output
   in the PR body.
3. **Prove the gate still fails, twice.** Run the same setup on this branch's
   head:
   - with a local edit that makes `fleet-config get autonomy` exit 1, the case
     must fail and name the baseline sha;
   - with a local edit that makes it exit 0 with a value outside talos's
     `values`, the case must fail without consulting the baseline.

   Record both outputs in the PR body.
4. On the **implementation** PR (this plan's PR is plans-only, and `ci.yml`
   skips plans-only pushes), `CI / talos-contract` is green and prints no
   warning, since talos is not ahead today.

## 5. Handoff

In the PR body, record the replay output (§4.2), both regression outputs
(§4.3), and the extra wall-clock the baseline clone, checkout and seed add when
a case does fail.

## 6. Resources

The `paths` lease above. `tests/test_talos_contract_live.py` is the 0097
module this extends. The job definition is `.forgejo/workflows/ci.yml`,
`talos-contract:` (read-only here). The incident commits are talos `67fad31`
and eunomia `1a3dd0b` (the #713 merge). Plan 0097 §3 holds the boundaries
this plan keeps. The lease is disjoint from plan 0113's (checked on every
branch on 2026-10-06), so the two can dispatch in either order.

Related, not in scope: plan 0095's review-path probe runs the same contract
against the **running pin** to decide whether to hold dispatch. When talos is
ahead of the pin it would hold the fleet for the same reason this job went
red, so 0095 needs its own answer.
