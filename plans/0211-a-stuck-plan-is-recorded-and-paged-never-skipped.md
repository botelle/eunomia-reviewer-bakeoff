---
id: 0211-a-stuck-plan-is-recorded-and-paged-never-skipped
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "bin/mopsus", "tests/test_stuck_plans.py", "tests/test_blocked_snapshot.py", "docs/plan-dependencies.md", "docs/mopsus.md", "plans/0211-a-stuck-plan-is-recorded-and-paged-never-skipped.md"]
depends_on: []
---

# A stuck plan is recorded and paged, never skipped silently

## 1. Goal

A `ready` plan whose newest marked PR is merged or closed is reported as
blocked, with its PR, every cycle. `fleet-watch` writes every blocked plan to
`$FLEET_DIR/blocked.json` at the end of each scan. mopsus pages each stuck
plan once, with a brief that offers three actions. A plan waiting on a file
that no plan in the fleet will create is reported as `orphan` rather than as
an ordinary wait. Nothing is done automatically.

## 2. Deliverables

**D1. The dedupe branch reports instead of skipping.** In `_cycle`, the
branch under `# a closed/merged marked PR is done, unless the owner says
redispatch` ends today in two bare `continue`s: `newest is None` and
`comment is None`. When `_redispatch_comment` answers `ok` True with no fresh
comment, classify `newest` and report it through `_report_blocked`, then
`continue`. It still never spawns.

| newest marked PR | `form` | `reason` | `detail` |
|---|---|---|---|
| merged, body has no `Plan-partial: <id>` line | `built` | `built-not-done` | `#<n> merged <merged_at>; the plan still says ready` |
| merged, body has `Plan-partial: <id>` | `built` | `partial` | the `Remainder:` text from the next line, or `no Remainder: line` |
| closed without merge | `rejected` | `closed-unmerged` | `#<n> closed <closed_at> without merge` |

- `dependency` is `pr:#<n>`, so a new marked PR is a new transition and emits
  a new `plan-blocked` event. The event detail gains `"pr": <n>`.
