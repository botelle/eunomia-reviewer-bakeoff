---
id: 0173-sub-muse-holds-reviewer-seats
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "bin/fleet-models"
  - "tests/test_review_harness.py"
  - "tests/test_reviewer_runner.py"
  - "docs/per-repo-models.md"
  - "plans/0173-sub-muse-holds-reviewer-seats.md"
depends_on: ["0158-subscription-runners-hold-reviewer-seats", "0172-glm-5-3-is-a-hosted-runner"]
---

# sub-muse is a runner, and can hold every reviewer seat

## 1. Goal

`sub-muse`, the owner's Meta muse-code subscription, is a `RUNNERS` entry whose
harness derives to `"muse"`, and `REVIEW_HARNESSES` gains `"muse"`. Then
`fleet-models` accepts it at `plan_reviewer`, `code_reviewer`, `style_reviewer` and
`lane_reviewer` on every repository, and refuses it at the other positions until a
spawn path exists for them.

## 2. Deliverables

### Why (verified 2026-10-29)

- talos plan 0035 (operator/talos#216) and its follow-up talos#218 built the
  review spawn path. talos `dispatch-review.py` launches the `muse` harness
  through the root-owned `review-as-revbot` wrapper as uid 502, using a
  pinned payload whose SHA-256 is checked before every spawn, with
  `--preset empty`, no shell, no write, no web tools, `--contributor-mode off`,
  and the diff as the only input (`SUBSCRIPTION_CLI_HARNESSES` in
  `dispatch-review.py` at talos `1a83fac`).
- The owner's login exists as uid 502, file-stored
  (`TBH_CREDENTIAL_BACKEND=file`, talos README §9.2), and the payload is
  installed root-owned.
- eunomia has no `sub-muse` runner at all, so there is nothing to select. After
  plan 0158, `REVIEW_HARNESSES` is `("claude", "epeius", "codex",
  "antigravity")`, which still lacks `muse`.

### D1. The runner

- `bin/orchestrator`: `Runner` gains an optional `harness` field (default
  `None`), which `fleet-models`' `runner_harness()` already prefers over
  derivation. The `sub-muse` entry declares `harness="muse"` and an **empty
  argv**, with provenance `us-hosted` and family `muse`. The empty argv is the
  guard (D3), not an omission. The entry gets a call-site comment naming
  operator/talos `dispatch-review.py` `SUBSCRIPTION_CLI_HARNESSES` and
  `reviewer-uid/review-as-revbot` at `1a83fac` as the only process that
  launches it.
- **The model must be a full version (ADR-0026 §5).** The muse CLI's catalog
  offers `muse-wonder`, its strongest model, only under that unversioned name
  (`muse-bin model-profile show muse-wonder`, 2026-10-29), and `FULL_MODEL`
  refuses it. Pin the newest versioned catalog id at build time, which on
  2026-10-29 is `muse-spark-1.3`. Record `muse-wonder` in the handoff as the
  model the owner wants once Meta publishes a versioned id or the owner amends
  §5. Do not weaken `FULL_MODEL` here.
- `bin/fleet-models`: `REVIEW_HARNESSES` gains `"muse"`, with the same talos
  call-site comment beside the tuple. `runner_harness()` needs no change, because
  the declared field wins. If a registry-wide test asserts that every argv
  carries `--model` or a binary, exempt runners with a declared harness and an
  empty argv, and say why in the test.

### D2. Tests and docs

- `tests/test_review_harness.py` / `tests/test_reviewer_runner.py`: `sub-muse` is
  accepted at the four reviewer positions, and `fleet-models reviewers --json`
  emits `harness: "muse"` and the pinned model, with no epeius keys. It is
  refused at `implementer`, `tester` and `mediator` (D3). A stub runner whose
  harness derives to `None` is still refused.
- `docs/per-repo-models.md`: the reviewer section names `muse` as launchable,
  cites talos 0035, and states the `muse-wonder` versioning gap. The runner
  catalogue gains rows for `sub-muse` and for `hosted-glm-5.3` from plan 0172,
  which could not touch this file.

### D3. Not an implementer or tester

The orchestrator has no confined spawn path for muse. codex got one from plan
0101's measured `codex-tester.sb`, and nothing comparable exists for muse. Two
layers keep it unspawned:

- **The guard: an empty argv.** Every orchestrator spawn goes through
  `harness_argv()` (`bin/orchestrator`, called by the spawn at the
  `argv = harness_argv(route)` site), and that already raises `Stop` for a
  runner that "declares no harness command". `route_implementer`'s
  `EUNOMIA_IMPL_RUNNER` override and `fleet-arena`, which launches the
  orchestrator with that override, both reach it. A `validate_runner` check
  alone would not cover them, because neither calls it (review of
  eunomia#1201).
- **The message: `validate_runner`** refuses `sub-muse` at every non-reviewer
  position with "no implementer/tester spawn path for muse yet", so a write to
  `repo_model` fails at once, not at dispatch.

## 3. Boundaries

- **eunomia never spawns muse.** The review spawn is talos's, behind the
  root-owned wrapper and uid 502. A muse process started by the orchestrator
  would run as uid 501, which is exactly the path talos 0032 refused because a
  CLI with a shell under the operator uid can publish the operator's files.
- **No unversioned model id.** `muse-wonder` is the owner's preference, and it is
  still refused, because ADR-0026 §5 exists so that a reviewer's model cannot
  move under a name without a decision. The fix is a versioned id or an owner
  amendment, not this plan.
- **No repository row is written.** Seating `sub-muse` anywhere is the owner's
  choice in the Repos grid, which the owner rule of 2026-10-25 leaves to them.
  The handoff says the seat should wait for talos README §9.0, the nonce check.
  An attempt on 2026-10-29 through a throwaway PR proved nothing, because the
  reviewer declined to try the reads. The check needs an owner-authored prompt,
  and that is the owner's to run, not a dependency a merge can hold.
- **Plans 0158 and 0172 land first** (`depends_on`). 0158 and this plan both
  change `REVIEW_HARNESSES` and the same tests, and 0172 and this plan both edit
  `bin/orchestrator`. Writing the tuple twice in parallel
  branches would make one of the two merges silently drop the other's words.

## 4. Definition of done

- `python3 -m unittest discover -s tests` green, no network.
- `fleet-models reviewers <repo> code_reviewer --json` with a stub `sub-muse` row
  emits `harness: "muse"`.
- `validate_runner("sub-muse", "implementer")` raises with the D3 message.
- With `EUNOMIA_IMPL_RUNNER=sub-muse`, `route_implementer` followed by
  `harness_argv` raises `Stop` and nothing is exec'd (a test with a stubbed spawn
  that fails if called).

## 5. Handoff

Name the pinned model, the `muse-wonder` gap, and the remaining talos owner step:
talos README §9.0, the nonce check, still has to be recorded before a muse review
should be trusted.

## 6. Resources

- talos plans 0033 and 0035, talos#218: the spawn path and its owner steps.
- eunomia plans 0157 and 0158: `REVIEW_HARNESSES` and `runner_harness()`.
