---
id: 0011-review-loop
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/orchestrator", "bin/reviewer-contract.md", "config/review-bounds.conf", "docs/plan-dispatch.md", "tests/test_orchestrator*.py"]
depends_on: [0010-implementer-session]
---

# Orchestrator part 2b — the reviewer contract, and a loop that ends

## 1. Goal

After the implementer opens its marked PR, the orchestrator dispatches a review
under a **fixed** contract, drives a bounded fix loop against the blocking
findings, and stops — approved, or hard-stopped with a page. `UNBUILT_PHASES`
loses its second entry.

## 2. Deliverables

- **`bin/reviewer-contract.md`** — the reviewer's mandate as versioned text,
  parameterised by exactly four structured facts: repo, PR number, head SHA, and
  the path of the human-merged plan file. The orchestrator substitutes those and
  supplies nothing else — no framing, no per-feature emphasis, no summary of what
  it tried. Changing the contract is a PR to this repo, reviewed like any other.
- **`config/review-bounds.conf`** — per-repo iteration bounds, one
  `owner/repo = N` per line, `default = 5`, in the shape of
  `config/secret-patterns.conf` (a plain conf file, so no YAML dependency
  arrives with it). `N` is clamped to a hard ceiling in code; there is no value
  meaning unlimited.
- **`review_round(...)`** — dispatch a review as **revbot**, not as the
  orchestrator's identity, and bind the resulting verdict to the **head SHA it
  reviewed**. A verdict whose SHA is no longer the head is stale and does not
  count as anything.
- **The fix loop** — blocking findings go back to a fresh implementer round in
  the same worktree, then a fresh review. Each round appends to an **iteration
  ledger posted in the PR thread**, so a successor process can reconstruct how
  many rounds were spent without reading a local file it may not have.
- **Deferred findings** — non-blocking findings are collected and posted once, at
  the end, as a structured comment. This plan does **not** turn them into plan
  files; 0014 consumes that comment. The comment is the interface between the
  two, which is why its shape is specified here and parsed there.
- **Exhaustion** — hitting the bound is a hard stop: a structured failure comment
  (findings, round count, transcript paths — never raw output), a page, the lease
  **held**, exit non-zero. No model escalation, no extra rounds, no waiting.
- **`docs/plan-dispatch.md` updated** — the review loop leaves the "not wired
  yet" list.
- **Tests**: approval at head SHA ends the loop; a verdict against a stale SHA is
  ignored; the bound is read per-repo and honoured; a config value above the
  ceiling is clamped, not obeyed; exhaustion holds the lease and pages;
  deferred-finding comments round-trip through the parser 0014 will use;
  everything written to the thread passes `redact()`. Plus the standing
  assertion that no approval API call exists anywhere in the suite.
- `UNBUILT_PHASES` drops `"the review loop"`. `--ready` still exits non-zero:
  two phases remain.

## 3. Boundaries

- **Do not let the orchestrator author any part of the review mandate.** The
  temptation is strong and specific: the wrapper knows what it just tried, and
  passing that context "so the reviewer isn't starting cold" reads like a
  kindness. It is the failure. The orchestrator is graded on *approved*, so a
  mandate it writes lets it steer the reviewer away from its own weak spots
  without ever touching the reviewer's credentials. Coder ≠ reviewer has to hold
  at the **mandate** level, not only the credential level.
- **Do not infer approval from the absence of blocking findings.** The approval
  is a review verdict posted by the reviewer at a specific head SHA. A wrapper
  that concludes "no blockers, therefore approved" has invented an approval path
  in a system whose central control is that it has none — even though no API call
  was made, which is what makes this one easy to miss in review.
- **Do not carry a verdict across a push.** Bind it to the SHA it reviewed. A
  fix round changes the head, and an approval of the earlier tree satisfying the
  later one is exactly what `dismiss_stale_approvals` exists to prevent upstream;
  re-implementing the opposite locally would quietly undo it.
- **Do not make the bound a constant in the wrapper, and do not allow an
  unlimited value.** Per-repo because a tier-3 repo deserves more rounds than a
  docs repo; clamped because "0 means unlimited" is the conventional reading of a
  config integer and here it means an unattended process spending model budget
  until someone notices.
- **Do not escalate the model when the bound is hit.** A stronger model on round
  six is the plausible fix and it is wrong: rounds are exhausted because the
  findings are not converging, which usually means the *plan* is wrong, and a
  plan defect is a human decision. Escalation converts a bounded failure into an
  expensive one that fails anyway.
- **Do not emit new event types.** `SPEC.md` defines the event set as closed, and
  the watcher and wrapper emit only types it names. A `review-round` event would
  be genuinely useful and still needs its own SPEC PR first — that is the rule
  the plan-dispatcher already had to follow for `plan-dispatched`.
- **Do not give the reviewer the implementer's session state, worktree diff, or
  transcript.** It reviews the PR, which is what a human reviewer sees. Handing
  it the implementer's reasoning biases it toward accepting that reasoning, and
  the transcript is the artefact most likely to carry a credential shape.
- **Do not write reviewer output to the thread unredacted**, for the reason 0010
  states: the transcript class is where the 2026-08-28 PAT leak happened, and a
  review body quoting a failing test's output is the same shape.
- **Do not wire the comment/ack protocol or the freeze here** even though the
  loop obviously wants to be steerable. Those are 0012 and 0013. A PR that lands
  the loop *and* its steering is a PR whose review can bound neither.

## 4. Definition of done

- `bin/orchestrator --ready` exits non-zero naming two remaining phases.
- The suite passes, including the stale-SHA case and the clamped-bound case.
- A scratch-repo run drives at least one fix round and ends on a real reviewer
  approval bound to the head SHA, then stops with a `plan-failed` naming the
  comment/ack protocol — the boundary having moved exactly one phase.
- A second scratch-repo run with the bound set to 1 exhausts, pages, holds its
  lease, and leaves a structured failure comment carrying no raw output.
- `docs/plan-dispatch.md` no longer lists the review loop as unwired.

## 5. Handoff

Record the deferred-findings comment format precisely — 0014 parses it, and a
format that drifts between the writer and the reader silently drops follow-up
work. Record which repos got non-default bounds and why, because the first
instinct on a noisy repo is to raise the number rather than fix the plan.

## 6. Resources

- lease: branch `feat/orchestrator-review-loop`; paths as in front matter.
