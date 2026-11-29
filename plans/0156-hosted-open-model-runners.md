---
id: 0156-hosted-open-model-runners
status: done
repo: operator/eunomia
zone: public
tier: 3
paths:
  - "bin/orchestrator"
  - "bin/fleet-models"
  - "tests/test_hosted_runners.py"
  - "tests/test_provenance_class.py"
  - "docs/per-repo-models.md"
  - "docs/epeius-runners.md"
  - "plans/0156-hosted-open-model-runners.md"
depends_on: ["path:tests/test_epeius_runners.py"]
---

# DeepSeek, Kimi and Muse Spark Open are runners, through epeius, selectable on every repository

## 1. Goal

Three hosted open-weights models, reached through their vendors' APIs, are
implementer runners spawned through epeius's `openai:` backend, each with its
own key delivered from keyvault to epeius on a pipe and never through argv,
the environment, a file or the transcript. Like the local runners, they are
selectable on every repository (ADR-0026 §1). This plan adds no per-repository
restriction. One the owner wants later is provenance configuration in plan
0155's policy file (ADR-0026 §2), not something this plan writes (owner,
2026-10-25). The owner's first use is bakeoffs on sample apps, within a $50
prepaid balance, to decide whether a Mac that runs these weights locally is
worth buying.

## 2. Deliverables

### Why, verified 2026-10-25

- The owner chose the vendors' own APIs: DeepSeek (`api.deepseek.com`) and
  Moonshot (`api.moonshot.ai`). Meta serves no API for Muse Spark Open's
  open weights, so that one goes through OpenRouter (`openrouter.ai`).
- OpenRouter's public model list (`GET https://openrouter.ai/api/v1/models`,
  no key) names dated versions for all three families:
  `meta/muse-spark-open` → `meta/muse-spark-open-20261015` ($1.25 / $4.25
  per million input / output tokens), `moonshotai/kimi-k3.1-pro` →
  `-20261023` ($2 / $10), `deepseek/deepseek-v4-pro-0813` → `-20260813`
  ($0.66 / $1.98). The vendors' own ids are measured in D1, because the
  vendors' catalogues, not OpenRouter's, decide what those endpoints accept.
- `FULL_MODEL` (`bin/fleet-models:124`) is `[a-z][a-z0-9._:-]*\d[a-z0-9._:-]*`.
  It refuses `/`, so no OpenRouter id can pass it today.
- `route_implementer()` stops when `runner.needs` differs from the resolved
  Claude credential's kind. A vendor key is not a Claude credential, so it
  cannot ride in `needs`.
- `check_open_weights_box()` refuses any credential to a runner whose class is
  in `OPEN_CLASSES`. These runs need a key, so their class must describe where
  they are **served**. ADR-0026 §3 names this case exactly: "a model served by
  a Chinese lab's own service adds a class with it".

### D1. The runners, with versions measured from the vendors

| runner | endpoint | model | provenance |
|---|---|---|---|
| `hosted-deepseek-v4-pro` | `https://api.deepseek.com` | the dated V4 Pro id DeepSeek's `GET /models` returns | `cn-hosted` (new) |
| `hosted-kimi-k3.1-pro` | `https://api.moonshot.ai/v1` | the dated K3.1 Pro id Moonshot's `GET /v1/models` returns | `cn-hosted` |
| `hosted-muse-spark-open` | `https://openrouter.ai/api/v1` | `meta/muse-spark-open-20261015`, if OpenRouter's free `GET /api/v1/models/meta/muse-spark-open-20261015/endpoints` resolves it; otherwise stop and report (below) | `routed-hosted` (new) |

Measure each id with one `GET` of the vendor's model list, through the
vendor's fetch helper (D3), with the key on a header file descriptor
(`curl -H @<(printf 'Authorization: Bearer '; ~/bin/fetch-<vendor>-key.sh)`).
A model listing or endpoint lookup generates no tokens and bills nothing.
No completion request is made to check an id. Record command, date
and the ids returned in `docs/per-repo-models.md`. **If a vendor offers only
an undated alias for the model**, do not add that runner. Record what the
listing returned, and say in the PR that the runner waits for an owner
decision, because ADR-0026 §5 forbids an alias runner and choosing a different
model is not this plan's call.

Each runner: `local=False`, `needs=None`, `extra_env=()`, the new
`vendor_key` field naming its fetch helper, `max_output_tokens` (16000),
`max_input_tokens` (200000; a prompt whose estimate, at characters ÷ 3,
exceeds it `Stop`s before the key is fetched), and argv:

```
(EPEIUS_BIN, "run", "--worktree", ".", "--task", "-",
 "--backend", "openai:<model>", "--endpoint", "<vendor endpoint>",
 "--zone", "<zone>", "--key-fd", "<fd>",
 "--max-output-tokens", "<max_output_tokens>", "--json")
```

