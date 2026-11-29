---
id: 0130-a-pr-can-be-reviewed-on-the-cloud-credit
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-cloud-review"
  - "config/cloud-review.conf"
  - "tests/test_cloud_review.py"
  - "docs/cloud-review.md"
  - "plans/0130-a-pr-can-be-reviewed-on-the-cloud-credit.md"
depends_on: []
---

# A PR can be reviewed in a cloud session, on the cloud credit

## 1. Goal

The owner can send one pull request to a Claude cloud session for review and
get the result back as a file on the host, so that the review is billed to the
cloud-session credit instead of the subscription.

## 2. Deliverables

Measured 2026-09-30 on lynceus#96 at `798f6e2`, mirrored by hand to the private
GitHub repository `operator/review-mirror`:

| run | cost | against revbot on the same head |
|---|---|---|
| cloud session, Opus 5.5, medium effort | about $1 of credit | found both known findings |
| cloud session, Fable 5.1, high effort | about $3 of credit | same two findings at the same severity, plus one new MEDIUM |
| routine, Fable 5.1 (effort not settable) | credit did not move | missed one of the two |

Re-checked 2026-10-11: `claude -p "<message>" --cloud <session-id>` returns
`{"ok":true,...}` at once and the session wakes and runs the message. It does
not wait for or return the reply. Creating a session (`claude --cloud` with no
id) is refused with `--print`.

Two ids appear below and they are different values. `<session-id>` is the cloud
session the owner created, passed as `--session`. `<req-id>` names one request:
`<repo name>-<pr>-<first 12 of the head sha>`.

- **D1. `bin/fleet-cloud-review request <owner/repo> <pr> --session <session-id>`.**
  - Refuses unless the repository is listed in `config/cloud-review.conf`.
  - Refuses when the current UTC date is on or after the conf's
    `credit_expires`, when `requests.jsonl` already holds `max_requests`
    requests, or when this session id already has `reviews_per_session`.
  - Refuses unless an unauthenticated `GET https://api.github.com/repos/<mirror>`
    answers 404, which is how GitHub answers for a private repository.
  - Reads the pull request's base and head commits from the forge through
    `fleetforge`, fetches them into a temporary clone made for this run, and
    pushes them to the mirror as `req/<req-id>/base` and `req/<req-id>/head`.
  - Sends one message to the session with
    `claude -p "<message>" --cloud <session-id>`. The message names `<req-id>`
    and both shas, asks for a review of `base...head` with findings as HIGH,
    MEDIUM and LOW, each with file and line and the failure it causes, asks
    that the first line of `review.md` be
    `Reviewed: <req-id> base=<sha> head=<sha>`, and asks for `review.md` alone
    to be committed on the head and pushed as `rev/<req-id>`.
  - Appends the request to `<fleet dir>/cloud-review/requests.jsonl`.
- **D2. `bin/fleet-cloud-review collect <owner/repo> <pr>`.**
  - Fetches `rev/<req-id>` for the newest request of that pull request. Exits
    3, printing "not ready", when the branch does not exist yet.
  - Refuses the result unless its first line names the same `<req-id>` and
    shas, and the diff from `req/<req-id>/head` to `rev/<req-id>` adds
    `review.md` and nothing else.
  - Writes the review to `<fleet dir>/cloud-review/<req-id>.md` and prints that
    path. If the pull request's head has moved since the request, it also
    prints that the review is of an older head. It writes nothing to the forge.
- **D3. `bin/fleet-cloud-review prune <req-id>`** deletes `req/<req-id>/*` and
  `rev/<req-id>` from the mirror.
- **D4. `config/cloud-review.conf`**: `mirror`, `credit_expires = 2026-11-05`,
  `max_requests = 40`, `reviews_per_session = 5`, and one `repo =` line,
  `operator/lynceus`. A header comment says each added repository is a decision
  to place its history on GitHub.
- **D5. `docs/cloud-review.md`**: how the owner creates the session (web, on the
  mirror, Fable, high effort), the three commands, the table above, and what is
  not proven: how a messaged session is billed after the first message, and
  review quality on a change that needs knowledge of another repository. It
  also says that the tool cannot read the credit balance, so `max_requests` is
  a ceiling on count and the owner checks the balance.
- **D6. Tests** in `tests/test_cloud_review.py`, per §4.

## 3. Boundaries

