---
id: 0006-secret-guard
status: done
repo: operator/eunomia
zone: public
tier: 3
paths: ["bin/fleet-secret-guard", "bin/fleet-leak-watch", "config/secret-patterns.conf", "launchd/org.eunomia.fleet-leak-watch.plist", "tests/test_secret_guard.py", "docs/secret-guard.md"]
depends_on: []
---

# Secret guard — block the read before it happens, catch the leak within minutes

## 1. Goal
The cat-a-secrets-file-into-the-transcript incident class (CF Access token
2026-08-17, GITHUB_WEBHOOK_SECRET 2026-08-18, tunnelhost cloudflared token 2026-08-27 —
three occurrences, identical mechanism) is closed by enforcement, and any leak that
still lands in a transcript pages the phone within minutes instead of surfacing by
accident days later.

## 2. Deliverables
- **`bin/fleet-secret-guard`** — a Claude Code **PreToolUse hook**. Reads the hook
  JSON on stdin; for `Bash` it inspects the command, for `Read`/`Grep` the target
  path; a match against the deny patterns **blocks the call** (exit 2) with a
  message naming the sanctioned alternative (the keyvault pipe helpers). Installed
  in `~/.claude/settings.json` for matchers `Bash`, `Read`, `Grep` — every session,
  fleet-wide, no model discipline involved.
- **`config/secret-patterns.conf`** — the deny list, versioned: `*.env` files, the
  keyvault tree (`~/bao/`), cloudflared configs and `token.env`, `.credentials.json`,
  `~/agent/.forgejo-token-*`, private-key material (`*.pem`, `id_*` keys), plus
  command-shaped rules (`systemctl cat|show …cloudflared` — the exact read that
  leaked the tunnel token). Extending the list is a PR, not an edit.
- **`bin/fleet-leak-watch`** — the detection backstop, failwatch-shaped: a launchd
  job scanning *new* transcript bytes (offset state per file) for credential shapes
  (the free-text `_SECRETISH` family, `eyJ…` tunnel/JWT tokens, `PRIVATE KEY`
  blocks), pushing **ntfy** on first sight of each finding. Alerts carry the shape
  name, file, and line — **never the matched text**.
- **`docs/secret-guard.md`** — what is blocked and why, the sanctioned patterns for
  legitimately *using* a secret, install steps, and how to verify both pieces fire
  (§8.3: a guard must be seen refusing before it is trusted).

## 3. Boundaries
- **The guard blocks reads; it never rewrites, redacts, or "helps".** A blocked
  call returns a refusal naming the sanctioned path (pipe helpers, keyvault pull at
  service start). Rewriting the command would make the hook a silent editor of
  intent — the autopilot lesson.
- **The block message and the ntfy alert must never contain the secret or the
  matched text.** Report the rule name and the location; a guard that echoes what
  it caught is itself the leak (the CF-leak class rode exactly such an echo).
