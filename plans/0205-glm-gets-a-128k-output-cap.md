---
id: 0205-glm-gets-a-128k-output-cap
status: ready
repo: operator/eunomia
zone: public
tier: 1
paths: ["bin/orchestrator", "tests/test_hosted_runners.py", "docs/epeius-runners.md", "plans/0205-glm-gets-a-128k-output-cap.md"]
depends_on: ["0202-every-catalog-model-has-a-runner"]
---

# GLM-5.3 gets a 128,000-token output cap, so its reviews finish

## 1. Goal

`hosted-glm-5.3` carries `max_output_tokens = 128000`, so a review it is
seated for gets room to reason and still write the review. Every other hosted
runner keeps 16,000.

## 2. Deliverables

- **D1. `_hosted_runner` takes the cap per runner.** In `bin/orchestrator`,
  `_hosted_runner` gains a keyword argument `max_output_tokens`, defaulting to
  `HOSTED_MAX_OUTPUT_TOKENS` (still 16000). The `hosted-glm-5.3` entry passes
  `max_output_tokens=GLM_MAX_OUTPUT_TOKENS`, a new module constant equal to
  128000, with a comment giving the reason (§3, first entry) and the date it was
  measured (2026-11-04, eunomia#1334). Nothing else changes: `fleet-models
  reviewers` already emits `r.max_output_tokens` for a hosted runner
  (`bin/fleet-models`, the `"max_output_tokens"` field of `cmd_reviewers`), and
  talos dispatch-review already passes it to epeius as `--max-output-tokens`.
- **D2. The test states both caps.** `tests/test_hosted_runners.py`
  `test_each_registered_hosted_runner_is_declared_as_the_plan_says` today asserts
  `r.max_output_tokens == 16000` for every hosted runner. Change it to expect
  128000 for `hosted-glm-5.3` and 16000 for every other hosted runner, and add
  one test that `fleet-models reviewers` emits 128000 for a seat holding
  `hosted-glm-5.3`.
- **D3. The doc says why.** `docs/epeius-runners.md`, in the hosted-runner
  section: one paragraph saying GLM-5.3's cap is 128,000 and every other hosted
  runner's is 16,000, with the measurement in §3.

## 3. Boundaries

- **Do not raise the cap for every hosted runner.** The measurement is for GLM
  only. On eunomia#1334 (about 145,000 prompt tokens), GLM-5.3 with the 16,000
  cap spent all of it reasoning and returned no text, which dispatch-review
  recorded as `other`. With no effort set and a 64,000 cap it used 59,046
  output tokens in a good review, close enough to 64,000 that the next larger
  PR would be cut off. Muse Spark Open has no such measurement, and a larger
  cap is a larger possible bill against the prepaid OpenRouter balance.
- **128000, not 131072.** Z.AI's own maximum is 131,072, but OpenRouter routes
  GLM-5.3 to several providers, and 128,000 was the lowest maximum among them
  on 2026-11-04. A value one provider refuses becomes a provider-dependent HTTP
  400.
- **The cap still has to fit beside the input.** GLM-5.3's context is
  1,048,576 tokens, and input plus output must fit inside it. With
  `HOSTED_MAX_INPUT_TOKENS` at 200,000, 200,000 + 128,000 fits. Do not raise
  `HOSTED_MAX_INPUT_TOKENS` here. A request of 940,000 output tokens was
  refused for exactly this reason during the measurement.
- **No reasoning-effort field.** The owner chose no effort for GLM (2026-11-05),
  because the unconstrained run found the most. `low` was faster (191 s against
  484 s) but missed one of the two MEDIUMs. epeius can now send an effort
  (`--reasoning-effort`, epeius#14), but adding a runner field nobody sets is
  surface with no user. A later plan can add it if the owner changes the choice.
- **Implementers get the same cap.** `hosted-glm-5.3` as an implementer uses the
  same `max_output_tokens`. That is intended: an implementer writes more than a
  reviewer does.
- **Do not touch the seat assignments.** Seating GLM on a repo is an owner
  `fleet-models set`, not part of this plan.
- **Wait for 0202.** Plan 0202 rewrites the runner registry in the same file,
  and `depends_on` holds this plan until 0202 is done, so this change lands on
  0202's version of `RUNNERS`.

## 4. Definition of done

- `python3 -c` importing `bin/orchestrator` shows
  `RUNNERS["hosted-glm-5.3"].max_output_tokens == 128000` and
  `RUNNERS["hosted-muse-spark-open"].max_output_tokens == 16000`.
- `pytest tests/test_hosted_runners.py` passes. With the GLM entry's argument
  removed, the D2 test fails (the session shows both runs).
- The full suite has no failures beyond those already failing on `main` when
  the work starts (list them in the PR body).

## 5. Handoff

The PR body says that the runner still has to be seated (`fleet-models set …
code_reviewer <n> hosted-glm-5.3`) before any review uses it, and that the
first seated review is the proof that the cap is enough.

## 6. Resources

- `bin/orchestrator` `_hosted_runner`, `HOSTED_MAX_OUTPUT_TOKENS`, the
  `hosted-glm-5.3` entry (plan 0172)
- `bin/fleet-models` `cmd_reviewers`
- `tests/test_hosted_runners.py`
- `docs/epeius-runners.md`