`local=False` means `route_implementer()`'s zone allowlist already refuses
these runners for any plan whose zone is not `public` (ADR-0006 §7), so private
text cannot reach a vendor whatever the policy says.

### D2. A full version may carry a vendor namespace

Widen `FULL_MODEL` to accept one `/`-separated namespace segment before the
id (`meta/muse-spark-open-20261015` passes; `meta/` and `/x1` do not), and keep
every existing pass and fail case. Bare aliases such as `sonnet`, and
`~deepseek/deepseek-pro-latest` (OpenRouter's leading-`~` alias form) still
fail.

### D3. The key reaches epeius on a pipe, and never passes through Python

For a runner with `vendor_key`:

1. `r, w = os.pipe()`.
2. Spawn `~/bin/fetch-<vendor>-key.sh` with `stdout=w`, `stdin=DEVNULL`,
   stderr to a pipe read by `communicate(timeout=30)` and kept to its first
   2 KB. Close `w` in the parent. A non-zero exit, or a timeout (the helper is
   killed), is a `Stop` that names the helper and its exit status, never its
   stdout. The captured stderr goes into no `Stop`, event or log text either
   (the rule `bin/orchestrator`'s `TokenError` already keeps for token
   helpers). It is discarded after the exit status is read.
3. **Check the pipe is non-empty without reading it**:
   `fcntl.ioctl(r, termios.FIONREAD, …)` returns the byte count, and `Stop`
   when it is 0. The orchestrator never calls `os.read` or any read on `r`.
   A test monkeypatches `os.read` and `os.fdopen` to fail on `r`.
4. Spawn epeius with `pass_fds=(r,)` and `--key-fd <r>`, then close `r` in the
   parent.

The key travels helper → pipe → epeius. The orchestrator never reads it, so it
cannot reach the transcript, an event or a log, whatever later code does with
the orchestrator's memory. `redact_transcript()` still runs over epeius's
output. The secret patterns' `openai-key` rule (`\bsk-[A-Za-z0-9_-]{20,}`)
matches all three vendors' key shapes too, as a second net.

### D3b. The epeius child is confined to what it is given

The epeius child for a hosted runner gets the same bare environment as plan
0154's local one: `PATH`, `LANG`, `LC_ALL`, `LC_CTYPE`, `TZ`, and `TMPDIR`
and `HOME` set to a fresh per-run temp directory, removed afterwards. It gets
no `SSH_AUTH_SOCK`, no real `HOME`, and no `implementer_env()`. So even a bug
in epeius cannot reach the ssh agent, the fetch helpers' ssh lane to vaulthost, or
the Forgejo helpers.

What reaches the vendor is fixed by construction rather than by a sandbox.
epeius sends exactly one request, built from the plan text on stdin and the
current contents of the `--target-file`s, and runs no model-directed tool or
command (epeius plan 0001 §3: one turn, no `--verify`, no subprocess). The
model cannot ask for more files. So the text a vendor sees is the plan and its
lease files, for a plan whose zone is `public` (ADR-0006 §7).

The three helpers (`fetch-deepseek-key.sh`, `fetch-moonshot-key.sh`,
`fetch-openrouter-key.sh`) are written by the owner's step-1 script. Each
reads its own single-path AppRole (`deepseek-read`, `moonshot-read`,
`openrouter-read`), and the scripts are adopted into operator/hosttools. The
call site carries a comment naming that repo, the script and its commit
(ADR-0022).

### D4. Provenance, and the box sees the new credential channel

Add `cn-hosted` (served by a Chinese lab's own service) and `routed-hosted`
(served through a router to providers the request does not pin, as OpenRouter
does for Muse Spark Open) to `PROVENANCE_CLASSES`, and **not** to
`OPEN_CLASSES`. These runs carry a key by design, and the class records where
the text is served. The classes are a record that refuses nothing (ADR-0026
§1, §3). They are what a later provenance rule in the policy file would name.

`check_open_weights_box()` also `Stop`s for a runner in `OPEN_CLASSES` that
declares a `vendor_key`. `vendor_key` is a credential channel the box did not
know about, and an open-weights runner must not be able to carry one through
it.

## 3. Boundaries

- **No per-repository restriction, and no policy-file edit.** The owner
  (2026-10-25): "I don't want to add that restriction, that is for the
  provenance." A hosted runner is offered wherever a local one is. Which
  repositories may use it is a provenance decision the owner makes, if ever,
  as a reviewed rule in `config/model-policy.json` (plan 0155, ADR-0026 §2).
  A session that adds a rule "to be safe" is making that decision for them.
- **The orchestrator never holds a vendor key in its own memory** (D3),
  because redaction by pattern is a net, not a guarantee. A key that never
  enters the process needs no pattern.
- **No key in argv, the environment or a file**, because argv is world-readable
  through `ps`, an environment is inherited by every child, and a file
  outlives the run. The fd number is the only thing in argv.
- **The spend cap is the prepaid vendor balance: $50 in total, prepaid once,
  with auto-recharge off at all three vendors.** Both are owner steps, checked
  in the merge hold. This is a balance, not a monthly limit: it caps total
  spend until the owner tops up, which is the owner's act. This plan adds no
  budget logic. `max_output_tokens` and `max_input_tokens` bound one request,
  so a runaway generation or an oversized prompt cannot drain the balance in
  one call. Nothing here tops up a balance, reads billing, or turns on
  auto-recharge.
- **No provider pinning on OpenRouter.** Muse Spark Open is served by several
  providers, and choosing among them is a data-handling decision, so it is the
  owner's provenance call, not this plan's. The class `routed-hosted` says so,
  and the response's served provider is recorded on every run, so the decision
  can be made from evidence.
- **No reviewer-position change.** `bin/fleet-models` still refuses a non-
  `claude` argv at reviewer positions until talos's review spawn path exists.
- **Never generate tokens to "test" a key.** D1's model listings are free.
  The first billed call is the DoD's one recorded run, and its cost is stated.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green, with no network access.
- `tests/test_hosted_runners.py`:
  - each D1 runner: `local=False`, `needs=None`, a `vendor_key` naming an
    existing-shape helper path, a `model` passing the widened `FULL_MODEL`;
  - the filled argv equals the D1 tuple with `--key-fd` set to the fd actually
    passed, and no argv element equals or contains the planted key;
  - with a stub helper that writes a planted key, the stub epeius receives it
    on the fd, and the planted bytes appear in none of the orchestrator's
    transcript, events, logs or exception text;
  - a helper exiting non-zero, one writing nothing (caught by `FIONREAD`, with
    `os.read` on the key fd monkeypatched to fail), and one that hangs past the
    timeout each `Stop` without spawning epeius, and the `Stop` text does not
    contain the helper's stdout;
  - the epeius child's environment is exactly D3b's set: no
    `SSH_AUTH_SOCK`, and `HOME` is the per-run temp directory;
  - a prompt over `max_input_tokens` `Stop`s before the helper is spawned;
  - an `OPEN_CLASSES` runner declaring `vendor_key` `Stop`s in
    `check_open_weights_box()`;
  - a `zone: private` plan routed to a hosted runner `Stop`s (ADR-0006 §7).
- `fleet-models set operator/eunomia implementer hosted-deepseek-v4-pro` and
  `set default implementer hosted-deepseek-v4-pro` both succeed (in
  `tests/test_hosted_runners.py`, against a tmp DB), so nothing in this plan
  restricts a hosted runner by repository.
- `tests/test_provenance_class.py`: `cn-hosted` and `routed-hosted` are
  classes and not in `OPEN_CLASSES`.
- `FULL_MODEL`'s pass and fail tables include the D2 cases.
- **Manual, one billed run, cost stated before it runs:** one throwaway plan
  in `operator/bakeoff-ongoing` through `hosted-deepseek-v4-pro`, the cheapest
  of the three by list price, ending in a marked pull request. Recorded in
  `docs/epeius-runners.md`, with the tokens the response reported and the
  vendor's price at that date.

## 5. Handoff

Record: the vendor ids as measured; any runner not added and why; the D3
pipe design and why the orchestrator never reads the key; that the owner
decided against a per-repository restriction (2026-10-25), and where one would
go. Name the follow-ups: reviewer seats for these
runners (talos review spawn path, then `fleet-models`); the bakeoff that uses
them (operator/bakeoff-ongoing).

## 6. Resources

- Built first: 0154 (`tests/test_epeius_runners.py`, the epeius spawn path).
  Plan 0155 is not a prerequisite: this plan writes no policy rule.
- epeius plan 0001's `openai:` backend, `--key-fd`, `--endpoint`, `--zone`,
  `--max-output-tokens`, `--json` (operator/epeius). The call-site comment at the
  spawn names operator/epeius, `bin/epeius`, and the epeius commit the pin is at
  when this is built (ADR-0022), and a DoD test greps for it. The fetch-helper
  call's comment names operator/hosttools, the script, and the commit that
  adopted it.
- Owner step 1 (2026-10-25): accounts opened, $50 total prepaid, keys seeded
  at `kv/{deepseek,moonshot,openrouter}/api` with single-path AppRoles, and the
  three fetch helpers present in `~/bin`.
