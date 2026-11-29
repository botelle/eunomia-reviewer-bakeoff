---
id: 0095-a-broken-review-path-holds-the-fleet
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "SPEC Principle 4 gains a fourth exception (ADR-0018) in a separate docs pull request (ADR-0014 §3), not here; one gate scope family, review-path:<repo>, joins plan 0094's quota_gate, with closed_by gaining `probe`; no new event types (0094's quota-closed/quota-opened and 0090's review-requeued carry it)"
paths:
  - "bin/fleet-quota"
  - "bin/fleet-watch"
  - "bin/mopsus"
  - "docs/quota-gate.md"
  - "docs/mopsus.md"
  - "docs/declared-behaviour.md"
  - "tests/test_review_path_gate.py"
  - "plans/0095-a-broken-review-path-holds-the-fleet.md"
depends_on:
  - "0094-a-usage-limit-holds-the-fleet"
  - "path:docs/adr/0018-a-review-the-review-path-could-not-run-may-be-resumed.md"
---

# A review path that cannot run holds the fleet, and the reviews it stopped resume

*(Restored 2026-09-29 by the owner. eunomia#701 had rescoped this plan to
detection only, but the full plan had already been built as eunomia#693,
against plan 0094's real gate. The owner chose to review #693, so this is again
the plan #689 merged, and #693 is reviewed against it.)*

*(Amended 2026-09-29, before dispatch, after review 3787 on eunomia#639:
- D3 and D4 now use ADR-0018 §3's recorded head;
- D1 fixes the argv template syntax, the evidence form, the owner override
  and `check`'s scope;
- D2 covers `--dry-run`;
- D5 drops `SPEC.md` and `docs/plan-dispatch.md`, which go to their own `docs`
  pull request under ADR-0014 §3;
- `docs/declared-behaviour.md` joins the lease.)*

## 1. Goal

Before `fleet-watch` spawns anything into a repo, it runs the review
dispatcher's pinned prerequisites the way the dispatcher runs them. If they
fail, dispatch into that repo holds and one page names the failing call. Once
they pass again, each plan that died at review in the meantime resumes its
review under ADR-0018, with no human `respawn`.

## 2. Deliverables

Measured on opshost, 2026-09-28 and 2026-09-29:

- **Every review on the fleet failed for about 70 minutes.** Three plans died
  at round 1 after finishing their implementations: lynceus 0024 (#95),
  eunomia 0083 (#635) and eunomia 0093 (#636). The reason was
  `round 1: review dispatch failed: PermissionError: [Errno 13] Permission
  denied: '…/pins/eunomia/bin/fleet-config'`. With the bit restored, the same
  call failed on `no such table: repo_setting`. Fixed by eunomia#637,
  talos#114 and talos#116, with plan 0096 for the schema.
- **mopsus could not see the failure class.** None of the three has a
  `review_attempt` row, because talos resolves the review bar in `main()`
  before recording anything. mopsus left them `unclassified`, and the owner
  posted `respawn` on each PR.
- **The dispatcher's pinned calls are now a published contract.** talos's
  `contracts/eunomia-calls.json` (talos plan 0016, v1) lists each call
  `dispatch-review.py` makes into the eunomia pin, with its `program`, `argv`
  template, `positions` and named `accept` rule. The deployed talos checkout on
  opshost, `~/agent`, carries it.
- **ADR-0018** permits mopsus to resume such a review, on this plan's probe,
  sharing ADR-0016's one-at-a-time slot and `review_retry_limit` counter.
- **Plan 0094's gate** (`bin/fleet-quota`, `quota_gate`), as merged:
  - `closed_by` is `meter` or `stop`;
  - "one stop closes once" dedupes on `evidence`;
  - it pages only `session`/`weekly` transitions, one page per transition;
  - mopsus probes every closed gate through `--probe-limit`.

  A `review-path` scope needs each of these adjusted (D1, D2, D4).

**D1. `fleet-quota probe-review-path <repo>`, and a `review-path:<repo>` scope.**
- **The calls.** The probe reads the calls from `~/agent/contracts/eunomia-calls.json`,
  the deployed dispatcher's own contract, never from a list here. It runs each
  entry, for each of its `positions`, against the pins under
  `~/.local/share/pins/eunomia/bin/`, as `subprocess.run([<pinned path>,
  …])`, and applies the entry's named rule.
- **Rendering `argv`.** Each `argv` element is a string. The probe replaces
  every occurrence of `{repo}` with the repo, and of `{position}` with the
  position, by plain string substitution, the way talos's
  `tests/test_eunomia_contract.py` reads the template. It fails to render, and
  exits 1, when:
  - an element still contains a `{` or `}` after substitution;
  - an entry has `positions` but no `{position}` in its `argv`;
  - an entry has a `{position}` but no `positions`.

  A template the probe cannot render is a probe defect, never evidence the
  review path is broken, so it must never close a gate. The two rules:
  - `json-list-first-ordinal-1`: exit 0, stdout a non-empty JSON list, and
    `[0]["ordinal"] == 1`;
  - `json-object-value-in`: exit 0, stdout a JSON object, and `value` in the
    entry's `values`.
- **Exit codes:**
  - **0** when every call passes.
  - **75** when any call fails, including when a pinned program or the pin
    directory is missing, because talos would fail the same way. It prints one
    line to stdout: the repo, the entry `id`, and the exception class or exit
    code, plus the first 200 characters of stderr. That line goes to the page
    and the log. It is never written to the gate.
  - **1** when the probe itself cannot judge: the contract file is missing or
    unparseable, `v` is not 1, a rule is unknown, or an `argv` fails to render.
    It prints the reason.
- **Writing the gate:**
  - **75** closes `review-path:<repo>` `by probe`. The gate's `evidence` is
    always the structured `probe:<UTC timestamp>:<entry id>`, never the printed
    line. It is unique per run, so "one stop closes once" cannot stop a repeat
    of the same fault from re-closing the gate after an open.
  - **0** opens it `by probe`.
  - **1** changes nothing. Neither "broken" nor "fine" was shown.
- **Writer changes this needs in `bin/fleet-quota`:**
  - `closed_by` gains `probe`.
  - A `review-path:*` scope accepts `open --by probe` only from this
    subcommand.
  - **The owner's override holds.**
    `fleet-quota open review-path:<repo> --by owner [--for <hours>]` (default
    24, bounded 1–168) opens the gate. For that long, a probe that exits 75
    still prints and pages, but does not close it. Without this, the next
    cycle's probe would re-close an override within minutes.
  - **`check` without `--scope` ignores `review-path:*`.** A one-off script
    must not stop fleet-wide because one repo's review path is broken.
    `check --scope review-path:<repo>` reports that scope.

**D2. `fleet-watch` probes before it spawns into a repo.**
- In `cycle()`, before the primary scan or `orphan_sweep` spawns into a repo,
  D1 runs for that repo. A repo whose `review-path:<repo>` gate is closed gets
  no spawn this cycle, from either path.
- Every closed `review-path:*` scope is re-probed once per cycle, so each has
  an opener. A repo with nothing to spawn and an open gate is not probed.
- **Pages: one per cycle, not per scope, and not through 0094's page.** 0094
  pages only `session`/`weekly` transitions, and would page one per
  transition. For `review-path:*`, `cycle()` collects the scopes this cycle's
  probes closed or opened, then sends at most two pages through `notify()`,
  and `record_page()` with `extra={"unit": LABEL_WATCH}`:
  - `review path broken: <repo>, … — <first line>`;
  - `review path restored: <repo>, …`.
- A probe that exits 1 sends one page per spell,
  `review-path probe cannot judge: <reason>`, and holds nothing.
- The summary line names each held repo.
- **Under `fleet-watch --dry-run`**, the probe runs with `--dry-run`: it reports
  the result, writes no gate row and sends no page. A dry-run cycle mutates
  nothing, as it does today.

**D3. mopsus classifies a review-path stop on the probe's evidence.**
- A failure whose reason matches `_ROUND_REVIEW_FAILED_RE`, and that 0090's
  `review-quota` reclass has not claimed, gets D1's probe run for its repo.
- **A plan that also has a `quota` `review_attempt` row** at the same PR is
  ADR-0016's (ADR-0018 §1). It is never claimed here. While its repo's
  `review-path` gate is closed, ADR-0016's retry of it also waits for that gate
  to open.
- **Exit 75:** the row is classed `review-path`. mopsus reads the marked PR's
  head from the forge and records the held entry in `state["leases"]` as
  `{"held": "review-path:<repo>", "lease": <id>, "head": <sha>}`. The head
  qualifies only if its commit's committer date is no later than the failure
  (ADR-0018 §3). Otherwise the entry is an ordinary paged entry, with the
  reason `head moved before classification`.
  - The gate write is D1's own. mopsus does not write a second `close`, so the
    gate's evidence is always D1's structured string.
  - The row is escalated once, with a `held:` line on the brief.
- **Exit 0 or 1:** the row stays exactly as today.

**D4. A held review-path row resumes under ADR-0018.**
- **0094's probe loop skips `review-path:*`.** Its `--probe-limit` probe answers
  whether a model responds. That is not evidence the review path works, and
  ADR-0018 §2 makes D1 the only opener.
- On the first sweep that finds the row's gate open, mopsus resumes it exactly
  as ADR-0016 §6–§7 do for a quota stop. In order:
  1. it checks the PR is open, that its head still equals the held entry's
     recorded `head` (ADR-0018 §3, ADR-0016 §2), and that the dispatch lease
     is orphaned;
  2. it checks ADR-0016 §4's single slot is free;
  3. it checks `review_retry_limit` is not reached for the repo, PR and head;
  4. it emits `review-requeued`;
  5. it writes the resume request.

  `fleet-watch` consumes the request with `resume=True`.
- If any check fails, the entry becomes an ordinary paged entry, with the reason
  on the brief. At the limit, mopsus escalates as ADR-0012 §2 does.
- The `held` entry becomes `{"resumed": true}`.

**D5. Docs this change owns.** `SPEC.md` Principle 4 and `docs/plan-dispatch.md`
are **not** edited here. They are the `docs` link of this chain (ADR-0014 §3),
in their own pull request.
- `docs/declared-behaviour.md` declares `fleet-quota probe-review-path`, its
  exit codes, `open --for`, and `check`'s scope rule, beside 0094's
  `fleet-quota` entries.
- `docs/quota-gate.md` gains the `review-path:<repo>` scope, D1's exit codes,
  the `probe` value, and 0094's probe loop skipping these scopes.
- `docs/mopsus.md` gains D3 and D4.

## 3. Boundaries

- **Run the pinned file as a program, never import it and never run it through
  `python3 <file>`.** *Why it matters:* importing by path is how every eunomia
  caller loads `fleet-config`, which is exactly why a missing exec bit was
  invisible for weeks. A probe that imports passes on the fault it exists to
  catch.
- **Read the calls from the deployed talos's contract; never restate them.**
  *Why it matters:* the contract is the dispatcher's own statement of what it
  runs, and talos's CI keeps it true. A copy here would drift from it: the
  cross-repo gap this whole family of plans exists to close.
- **Probe the pin, never `~/dev/eunomia` or `BIN`'s own checkout.** *Why it
  matters:* talos runs the pin. A probe of any other copy answers a question
  nobody asked.
- **Never fix the host.** No `chmod`, no schema creation, no pin edit, no
  setting. *Why it matters:* ADR-0018 forbids it, and the probe has no
  authority over a pin. A hand `chmod` on 2026-09-28 left the pin dirty, which
  blocked `fleet-pin-advance` until someone undid it. Page. The fix is a
  reviewed merge.
- **Never loosen a refusal to make the probe pass.** *Why it matters:* talos's
  FATALs and plan 0085's strict read are correct. This plan makes them visible
  and recoverable, not softer.
- **Only D1 opens a `review-path` gate, apart from the owner's override, and the
  failure text alone never classifies a row.** *Why it matters:* ADR-0018 §§1–2.
  A `review dispatch failed:` row whose probe passes may have failed for a
  reason in the PR itself, and resuming it would spend a review on the same
  wall.
- **Exit 1 holds nothing and opens nothing.** *Why it matters:* a missing
  contract file says the probe cannot judge, not that reviews are broken.
  Holding the fleet on it would turn a probe defect into an outage. Opening a
  gate on it would treat "could not tell" as "fine".
- **Resume through ADR-0016's machinery, never a fresh dispatch, and never post
  `respawn`.** *Why it matters:* the implementation is pushed and its PR is
  open. A fresh dispatch rebuilds pushed work (ADR-0012 §1). `respawn` is the
  owner's trigger, bound to `FLEET_OPERATOR_UID`.
- **Per-repo scopes, and a per-repo hold.** *Why it matters:* one repo's bad
  stored setting should not stop the fleet. A broken pin closes every repo's
  scope and holds everything anyway.
- **Do not edit talos, `bin/fleet-config` or `bin/fleet-models`.** *Why it
  matters:* the contract's other half lives in `operator/talos`. If the probe
  finds it wrong, that is a talos PR.

## 4. Definition of done

- **The discriminating case.** A pinned `fleet-config` with valid content at mode
  `0644` makes the probe exit 75, naming the entry and `PermissionError`. At
  `0755` it exits 0. A test that imported the file would pass both, so the test
  must exercise the exec.
- **The second fault.** A `fleet.db` with no `repo_setting` table exits 75,
  naming `fleet-config-review-bar`. After `fleet-db-migrate` it exits 0.
- **The contract drives it.**
  - A contract with a third entry makes the probe run it.
  - A contract with an unknown rule, `v: 2`, or no file exits 1, and the gate
    is unchanged.
  - A missing pin directory exits 75.
- **Re-closing.** Close, open, then the same fault again closes the gate a second
  time, with a distinct `evidence`.
- **0094's probe does not open it.** With `review-path:operator/x` closed and a
  `--probe-limit` stub that exits 0, mopsus's gate probe leaves it closed. D1
  exiting 0 opens it.
- **A holding cycle:**
  - with `review-path:operator/x` closed, `cycle()` spawns nothing into
    `operator/x`, from the scan or the sweep, and still spawns into an open
    `operator/y`;
  - the summary line names `operator/x`.
- **Pages:**
  - a cycle whose probes close three repos sends exactly one "broken" page,
    naming all three, and the next failing cycle sends none;
  - a cycle that opens all three sends one "restored" page;
  - every page's `pages.jsonl` row carries its unit;
  - no `session`/`weekly` page fires for a `review-path` transition.
- **mopsus:**
  - the 2026-09-28 reason, with the probe exiting 75, is classed
    `review-path`, held, escalated once, and re-read on later sweeps;
  - the same reason with the probe exiting 0 stays `unclassified`;
  - a row claimed by `review-quota` is never probed.
- **Resume:**
  - after the gate opens, a held row with an open PR at the same head and an
    orphaned lease gets `review-requeued` **before** exactly one resume
    request, and `orphan_sweep` consumes it with `resume=True`;
  - a moved head, a closed PR, a taken slot, or `review_retry_limit` reached
    each give no resume and a page;
  - a resume counts on the same counter a quota retry of that PR and head
    uses.
- **Rendering:** `{repo}` and `{position}` render. An element still holding
  `{`/`}`, `positions` without `{position}`, or `{position}` without
  `positions` each exit 1, and the gate is unchanged.
- **Evidence:** the gate row's `evidence` matches
  `^probe:\d{4}-\d\d-\d\dT[^:]+:[a-z0-9-]+$` and never contains stderr.
- **Override:** `open review-path:operator/x --by owner --for 2` holds the gate
  open against three failing probes in two hours. It pages each spell, and
  closes again on the first failing probe after the window.
- **`check`:** with only `review-path:operator/x` closed, `fleet-quota check`
  exits 0, and `check --scope review-path:operator/x` exits 75.
- **Dry run:** a `fleet-watch --dry-run` cycle with a failing probe writes no
  `quota_gate` row and sends no page.
- **Head baseline:**
  - a held entry records the PR head;
  - a head whose committer date is after the failure is not held, and pages
    `head moved before classification`;
  - a head that moves after classification gives no resume.
- **Both records:** a plan with a `quota` row at the same PR is not classed
  `review-path`, and its ADR-0016 retry waits while the repo's gate is closed.
- `test_event_type_sync.py` and `test_declared_behaviour.py` pass.
- `python3 -m pytest tests/` passes.

## 5. Handoff

- Record the first real hold: which repos, which entry failed, how long the
  gate was closed, and how many plans resumed without a comment. Against it,
  record 2026-09-28: three finished implementations dead at review for about
  70 minutes, and three hand-posted `respawn` comments.
- Name any pinned eunomia program talos runs that is missing from its
  contract. The probe inherits the contract's completeness, so that gap is
  talos's to fix.

## 6. Resources

- ADR-0018 (this plan's authority), ADR-0016 §§2, 4, 6, 7, and ADR-0012 §2.
- talos `contracts/eunomia-calls.json` (v1) and talos plan 0016;
  `~/agent/contracts/eunomia-calls.json` on opshost.
- `bin/fleet-quota`, plan 0094: the `quota_gate` columns, "one stop closes
  once", the transition pages, and the probe loop D4 changes.
- `bin/mopsus`: `_ROUND_REVIEW_FAILED_RE` and `_apply_review_quota_reclass`,
  the held-entry shape from 0094 D5, and the resume request from plan 0090 D4.
- `bin/fleet-watch`: `cycle()`, and `orphan_sweep()`'s `resume_request` path.
- eunomia#637, talos#114, talos#116, and plans 0085, 0090, 0091, 0094 and 0096.
- The `docs` link, which is not in this lease: `SPEC.md` Principle 4 and its
  Revisions entry, and `docs/plan-dispatch.md` §"Leases, death, and respawn".
