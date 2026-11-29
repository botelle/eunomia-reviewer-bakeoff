---
id: 0187-watcher-logs-explain-failures-and-rotate
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "launchd/org.eunomia.fleet-watch.plist", "tests/test_fleet_watch_forge_reads.py", "tests/test_watch_self_restart.py", "tests/test_launchd_units.py", "tests/test_watch_logging.py", "docs/plan-dispatch.md", "docs/declared-behaviour.md", "plans/0187-watcher-logs-explain-failures-and-rotate.md"]
depends_on: ["0181-a-dependency-service-hears-every-merge"]
---

# Watcher logs explain failed lookups and rotate weekly

## 1. Goal
An operator can see when and why a PR dedupe lookup failed, and the resident watcher keeps a current watch.log plus dated compressed weekly archives.

## 2. Deliverables
- Timestamp watcher log lines in UTC with an explicit timezone. On a failed PR listing, report repo, operation, page and HTTP status or the available transport error category. Distinguish malformed responses and a pagination cap. Log the underlying failure once per repo per cycle and make the affected plan warnings point to it.
- Rotate the active file at a safe cycle boundary when about seven days old. The active file is `~/dev/.fleet/watch.log`, the unit's `StandardOutPath` today. Archive it as `~/dev/.fleet/logs/archive/watch-<start>-<end>.log.gz` (one file per week: a second, a third, and so on), and gzip it only after the active writer has switched to a fresh watch.log. Keep every archive by default, with no pruning in this plan. operator/infra plan 0020 (infra#232) backs up that directory under restic tag `fleet-logs`, and its USB stager copies it (owner, 2026-11-03: the archives are backed up).
  - **Dates.** `<start>` and `<end>` are UTC calendar dates written `YYYYMMDD`, both inclusive. `<start>` is the date of the file's first timestamped record. A file with no timestamped record, such as today's 43 MB watch.log, which predates this plan's timestamps, uses the file's birth time (`st_birthtime`; that file's is 2026-09-08). `<end>` is the date of the rotation. "About seven days old" is measured from `<start>`'s instant. A name that already exists gets `-2`, `-3` and so on before `.log.gz`, and never overwrites.
  - **Atomic publish.** Rename the switched-out file to `~/dev/.fleet/logs/watch-<start>-<end>.log`, outside `archive/`. Gzip it to a temporary name in `archive/` that does not match `watch-*.log.gz` (for example `.watch-<start>-<end>.log.gz.partial`). Fsync it, `gzip -t` it, then rename it to its final name, and only then delete the uncompressed copy. A backup that runs during the gzip may capture the `.partial` file, but never a truncated file under an archive's name. infra 0020's restore probe picks the newest `watch-*.log.gz`. A leftover `.partial` from a crash is removed and the gzip redone on the next rotation attempt.
  - The first rotation archives today's existing watch.log the same way.
- Make descriptor ownership explicit. The resident writer must reopen the file it owns. Update the LaunchAgent so inherited stdout/stderr descriptors do not keep writing to the archived inode. Keep startup diagnostics visible and document owner installation of the changed unit. No HTTP route or screen changes.

## 3. Boundaries
- Preserve dedupe refusal and retry-on-next-cycle semantics because an unreadable listing cannot authorize a duplicate dispatch or an orphan page.
- Log bounded metadata only because raw Forgejo response bodies and request headers can carry sensitive data.
- Keep the archive directory fixed at `~/dev/.fleet/logs/archive/` and outside `snapshots/`, because infra 0020 names that path. It backs it up under its own tag, `fleet-logs`, which is never passed to `forget`. `snapshots/` is backed up under `fleet-db`, which `fleet-restic` thins with `forget --keep-daily 30 --keep-weekly 12 --prune`, so an archive there would fall out of old restic snapshots.
- Do not copy-truncate an actively written file or compress an open inode because either can lose records. A failed rotation or gzip must leave a readable log and a recoverable uncompressed archive. Do not restart active jobs to rotate the log.

## 4. Definition of done
- Simulate a page-two 503, transport failure, malformed response and page cap. Assert timestamp and cause are visible, one failed listing explains multiple plan warnings, and no orphan page or duplicate dispatch occurs.
- Use a fake clock and temporary files to cross seven days. Prove pre-rotation records are readable in the dated gzip and new records land in the new watch.log. Exercise compression failure and archive-name collision. Show three consecutive rotations producing three distinct archives in `logs/archive/`, none pruned. Demonstrate tests catch a writer left on the old inode and a warning with its cause removed.
- Exercise the date rules: a file whose first record is timestamped, a file with none (birth-time fallback), a rotation that crosses a UTC midnight, and a second archive for the same dates (gets `-2`). Exercise the publish order: kill the gzip mid-write and show that no `watch-*.log.gz` is partial, the uncompressed copy is intact, and the next attempt completes.
- Run watcher and LaunchAgent tests. On the installed unit, verify the live file receives new records after rotation and document how to follow it across replacement.
- After the first live rotation, prove the backup picked it up. `fleet-restic` has been installed on opshost since 2026-11-03 (`org.eunomia.fleet-restic`, repo `sftp:nashost:/backup/restic`). If infra 0020 is deployed, kickstart that unit once and quote its log lines: a `fleet-logs` snapshot containing the new archive, and a restore probe that passed. If infra 0020 is not deployed yet, say so in the handoff with infra#232's state. That is not a failure of this plan.

## 5. Handoff

**Logging.** Every `warn()` line (and the resident loop's own per-cycle
summary) now carries a UTC timestamp with an explicit `Z`. A failed dedupe
listing (`bin/fleet-watch`'s `_pull_pages`) names the repo, `list_pull_issues`,
the page, and either the HTTP status, `transport error` (status 0 —
`fleetforge.py`'s own collapse of every timeout/DNS/connection failure, kept
that way so no exception text carrying a token ever reaches a log line), or
a malformed-200 report — logged once per repo per cycle via the existing
per-cycle pull-listing memo; every later plan-level "dedupe unreadable"
warning in that same cycle points back to it instead of repeating it.

**Rotation.** `rotate_watch_log()` runs once between cycles in `resident()`.
Active file: `~/dev/.fleet/watch.log`. Archive:
`~/dev/.fleet/logs/archive/watch-<start>-<end>.log.gz` (UTC `YYYYMMDD`, both
inclusive dates, `-2`/`-3`... on a name collision, nothing pruned). The
uncompressed intermediate lives briefly at `~/dev/.fleet/logs/watch-<start>-
<end>.log` between the rename-out and the gzip's publish. Publish is atomic
(`.`-prefixed partial, fsync, `gzip -t`, rename, then delete the
intermediate); a leftover partial from an interrupted attempt is recovered
on the next rotation check regardless of whether a new rotation is due.
Immediately after the rename, the watcher reopens its own fd 1/2 onto a
fresh file at the active path (`os.dup2`) — this is what keeps new records
landing in the new `watch.log` rather than the now-archived inode launchd's
inherited `StandardOutPath`/`StandardErrorPath` fd would otherwise keep
writing into. `tail -f` does not survive a rotation (it follows the
descriptor); `tail -F` does (it follows the path) — recorded in both
docs/plan-dispatch.md and the plist's own comment.

**Deployment.** No functional plist key changed (`StandardOutPath` etc. are
unchanged — only a comment was added), so no `bootout`/`bootstrap` is
required for this change specifically. The code change reaches the running
resident watcher the way plan 0040's self-restart already delivers every
merged change to this file: once the pin this unit runs from advances onto
this PR's merge commit, the watcher ends its own loop between cycles and
`KeepAlive` relaunches it on the new code — no manual step, same as any
other `bin/fleet-watch` change.

**Not yet exercised live**, both DoD items this plan names explicitly as
not a failure of the plan when unmet at implementation time:
- The installed unit receiving new records after a real rotation, and
  "the first live rotation" the backup-probe item depends on, cannot happen
  before this PR is merged, the pin advances, and seven days pass on the
  resident watcher running the new code. That is a post-merge owner check,
  not something this run could produce.
- infra plan 0020 (infra#232) DOES appear deployed on this host already:
  `org.eunomia.fleet-restic` is a registered LaunchAgent (`launchctl list`)
  and `~/dev/.fleet/logs/fleet-restic.log` exists with recent entries. Note,
  though, that `~/dev/.fleet/logs/` already exists on this host, mode
  `0700`, holding `fleet-restic.log` — created by something outside this
  repo's own tracked files (no reference to that path exists in-tree). This
  plan's `logs/archive/` lands inside that same, already-owned directory;
  nothing here changes its permissions. Once a real rotation has run,
  kickstarting `org.eunomia.fleet-restic` once and quoting its `fleet-logs`
  snapshot and restore-probe lines (per the DoD) is the remaining owner
  step — it cannot be done now because there is nothing to back up yet.

## 6. Resources
Claim the listed paths. Read the installed watcher, its LaunchAgent and run-a-service. Plan 0181 shares the watcher lease, so this plan waits for it. The motivating warnings were for Eunomia 0148 and 0169.
