---
id: 0098-a-service-behind-main-pages
status: done
repo: operator/eunomia
zone: public
tier: 1
spec_impact: "none: a new read-only watcher and its config; no event types, no Principle change"
paths:
  - "bin/fleet-drift"
  - "config/deployed.conf"
  - "launchd/org.eunomia.fleet-drift.plist"
  - "tests/test_fleet_drift.py"
  - "docs/operating.md"
  - "plans/0098-a-service-behind-main-pages.md"
depends_on: []
---

# A deployed service that stays behind main pages

## 1. Goal

A service that reports whether it is running `main`'s code is polled. When it
has said "behind" for longer than its allowance, one page names it. Another
page follows if its answer stays unknown that long. When it catches up, the
page clears.

## 2. Deliverables

Measured 2026-09-28:

- **Minos's proxy ran code from 2026-09-10 for 18 days.** Plan 0004
  (advanced verbs, merged 2026-09-24) and every merge after it were not
  running on edgehost. The owner found out only because a button they expected
  was missing. The image was rebuilt by hand.
- **The service already said so.** pr-proxy's `/healthz` returns
  `running_sha`, `main_sha` and `up_to_date` (pr-proxy `app.py:1190`):
  - `running_sha` is `sha256(app.py)[:16]` of the running file;
  - `main_sha` is the same hash over the forge's `raw/app.py?ref=main`,
    cached 900 s;
  - `up_to_date` is omitted, not false, when the forge could not be reached.

  After the redeploy, `curl http://edgehost:8790/healthz` from opshost returns 200
  with `"up_to_date":true`, and no authentication.
- **Nothing reads it.** eunomia has no hit for `up_to_date` or `running_sha`.
  Pin-watch (`fleet-watch --pins-only`) checks pins, not services.
  `fleet-deploy` compares a pin with `origin/main` only for bindings in
  `config/environments.conf`, and only `dev:lynceus` is bound.
  `config/services.conf` lists supervised units (`edgehost:minos` included) with
  no health URL.
- **`bin/fleet-watch` is contended.** On `main`, plans 0075 and 0086 lease it,
  and the open plan PRs for 0094 and 0095 do too. A separate tool is the way to
  add this without queueing behind them.

**D1. `config/deployed.conf`.**
- One line per watched service: `<services.conf name> <healthz URL>
  [allow=<hours>]`. The name must be a `service:` name in
  `config/services.conf`, so the two cannot drift apart silently.
- `allow` defaults to 24.
- The first entry is `edgehost:minos http://edgehost:8790/healthz`.
- Malformed lines, unknown names and duplicates each refuse the whole file.

**D2. `bin/fleet-drift`.**
- For each entry, it fetches the URL with a 5 s timeout and classifies the
  answer:
  - **current:** `up_to_date` is `true`;
  - **behind:** `up_to_date` is `false`;
  - **unknown:** anything else, including the field missing, a non-200, a
    timeout or unparseable JSON.
- **A spell is one continuous run of non-current samples.** It starts at the
  first `behind` or `unknown` sample after a `current` one, and only a
  `current` sample ends it. Switching between `behind` and `unknown` inside a
  spell does not restart the clock. Otherwise a single transient `unknown` in
  the middle of a long `behind` would reset the allowance and suppress the
  page indefinitely.
- State per service goes to `lib.fleet_dir()/drift/<name>.json`:
  - `spell_since`, the first non-current sample of the spell (null when
    current);
  - the latest state, and its reason;
  - `paged`, whether this spell has been paged.
- **Pages** go through `bin/orchestrator`'s `notify()`/`record_page()`, as
  mopsus does:
  - one page per spell, when the spell has lasted longer than `allow`. Its
    wording follows the latest state:
    - `behind`: `drift: <name> behind main for <h>h (running <running_sha>,
      main <main_sha>)`;
    - `unknown`: `drift: <name> cannot tell for <h>h — <reason>`;
  - on the `current` sample that ends a paged spell, one page:
    `drift: <name> current again`. A spell that was never paged ends silently.
- **`<reason>` is a fixed vocabulary**, never the response body or `str(e)`:
  `field-missing`, `http-<status>`, `timeout`, `unreachable`, `bad-json`. A
  health endpoint's body is the service's text, and a page carries it to a
  phone. This is `fleet-orphans`'s rule.
- Every page records its unit in `pages.jsonl`:
  `record_page(..., extra={"unit": UNIT})` with `UNIT =
  "org.eunomia.fleet-drift"`, as `fleet-orphans` and `fleet-leak-watch` do
  (plan 0058).
- `--dry-run` prints each service's classification and changes nothing.
- It prints one summary line per run.

