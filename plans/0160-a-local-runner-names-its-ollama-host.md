---
id: 0160-a-local-runner-names-its-ollama-host
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/orchestrator"
  - "tests/test_epeius_runners.py"
  - "docs/epeius-runners.md"
  - "plans/0160-a-local-runner-names-its-ollama-host.md"
depends_on: ["path:tests/test_epeius_runners.py"]
---

# A local runner names the ollama host it runs on, and local-gemma3-12b runs on gpuhost

## 1. Goal

Each epeius runner declares which host's ollama it uses. `local-gemma3-12b`
runs on gpuhost's GPU, which is faster for it, and every other local runner
stays on cihost. A gpuhost run doesn't wait for cihost's lock. It never
unloads the model the other gpuhost workloads keep resident, and it refuses
while a training job holds the GPU.

## 2. Deliverables

### What is there now (measured 2026-10-26)

- Plan 0154 (merged 2026-10-26, building) routes every epeius runner to
  cihost. It opens an ssh forward to cihost's loopback ollama (D2 step 1),
  checks the digest (step 2), unloads with `keep_alive: 0` after the run
  (step 5), and takes one fleet-wide lock (D5).
- The owner, 2026-10-26: "gemma3:12b should be called from gpuhost (faster)."
- gpuhost (192.0.2.13, Ubuntu 24.04, RTX 5070 Ti, 16 GB VRAM) runs ollama
  0.33.1 on `0.0.0.0:11434`. Its `/api/tags` has `gemma3:12b` at digest
  `f4031aab637d`, the same digest as cihost's copy, which is the digest 0154
  pins for `local-gemma3-12b`. `/api/ps` shows gemma3:12b resident:
  `llama-server` holds 9.5 GB of 16 GB.
- gpuhost is also the fleet's training box. operator/trainrig trains there and
  uses `gemma3:12b` as its generation teacher. A training run evicts ollama
  first, because model and training together don't fit in 16 GB.
- opshost reaches gpuhost over ssh (`ssh gpuhost`, BatchMode), and
  `nvidia-smi --query-compute-apps=process_name,used_memory --format=csv,noheader`
  lists every process on the GPU.

**D1. A runner names its host.** Add a `host` field to epeius runners. It
names an entry in a small constant table in `bin/orchestrator`, `OLLAMA_HOSTS`:

- **`cihost`**: reached through 0154's ssh forward to `127.0.0.1:11434`, with
  unload after the run.
- **`gpuhost`**: reached through an ssh forward to gpuhost's `127.0.0.1:11434`.
  It uses the same forward code as cihost, with a different ssh host. It
  never unloads.

The default is `cihost`, so every runner 0154 added is unchanged. Set
`local-gemma3-12b`'s host to `gpuhost`. Its `model` and `digest` stay as
0154 pinned them, because the digest is the same on both hosts. The step-2
digest check runs against the runner's own host, so a moved model on gpuhost
refuses just as one on cihost does.

**D2. One lock per host.** 0154 D5's fleet-wide lock becomes one lock per
host, so a gpuhost run and a cihost run can proceed at once. Each lock keeps
0154's wait-then-`Stop` rule.

**D3. gpuhost never unloads.** Skip 0154 D2 step 5 when the host's entry says
so. On gpuhost, gemma3:12b is resident for other users. Unloading it after
every run would cost trainrig's teacher a cold reload, and would free VRAM
that nothing else on the box is waiting for.

**D4. Refuse while gpuhost trains.** Before spawning on gpuhost, the
orchestrator runs the `nvidia-smi` query above over ssh. If any process is on
the GPU other than ollama's (`llama-server` or `ollama` in its path), it
`Stop`s with "gpuhost's GPU is in use by `<process>`; not loading a model
beside a training run". An ssh or `nvidia-smi` failure is also a `Stop`. Not
being able to tell is never "probably free".

**D5. Tests and docs.**
- `tests/test_epeius_runners.py`:
  - every shipped epeius runner has a `host` in `OLLAMA_HOSTS`, and only
    `local-gemma3-12b` is on gpuhost;
  - the forward opens to the runner's host;
  - a gpuhost run skips the unload and a cihost run doesn't;
  - the two hosts' locks are independent;
  - a fake `nvidia-smi` listing a `python` process makes a gpuhost run
    `Stop` before any spawn;
  - a failing ssh also `Stop`s.
- `docs/epeius-runners.md` gets a table of runner, host and why.

## 3. Boundaries

- **Reach gpuhost through an ssh forward to its loopback, not its LAN port.**
  *Why it matters:* the run's path, its digest check and its box stay the
  same as cihost's. gpuhost's ollama is open on the LAN today, but a runner
  that depends on that breaks the day gpuhost is locked down, and 0154's
  forward code is already reviewed. epeius still sees only a loopback URL
  and holds nothing (ADR-0011 §3).
- **Never unload, pull or copy anything on gpuhost.** *Why it matters:*
  gpuhost's models belong to trainrig and the owner. The orchestrator is a
  guest there: it reads `/api/tags`, `/api/ps` and `nvidia-smi`, and runs
  generations.
- **Not being able to tell is a refusal (D4).** *Why it matters:* a model
  loaded beside a training run can OOM the training. That costs hours of
  owner time, against minutes for a refused dispatch.
- **Move only `local-gemma3-12b`.** *Why it matters:* the owner named one
  model. gpuhost's 16 GB doesn't fit most of cihost's runners, and moving
  others is a decision per model, with a measurement behind it.
- **Lease overlap, stated:** plans 0155, 0156 and 0157 also lease
  `bin/orchestrator`. The fleet runs overlapping leases one after another.
  This plan adds a field and a host table, and changes no existing
  runner's argv.

## 4. Definition of done

1. D5's tests and the existing suite pass.
2. **Prove the alarm.** Break each of these, watch its test fail, restore
   it, and record each failure in the PR body:
   - make a gpuhost run unload;
   - make D4 accept a `python` GPU process;
   - put `local-gemma3-12b` back on cihost.
3. One real `local-gemma3-12b` run against a scratch plan on a bakeoff repo.
   Record the time to first token on gpuhost next to the same run on cihost,
   so the "faster" claim is measured, not assumed. Do this only when
   `nvidia-smi` shows no training job.

## 5. Handoff

Tell the owner which runner moved, the measured speed difference, and that a
gemma3 dispatch during a trainrig training run now refuses instead of loading
beside it.

## 6. Resources

- Plan 0154 D2 (forward, digest check, unload) and D5 (lock); `bin/orchestrator`
  `run_implementer()`, `harness_argv()`.
- gpuhost: `ssh gpuhost`, ollama 0.33.1, RTX 5070 Ti 16 GB; operator/trainrig.