- **Fail open, log loudly, rely on the watcher — scoped (amended per #11 r4
  L2, tightened per #13 r1).** If the guard itself crashes on an error
  *unrelated to the rules conf* (malformed hook payload, unexpected runtime
  error after a healthy parse), the tool call proceeds and the failure is
  logged — a broken guard must not brick every session in the fleet (hook exit
  codes other than 2 do not block). But a **defective
  `config/secret-patterns.conf`** — unreadable or undecodable, an unparseable
  non-comment line, an uncompilable regex or unknown KIND, a parse yielding
  zero `path` rules **or** zero `cmd` rules (AND across kinds — #13 r3 M1:
  the versioned conf always carries both, so a one-hunk merge accident
  dropping either block is a defect; stated honestly, *partial* loss within a
  kind is still invisible to counting — only the hash-pin follow-up closes
  that), or *any* other exception raised while reading/parsing it — fails
  **CLOSED**: exit 2 with a message naming the defect (line number and defect
  class only, never conf content — a mangled line is uncontrolled text and
  the guard must not be the leak). One tabs→spaces accident must not silently
  disable the guard fleet-wide. Parity with fleet-cr is scoped precisely
  (#13 r3 L2): both parsers `line.strip()` (#13 r2 M) and both refuse loudly
  on the defect classes they share (unreadable conf, mangled line, zero rules
  of their kind), but the guard is deliberately stricter — unknown KIND and
  path/cmd regex compilation are its concern alone, so those defects brick
  only the guard, the safe direction. (fleet-cr's own silent unknown-KIND
  skip is the same silently-un-enforced-rule defect on the other side —
  follow-up.) The
  availability cost is accepted with eyes open: while the conf is defective,
  **every Bash/Read/Grep in the fleet is blocked and there is no *sanctioned*
  in-session recovery** — a human restores a known-good conf from a terminal
  outside any session. "Sanctioned" is a policy word, not an enforcement claim
  (#13 r2 H): Edit/Write are not hook-matched, and — the wider door (#13 r3
  M2) — a plain Bash redirect rewrites the conf through the *matched* hook
  today, since the conf's own path matches no rule. A session could replace
  the deny list with a minimal valid conf in one allowed call. Making the
  recovery boundary a real control must therefore cover Bash writes too:
  either a `path` rule protecting `secret-patterns.conf` itself (accepting
  that this also blocks benign `git diff config/...` command lines) plus
  hooking Edit|Write, or — stronger, and the only fix that also catches
  partial rule loss — a conf hash pinned outside session reach. Tracked as
  follow-up work, deliberately not bundled here because a matcher change
  must land in lockstep with settings.json (the 2026-08-27 ordering lesson).
  This differs from the 2026-08-27 incident only in that the refusal explains
  itself and points at the exact fix; the alternative (allow-all) is the guard
  silently gone, which is the one failure it exists to prevent. The watcher
  remains the layer that catches what the (now narrower) fail-open path
  misses.
- **No in-band override.** There is no environment variable, flag, or magic comment
  that bypasses the guard from inside a session — an override the model can invoke
  is not a control (guarantees live in code, and overrides live with the human:
  editing settings.json or the patterns file, both outside any session's reach
  mid-call). Prefixing the command with env assignments does not dodge the match.
- **The guard inspects only what the hook shows it** — the top-level tool call. A
  sanctioned helper that reads a secret *internally* (fetch-forgejo-token.sh) is
  invisible to it and stays allowed; that is the design, not a hole: the helpers
  exist precisely so secrets ride pipes instead of transcripts.
- **The watcher is incremental and idempotent**: per-file byte offsets, re-scan
  only growth, dedupe alerts by (file, finding-hash) so one leak pages once, not
  every two minutes. State lives in the fleet tree; losing state re-scans and
  re-dedupes without double-paging (the dedupe ledger is content-derived).
- **The watcher never quotes transcripts into anything** — not the alert, not its
  log, not its state file. Offsets and hashes only (Principle 6 applies to every
  byte the watcher writes anywhere).
- **Speed budget: the guard adds no felt latency** — stdlib only, no network, no
  subprocess, patterns compiled once; target under ~20 ms per call.
- **Blocking `Edit`/`Write` against secret files is out of scope** — writing a
  secret is the seed-script flow (row 13's infra half, still open); this plan
  closes the *read-into-transcript* class only. Say so in the docs.

## 4. Definition of done
- Guard, fed hook JSON: `cat ~/x/minos.env`, `grep -B2 SECRET sms-worker.env`,
  `ssh tunnelhost "systemctl cat cloudflared"`, `Read` of `~/bao/.implbot.role_id`,
  `Grep` in `/etc/cloudflared/` → **all blocked** (exit 2), each message naming the
  sanctioned alternative and none echoing the target's contents.
- The three historical leak commands, replayed verbatim from the incident record →
  all blocked.
- Env-prefix dodge (`FOO=1 cat x.env`), quoted paths, `cat < x.env`, and a
  compound `cd /etc/cloudflared && cat token.env` → blocked.
- Benign traffic passes: `cat README.md`, `grep TODO app.py`, `Read` of a plan
  file, `systemctl status cloudflared`, and the pipe-helper invocations
  (`fetch-forgejo-token.sh` one-liners) → exit 0.
- Guard crash path (malformed hook JSON): exits 0 (fail open), appends to its log,
  nothing on stderr.
- Watcher against a scratch transcript tree: plants of an `eyJ…` token, an
  `sk-…` key, and a `PRIVATE KEY` block each alert exactly once via the ntfy stub;
  growth-only rescan; alert bodies contain rule+file+line and provably not the
  planted values; state-file loss does not re-page (dedupe survives).
- A whole-corpus dry run of the watcher against the real transcripts completes and
  reports counts only (this is also the initial baseline sweep).
- `python3 -m pytest tests/ -q` green on system 3.9.

## 5. Handoff
Record: why fail-open (and what data would justify flipping it); why there is no
in-band override; the helper-invisibility design; what the watcher's dedupe ledger
is derived from; the §8.3 verification steps actually performed at install (the
guard seen refusing a real command, the watcher seen paging on a planted leak).

## 6. Resources
- lease: branch `feat/secret-guard`, paths as in front matter.
- Install (human, opshost): hook entries in `~/.claude/settings.json`; launchd
  bootstrap for the watcher. Both documented, neither performed by CI.
- ntfy: the existing `Fleet-ops` channel (failwatch's).