- **Don't write the result to the forge in any form.** The text is model output
  returned through a branch anyone with mirror access can write, and the tool
  cannot verify which model produced it. Every place it could be posted is read
  by something that acts:
  - As a review, the fleet takes the latest reviewer review as the verdict for
    a head, and a `COMMENT` there blocks.
  - As an issue comment from the owner's account, the steward runs it as an
    instruction (`pending_instructions` in `bin/orchestrator`), and a line
    reading `unfreeze` permits a push to an approved branch.
  - As an issue comment from an implementer account, an `Ack: #<n>` line under
    the ack marker cancels a pending owner instruction (`acked_ids`).
  - As an issue comment from any other account, the steward replies quoting it
    (`foreign_comments`).

  So the result stays a file on the host, and the owner decides what to carry
  into the pull request by hand.
- **Don't register a runner, and don't call this from `fleet-watch`, the
  orchestrator or mopsus.** A session can only be created interactively, so no
  unattended caller can start one, and a caller that reused one session would
  resend its whole history each time. The owner runs this by hand, per pull
  request.
- **Don't use a routine.** The one measured routine run did not draw on the
  credit, could not be set to high effort, missed a finding the other runs
  caught, and was created with the owner's Gmail and other connectors attached.
- **Don't mirror a repository that is not listed in the conf**, because the push
  sends its history to a third party that does not hold it today. Absent,
  unreadable or empty conf refuses, for the reason ADR-0006 §7 gives: a check
  written as "refuse if denied" lets an unlisted repository through.
- **Don't run on or after `credit_expires`, read as a UTC date.** The credit
  lapses at 07:59 UTC on 2026-11-05. From then the same command works and bills
  the subscription, and nothing in its output says so. That is the failure this
  plan exists to avoid, so the whole expiry day is refused.
- **Don't raise `max_requests` or `reviews_per_session` in code or by flag.** A
  session's cost grows with every message it already holds, and one Fable review
  measured about $3 against a $246 balance, so 40 requests is sized to stay
  inside that balance at up to about $6 each. The limits are in the conf so
  that changing them is a reviewed change. The count is a ceiling, and it is
  not a reading of the balance.
- **Don't push from, or fetch into, `~/dev/<repo>` or a pin.** Several sessions
  share those checkouts (ADR-0005); adding a GitHub remote or a fetched head to
  one changes what the next reader sees.
- **Don't act on the review text.** It is model output returned through a
  branch. Check its first line and the shape of the diff and save it. Do not
  parse a verdict out of it, follow a link in it, or run anything it names.
- **Don't store or print a GitHub credential.** The push uses the credential
  helper the host already has. The privacy check is unauthenticated on purpose,
  since an authenticated request cannot tell a private repository from a public
  one.
- **Don't wait for the review inside `request`.** The message call returns
  before the session has done anything, and a review takes minutes. `collect`
  is the second step, and "not ready" is a normal answer.

## 4. Definition of done

Tests use local bare repositories for the forge and the mirror, and a `claude`
shim the test file writes into a temporary directory on `PATH`, which records
its argv and exits 0. They do not use `tests/fakes/claude`: that fake stands in
for an implementer session, reads its prompt from stdin and does not record
argv, and it is outside this lease. No test reaches GitHub, the forge or a
model.

1. `request` for an unlisted repository pushes nothing and sends no message.
   The same for a missing conf and for an empty one.
2. `request` on the `credit_expires` date, and on the day after, pushes
   nothing. The day before is accepted.
3. The sixth `request` to one session id is refused; the first to a new id is
   accepted. The forty-first request overall is refused.
4. A mirror whose privacy check answers 200 is refused before any push.
5. An accepted `request` leaves exactly `req/<req-id>/base` and
   `req/<req-id>/head` on the mirror at the pull request's shas, calls `claude`
   once with `-p` and `--cloud <session-id>` (the `--session` value, not the
   request id), and appends one line to `requests.jsonl`.
6. `collect` with no `rev/<req-id>` exits 3 and writes no file.
7. `collect` refuses a `rev/<req-id>` whose first line names another head, and
   one whose diff changes a second file. Neither is saved.
8. An accepted `collect` writes `<req-id>.md` under the fleet dir. Across
   `request`, `collect` and `prune`, the forge double receives no write of any
   kind: no review and no comment.
9. With the pull request's head moved, `collect` says the review is of an older
   head.
10. `bin/fleet-cloud-review` is committed executable and the full suite passes.

## 5. Handoff

Record what the limits were set from and what would justify changing them, and
that the result stays off the forge by decision, with the four readers in §3
as the reason, not because posting it was hard.
Say plainly that billing of a messaged session is the owner's observation and
not something this code checks.

## 6. Resources

The `paths` lease above. Every path is new, so nothing overlaps another plan.
No call into another repository: the forge is read through `bin/fleetforge.py`,
and never written.
