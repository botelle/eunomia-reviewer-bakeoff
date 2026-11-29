---
id: 0092-the-leak-watch-and-collector-see-reviews
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none. No SPEC section, event type or lease shape changes. Principle 6 already binds every byte both tools write."
paths:
  - "bin/fleet-leak-watch"
  - "bin/fleet-collect"
  - "tests/test_leak_watch_roots.py"
  - "tests/test_fleet_collect.py"
  - "plans/0092-the-leak-watch-and-collector-see-reviews.md"
depends_on:
  - 0071-the-leak-watch-knows-the-fleets-own-credentials
---

# The leak watch and the cost collector read the reviewer's published transcripts, and a guard that failed open pages

## 1. Goal

`fleet-leak-watch` and `fleet-collect` read the transcripts that the reviewer
uid publishes (talos plan 0014), as well as the operator's own. That puts
reviews back inside leak detection and cost measurement. `fleet-leak-watch` also
pages when either secret-guard log gains a line, because a new line means the
guard failed open.

## 2. Deliverables

Measured on opshost 2026-09-27:
- Both tools read only `Path.home() / ".claude" / "projects"`
  (`fleet-leak-watch:249`, `fleet-collect:47`).
- Since that day, reviews run as `revbot` (talos plan 0005), so their
  transcripts are outside both tools. Talos plan 0014 copies each one to
  `/Users/Shared/dispatch-review/transcripts/<session_id>.jsonl`, mode `0640`,
  group `staff`.
- `bin/fleet-secret-guard` appends to `<EUNOMIA_FLEET_DIR>/secret-guard.log`
  only when it fails open (`fleet-secret-guard:148`). There are two such logs:
  `~/dev/.fleet/secret-guard.log`, last written 2026-09-07, and
  `/Users/Shared/dispatch-review/guard-log/secret-guard.log`, the reviewer's.
  Nothing reads either.
- Both tools key per-file state by the path relative to `PROJECTS`, and by the
  absolute path otherwise (`fleet-collect:1073-1076`, `fleet-leak-watch:253-256`).
  A second root therefore cannot collide with the first.

- **D1. More than one transcript root.** Both tools read a list of roots:
  `~/.claude/projects` (with its existing `*/*.jsonl` and subagent layouts) and
  `/Users/Shared/dispatch-review/transcripts` (flat, `*.jsonl`). The second can
  be overridden with `FLEET_REVIEWER_TRANSCRIPTS`. A root that does not exist is
  skipped, with one line in the run's output, and is never an error.
- **D2. The collector attributes a published transcript.** A file from the
  second root is recorded under the project name `revbot-reviews`, and its
  session id is the file's stem. That id is the same uuid the `review` table
  already carries as `session_uuid`, so a review's cost joins to its round.
- **D3. A new guard-log line pages.** `fleet-leak-watch` keeps a byte offset for
  each guard log in its existing state file. On growth it sends one page per log
  per run, naming the log path and the number of new lines, never their text.
  `--dry-run` reports the counts and pages nothing, as it does for transcripts.

## 3. Boundaries

- **Never quote a transcript or a guard-log line into a page, the log or the
  state file.** Principle 6 and plan 0006 §3 bind every byte this watcher writes.
  Offsets, hashes, paths and counts only.
- **Don't widen what counts as a finding.** Plan 0071 owns the shapes, and this
  plan depends on it, because both change `bin/fleet-leak-watch`. This
  plan changes where the watcher looks, not what it looks for.
- **Don't read the reviewer's home.** `/Users/revbot` is `drwx------` by
  design (talos plan 0005: the reviewer's account is the boundary). The published
  copy is the only sanctioned read path. Reaching around it with `sudo` or an ACL
  would undo that boundary from the operator's side.
- **Don't treat a missing root as a fault.** The directory exists only after
  talos 0014's owner step, and on a host with no reviewer uid it never exists. An
  error there would page every run on every other host.
- **A guard-log line pages once.** The offset advances only after the page is
  sent. A re-read after lost state re-pages at most once, which follows the
  existing dedupe contract for transcripts.

## 4. Definition of done

1. With a fixture transcript under a temporary second root carrying a
   `github-pat` shape, `fleet-leak-watch` alerts once. A second run alerts
   nothing.
2. `fleet-collect` records that fixture under `revbot-reviews` with the
   file's stem as its session id, and a `review` row with that `session_uuid`
   joins to it.
3. With the second root absent, both tools run clean and print one skip line.
4. Appending two lines to a fixture guard log produces one page naming the path
   and `2`, with neither line's text anywhere in the page, the log or the state.
   A second run pages nothing.
5. The full suite passes.

## 5. Handoff

Record the first review whose cost appeared through D2, and the first guard-log
page if one fires. Record whether the operator's own guard log had lines written
after 2026-09-07 that nobody saw.

## 6. Resources

The `paths` lease above. `bin/fleet-leak-watch` is also leased by plan 0071,
which this depends on. 0071's orchestrator was orphaned on 2026-09-27, so it
needs a `respawn`, which resumes correctly once plan 0091 is built. Talos plan
0014 must be deployed, with its owner step done, before D1's second root holds
anything. D1 tolerates its absence, so no merge hold is needed.
