---
id: 0108-mergebot-merges-what-two-reviews-and-the-status-allow
status: done
repo: operator/eunomia
zone: public
tier: 3
spec_impact: "none: a new merger program and unit; each merge or refusal is reported through the existing notify path, no new event type"
paths:
  - "bin/fleet-merge"
  - "launchd/org.eunomia.fleet-merge.plist"
  - "tests/test_fleet_merge.py"
  - "docs/fleet-merge.md"
  - "plans/0108-mergebot-merges-what-two-reviews-and-the-status-allow.md"
depends_on:
  - "path:docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md"
  - "0105-a-repo-is-autonomous-or-critical"
  - "0106-the-verdict-knows-the-merger-and-the-second-reviewer"
  - "0107-a-required-status-holds-what-a-pr-depends-on"
  - "0109-the-guard-refuses-the-merger-and-second-reviewer-helpers"
  - "path:bin/fleet-meet"
  - "path:tests/test_main_health.py"
  - "path:tests/test_meeting_status.py"
---

# mergebot merges a planned implementation PR, or its lane tests, once reviews, CI and the tests allow it

*(Amended by the owner, 2026-11-15, after the build.)* This plan was built
from the text it had before its 2026-10-17 amendment (pull request #952)
reached `main`. It was dispatched on 2026-10-19, nineteen minutes after its
last dependency merged, and the amendment merged almost three days later.
`bin/fleet-merge` therefore runs D1's checks 1 to 10 and nothing that
amendment added. What stands:

- **Check 11 is withdrawn.** It was never built. ADR-0002 had already
  rejected requiring a branch to be current with `main`, because the only way
  to make it current is to push to it, and a push dismisses both approvals.
- **Check 12 is built by plan 0228**, as check `11 main state`, with the
  rules this text left open: a state recorded for another tip, a stale or
  missing record, `none`, and more than one merge in a pass.
- **D1b's `eunomia/meeting` condition is built by plan 0228 too**, as check
  `t5 meeting` (issue #1249).
- **D1b's `WIP:` paragraph is not built.** It stays below as written, and
  issue #995 tracks it.

D5 and §4 still say ten checks, which is what was built.

## 1. Goal

On an autonomous repository, `bin/fleet-merge` merges, as `mergebot`, exactly
the PRs ADR-0019 §4 allows: a `src` PR under a live plan, or that plan's
`tests` PR. It leaves every other PR alone and reports why. It is
mechanical: no model is called anywhere in it (ADR-0019 §4).

## 2. Deliverables

- **D1. `bin/fleet-merge once`**: one pass over `FLEET_WATCH_REPOS`. A `src`
  PR is merged only if **every** check passes, in this order, with the first
  failure reported:
  1. `fleet-config get autonomy --repo <r>` is `autonomous`. A read failure
     means stop.
  2. The PR's base is `main`. Its body carries a line-anchored `Plan: <id>`,
     matched as fleet-watch's `MARKER` is, so a longer id cannot satisfy a
     shorter one. A body with more than one `Plan:` line refuses.
     `plans/<id>.md` is on `main` at `status: ready`, never
     `done`: a spent plan authorises nothing (review 3837).
  3. Under `plans/**`, the PR's file list names at most `plans/<id>.md`, with
     no rename (`previous_filename` set on any plan file refuses). Fetch
     that file's content at the base and head SHAs through the contents API.
     The two must differ only in the front-matter `status:` line, from
     `ready` to `done`. The file list carries no patch, so the comparison is
     by content.
  4. The PR changes nothing under `docs/adr/**` or `tests/lane/**` (the
     `tests` kind of ADR-0014), and none of the files on `ENFORCING`. That is
     a constant in `bin/fleet-merge` naming `bin/fleet-merge` itself,
     `bin/fleet-deps`, `bin/fleet-watch`, `bin/fleetlib.py`,
     `bin/fleetforge.py`, `bin/fleet-config`, `bin/fleet-install-hooks`,
     `bin/fleet-secret-guard`, `config/secret-patterns.conf`, and both
     `launchd` units (ADR-0019 §4).
  5. The author is none of the `agent_merger`, `reviewer` or
     `second_reviewer` roles' accounts (plan 0106), resolved from the role
     table, never literals.
  6. The `reviewer` and `second_reviewer` accounts each have an `APPROVED` review whose
     `commit_id` is the head SHA, not stale and not dismissed, with no later
     non-approving review from either on the head.
  7. The latest `eunomia/deps` status on the head is `success`, and its
     `creator.login` is the `agent_merger` account.
  8. CI is green at the head: every context that is required on `main`
     *other than* `eunomia/deps` is `success`. A missing required context
     counts as not green.
  9. The plan's integration tests pass at the head. `fleet-meet`'s findings
     document for this plan and this head SHA
     (`~/dev/.fleet/work/meetings/<plan>/<head-sha12>/findings.json`, plan
     0102) exists, validates against `config/meeting-findings.schema.json`,
     and records at least one test and every test `pass`. A `fail`, an
     `error`, a `skip`, a missing document, or one for another head all
     refuse. 0102's rule that a skip is never a pass holds here.
  10. Forgejo reports the PR `mergeable`.
  11. *(Withdrawn 2026-11-15 and never built; see the note at the top.)* The
      head contains `main`'s current tip (`git merge-base --is-ancestor
      <main tip> <head>`, the tip read once with the other reads). A PR
      whose CI ran against an older `main` is not merged: green against an
      old base says nothing about the new one. mergebot does not update the
      branch itself; the orchestrator's wait (plan 0144 D4) or a person does.
  12. `main`'s test state (plan 0144 D1) is `green`. Nothing is merged onto
      a `main` whose last test run failed, is still running, or is unknown.
      *(Not built by this plan; plan 0228 builds it.)*

  If all of them hold (ten as built; see the note at the top), call plan
  0107's `fleetforge.merge_pull` with the checked SHA as `head_commit_id`,
  so a push between the check and the merge makes the merge refuse.
- **D1b. A `tests` PR** (ADR-0019 §4) is merged only if all of these hold:
  - the repository is autonomous;
  - the base is `main`;
  - the body carries a line-anchored `Tests-for: <id>` for a plan on `main`
    at `ready` or `done`;
  - every changed file is under `tests/lane/**`, with no rename;
  - the author is the lane wrapper's account, not a reviewer or `mergebot`;
  - both reviewer accounts approved the head;
  - check 8 (CI green) passes;
  - the latest `eunomia/meeting` status on the head (plan 0145) is
    `success` and its `creator.login` is the `agent_merger` account: the
    lane's tests met the implementation at this head and all passed
    *(not built by this plan; plan 0228 builds it)*;
  - check 12 passes *(plan 0228 builds it; check 11 is withdrawn)*;
  - Forgejo reports it `mergeable`, apart from a `WIP:` title.

  *(This paragraph is not built; issue #995.)*
  A lane pull request is opened with its title prefixed `WIP:` (plan 0070:
  Forgejo's create API has no draft field), meaning "not yet read", and
  Forgejo refuses to merge a WIP-titled pull request. On an autonomous
  repository the read is the two tool-less approvals above (ADR-0019 §4,
  plan 0138), so when every condition above holds, mergebot removes the
  `WIP: ` prefix (a title edit, nothing else) and then merges with the same
  checked `head_commit_id`. It never removes the prefix otherwise: a lane
  pull request that is not ready to merge stays marked not read. If the
  edit succeeds and the merge refuses, the next pass sees no prefix and
  re-checks every condition from the start; a refusal is logged as for any
  other merge. On a critical repository mergebot does not act at all, and
  removing the prefix stays with the owner.

  The same `head_commit_id` merge applies.
- **D2. The identity check** is plan 0107's D4 unchanged. The token comes
  from `FLEET_MERGE_TOKEN_CMD`, default `~/bin/fetch-forgejo-mergebot-token.sh`,
  and `GET /user` must return the `agent_merger` login.
- **D3. Every merge and every refusal past check 1 is logged** to the
  unit's own log (stdout under launchd), one line naming the PR, the head
  SHA and the deciding check. A PR that stays blocked on the same check is
  logged once. Only an undecidable read or an identity failure pages,
  through `fleet-watch notify`. There is no info-level page, and a page per
  blocked PR would bury the owner (review 3844).
- **D4. `launchd/org.eunomia.fleet-merge.plist`**, an opshost LaunchAgent that
  runs every 60 s.
- **D5. `docs/fleet-merge.md`**, covering:
  - the ten `src` checks and the `tests` checks;
  - what the merger never touches;
  - how the owner makes a repository autonomous (plan 0105's `set`);
  - that eunomia, talos and hosttools hold the code that enforces this,
    and should stay critical unless the owner decides otherwise.

## 3. Boundaries

- **Never merge a PR that changes any plan other than its own `status:`
  line, or anything under `docs/adr/**` or `tests/lane/**`.** *Why it
  matters:* merge is ignition (ADR-0004). A new or edited plan at `ready` is
  an ignition, and ADR-0019 §2 keeps that decision with the owner. An
  implementation PR's own `ready`→`done` flip ignites nothing, which is why
  it alone is allowed (review 3824). Test PRs keep ADR-0014 §6's human
  reader.
- **Never merge a PR without `Plan: <id>`.** *Why it matters:* an unplanned
  PR has no owner-approved plan behind it, so two bot approvals would be the
  only authority. The status is `success` for such PRs by design (plan 0107),
  so this check must be here (review 3828).
- **Never merge on a status whose creator is not `mergebot`.** *Why it
  matters:* any write collaborator can post any context. Forgejo's required
  check stops a merge, but it does not say who allowed it.
- **Both accounts are required, and they are different accounts.** *Why it
  matters:* ADR-0019 §3's independence is two sessions on two models. One
  account approving twice is one review.
- **Do not retry a failed merge in the same pass, and do not rebase or push
  to make a PR mergeable.** *Why it matters:* a push dismisses both
  approvals, and a merger that writes branches is also an author.
- **Do not call a model, and do not import anything that does.** *Why it
  matters:* ADR-0019 §4 says mergebot is a program, not a model. Every check
  above is a read of forge or file state, so a merge can be explained by
  re-running the checks.
- **Do not relax check 9 for skips.** *Why it matters:* the first real lane
  run skipped at least eight cases where the contract was silent (plan
  0102). A suite that skips is a suite that did not test those cases, and
  "integration tests pass" is the owner's merge criterion.
- **Never schedule an auto-merge (`merge_when_checks_succeed`).** *Why it
  matters:* a scheduled merge fires later, on whatever the head is then, and
  skips every check above. ADR-0019 §4 forbids it.
- **Do not act on critical repositories at all**, not even to comment.
  *Why it matters:* the owner merges there. A bot comment is noise on the one
  queue a human reads.

## 4. Definition of done

`tests/test_fleet_merge.py`, against a fake forge, proves:

- the happy path merges exactly once, with `head_commit_id` equal to the
  checked SHA, including a PR that flips its own plan `ready`→`done`;
- each of checks 1–10 failing alone leaves the PR unmerged, and the report
  names that check;
- no merge for:
  - a PR with no `Plan:` line;
  - a PR whose base is not `main`;
  - a PR that also edits another plan, or its own plan's body;
  - a PR that adds `plans/0999-x.md`;
  - a PR that touches `docs/adr/`, `tests/lane/`, or any `ENFORCING` file;
  - a PR citing a plan already `done` on `main`;
  - a PR with `Plan: 0105` when the plan id is `0105-a-…`, or the reverse;
  - a PR that renames a plan file;
- no merge when a `success` status was created by `implbot`;
- no merge when `revbot` approved twice with no `rev2bot` review;
- `GET /user` returning anything but `mergebot` refuses the run and merges
  nothing;
- a repository with no `autonomy` row is skipped with no forge write;
- a `src` PR with a findings document holding one `skip`, or holding the
  right plan but another head SHA, does not merge;
- a `src` PR with a required CI context `pending` does not merge;
- a `tests` PR touching a file outside `tests/lane/`, or approved by only
  one reviewer, does not merge; one meeting D1b merges.

Also: `python3 -m pytest tests/test_fleet_merge.py -q` passes, and `plutil
-lint` on the plist is clean.

## 5. Handoff

Tell the owner that plan 0102 runs a lane only after a *human* approves the
lane PR. On an autonomous repository, ADR-0019 gives that approval to the two
no-tool reviews, so 0102's gate needs a follow-up before check 9 can pass
without him.

Record which check blocks most often in the first week. That tells the owner
whether dual review, the status or conflicts is the new bottleneck.

## 6. Resources

- lease: branch `feat/0108-…`; the paths above
- `docs/adr/0019-…` §2–§4; ADR-0014's kinds table
- `fleetforge.merge_pull` (plan 0107 D5)