**D3. `launchd/org.eunomia.fleet-drift.plist`.**
- It runs the pinned `/Users/operator/.local/share/pins/eunomia/bin/fleet-drift`
  every 900 s. The path is absolute, as in every sibling plist: launchd does
  not expand `~`. Every shipped unit runs a pinned path, which
  `tests/test_launchd_units.py` checks by globbing `launchd/`, so the new
  plist is covered with no change to that test.
- `docs/operating.md` gains the unit, the config format, the three states, and
  the install step. Installing the unit on opshost is a host step after the
  merge, the same as for any new unit here.

## 3. Boundaries

- **Report only. Never deploy, restart or roll back.** *Why it matters:* the
  proxy is the inbox the owner merges from. A watcher that rebuilt it on a
  mismatch would take a production action on a hash comparison, and a
  redeploy has host steps (image build, env, quadlet) that this tool cannot
  see. The page is the action.
- **Unknown is not current.** *Why it matters:* pr-proxy omits `up_to_date`
  when it cannot reach the forge, and says why in its own runbook: unknown is
  not "behind" and is certainly not "current". Treating silence as healthy is
  how a status-only monitor goes green on a sign-in page. Unknown gets its own
  page after the same allowance.
- **Page once per spell, with a grace period.** *Why it matters:* a merge makes
  every watched service "behind" until someone redeploys, which is normal for
  hours. A page on every merge would be noise the owner learns to ignore. The
  18-day gap is what this plan exists to catch.
- **Read the service's own verdict; never compute one here.** *Why it matters:*
  what `running_sha` covers is the service's knowledge. For pr-proxy it is
  `app.py` only. A second computation here, from a guessed file set, would
  disagree with the service and page on the disagreement.
- **A service joins by config, not by code.** *Why it matters:* oracle, angelia
  and intakebot have no `up_to_date` today. Adding the field is each service's own
  PR. A service listed before it reports the field sits at `unknown` and pages
  "cannot tell", which is the honest answer.
- **Do not touch `bin/fleet-watch`.** *Why it matters:* four plans lease it,
  and this is a separate question from pins. A separate unit keeps the lease
  free and lets this ship now.

## 4. Definition of done

Against a local stub `/healthz` server:
- **Classification:** `{"up_to_date":true}` is `current` and
  `{"up_to_date":false}` is `behind`. `{"ok":true}`, a 500, a timeout and
  `not json` are all `unknown`, and each names its reason.
- **Grace:** with `allow=24`, `behind` for 23 h sends no page, and 25 h sends
  exactly one. Ten more runs send none. Returning to `current` sends one
  "current again" page. The clock is injected, never slept.
- **One spell across a flap:** `behind` for 20 h, then one `unknown` sample,
  then `behind` again sends its page at 24 h from the first `behind`, not
  from the flap. The page's wording follows the latest state.
- **Bounded reason:** a `/healthz` whose body is 10 kB of text, and a
  connection error with a long message, each page with a reason from the
  fixed vocabulary only.
- **Unit:** every page's `pages.jsonl` row carries
  `unit=org.eunomia.fleet-drift`.
- **No page for a spell that was never paged:** `behind` for 2 h and then
  `current` sends nothing.
- **Unknown:** `unknown` for 25 h sends one "cannot tell" page, naming the
  reason.
- **Config:**
  - a name missing from `config/services.conf` refuses the file;
  - a duplicate name refuses it;
  - `allow=abc` refuses it;
  - the shipped `config/deployed.conf` parses and names `edgehost:minos`.
- **`--dry-run`** sends no page and writes no state file.
- **The unit** runs the absolute pinned path, at `StartInterval` 900, and
  `tests/test_launchd_units.py` passes unchanged.
- `python3 -m pytest tests/` passes.

## 5. Handoff

- Record the first real page, or state that none has fired yet.
- `config/services.conf` records `edgehost:minos` as `domain=system`, but the unit
  runs under `systemctl --user` on edgehost. Name this for a fix in whichever plan
  next touches `services.conf`.
- List which other services would need an `up_to_date` field to join.

## 6. Resources

- pr-proxy `app.py`: `/healthz` `:1190`, `running_sha` `:1147`, `main_sha`
  `:1166`, and `runbooks/README.md`'s "Server → edgehost" section.
- `config/services.conf`, `config/environments.conf`, and `bin/fleet-deploy`
  (the pin comparison for bound environments).
- mopsus's use of `orch.notify()`/`record_page()` (`bin/mopsus` ~line 92).
- `tests/test_launchd_units.py`, the pinned-path rule (it globs `launchd/`).
- `bin/fleet-orphans`, whose page-reason vocabulary D2's reasons follow, and
  plan 0058's `unit` field in `pages.jsonl`.
