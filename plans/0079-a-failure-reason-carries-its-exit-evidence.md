---
id: 0079-a-failure-reason-carries-its-exit-evidence
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "bin/mopsus"
  - "docs/mopsus.md"
  - "tests/test_orchestrator_session.py"
  - "tests/test_mopsus_classify.py"
  - "plans/0079-a-failure-reason-carries-its-exit-evidence.md"
depends_on:
  - 0078-mopsus-requeues-a-transient-failure
---

# A failure reason says when the model backend failed, and whether any work existed

## 1. Goal

When an implementer session ends on a model-backend error, `failure_reason`
says so: the status, whether any work existed, and a short excerpt. mopsus
classifies that string, so a backend error that happened before any work began
is requeued under ADR-0012, and a spend-limit error is not.

## 2. Deliverables

Measured 2026-09-22: infra 0011 exited `rc=1` after 5 seconds on an API 500,
and eunomia 0071 exited `rc=1` after 5 seconds on a monthly spend-limit 429.
Both transcripts end in a `result` record with `is_error: true` and
`api_error_status`. Both `failure_reason`s read
`no verified marked PR: no pull request with head … (session exit 1)`, so
mopsus classified them `work-exists-unverified` and told the owner to check
the branch first. There was no branch. The evidence was in the orchestrator's
hands at exit (`run_implementer`'s `text`) and never reached the reason.

- **D1. `Session` gains `backend_error`**: `None`, or
  `{status, message}` read from the last `result` record in the session's
  stream (`type == "result"` and `is_error` true, `api_error_status` set).
  `message` is taken from `result`, passed through `redact_transcript`, and
  cut to 120 characters. Read from the in-memory `text` before it is written,
  never by reopening the transcript. A harness whose stream carries no such
  record yields `None`, and its behaviour is unchanged.
- **D2. `work_began`**: whether the lane's branch has any commit beyond the
  base it was cut from, locally or on the forge. `False` only when both are
  checked and both are empty. When either check fails, the answer is "could
  not tell", which counts as work.
- **D3. The unverified branch of the verdict** (`no verified marked PR`) is
  replaced when `session.backend_error` is set:
  - `session ended on a backend error before any work: API <status> after <s>s — <message>`
    when `work_began` is `False`;
  - `session ended on a backend error after work began: API <status> after <s>s — <message>`
    otherwise.

  With no backend error, the reason is unchanged, byte for byte.
- **D4. Three classes in `bin/mopsus`**, as data beside `CLASS_RULES`:
  - `backend-before-work` for the first form of D3, unless its status is 429
    or the message names a spend or usage limit. Shortlist: `retry`. **Added
    to `RETRYABLE_CLASSES`.**
  - `quota` for a 429, or a message naming a spend or usage limit. Shortlist:
    `wait-for-reset`, then `retry`. **Not retryable.**
  - `backend-after-work` for the second form of D3. Shortlist:
    `check-branch`, then `retry`. **Not retryable.**
- **D5. `docs/mopsus.md`**: the class table gains the three rows.

## 3. Boundaries

- **Do not let mopsus read the transcript.** *Why it matters:* 0064 kept the
  classifier on `failure_reason` because transcripts are 0600 and outside the
  fleet tree (SPEC Principle 6). The orchestrator already holds the stream
  and already redacts, so the evidence belongs in the reason it writes.
- **Do not treat a backend error alone as "no work."** *Why it matters:* a 500
  can arrive twenty minutes into a session that has pushed commits. Requeuing
  that session rebuilds pushed work, which is the one thing ADR-0012 §1
  forbids. `work_began` is the evidence, and "could not tell" counts as work.
- **Do not make `quota` retryable.** *Why it matters:* a spend limit fails
  identically until it resets. Requeuing up to `retry_limit` times burns every
  attempt in minutes and then escalates anyway, with the limit spent on
  nothing.
- **Do not change any other reason string.** *Why it matters:* 0064's rules
  match the existing strings, and every brief and lynceus row on record uses
  them. D3 replaces one branch only when a backend error is present.
- **Do not put the raw `result` text in the reason.** *Why it matters:* the
  reason goes into `fleet.db`, pages and lynceus, all inside the fleet tree.
  Only the redacted, 120-character excerpt may leave the transcript.

## 4. Definition of done

- A stubbed claude stream ending in
  `{"type":"result","is_error":true,"api_error_status":500,"result":"API Error: 500 …"}`,
  with no branch commits, produces
  `session ended on a backend error before any work: API 500 after …`.
  mopsus classifies it `backend-before-work`, and it is in `RETRYABLE_CLASSES`.
- The same stream with one commit on the lane branch produces the
  `after work began` form and classifies as `backend-after-work`.
- The 0071 shape (429, `monthly spend limit`) classifies as `quota` and is not
  retryable.
- A forge branch check that raises produces the `after work began` form.
- A stream with no `result` error record produces the existing
  `no verified marked PR: …` string unchanged (assert equality with the
  pre-change output).
- A message containing a token-shaped string is redacted in the reason.
- `python3 -m pytest tests/test_orchestrator_session.py tests/test_mopsus_classify.py -q`
  passes under `pytest-randomly`.

## 5. Handoff

Re-run `mopsus <handle> --format json` against a copy of the 2026-09-22 0011
and 0071 rows with their reasons rewritten in the new form, and record the
classes they get. Say whether any non-claude harness emits an equivalent
record, and if so, which field carries the status.

## 6. Resources

- lease: branch `feat/0079-…`; paths above
- `bin/orchestrator` `run_implementer` (`text`, `Session`), the
  `no verified marked PR` site, `redact_transcript`
- `bin/mopsus` `CLASS_RULES`, `CLASS_ACTIONS`, `RETRYABLE_CLASSES` (plan 0078)
- ADR-0012 §1: "a class qualifies only if its evidence shows that no session
  produced work"
- transcripts `branch--feat-0011-fleet-db-has-a-copy-off-opshost--001.log` and
  `branch--feat-0071-the-leak-watch-knows-the-fleet--001.log` under
  `~/dev/.orchestrator-transcripts/` (0600; read on opshost, never copy)
