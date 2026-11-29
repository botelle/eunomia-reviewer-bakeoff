---
id: 0187-watcher-logs-explain-failures-and-rotate
status: ready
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
- Rotate the active file at a safe cycle boundary when about seven days old. Archive it under a unique dated name and gzip it after the active writer has switched to a fresh watch.log. Keep archives by default and document their location.
- Make descriptor ownership explicit. The resident writer must reopen the file it owns. Update the LaunchAgent so inherited stdout/stderr descriptors do not keep writing to the archived inode. Keep startup diagnostics visible and document owner installation of the changed unit. No HTTP route or screen changes.

## 3. Boundaries
- Preserve dedupe refusal and retry-on-next-cycle semantics because an unreadable listing cannot authorize a duplicate dispatch or an orphan page.
- Log bounded metadata only because raw Forgejo response bodies and request headers can carry sensitive data.
- Do not copy-truncate an actively written file or compress an open inode because either can lose records. A failed rotation or gzip must leave a readable log and a recoverable uncompressed archive. Do not restart active jobs to rotate the log.

## 4. Definition of done
- Simulate a page-two 503, transport failure, malformed response and page cap. Assert timestamp and cause are visible, one failed listing explains multiple plan warnings, and no orphan page or duplicate dispatch occurs.
- Use a fake clock and temporary files to cross seven days. Prove pre-rotation records are readable in the dated gzip and new records land in the new watch.log. Exercise compression failure and archive-name collision. Demonstrate tests catch a writer left on the old inode and a warning with its cause removed.
- Run watcher and LaunchAgent tests. On the installed unit, verify the live file receives new records after rotation and document how to follow it across replacement.

## 5. Handoff
Record the archive naming convention, UTC timestamps, deployment command and observed active-file switch. Name any pending owner installation.

## 6. Resources
Claim the listed paths. Read the installed watcher, its LaunchAgent and run-a-service. Plan 0181 shares the watcher lease, so this plan waits for it. The motivating warnings were for Eunomia 0148 and 0169.
