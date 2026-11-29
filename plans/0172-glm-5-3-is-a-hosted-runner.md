---
id: 0172-glm-5-3-is-a-hosted-runner
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "tests/test_hosted_runners.py"
  - "docs/epeius-runners.md"
  - "plans/0172-glm-5-3-is-a-hosted-runner.md"
depends_on: []
---

# GLM-5.3 is a hosted runner, through epeius and OpenRouter, like Muse Spark Open

## 1. Goal

`hosted-glm-5.3` is a `RUNNERS` entry built by `_hosted_runner`, reaching
`z-ai/glm-5.3-20260816` on OpenRouter through epeius's `openai:` backend with the
existing OpenRouter key helper. It is selectable wherever `hosted-muse-spark-open`
is, and a reviewer seat once the pin carries plan 0157.

## 2. Deliverables

### Why (measured 2026-10-29)

The reviewer replay in `operator/bakeoff-ongoing`
`records/20261029-reviewer-replay-open-models/` replayed four changes, on each of
which Fable's live review had caught a real bug. On the replay Fable caught two of
the four. GLM-5.3 caught the same two and missed the same two, with no false HIGH,
at about a tenth of Fable's list-price cost per review. Every other hosted
open model caught none, Muse Spark Open included. Muse Spark Open is the only
hosted runner today, so the best measured open reviewer cannot be selected and a
weaker one can.

### D1. One registry entry

Add the entry to the `_hosted_runner` loop beside `hosted-muse-spark-open`:

```python
_hosted_runner("hosted-glm-5.3", "z-ai/glm-5.3-20260816",
               "https://openrouter.ai/api/v1", "~/bin/fetch-openrouter-key.sh",
               "glm", "routed-hosted"),
```

- **The model id is OpenRouter's dated canonical slug.** OpenRouter's
  `/api/v1/models` lists `z-ai/glm-5.3` with `canonical_slug`
  `z-ai/glm-5.3-20260816` (read 2026-10-29). That is the same form as
  `meta/muse-spark-open-20261015`, so the model cannot move under the name.
- **The key path is the existing helper.** `~/bin/fetch-openrouter-key.sh` is the
  one plan 0156 uses, so this plan adds no key, no keyvault path and no owner
  step. It is a call into `operator/hosttools`, so the entry gets a call-site
  comment naming that repo, `bin/fetch-openrouter-key.sh` and its commit
  (`8d1f8a0`, the last change to it on 2026-10-27).
- **Provenance `routed-hosted`**, for the reason plan 0156 gives Muse Spark Open:
  OpenRouter chooses among several providers. On 2026-10-29 the replay's requests
  were served by inference.net at fp4.

### D2. Tests and docs

- `tests/test_hosted_runners.py`: add a `hosted-glm-5.3` case beside each
  `hosted-muse-spark-open` assertion: it resolves through `_hosted_runner` with
  the slug, endpoint, key helper and class above, `fleet-models` validates it at
  the implementer position, and its key reaches epeius only through `--key-fd`.
  The key-fd test is not parametrised today. Parametrise it over both runners
  rather than copying it.
- `docs/epeius-runners.md`: where the hosted path is described, name
  `hosted-glm-5.3` beside Muse Spark Open and cite the replay record. The by-name
  catalogue in `docs/per-repo-models.md` is outside this lease, because plan 0158
  holds that file, so plan 0173 adds the GLM row there.

## 3. Boundaries

- **No provider pinning**, because choosing a provider is a data-handling decision and the owner's provenance call. The
  replay measured the fp4 build OpenRouter's default routing served. Pinning a
  provider would change what was measured without saying so.
- **No new key, spend cap or budget logic**, because the OpenRouter balance
  plan 0156 set up is already the cap. A second runner on the same key spends the same balance,
  and topping it up is the owner's act.
- **No reviewer-position change here.** Whether a `routed-hosted` runner may
  hold a reviewer seat is decided by `REVIEW_HARNESSES` (plans 0157 and 0158),
  which already names `epeius`. This plan does not touch `bin/fleet-models`, so
  it stays disjoint from 0158's lease and can run beside it.
- **Never generate tokens to test the entry.** The model listing that proves the
  slug exists is free. A real call spends the owner's balance, so it belongs to
  the first dispatch that selects the runner, not to this plan.

## 4. Definition of done

- `python3 -m unittest discover -s tests` green, with no network.
- `bin/orchestrator`'s `RUNNERS` contains `hosted-glm-5.3` with model
  `z-ai/glm-5.3-20260816`.
- The entry carries the hosttools call-site comment from D1.

## 5. Handoff

Say that the runner exists and is unselected: no repository row is written, and
choosing it for a position is the owner's decision in the Repos grid. Name the
replay record as the evidence.

## 6. Resources

- Plan 0156, `_hosted_runner` and the `hosted-muse-spark-open` entry: the pattern
  this copies.
- `operator/bakeoff-ongoing` `records/20261029-reviewer-replay-open-models/` and
  example.org `/open-model-reviewers.html`: the measurement.
