# eunomia

Fleet control plane for multi-agent workstreams: leases on shared state, an
append-only event log, session heartbeats, and the controls-registry lint.
Named for the goddess of good order.

Born from the 2026-08-17 parallel-workstreams postmortem
(`infra/runbooks/parallel-workstreams-postmortem-2026-08-17.md`): thirteen
sessions at once, and every failure was between lanes, not inside them.

- `SPEC.md` — the ledger, lease, and event contracts (PR #1)
- `docs/fleet-history.md` — the passive half: fleet history derived from Claude Code
  transcripts, with no opt-in (`bin/fleet-collect`, `bin/fleet-snapshot`)
- `docs/feature-plans.md` — the unit of delegated work: a plan states what to build
  **and which local patterns don't apply**, which is what makes one-session-per-feature
  safe (`plans/`, `bin/fleet-plan`)
- `ROADMAP.md` — the PR sequence across eunomia / minos / agent-bus / infra / atlas

Runtime state lives in `~/dev/.fleet/` and is never committed. This repo holds
the code, the schemas, and the hooks.
