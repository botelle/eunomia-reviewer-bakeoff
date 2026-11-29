---
id: 0154-local-runners-through-epeius
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "tests/test_epeius_runners.py"
  - "tests/test_provenance_class.py"
  - "tests/test_reviewer_runner.py"
  - "docs/per-repo-models.md"
  - "docs/epeius-runners.md"
  - "plans/0154-local-runners-through-epeius.md"
depends_on: []
---

# Every model on cihost is a runner, spawned through epeius, and local-qwen is wired

## 1. Goal

Every non-duplicate ollama model on cihost, plus Muse Glimmer, is a runner in
`bin/orchestrator`'s `RUNNERS` that an implementer position can actually run:
the orchestrator spawns `epeius` against the lease worktree with the plan on
stdin, reaches cihost's loopback ollama through an ssh forward it owns, checks
the installed model's digest before sending anything, and publishes the
resulting edits as a marked pull request itself. `local-qwen` stops being
`unwired`. Local runners are open on every repository (ADR-0026 §1).

## 2. Deliverables

### Why, verified 2026-10-25

- `local-qwen` is declared with `argv=()` and `unwired` set ("the agent-bus
  worker harness consumes a task file from the bus, not a prompt on stdin"), so
  `harness_argv()` stops every run that reaches it. No other local runner
  exists.
- The orchestrator runs on opshost (fleet-watch's LaunchAgent). cihost's ollama
  listens on `127.0.0.1:11434` only (measured with `lsof` on cihost); the LAN
  bridge `192.0.2.4:11435` is Caddy with basic auth. A runner that used the
  bridge would carry that credential, which ADR-0011 §3's box forbids an
  open-weights run. `check_open_weights_box()` would not catch it if the
  credential rode as userinfo in a single endpoint variable, so the rule is
  enforced by never giving an epeius runner an endpoint variable at all: the
  endpoint is filled at spawn, from the forward.
- **Registry tags move.** The digests ollama reports on cihost no longer match
  the registry's manifest for the same tag: `gemma3:12b` (installed
  `f4031aab637d`, registry `b92b218582c5`), `gemma4:31b` (`6316f0629137` vs
  `17ba34c06c80`), `gpt-oss:120b` (`a951a23b46a1` vs `714d86958b6e`) and
  even the explicit-quant `qwen3.6:35b-a3b-q8_0` (`0218f872e86b` vs
  `53003244b9b5`). Measured by hashing
  `registry.ollama.ai/v2/library/<name>/manifests/<tag>` against cihost's
  `/api/tags`. So a tag alone is not a full version (ADR-0026 §5); the
  installed digest is.
- The Claude implementer commits, flips its plan to `status: done`, pushes and
  opens its own pull request. epeius does none of those by design (epeius plan
  0001 §3), so for an epeius runner the orchestrator must.

### D1. The runners

Add one runner per model below. Each declares: `model` (the local tag),
`digest` (a new `Runner` field, the first 12 hex of the digest cihost's
`/api/tags` reports **at implementation time**, re-measured, not copied from
this table), `num_ctx` (a new field: the context the run asks ollama for,
no larger than the model's own maximum from `/api/show`), `family`,
`provenance`, `local=True`, `needs=None`, `extra_env=()`.

| runner | model (local tag) | digest 2026-10-25 | provenance |
|---|---|---|---|
| `local-qwen` (exists) | `qwen3.6:35b-a3b-q8_0` | `0218f872e86b` | cn-open |
| `local-qwen3.8-27b` | `qwen3.8:27b-q8_0` | `8f5fb6b71ea0` | cn-open |
| `local-qwen3.6-27b-mlx` | `qwen3.6:27b-mlx` | `60b0437bbd02` | cn-open |
| `local-qwen3-coder-next` | `qwen3-coder-next:80b-q4_k_m` | `ca06e9e4087c` | cn-open |
| `local-qwen3-coder-30b` | `qwen3-coder:30b-a3b-q4_k_m` | `06c1097efce0` | cn-open |
| `local-qwen2.5-coder-32b` | `qwen2.5-coder:32b` | `b92d6a0bd47e` | cn-open |
| `local-deepseek-r1-70b` | `deepseek-r1:70b` | `d37b54d01a76` | cn-open |
| `local-deepseek-coder-v2-16b` | `deepseek-coder-v2:16b` | `63fb193b3a9b` | cn-open |
| `local-gemma3-12b` | `gemma3:12b` | `f4031aab637d` | us-open |
| `local-gemma4-31b` | `gemma4:31b` | `6316f0629137` | us-open |
| `local-gpt-oss-120b` | `gpt-oss:120b` | `a951a23b46a1` | us-open |
| `local-muse-glimmer-30b` | `muse-glimmer:30b` | measured after the owner's pull | us-open |
| `local-devstral-small-2-24b` | `devstral-small-2:24b-instruct-2512-q8_0` | `691a8e03a6dd` | eu-open (new) |
| `local-exaone-deep-32b` | `exaone-deep:32b` | `a9422f9a5071` | kr-open (new) |
| `local-north-mini-code` | `north-mini-code-1.0:q8_0` | `b6c144236e03` | ca-open (new) |
| `local-ornith-35b` | `ornith-1.0:35b-q8_0` | `9330ee859a36` | see below |

- The installed `qwen3-coder-next:latest` and `qwen3-coder:latest` hash to the
  registry's `qwen3-coder-next:q4_K_M` and `qwen3-coder:30b-a3b-q4_K_M`. Those
  registry names contain capitals, which `FULL_MODEL` refuses. So the owner gives
  them the lowercase local names in the table with `ollama cp` (no download).
  The digest is the version, the name is a handle, and no runner names `:latest`.
  Every `model` in the table is checked against `FULL_MODEL` in the DoD.
- `ornith-1.0:35b-q8_0` is a local `ollama cp` name for
  `hf.co/deepreinforce-ai/Ornith-1.0-35B-GGUF:q8_0`, whose name fails
  `FULL_MODEL` (uppercase, `/`). Its class is decided from the model card:
  the publisher's jurisdiction if the card states one, otherwise `cn-open`,
  the class of its Qwen base weights, and the runner's comment says which.
- **Excluded, each a duplicate:** `ornith-35b-bakeoff`, `ornith-35b-native`,
  `qwen3.6-bakeoff`, `devstral-small-2-bakeoff`, `gpt-oss-bakeoff` (bakeoff
  Modelfile copies of models above). **Excluded as not a generative coder:**
  `shieldgemma` (a safety classifier).
- New provenance classes `eu-open`, `kr-open`, `ca-open` join
  `PROVENANCE_CLASSES` **and** `OPEN_CLASSES`, so the open-weights box applies
  to them exactly as to `us-open` and `cn-open` (ADR-0026 §3: a source no class
  describes adds a class with it). `registry_errors()` and its test follow.

### D2. The spawn path

The argv is a pinned tuple with placeholders, in the shape of `sub-codex`:

```
(EPEIUS_BIN, "run", "--worktree", ".", "--task", "-",
 "--backend", "ollama:<model>", "--endpoint", "<endpoint>",
 "--zone", "<zone>", "--num-ctx", "<num_ctx>", "--json")
```

`EPEIUS_BIN` is `~/.local/share/pins/epeius/bin/epeius`, expanded, as
`CODEX_BIN` names its binary absolutely. Filling the placeholders is the
orchestrator's, in `harness_argv()`, and an unfilled placeholder is a `Stop`.
Each lease path that exists in the worktree is passed as a `--target-file`, and
the plan's own file is always one, so the run can set `status: done` (D3 sets
it if the model did not). A glob in the lease is expanded to the files it
matches in the worktree. A glob that matches nothing names a file the plan
creates, and the plan text says which.

`run_implementer()` for an epeius runner, in order:

1. **Open the forward**: `ssh -N -o ExitOnForwardFailure=yes -o BatchMode=yes
   -L 127.0.0.1:<port>:127.0.0.1:11434 cihost`, owned by this run, in its
   own process group, killed in a `finally`. The port is chosen free and the
   forward retried on a different one if `ExitOnForwardFailure` fires, because
   choosing a free port and binding it are not atomic. `<endpoint>` is
   `http://127.0.0.1:<port>`. The forward is the orchestrator's process, not
   epeius's: epeius sees a loopback URL and holds nothing.
2. **Check the model**: `GET <endpoint>/api/tags` through the forward, and
   `Stop` unless the runner's `model` is present with a digest that starts with
   the runner's `digest`. A moved or missing model refuses before the plan text
   leaves opshost.
3. **Bound the prompt**: estimate the prompt (plan plus target files) at
   characters ÷ 3 tokens and `Stop` when the estimate **plus a reply reserve**
   (a new runner field `reply_reserve`, default 16384 tokens) exceeds
   `num_ctx`. ollama truncates or context-shifts an over-long request silently,
   which reads as a model ignoring its spec, and a bound that leaves no room for
   the reply only moves where that happens.
4. **Spawn** epeius with the plan text on stdin and the existing transcript,
   timeout and process-group handling. Its environment is **not**
   `implementer_env()`, which passes `SSH_AUTH_SOCK` and the real `HOME` (a
   Claude implementer needs both to push). An epeius child gets `PATH`,
   `LANG`, `LC_ALL`, `LC_CTYPE`, `TZ`, and `TMPDIR` and `HOME` both set to a
   fresh per-run temp directory, and nothing else: no agent socket, no real
   home. `check_open_weights_box()` inspects only `needs` and `extra_env`, so
   this is asserted separately (DoD).
5. **Unload** the model: `POST <endpoint>/api/generate` with
   `{"model": <model>, "keep_alive": 0}` through the forward, whatever the run's
   outcome. epeius sets no `keep_alive`, and ollama's default keeps a model
   resident for five minutes, so without this a released lock would still leave
   a 65 GB model loaded beside speakhush's.
6. **Publish** (D3), then the existing `verify_marked_pr()`.

### D3. The orchestrator publishes an epeius run

When epeius exits with *edits produced*: commit the worktree on the lease
branch (implbot's identity, the commit body naming the runner, model and
digest), set the plan's `status:` to `done` if the model did not, push through
the lease's normal pre-push path, and open the pull request through
`~/bin/forgejo-open-pr.sh` with the `Plan: <id>` marker, exactly as a Claude
implementer's PR is shaped. A fix round on an existing PR commits and pushes to
it and opens nothing. Any other epeius exit class is the run's outcome,
recorded as the transcript and event say, and nothing is pushed.

### D4. Wire `local-qwen`

Give it the D2 argv and clear `unwired`. `tests/test_provenance_class.py`'s
`test_shipped_local_qwen_is_refused_at_code_reviewer_as_unwired` changes to
assert the refusal it now gets at a reviewer position (no review spawn path,
`bin/fleet-models`), because that refusal is the next plan's to remove.

### D5. One local run at a time

A lock under the fleet directory admits one epeius run against cihost at a
time, fleet-wide. It is held from the forward opening until D2 step 5's unload
returns. A second run waits up to the implementer timeout, then `Stop`s with
that reason.

## 3. Boundaries

- **No credential reaches an epeius child.** `needs=None`, `extra_env=()`, and
  `check_open_weights_box()` still runs. The ssh forward uses opshost's existing
  ssh lane to cihost from the orchestrator process. A session tempted to point
  a runner at the Caddy bridge "because it is already there" would hand an
  open-weights run a basic-auth credential, which is what ADR-0011 §3's box
  exists to stop.
- **Never `ollama pull` or `ollama cp` from the orchestrator or a test.**
  cihost is the compute tier and runs no automation; a pull would also move the
  very tags D1 pins. The two `ollama cp` names and the Glimmer pull are owner
  steps, done before this plan merges.
- **A digest mismatch refuses; it never re-pins.** Updating a runner's
  `digest` is a reviewed change to `RUNNERS`, because a model that changed
  under its name is a different model, and review provenance (ADR-0024 §4)
  records the version that ran.
- **Hosted runners are not this plan.** DeepSeek, Moonshot and Muse Spark
  carry a key and are restricted to bakeoff repositories by a policy that does
  not exist yet (ADR-0026 §2, ROADMAP row 22). This plan adds nothing a policy
  would have to deny.
- **No reviewer-position change.** `bin/fleet-models` still refuses a non-
  `claude` argv at reviewer positions. Removing that waits on talos's review
  spawn path, because a seat the dispatcher cannot launch fails at review time
  instead of at configuration time.
- **No change to the Claude runners' argv, sandbox or credential path.** The
  epeius branch in `run_implementer()` is keyed on the runner, not on a
  rewrite of the shared spawn.
- **speakhush runs on cihost.** Its production uses cihost's ollama, so D5's
  lock and short `keep_alive` are not optional tuning: two large fleet models
  loaded at once would evict speakhush's model and slow a live user.
- **No new runtime dependency.** The forward is `ssh`, the checks are
  `urllib` with an empty `ProxyHandler`, as epeius does.
- **The forward's residual, stated:** for the run's duration, cihost's
  unauthenticated ollama API is reachable on opshost's loopback by any local
  account. opshost has one interactive user, and the run is short and serialised
  (D5). A per-run unix-socket forward would close it, but epeius speaks only
  TCP URLs, so it is a later change to both.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_epeius_runners.py`:
  - every D1 runner has `local=True`, `needs=None`, `extra_env=()`, a class in
    `OPEN_CLASSES`, a `model` passing `FULL_MODEL` and not ending `:latest`, a
    12-hex `digest`, and a positive `num_ctx`;
  - the filled argv equals the D2 tuple followed by one `--target-file <path>`
    pair per lease file, with no placeholder left, and an unfilled one is a
    `Stop`;
  - the epeius child's environment is exactly the D2 step 4 set:
    `SSH_AUTH_SOCK` is absent, and `HOME` is the per-run temp directory, not
    the real one;
  - a prompt whose estimate plus `reply_reserve` exceeds `num_ctx` `Stop`s,
    and one that fits with the reserve does not;
  - the unload request is sent after a run that raised, and the lock is
    released only after it;
  - a stubbed `/api/tags` with a different digest, and one without the model,
    each `Stop` before epeius is spawned (`subprocess.Popen` asserted not
    called for epeius);
  - with a stub epeius that writes a file and exits *edits produced*, the
    publish step commits, sets `status: done`, and calls the PR opener with the
    marker; with *edits rejected* nothing is committed or pushed;
  - the forward process is gone after a run that raised;
  - a second concurrent run waits on the lock.
- `tests/test_provenance_class.py`: the set is the six classes; each new
  class is in `OPEN_CLASSES`; a `kr-open` runner with a credential `Stop`s.
- **Manual, recorded in `docs/epeius-runners.md`:** one real run of
  `local-gemma4-31b` on a throwaway plan in a bakeoff repository, from opshost,
  ending in a marked pull request; the forward, the digest check and the PR
  link recorded.
- `docs/per-repo-models.md` lists the new runners, the digest rule and the
  excluded models with their reasons.

## 5. Handoff

Record: the digest table as measured at implementation; that registry tags
move and the digest is the version; why the forward and not the bridge; why the
orchestrator publishes for epeius; the owner steps this plan was held on.
Name the follow-ups: the model policy (ROADMAP row 22), the hosted runners, and
reviewer seats for these runners after talos's review spawn path.

## 6. Resources

- Built epeius: `operator/epeius` plan 0001 (`bin/epeius`, `--task -`,
  `--target-file`, `ollama:` backend, exit classes). Cross-repo evidence: a
  call-site comment at `EPEIUS_BIN` naming operator/epeius, `bin/epeius`, and
  the epeius commit the pin was at when this was built (ADR-0022).
- `~/bin/forgejo-open-pr.sh` (operator/hosttools): a call-site comment naming
  the repo, script and commit.
- cihost ollama `0.33.3`, 128 GB. opshost → cihost ssh lane as used by sessions.
