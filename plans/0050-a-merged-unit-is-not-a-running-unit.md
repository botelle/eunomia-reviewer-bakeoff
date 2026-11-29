---
id: 0050-a-merged-unit-is-not-a-running-unit
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-svc"
  - "bin/mopsus"
  - "docs/unit-audit.md"
  - "docs/service-lease.md"
  - "docs/mopsus.md"
  - "tests/test_mopsus.py"
  - "tests/test_unit_audit.py"
  - "plans/0050-a-merged-unit-is-not-a-running-unit.md"
depends_on: []
---

# Three registries of what runs, reconciled by something other than a person

## 1. Goal

`fleet-svc audit` reports, per host, every place a supervised unit is declared
and every place it actually is — so a unit that was merged and never deployed is
a line of output instead of a discovery weeks later.

## 2. Deliverables

### Three registries, and nothing compares them

Measured on opshost, 2026-09-14:

| registry | holds | mopsus |
|---|---|---|
| the repo's `launchd/` | 8 eunomia units | **present** |
| `config/services.conf` | 10 enrolled services | **absent** |
| `~/Library/LaunchAgents` + `launchctl` | what is loaded | **absent** |

**`bin/mopsus` was merged, reviewed and built on 2026-09-13 and had never run.**
No plist, never loaded, no log. `bin/fleet-orphans` — plan 0020, `done` — was in
the same state. Both were installed by hand on 2026-09-14, and each view of the
fleet looked correct on its own: the repo shipped the unit, `fleet-svc status`
listed the services it knew about, and `launchctl` listed what was loaded.

Two more things the same look found:

- **Two installed plists fail a strict parser** — `org.eunomia.fleet-broker-tunnel`
  and `org.eunomia.lynceus` raise `ExpatError` on a `--` inside an XML comment.
  `plutil` accepts it and launchd's parser is lenient enough to run them; any
  strict consumer is not. **Neither is a defect in this repository today**:
  broker-tunnel's shipped plist was fixed in `c851b26` and only the *installed*
  copy still carries the pre-fix comment, which makes it the same class as the
  pin-watch case below rather than a second finding.
- **`org.eunomia.fleet-pin-watch` was installed, loaded, and stale** — running a
  plist the repository had already fixed. Present and wrong is not a state any
  existing view reports.

**D1 — `fleet-svc audit`**, report-only. Per unit: shipped / enrolled /
installed / loaded, and whether the installed file **matches** the shipped one.

*"Matches" is a parsed comparison, and what it ignores is **derived from the
shipped plist, never enumerated**.* Byte inequality is the wrong rule: on opshost
today **7 of 8 correctly installed units differ byte-for-byte**, and none is
misconfigured — a shipped plist marks a value the installer must supply by
shipping it **empty**, and the install rewrites the file and strips the comment.

**An enumerated exclusion list has now been wrong twice.** The first revision
excluded nothing. The second named `FLEET_NTFY_URL`, the angelia group, `PATH`,
`FLEET_SPAWN` and `FLEET_GIT_SSH_BASE` — and still missed `FLEET_WATCH_REPOS`,
`FLEET_OPERATOR_UID` and `FLEET_IMPLEMENTER_UIDS`, which `fleet-watch` also ships
empty. A hand-kept list is wrong again the next time a unit gains a placeholder,
and silently.

So each key is classified by **what the shipped copy says**:

| shipped | installed | verdict |
|---|---|---|
| **empty string** | non-empty | `install-filled` — **information** |
| empty string | empty / absent | `unfilled` — **information** |
| non-empty | differs | **drifted** |
| present | **absent** | **drifted** — the install lost a key |
| absent | present | `install-added` — **information** (`PATH`, `FLEET_SPAWN`) |

Everything outside `EnvironmentVariables` — `ProgramArguments`,
`WorkingDirectory`, `StartInterval`, `StartCalendarInterval`, `KeepAlive`,
`ThrottleInterval` — is compared directly, and **any difference there is drift**.
That is where a real misinstall shows.

*Not every shipped plist has the dict at all:* `fleet-broker-tunnel` and
`fleet-collect` carry no `EnvironmentVariables`, so an absent dict compares as an
empty one rather than as a difference.

**D1b — scope, and what makes the audit exit non-zero.** `launchctl` on opshost
carries labels this plan has no business judging: `org.eunomia.fleet-orch.<lease>`
(fleet-watch's per-dispatch jobs, whose plists live under
`~/Library/Application Support/eunomia/jobs`, and which come and go with a
dispatch), plus `org.eunomia.lynceus` and `org.eunomia.usagebar-mirror`, which
eunomia does not ship. `config/services.conf` also carries four rows for other
hosts.

| row | reported | non-zero |
|---|---|---|
| shipped, not installed **or** not loaded | yes | **yes** |
| installed, drifted by D1's rule | yes | **yes** |
| any **in-scope** plist failing the strict parse | yes | **yes** |
| enrolled for **this host**, label not installed | yes | **yes** |
| loaded `org.eunomia.*` that eunomia does not ship | yes | no — **including its parse failures**: scope is decided before condition, so an unshipped label can never make the audit non-zero |
| `fleet-orch.<lease>` jobs | **not at all** | no |
| `services.conf` rows for other hosts | yes, as "not audited here" | no |