- Add one parser, `partial_remainder(body, plan_id)`, beside `MARKER`. It
  returns `None` when the body has no line `Plan-partial: <plan_id>`
  (line-anchored, matched the way `marked_pr`'s needle is). Otherwise it
  returns the text after `Remainder:` on the next non-empty line, or `""` when
  that line is missing. Plan 0212 imports this function, so it is the only
  definition.
- `newest is None` after `marked_pr` returned a PR cannot happen on a
  readable listing. Keep the `continue`, and add a `warn`.
- `ok` False (comments unreadable, no pinned uid, a bad timestamp) keeps
  today's `continue` without a report. The answer is unknown, and paging
  "stuck" over a `redispatch` comment that could not be read would be wrong.
- **Move `_clear_blocked`.** It runs today after the overlap check, before
  `marked_pr`. If it stays there, every cycle clears the state file and the
  page marker that D1 just wrote, so the event is emitted again every cycle.
  Call it only once the plan is known not to be stuck: an open marked PR, no
  marked PR, or a fresh `redispatch`. When dedupe is unreadable, neither
  clear nor report.
- `_report_blocked` gains `page=True`. The `built` and `rejected` forms pass
  `page=False`: mopsus pages them (D4), and a second "Plan blocked" page from
  `fleet-watch` would duplicate it. Every existing call is unchanged.
- `--dry-run` prints `DRY-RUN blocked …` for these, like the existing
  dependency and overlap blocks, and writes nothing.

**D1b. A wait that nothing will satisfy is `orphan`.** Measured 2026-11-07,
across the 45 repos in the pin's `repos.conf`: intakebot 0016 waits on
`lab/fleet_questions.py`, eunomia 0084 (since 2026-09-28) on
`docs/measurements/followup-triage-accuracy.md`, and most of devicerepo
0002–0015 on files such as `lib/BeamStatus/src/BeamStatus.h`. No plan in any
repo leases any of them, so these plans never start. Today they are reported
exactly like a path that a queued plan will create next week.

- **The producer index.** Build it once per cycle from the plan files the
  scan loop already reads: for each repo, every plan at `ready` or `draft`
  with its `paths` lease. A path is *produced* when some plan other than the
  waiting one has a lease entry that matches it. Use the matcher the lease
  check uses (`_plan_overlap_block`'s path comparison), not `fnmatch` or
  `startswith`, so that "overlaps a lease" and "is produced by a lease" agree.
- **Which edges.** Check every `path:` entry in `depends_on` that is unmet,
  not just the first one `_plan_dependency_block` returns. A plan whose
  second edge is orphaned is stuck for good, even while its first edge waits
  normally. A cross-repo `path:<owner/repo>:<p>` edge looks in that repo's
  index entry.
- **Unknown is not orphan.** If the repo an edge points into was not read
  this cycle (held, skipped, unreadable, not in `repos.conf`, or past a cap
  break), the producer is unknown. Do not report `orphan` for that edge.
- **Reporting.** When the edge `_plan_dependency_block` returns is orphaned,
  report it with the same `dependency` and `form` (`path`), reason `orphan`
  and detail `no plan leases <p>`. When a later edge is orphaned and the first
  is not, report the first edge as today. Either way the D2 entry carries
  `orphans`, the list of every orphaned edge, written exactly as it appears in
  `depends_on`. It is `[]` for every other entry.
- **No page.** `fleet-watch` already pages a new block once, through
  `_report_blocked`. An orphan is a re-plan for the owner to pick up from the
  lynceus view (plan 0051), not something to repeat on his phone.
- `--dry-run` prints `DRY-RUN blocked … (orphan)` like the other blocks.

**D2. `blocked.json`.** At the end of every `_cycle` that reached the
per-repo scan loop, and not under `--dry-run`, write
`lib.fleet_dir() / "blocked.json"` atomically (a temp file in the same
directory, then `os.replace`). A cycle that returns before the loop (broker
down, no token, orchestrator not ready, `repos.conf` unreadable) leaves the
previous file in place. Its `written_at` shows how old it is.

```json
{"v": 1, "written_at": "2026-11-06T12:00:00Z", "cycle_complete": true,
 "held_repos": [{"repo": "operator/x", "gate": "vendor:muse",
                 "until": "2026-11-09T00:00:00Z", "seat": "implementer#1 sub-codex"}],
 "skipped_repos": [{"repo": "operator/y", "why": "main-red"}],
 "blocked": [
   {"repo": "operator/eunomia", "plan": "0196-…", "dependency": "overlap:0176-…",
    "form": "overlap", "reason": "overlap", "detail": "…",
    "since": "2026-11-05T21:00:00Z", "pr": 1334, "handle": null, "orphans": []}
 ]}
```

This is the shape lynceus plan 0051 is written against. Keep every key and
its meaning. A later change may only add fields.

- `blocked`: one entry for each `_report_blocked` call this cycle, which
  covers dependency blocks, overlap blocks and D1's stuck forms, with the
  same `dependency`, `form`, `reason` and `detail` that call received.
  - `since`: when this exact `dependency|reason` was first seen. Use the
    mtime of the `<key>.blocked-state` file, which is written only on a
    transition. Write the file before reading its mtime.
  - `pr`: for an overlap block, the open PR number named in its detail; for
    a stuck form, the marked PR. Otherwise `null`. Return the number
    beside the detail, and do not parse it out of the text.
  - `handle`: for a stuck form, the mopsus handle recorded for
    `(repo, plan, pr)` in `mopsus.state.json`'s `stuck_paged` (D4), read
    only. `null` before mopsus has paged it. lynceus needs the handle for the
    "mark done" action.
  - `orphans`: D1b's list of orphaned `depends_on` entries, or `[]`.
- `held_repos`: one entry for each repo that `_hold_for` skipped, with
  `gate` (the scope), `until` (`resets_at`, or `null`) and `seat`.
- `skipped_repos`: repos the loop skipped before reading plans. `why` is one
  of `undetermined`, `refused`, `main-red` (plan 0144) or `plans-unreadable`.
  Without this, a reader cannot tell "nothing blocked" from "not scanned".
- `cycle_complete`: `false` when either `live >= effective_cap` break left
  repos or plans unread. Readers show that as partial.
- A plan skipped for any other reason is not listed: in flight, dedupe
  unreadable, review path held, refused by the human-merge gate (it pages
  on its own), or `main` moved under the read. These are either running or
  transient, and none is a dependency a reader could act on.
- A write that fails is warned once per cycle and never stops dispatch.

**D3. The summary line.** `cost_note()` appends `; stuck: N` when any plan
was reported with a D1 form this cycle.

**D4. mopsus: the stuck-plan sweep.** A new `stuck_sweep(dry_run=False)`,
called from `main()` after `review_retry_sweep`. Like the review-retry
sweep, it does not dispatch and has its own idempotence. `sweep()`'s return
value and its `mopsus: N paged, …` line are unchanged.

- Read `lib.fleet_dir() / "blocked.json"`. If it is missing, unparseable,
  `v` is not 1, or `written_at` is more than 2 hours old, page nothing and
  write one stderr line. A stale file can still list a plan the owner has
  since redispatched. Cycles have been measured at ~1,230 s under load
  (plan 0209), so 2 hours is several cycles.
- Take the entries whose `form` is `built` or `rejected`. Skip a repo whose
  `config/mopsus.conf` mode is `off`.
- Key: `"<repo>|<plan>|<pr>"` in a new state namespace `stuck_paged`, which
  `_load_state` normalises like `review_paged`. A key already present is
  never paged again, so a later cycle that still lists the plan sends
  nothing.
- For a new key, write a brief (D5), mint a handle, and record `{handle,
  repo, plan, pr, form, reason, detail}`. Then page with `compose_page(repo,
  plan, "<reason> #<pr>", handle)`.
- **First run.** If the state file has no `stuck_paged` key at all, this is
  the first stuck sweep. Brief and record every entry, and send one summary
  page, `mopsus: first stuck-plan sweep — N stuck plans found` and then
  `mopsus list`. Do not send one page per plan. This is the precedent of plan
  0050's D5: the 2026-11-06 scan found six such plans.

**D5. The brief and its actions.** The header line is `Stuck plan: <repo>
<plan>`, followed by the PR, form, reason and detail, and then a numbered
shortlist. Keep it as data in a new `STUCK_ACTIONS` constant, outside
`CLASS_ACTIONS`, for the reason `REVIEW_QUOTA_ACTIONS` gives
(`tests/test_mopsus_classify.py` pins `CLASS_ACTIONS`' keys).

1. `redispatch`: the owner comments a line `redispatch` on `#<pr>` (Minos
   link and forge link, as `build_actions` builds them), and `fleet-watch`
   dispatches a fresh run on its next cycle (`docs/redispatch.md`). Cost: a
   whole new implementation session.
2. `mark-done`: run `mopsus <handle>`. The session that opens must read the
   plan in full on `main`, including §5 Handoff, and the PR. Only then may it
   propose a plan PR that sets `status: done`. If §5 or the PR says the plan
   stays `ready`, it must say so and propose nothing. Cost: one reviewed plan
   PR.
3. `abandon`: the same session proposes `status: abandoned`. Cost: one
   reviewed plan PR, and every plan that depends on this one stays blocked
   until its edge is edited.

For the `partial` reason, the brief prints the `Remainder:` text above the
list, because it usually answers the question already.

- `mopsus list` also lists the `stuck_paged` handles, as `<handle>\t<repo>\t<plan>\tstuck:#<pr>`,
  read from the state entry rather than the brief.
- `mopsus <handle> --format json` answers for a stuck handle from its state
  entry: `{handle, repo, plan_id, lease: null, class: "stuck-plan", reason,
  pr, actions}`, where each action carries `cost` and, for `redispatch`,
  `pr` and `links`. These are the keys `failure_view` already prints, so
  lynceus's existing reader works.

**D6. Docs.**

- `docs/plan-dependencies.md`, "Reading what is blocked": the four new
  reasons in the reason table (`orphan` included, with the producer rule and
  "unknown is not orphan"), the `pr` detail field, `blocked.json` and its
  fields, and that the stuck forms are paged by mopsus and not by
  `fleet-watch`.
- `docs/mopsus.md`: a section on the stuck-plan sweep. Cover its input, its
  key, the 2-hour staleness rule, the first-run summary, the three actions,
  and why none of them runs by itself (§3).

**D7. Tests.**

- `tests/test_stuck_plans.py` (new), with `fleet-watch`'s fake forge, as
  `tests/test_fleet_watch.py`'s `_rd_world` builds it:
  - a merged marked PR with no partial line → one `plan-blocked` event with
    form `built`, reason `built-not-done` and `pr`; no spawn; no `fleet-watch`
    page;
  - the same over three cycles → still one event, and the state file
    survives (this fails with `_clear_blocked` in its old place);
  - `Plan-partial: <id>` plus `Remainder: 0214-…` → reason `partial`, with
    the remainder in the detail; without the `Remainder:` line, the detail
    says so;
  - `Plan-partial: <other-id>` does not count for this plan;
  - a closed, unmerged marked PR → form `rejected`, reason
    `closed-unmerged`;
  - a fresh owner `redispatch` → spawns and reports nothing;
  - unreadable comments → no report and no spawn;
  - a second, newer marked PR → a new event (`dependency` changed);
  - mopsus: one page per `(repo, plan, pr)` across three sweeps; a new PR
    on the same plan pages again; a file with `written_at` 3 hours old pages
    nothing; mode `off` pages nothing; the first sweep sends one summary for
    three plans; `mopsus list` and `--format json` show the stuck handle;
  - orphans: a `path:` edge that no other plan leases → reason `orphan`,
    detail `no plan leases <p>`; the same path leased by a `ready` plan in
    the same repo → an ordinary `unmet`; leased only by the waiting plan
    itself → `orphan`; leased by a `done` or `abandoned` plan only →
    `orphan`; a glob lease (`lib/**`) produces a path under it; a cross-repo
    edge into a repo leased there → not orphan, and into a repo not read this
    cycle → not orphan; a plan whose first edge waits normally and whose
    second is orphaned → reported on the first edge, with `orphans` naming
    the second;
  - no code path in either program changes a plan file, comments on the
    forge or spawns for a stuck plan. Assert that the fake forge saw no
    write and that no `Popen` ran.
- `tests/test_blocked_snapshot.py` (new): lynceus plan 0051 depends on this
  path existing on `main`, so it is created here and keeps that name.
  - after a cycle, the file parses and has exactly the D2 top-level keys
    (`v`, `written_at`, `cycle_complete`, `held_repos`, `skipped_repos`,
    `blocked`), and each entry has the D2 keys;
  - a dependency block, an overlap block (with `pr`) and a stuck plan all
    appear; an in-flight plan does not;
  - `since` stays the same across two cycles with the same blocker, and
    changes when the blocker changes;
  - a `_hold_for` repo appears in `held_repos` with `until`; a red-`main`
    repo appears in `skipped_repos`;
  - a cap of 1 with two dispatchable plans → `cycle_complete: false`;
  - `--dry-run` writes no file; a cycle that returns early (no token)
    leaves the previous file byte-identical;
  - a crash between write and rename leaves the old file whole. Monkeypatch
    `os.replace` to raise, and the old file still parses.

## 3. Boundaries

- **Never change a plan's status automatically, in either program.** *Why
  it matters:* of the six stuck plans found on 2026-11-06, the two examined
  closely were left at `ready` on purpose. talos 0040's reviewer-uid
  README §10 says it must stay ready. eunomia 0207's handoff keeps it ready
  until the arg0-macos blocker has its own plan. talos#294 and eunomia#1387
  each tried to flip one to `done` and were refused at review. Automation
  that flipped them would have done the wrong thing twice out of two. The
  owner chose (2026-11-06) to page and let the owner pick. `done` and
  `abandoned` stay reviewed merges (`docs/plan-triage.md`).
- **Never spawn on a stuck plan.** *Why it matters:* a merged PR means the
  work, or part of it, is on `main`. A fresh session rebuilds it on top of
  itself. The only re-dispatch is the owner's `redispatch` comment, which
  plan 0086 bounds to one attempt per comment.
- **Never post, comment or merge as the owner, and never write to the
  forge.** *Why it matters:* the actions are things the owner does. mopsus
  only describes them and gives the links. lynceus plan 0048 §3 has the same
  rule, and `docs/declared-behaviour.md` records both programs as forge
  read-only.
- **No `redispatch` comment from mopsus or its session.** *Why it matters:*
  `_redispatch_comment` trusts only the owner's uid (`FLEET_OPERATOR_UID`), so
  a comment from any fleet account is ignored. Writing one would also make
  the brief's first action look done when it is not.
- **The `mark-done` session reads the plan's §5 before it proposes
  anything.** *Why it matters:* §5 is where an author records that a plan
  stays ready (eunomia 0207). The reviewers of talos#294 and eunomia#1387
  caught the flips only because they read it.
- **Do not lease `docs/declared-behaviour.md`.** *Why:* this plan changes no
  route, screen, program or CLI argument. Seventeen ready plans hold that
  file or wait on it (0176, 0181, 0183, 0185–0187, 0189, 0191, 0194,
  0196–0198, 0200, 0201, 0203, 0208, 0209), so leasing it would queue this
  plan behind all of them. Its fleet-watch and mopsus "Writes" entries do
  gain `blocked.json`, the stuck pages and the `stuck_paged` state. Plan 0212
  leases that file anyway, because `fleet-prhook` starts writing to the
  forge, and it records both changes. It depends on this plan's test file,
  so it always lands after this one.
- **`blocked.json` lists, and never ranks.** *Why:* lynceus 0051 computes
  what each blocker frees from this file and `fleet-plan ledger` edges.
  Computing it in two places would let them disagree.
- **Keep the `blocked.json` shape exactly. Only add fields.** *Why:* lynceus
  0051 is written against it, and a renamed key fails there silently, as an
  empty view.
- **An orphan is reported, never repaired.** Do not edit the waiting plan's
  `depends_on`, mark it `draft` or `abandoned`, or draft the missing plan.
  *Why:* the same file can be missing for three different reasons. An
  author can mistype a path (fix the edge), a step can belong to the owner
  rather than to a plan (devicerepo's hardware), or a producing plan can simply
  not be written yet (intakebot 0016). Only the owner can tell which.
- **Report `orphan` only when the producer is known to be absent.** *Why:* a
  false orphan tells the owner to re-plan work that a plan in an unscanned or
  held repo is about to build. Silence on an unknown costs one more cycle;
  a wrong orphan costs a re-plan.
- **Do not add the stuck reasons to `CLASS_RULES` or `CLASS_ACTIONS`.**
  *Why:* `tests/test_mopsus_classify.py` pins those two to each other, and a
  stuck plan is not a failed lease. It has no `dispatch` row, no lease and no
  log.
- **Do not page from `fleet-watch` for the stuck forms.** *Why:* mopsus
  pages them with a handle. A bare "Plan blocked" page as well would be two
  pages for one fact, and the bare one carries no action.
- **Tests never touch the real fleet dir.** *Why:* a test `blocked.json` or
  `mopsus.state.json` in `~/dev/.fleet` is read by the live mopsus and
  lynceus.

## 4. Definition of done

- `python3 -m pytest tests/test_stuck_plans.py tests/test_blocked_snapshot.py`
  passes.
- `tests/test_fleet_watch.py` (the plan 0086 redispatch tests),
  `tests/test_plan_dependencies.py`, `tests/test_plan_overlap_hold.py`,
  `tests/test_plan_dependencies_cross_repo.py`, `tests/test_mopsus.py`,
  `tests/test_mopsus_classify.py` and `tests/test_mopsus_review_retry.py`
  pass unchanged.
- With `_clear_blocked` moved back above `marked_pr`, the three-cycle test
  fails. The session shows that failing run.
- `bin/fleet-watch --dry-run` against the live forge prints a `DRY-RUN
  blocked … (built-not-done)` line for at least one of the six plans in §3,
  and writes no `blocked.json`. Paste the line into the PR body.
- The full suite has no failures beyond those already failing on `main` when
  the work starts. List them in the PR body.

## 5. Handoff

In the PR body:

- Every plan the first live cycle reports as `orphan`, with its edges.
  Expect intakebot 0016, eunomia 0084 and most of devicerepo 0002–0015. Name any
  difference.
- The six plans the first live cycle reports as stuck, with each one's
  reason. Expect eunomia 0207, talos 0040, lynceus 0046, usagebar 0001,
  infra 0008 and infra 0010. Name any difference.
- That the first mopsus sweep after the pin advances sends **one** summary
  page, and how to read the handles (`mopsus list`).
- Whether `since` for an existing blocker reset when the pin advanced. It
  should not, because the state files survive.
- A note for plan 0212: `partial_remainder` is the function to import.

## 6. Resources

- `bin/fleet-watch`: `_cycle` (the dedupe branch, the scan loop and its two
  cap breaks, `_hold_for`, `main_held`), `_report_blocked`, `_clear_blocked`,
  `_blocked_state_file`, `newest_closed_marked_pr`, `_redispatch_comment`,
  `_plan_overlap_block`, `cost_note`, `MARKER`.
- `bin/mopsus`: `sweep`, `review_retry_sweep` (the precedent for a second
  sweep with its own idempotence), `compose_brief`, `compose_page`,
  `compose_first_run_page`, `_load_state`/`_save_state`, `build_actions`,
  `failure_view`, `handle_view`, `list_handles`, `cmd_list`, `main`.
- `docs/redispatch.md` (read only): the gesture the first action names.
- Lease overlap: `bin/fleet-watch` with 0181, 0187 and 0209; `bin/mopsus`
  and `docs/mopsus.md` with 0169. fleet-watch runs overlapping plans one
  after another.
