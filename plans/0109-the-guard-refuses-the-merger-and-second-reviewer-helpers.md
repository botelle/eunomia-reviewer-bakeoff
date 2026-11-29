---
id: 0109-the-guard-refuses-the-merger-and-second-reviewer-helpers
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: two new cmd rules in the guard's pattern file"
paths:
  - "config/secret-patterns.conf"
  - "tests/test_secret_guard.py"
  - "docs/secret-guard.md"
  - "plans/0109-the-guard-refuses-the-merger-and-second-reviewer-helpers.md"
depends_on:
  - "path:docs/adr/0019-on-an-autonomous-repo-the-plan-is-the-human-approval.md"
  - "0074-the-guard-refuses-a-keychain-read"
---

# The guard refuses a session that runs the merger's or the second reviewer's token helper

## 1. Goal

A Bash command in an agent session that names
`fetch-forgejo-mergebot-token.sh` or `fetch-forgejo-rev2bot-token.sh` is refused
by `bin/fleet-secret-guard`. So no implementer or reviewer session casually
holds the identity that ADR-0019 §4–§5 trusts, and none can forge an mergebot
status or cast a rev2bot approval.

## 2. Deliverables

- **D1. Two `cmd` rules** in `config/secret-patterns.conf`, one per helper.
  Each matches the helper's basename anywhere in the command string, with
  the file's existing tight-regex style, and carries a comment naming
  ADR-0019 and the programs meant to hold each token:
  - mergebot: `bin/fleet-deps`, `bin/fleet-merge`;
  - rev2bot: talos `dispatch-review.py`.
- **D2. Tests** in `tests/test_secret_guard.py`:
  - a bare run, `$(…)`, `bash -c '…'` and a `~/bin/…` path are each refused
    for both helpers;
  - the implbot and revbot helper commands still pass, since no rule
    names them and this plan adds none;
  - `python3 ~/agent/dispatch-review.py operator/x 1 --post` passes.
- **D3. `docs/secret-guard.md`** gains a paragraph on these two rules, and
  on what they do not cover (§3's first boundary).

## 3. Boundaries

- **State plainly that this is a command-string guard, not a uid
  boundary.** *Why it matters:* a program a session launches can still run
  the helper. The same is true today of the revbot helper, and talos's
  `reviewer-uid/` work is the real boundary for that. Claiming more here
  would repeat the false-comment failure the triage helper's header
  records.
- **Do not refuse `dispatch-review.py` or the launchd units.** *Why it
  matters:* they are the sanctioned holders. Blocking them stops review and
  merging entirely, and then sessions learn to route around the guard.
- **Add these two rules and nothing else.** *Why it matters:* the file is
  the fleet's one source of truth for secret shapes, and 0074 changes it
  first (this plan depends on it). An unrelated edit here would widen a
  review that should be two lines.

## 4. Definition of done

- `python3 -m pytest tests/test_secret_guard.py -q` passes, with every D2
  case asserted.
- An installed guard (`fleet-install-hooks`) refuses
  `~/bin/fetch-forgejo-mergebot-token.sh` when a session runs it, and names
  the rule.

## 5. Handoff

Tell the owner that the uid boundary for mergebot and rev2bot is still open work,
and where talos's `reviewer-uid/` pattern would apply.

## 6. Resources

- lease: branch `feat/0109-…`; the paths above
- `config/secret-patterns.conf` `cmd` rules; `bin/fleet-secret-guard`
- review 3828 (eunomia#694): the finding this closes