*Without this, the audit is red whenever a dispatch is running and permanently
red on lynceus — and a red that is always red is a green.*

**D1c — "loaded" means `launchctl print gui/$UID/<label>`, and the report says
which domain it asked.** A plain `launchctl list` run over ssh lands in the
background domain and reports **every** user agent unloaded — which would make
the whole report a false alarm, delivered daily.

**D1d — the report prints key NAMES and states, never values.**
`FLEET_NTFY_URL` is a capability URL: anyone holding it can page the operator's
phone. A drift or information line echoing it puts it in a transcript, a log and
a scheduled unit's stdout — `fleet-secret`'s rule, arriving through a tool whose
job is to describe configuration.

**D2 — the alert-path column, in three states.** `SET`, `EMPTY` and **`ABSENT`**
are different answers, for `FLEET_NTFY_URL` and for the angelia group. Today:
ntfy `SET` on five units, `EMPTY` on one, `ABSENT` on two; angelia `SET` on
**one**, and that one was wired by hand.

*The three-state distinction is the deliverable, not a detail.* The audit loop in
the `fleet-push` skill originally printed `EMPTY` for both a blank value and a
missing key, because `PlistBuddy` fails on a missing key and its stderr was
discarded — so two units with no alert path at all rendered exactly like units
that had one and had not filled it in.

**D3 — validate with a strict parser, never `plutil`.** `plistlib.load`, on both
the installed file and the shipped one.

**D4 — "shipped but not enrolled" is reported as INFORMATION, not as a fault,
and this plan enrols nothing.** An earlier revision added `mopsus` and
`fleet-orphans` to `config/services.conf`. That was wrong on the file's own
stated criterion, which its header gives as *"each one, stuck, stops the dispatch
flow in a way the operator cannot see"* — neither of them does. Enrolling them
would have made that sentence false and quietly redefined the file from **the
lease-protected set** into **a registry of everything on opshost**, which is the
audit's job and not that file's. The report quotes the criterion beside the
column so a reader deciding about the next unit sees the bar rather than the
precedent.

**D5 — mopsus does not page a backlog.** Its first run on 2026-09-14 sent **18
pages in one burst** — every failed dispatch in `fleet.db` since the fleet
started, because the idempotence key plan 0046 §3 required works forward and
there was nothing to mark where "now" began.

**The trigger is the state file being absent, not a row count.** A threshold
would collapse two genuine failures landing in one cycle into a single page, and
plan 0046 D3 requires a page to carry a handle — so a summary must be the
first-run case only, and never the everyday one.

**D5b — `mopsus list`.** The summary page names a count, and the handles it
recorded have to be reachable by something other than reading
`mopsus.state.json`. `bin/mopsus` has two entry points today, the sweep and
`mopsus <handle>`; a third that lists them is what makes D5 honest rather than a
page that says "18 things happened somewhere".

*The state file records only a handle per lease*, so `list` reads each handle's
**brief** — the briefs already carry repo, plan id and reason on their first
lines, and they are the artifact `mopsus <handle>` opens. Deriving the listing
from the same file the handle resolves to is what stops the two disagreeing.

**D6 — `docs/unit-audit.md`** and **D7 — `tests/test_unit_audit.py`**.

## 3. Boundaries

**The audit reports and never installs, loads, repairs or enrols.** *Why it
matters:* this is `fleet-orphans`' discipline and `mopsus`'s, and the reason is
concrete rather than stylistic — an audit that installed what was missing would
"fix" a unit an operator had deliberately booted out, at 07:00, with no one
watching. The fleet has exactly one tool that acts unattended and it is the
dispatcher.

**Never validate a plist with `plutil` alone.** *Why it matters:* `plutil` and
launchd both accept the malformed comment that `plistlib` rejects, so a check
that agrees with launchd reports zero problems on the two files that are broken
today. The check must be stricter than the consumer, or it is measuring the
consumer.

**Treat the three registries as three facts. Never infer one from another.**
*Why it matters:* every single view was correct while mopsus was undeployed. The
defect is only visible as a disagreement, so a tool that derives "installed" from
"shipped", or "running" from "enrolled", cannot see the class of problem it
exists to find.

**Compare file contents, not presence.** *Why it matters:* `fleet-pin-watch` was
installed, loaded, running, and executing a plist the repository had already
corrected. Presence checks report that as healthy.

**`install-added` is a blind spot, and the report must say so.** *Why it
matters:* a key present only in the installed copy is information, never drift —
which is right for `PATH`, `FLEET_SPAWN` and `FLEET_GIT_SSH_BASE`, and means a
key added by a mistake or by a session poking at a plist reads exactly the same.
The audit cannot tell them apart and must not imply it can. Name the limit in
`docs/unit-audit.md` and label the column `install-added (not verified)`, because
a reader who believes drift is total will stop looking.

