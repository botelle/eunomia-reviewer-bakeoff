---
id: 0238-fleet-sessions-says-which-session-is-on-which-pr
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-sessions"
  - "tests/test_fleet_sessions.py"
  - "tests/fixtures/sessions/**"
  - "docs/fleet-sessions.md"
  - "docs/declared-behaviour.md"
  - "docs/declared-behaviour/fleet-sessions.md"
  - "plans/0238-fleet-sessions-says-which-session-is-on-which-pr.md"
depends_on: []
---

# `fleet-sessions` says which Claude session is working on which pull request and repository, and whether it is waiting on the owner

## 1. Goal

One read-only command, `fleet-sessions list --json`, lists every recent
Claude Code session on opshost: the owner's desktop sessions and the fleet's own
orchestrator, review and lane sessions. Each one shows:
- its title and kind;
- whether it is working, idle, or waiting on the owner, and the question when
  it is waiting;
- the repositories and worktrees it has been in;
- the pull requests it opened or pushed, with each one's state.

A second command, `fleet-sessions stamp`, is the one writer that records a
session's link to a pull request.

## 2. Deliverables

### Why (owner, 2026-11-16)

The owner feeds 5 to 12 desktop sessions at once, alongside the fleet's
dispatches, and cannot tell which session is on which PR or repo ("very hard
to keep track"). This is the data layer of a tracker the owner wants:
- in Lynceus on the phone;
- in the Claude desktop sidebar;
- later, in Intakeapp.

Those are separate plans that read this command. The owner agreed the order
on 2026-11-16: this data first, then the stamps (operator/hosttools), then
Lynceus, then a desktop mod.

**Measured 2026-11-16 on opshost:**
- Every shell a session runs carries `CLAUDE_CODE_SESSION_ID` (the transcript
  uuid, which `fleet.db` `session.session_uuid` also holds) and
  `CLAUDE_CODE_HOST_SESSION_ID` (the desktop app's `local_…` id, which its
  links use: `claude://claude.ai/epitaxy/<local id>`).
- Each transcript (`~/.claude/projects/<slug>/<uuid>.jsonl`) carries:
  - a `custom-title` record;
  - `cwd` on every user and assistant record. This is how a worktree such as
    `/Users/operator/dev/wt/lynceus-fleet-holds` shows up, even though every
    desktop session's own project directory is the home directory;
  - on its last assistant record, `stop_reason`: `tool_use` while it works,
    and `end_turn` or `stop_sequence` once it has ended its turn;
  - a turn that ends with a question carries it as the `ask` input of an
    `mcp__ccd_turn__wrap_up` tool use, in that final turn.
- `fleet.db` `session` (from `bin/fleet-collect`) has 7,119 sessions with
  title, first and last timestamp, and tokens. `tool_use.target` keeps only a
  command's verb, so nothing there links a desktop session to a PR today.

### D1. The table and its one writer

A table `session_link` in `fleet.db`:

| column | meaning |
|---|---|
| `session_uuid` | `CLAUDE_CODE_SESSION_ID` |
| `host_session_id` | `CLAUDE_CODE_HOST_SESSION_ID`, or `NULL` for a session not run by the desktop app |
| `repo` | `owner/name` |
| `pr` | the pull request number |
| `kind` | `opened`, `pushed` or `backfill` |
| `created_at`, `updated_at` | UTC ISO-8601, stamped in one helper |

Primary key `(session_uuid, repo, pr)`. A repeat stamp updates `updated_at`,
and raises `kind` from `pushed` to `opened` but never back down. The service
writes every row and no person edits one, so there are no actor columns and
no history table (the owner's data-model rule, 2026-10-16).

`fleet-sessions stamp --repo <owner/name> --pr <n> --kind opened|pushed`
reads both ids from its environment, and refuses (exit `2`) when
`CLAUDE_CODE_SESSION_ID` is absent. Every other failure exits `1` with one
line on stderr. A caller (the hosttools scripts) must never fail its own work
because a stamp failed, and the doc says so.

### D2. `fleet-sessions list [--hours N] [--json]`

Read-only. It lists sessions whose transcript changed in the last `N` hours
(default 24). For each:

- `session_uuid`, `host_session_id` (from `session_link`, else `null`),
  `title`, `last_activity`, and `link` (`claude://claude.ai/epitaxy/<local
  id>`, only when the host id is known).
- **`kind`:**
  - `fleet-orchestrator` when the project directory is a fleet worktree
    (`…-fleet-work-…-branch--feat-…`); it carries `repo` and `plan` from the
    `dispatch` view;
  - `review` when it is a reviewer's;
  - `lane` for a test lane's;
  - otherwise `desktop`.
- **`state`:**
  - `working` when the last assistant record stopped for `tool_use` and the
    transcript changed in the last 10 minutes;
  - `waiting` when the last turn ended and its `wrap_up` carried an `ask`, with
    `ask` (at most 300 characters) included;
  - `idle` when it ended with no `ask`;
  - `unknown` when the transcript cannot be read or does not look like this.
- **`worktrees`:** the distinct `cwd`s under `~/dev/wt/` and `~/dev/<repo>`
  seen in the transcript. **`repos`:** each one's `origin` remote as
  `owner/name`, read once per path and cached.
- **`prs`:** the `session_link` rows, plus the `dispatch` view's PR for a
  fleet orchestrator. Each one carries the forge's current `state`
  (`open`, `merged` or `closed`), `title`, and for open ones the latest review
  state per reviewer and the combined status. These are read with the
  implbot token, with a short cache (60 s), so `list` costs at most one forge
  read per PR per minute.
- **`finished`:** true when every one of its PRs is merged or closed, and it
  has at least one. This is the archive hint the owner asked for.

`--json` is the contract the Lynceus and desktop-mod plans read. Without it,
one line per session.

### D3. Backfill

`fleet-sessions backfill` scans transcripts once for `forgejo-open-pr.sh`
results: the `<owner/repo>#<n> by implbot — <url>` line its own output
prints. It writes those as `kind: backfill`, so today's live sessions show
their PRs before any stamp exists. It is idempotent. A transcript it cannot
parse is skipped and counted.

### D4. Docs

`docs/fleet-sessions.md`: the commands, the JSON shape, how each field is
derived, and the transcript-format dependency (below). Also the declared
behaviour of `bin/fleet-sessions`. **Edit whichever declared-behaviour layout
is on `main`.** If plan 0221 has split it, edit
`docs/declared-behaviour/fleet-sessions.md`. Never create the layout that is
not on `main`.

## 3. Boundaries

- **Never print transcript text except the `wrap_up` `ask`, capped**, because
  transcripts hold everything a session saw: secrets that passed through a
  tool, other people's data, the owner's own words. The `ask` is the one field
  written to the owner. Pass it through `bin/fleet-collect`'s `_redact`
  (the same patterns as `bin/orchestrator`'s `_redaction_patterns`) before
  output.
- **Read the transcript format in one function, with fixtures, and answer
  `unknown` for anything it does not recognise**, because the format belongs to
  Claude Code, not to the fleet, and changes with releases. A format change
  must show up as `unknown`, never as a confident wrong state.
- **Read the tail, not the whole file, for `state`**, because some transcripts
  are tens of megabytes and `list` runs from an API on every refresh. Worktrees
  may come from the collector's cached pass, or from a bounded scan whose cost
  is recorded in the PR.
- **One writer for `session_link`**, `fleet-sessions stamp`, because every
  other program reading the table must be able to trust how a row was made.
- **Do not act on a session**: no archive, no message, no open. This command
  answers questions. The desktop mod does the acting (a later plan).
- **Change nothing in `bin/fleet-collect`**, because its tables are rebuilt
  from transcripts and it has its own plans. Read its `session` table only.

## 4. Definition of done

- `tests/test_fleet_sessions.py` (new), with fixture transcripts under
  `tests/fixtures/sessions/` and a fake forge:
  - A transcript whose last assistant record is `tool_use`, changed 2 minutes
    ago: `working`. The same, changed 20 minutes ago: `idle`.
  - `end_turn` with a `wrap_up` `ask`: `waiting` with the ask. A 1,000-character
    ask is cut to 300. An ask containing a token-shaped string comes out
    redacted.
  - An unrecognised last record, or a truncated file: `unknown`.
  - `cwd`s under `~/dev/wt/` map to repos through their remotes. The home
    directory alone gives no repo.
  - `stamp` without `CLAUDE_CODE_SESSION_ID`: exit `2` and no row. Repeating a
    stamp: one row, `updated_at` moves, `opened` is never lowered to `pushed`.
  - `backfill` finds the PR in a transcript that holds the `forgejo-open-pr.sh`
    result line, twice, and writes one row.
  - A fleet orchestrator's session is `fleet-orchestrator`, with the plan and
    PR from the `dispatch` view.
  - `finished` is true only when every linked PR is merged or closed.
  - The forge is read at most once per PR per cache window.
- `python3 -m pytest tests/test_fleet_sessions.py -q` passes, and so does the
  full suite the repo's CI runs.
- `python3 bin/fleet-plan lint plans/0238-fleet-sessions-says-which-session-is-on-which-pr.md`
  reports 0 problems.

## 5. Handoff

In the PR body: `fleet-sessions backfill` and then `fleet-sessions list` run on
opshost. Give the counts by kind and state, and the number of desktop sessions
with at least one PR, with no transcript text beyond what `list` prints.

## 6. Resources

- `bin/fleet-collect` (`PROJECTS`, the `session` table), and the `dispatch`
  view (`docs/fleet-db.md`)
- `fleetforge` for the forge reads; `bin/fleet-collect` `_redact`
- The owner's data-model rule (created_at/updated_at; history only for
  user-edited rows)
