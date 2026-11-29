---
id: 0210-glm-reads-a-400k-prompt-and-a-review-gets-time-to-finish
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/orchestrator", "tests/test_hosted_runners.py", "tests/test_orchestrator_review_dispatch.py", "docs/epeius-runners.md", "plans/0210-glm-reads-a-400k-prompt-and-a-review-gets-time-to-finish.md"]
depends_on: []
---

# GLM reads a 400K prompt, and a review gets time to finish

## 1. Goal

The `hosted-glm-5.3` runner accepts a prompt of up to 400,000 estimated
tokens. The orchestrator waits long enough for `dispatch-review` to finish. A
review that fails is recorded with the line that explains why, not the last
line it printed.

## 2. Deliverables

**D1. GLM's input cap is 400,000.** `_hosted_runner` gains a
`max_input_tokens` parameter, default `HOSTED_MAX_INPUT_TOKENS` (200,000,
unchanged). Add `GLM_MAX_INPUT_TOKENS = 400000` next to `GLM_MAX_OUTPUT_TOKENS`
and pass it for `hosted-glm-5.3` only. Its comment records:

- GLM-5.3's context is 1,048,576 tokens at every OpenRouter provider, and
  1,000,000 at the smallest (Alibaba, Venice), per OpenRouter's
  `/api/v1/models/z-ai/glm-5.3/endpoints` on 2026-11-06. 400,000 input plus
  the 128,000 output cap is about half of that.
- 400,000 is chosen so the same review also fits a local run of the open
  weights on a 512 GB Mac cihost: GLM-5.3 is 753B parameters (`zai-org/GLM-5.3`),
  about 424 GB at 4.5 bits per weight. The MLA cache is 78 layers × 576 values,
  plus 20 indexer layers × 128, about 95 KB per token in BF16. So 528,000 tokens
  of context is about 50 GB, which fits within the GPU memory limit.
- On eunomia#1334 round 2 (head 49fbe564), the prompt was 611,183 characters,
  an estimate of 203,728 tokens. The cap refused it. The round-1 prompt, at the
  same character ratio, measured 145,513 real tokens. The ÷3 estimate
  over-counts, and it stays: the cap must never let through a prompt that is
  really bigger.
- The other hosted runners keep 200,000, because their contexts were not
  re-measured.

**D2. The orchestrator waits 6,000 seconds for a review.**
`dispatch_review(..., timeout=2400)` becomes `REVIEW_DISPATCH_TIMEOUT = 6000`.
The constant's comment explains why: talos `dispatch-review.py` waits up to
1,800 s for CI and then gives each reviewer `REVIEW_TIMEOUT` (3,600 s). A
2,400 s wrapper kills a review that is still within its own limits.

Add a call-site comment naming operator/talos, `dispatch-review.py`
`REVIEW_TIMEOUT` and the CI wait, at the talos commit they were read at. When a
seat on the repository is a cihost runner (`host == "cihost"`), the timeout is
9,600 s instead: talos plan 0054 gives a local reviewer 7,200 s.

**D3. A failed review names its cause.** When the review command exits
non-zero, `dispatch_review` returns the **last** stderr line that starts with
`FATAL:`, `REFUSING:` or `dispatch-review: WARN ordinal`. Only when none exists
does it fall back to the last line. Redact it as today, and cut it to 200
characters. The motivating case is #1334 round 2: the line kept was
`dispatch-review: recorded round 9 …`, which is Opus's bookkeeping, and the
`WARN ordinal 1 … did not run: FATAL: … exceeds max_input_tokens` line was
dropped.

**D4. `docs/epeius-runners.md`.** In the step-1 text (`max_input_tokens`
(200000)), state the per-runner value and GLM's 400,000, with the date and a
one-line reason.

**D5. Tests.**

- `tests/test_hosted_runners.py`: GLM's `max_input_tokens` is 400,000, and every
  other hosted runner's is 200,000. Adjust the existing parametrised assertion;
  do not delete it.
- `tests/test_orchestrator_review_dispatch.py` (new), with a fake review
  command:
  - a non-zero exit whose stderr ends with a bookkeeping line after a
    `FATAL:` line returns the `FATAL:` line;
  - with no marked line, it returns the last line;
  - the timeout passed to `subprocess.run` is 6,000, and 9,600 when a seat is
    a cihost runner.

## 3. Boundaries

- **Do not change the ÷3 estimate,** because it is the only guard that runs
  before the key is fetched. A tokenizer-accurate count would need GLM's
  tokenizer on the host. An estimate that under-counts would send a prompt the
  vendor refuses after billing starts.
- **Do not raise any other hosted runner's cap,** because only GLM's context was
  measured. A cap above a vendor's context is an HTTP 400 that looks like an
  outage.
- **Do not change talos's prompt sizes or `REVIEW_TIMEOUT`,** because those are
  talos files. talos plan 0054 sizes GLM's prompt to its cap and adds the local
  timeout. This plan only stops refusing what talos may build.
- **Do not lease `docs/declared-behaviour.md`,** because this changes no route,
  screen or CLI argument. Plans 0176, 0194, 0196, 0197 and 0208 hold or wait on
  that file, and leasing it would queue this fix behind all of them.
- **Do not retry a failed review from `dispatch_review`,** because a retry spends
  a reviewer run. Recovery stays the owner's `respawn` (docs/plan-dispatch.md).

## 4. Definition of done

- `python3 -m pytest tests/test_hosted_runners.py tests/test_orchestrator_review_dispatch.py tests/test_review_harness.py`
  passes, and `tests/test_fleet_style.py` stays green.
- `bin/fleet-models reviewers operator/eunomia code_reviewer --json` shows
  `max_input_tokens: 400000` for `hosted-glm-5.3`.
- `git grep -n 'timeout=2400' bin/orchestrator` finds nothing.

## 5. Handoff

In the PR body, say whether `fleet-models` needed a change to pass the new
value through (it reads `r.max_input_tokens`, so it should not). Give the
talos commit cited in D2's comment.

## 6. Resources

- `bin/orchestrator` (`_hosted_runner`, `GLM_MAX_OUTPUT_TOKENS`,
  `dispatch_review`), `tests/test_hosted_runners.py`,
  `docs/epeius-runners.md`.
- operator/talos `dispatch-review.py` (`REVIEW_TIMEOUT`, the CI wait,
  `run_two_account_round`'s `WARN ordinal … did not run` line).
- Plan 0205 (GLM's output cap) and eunomia#1334 round 2: the failure this fixes.