**A clean drift column does not mean a configured unit.** *Why it matters:*
`fleet-pin-advance` ships `FLEET_NTFY_URL` empty and it is **still empty** — the
reason it cannot page. The rule classes that `unfilled`, which is information,
not drift. It is caught by D2's alert-path column instead, and the split is
deliberate: drift asks "is this the file we shipped", D2 asks "is this unit able
to do its job". Neither answers the other, and the report must present them as
two questions rather than one verdict.

**Never write `config/services.conf`, and do not enrol anything here.** *Why it
matters:* that file's header says enrolment is a reviewed pull request and never
an environment value, because the incident it closes differed by environment —
and it states a criterion, *"each one, stuck, stops the dispatch flow in a way
the operator cannot see"*, which is a narrower set than "everything eunomia
ships". An audit that enrols what it finds would erase the distinction between
the lease-protected set and the inventory, leaving the file's own header false.
The audit reports the gap and names the bar; a person decides.

**`audit` takes no lease.** *Why it matters:* `fleet-svc`'s lease gate exists for
verbs that change a supervised process. Requiring one to read would make the
audit refuse on exactly the unit holding a lease on itself, which is
`fleet-watch` — the most important row in the report.

**Do not extend this to remote hosts in this plan.** *Why it matters:* edgehost and
cihost need ssh and a second supervisor's vocabulary, and an audit that is
sometimes wrong about a host it cannot reach is worse than one that says it only
knows opshost.

## 4. Definition of done

- `fleet-svc audit` on opshost lists every unit in the repo's `launchd/`, every row
  of `config/services.conf`, and every loaded `org.eunomia.*` label, with the
  four booleans per unit.
- Against a fixture reproducing 2026-09-13 — unit shipped, not enrolled, not
  installed — the audit reports it, and **exits non-zero**.
- It reports the two `ExpatError` plists. Asserted on a fixture carrying `--`
  inside a comment, **and** shown to pass `plutil -lint`, so the test proves the
  strict parser is doing work.
- `ABSENT`, `EMPTY` and `SET` are three distinct outputs for a missing key, a
  blank value and a value — asserted against three hand-built plists, the case
  the `fleet-push` loop got wrong.
- **The drift rule is proved by its classes, not against a list.** A key shipped
  **empty** and installed non-empty is `install-filled`, never drift — asserted
  with a key name the test **invents**, so passing cannot depend on knowing
  today's placeholders. A key shipped non-empty and installed different is
  drift; a key in shipped and absent from installed is drift; a difference in
  `ProgramArguments` is drift.
- A shipped plist with **no `EnvironmentVariables` dict** compares clean against
  an installed copy carrying an empty one.
- Run live on opshost the drift column names **at most one** unit, and in
  particular **`fleet-watch` — which ships six empty placeholders — is not
  drifted**.
- **No line of output contains a `FLEET_NTFY_URL` or angelia value**, asserted
  by scanning the whole report for the configured strings.
- An unshipped label whose plist fails to parse is reported and **does not
  change the exit status**, asserted against a `org.eunomia.lynceus`-shaped
  fixture.
- A dispatch in flight does not change the exit status: `fleet-orch.<lease>`
  labels are absent from the report entirely, asserted against a fixture
  carrying two of them.
- `mopsus` with **no state file** and a database of failures sends **one** page
  naming the count, writes every brief, and on the next run sends none —
  asserted by page count, not by reading the log. With a state file present, two
  new failures in one sweep send **two** pages, each carrying its handle.
- `mopsus list` prints every recorded handle with the repo and plan id **read
  from that handle's brief**, and a handle whose brief is missing is listed as
  such rather than skipped. D5's new page-count assertions go in
  `tests/test_mopsus.py` beside the existing sweep tests, which pass unchanged.
- `config/services.conf` is **unchanged by this plan**, and `mopsus` and
  `fleet-orphans` appear in the report as shipped-and-installed but not
  enrolled, with the file's own criterion quoted beside the column.
- `docs/service-lease.md` no longer says every verb but `status` needs a lease,
  and `docs/mopsus.md` describes the first-run behaviour.
- `python3 -m pytest tests/test_unit_audit.py tests/test_mopsus.py -q` passes.

## 5. Handoff

Record what the first audit found that this plan did not predict. It was written
from one host on one evening, and the failure it describes — a merged unit nobody
deployed — is by nature the kind nobody was looking for.

Record whether `audit` belonged in `fleet-svc` or wanted its own binary. It is
here because `fleet-svc` already reads `services.conf` and speaks to launchd; if
the host-reach work in §3's last boundary lands, that judgement is worth
revisiting rather than inheriting.

## 6. Resources

- `bin/fleet-svc` and `config/services.conf` — two of the three registries
- `bin/fleet-orphans` — the surface-once-never-act discipline D1 copies
- `plans/0046-mopsus-escalates-with-a-handle.md` §3 — the idempotence rule D5
  completes, and the "48 rows a day" lesson it cites
- the `fleet-push` and `run-a-service` skills — the three-state audit loop and
  the bootout race
- `docs/plans-need-parsing/0030-activation.md` — the shelved plan whose live half
  this replaces; its plist claim is already stale, which is why it is a rewrite
