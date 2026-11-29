---
id: 0058-every-unit-that-pages-records-it
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "bin/fleet-leak-watch", "bin/fleet-orphans", "bin/mopsus", "bin/fleet-pin-advance", "docs/operating.md", "tests/test_page_record.py", "plans/0058-every-unit-that-pages-records-it.md"]
depends_on: [0056-author-reviewer-merger-are-roles, 0057-the-verb-inventory-covers-fleet-orphans]
---

# Every unit that pages records it

## 1. Goal

After a burst of alerts, `pages.jsonl` says which unit sent each one — for every
unit that can page, not only the two that already write it.

## 2. Deliverables

**Measured 2026-09-13.** The owner received a burst of ntfy pages and asked which
unit sent them. `~/dev/.fleet/pages.jsonl` answered it — 18 pages from `mopsus`
at `00:49:38Z`, all `delivered: true` — but only because mopsus is one of the two
units that write it. The record already exists and is good: append-only under the
ledger tree, with a `delivered` flag and a `detail` for the failure reason.

The gap is coverage, and the code currently claims otherwise. `bin/mopsus` says:

> `notify()/record_page()` … reused rather than restated so every page this fleet
> sends — **the watcher's**, the orchestrator's, and mopsus's — lands in the one
> `pages.jsonl`

`bin/fleet-watch` contains **zero** references to `record_page` or `pages.jsonl`.
It has its own `notify()`, which POSTs and returns. So the watcher's pages — the
orphan sweep, broker-unreachable, token-helper failures, pin drift — land
nowhere, while a comment asserts they do.

- **`bin/fleet-watch`'s `notify()` records every page**, reusing
  `bin/orchestrator`'s `record_page` the way `bin/mopsus` already does (a module
  load, not a fourth copy). Record on delivery **and** on failure — the existing
  `delivered` flag already carries that distinction.
- **`bin/fleet-leak-watch`'s `_alert()` records too.**
- **`bin/fleet-orphans` records too** — it is installed with a live ntfy URL and
  has the same silent-on-success shape.
- **The inventory is by launchd label, not by program**, and it includes
  `fleet-pin-advance`. Measured: `bin/fleet-watch` runs under **two** labels —
  `org.eunomia.fleet-watch` (`--resident`) and `org.eunomia.fleet-pin-watch`
  (`--pins-only`) — and `fleet-pin-advance` is a third, separate binary that can
  also page. So a record saying `fleet-watch` cannot distinguish a dispatch page
  from a pin page, which is exactly the question the 2026-09-13 burst asked.
  Record the **label**, and do not take it from `XPC_SERVICE_NAME`: it is the
  only variable launchd sets, `fleet-watch`'s `_child_env` passes it to every
  orchestrator it spawns — so orchestrator rows would inherit
  `org.eunomia.fleet-watch` — and a hand run from Terminal reads `0`. Each entry
  point **declares its own identity** as a constant in its own file **and passes
  it to `notify()`**, which must therefore take it as a parameter: one `notify()`
  in `bin/fleet-watch` serves two labels from one file, and
  `bin/fleet-pin-advance:224` calls that same `watch.notify(...)` rather than
  having its own. A constant alone cannot disambiguate a function three callers
  share. No `launchd/` change is needed, and none is in this lane. The full
  pager inventory to cover, and no more: the two `fleet-watch` labels,
  `fleet-leak-watch`, `fleet-orphans`, `fleet-pin-advance`, and the two that
  already record (`orchestrator`, `mopsus`).
- **A failure records the exception CLASS NAME, never `str(e)`.** A schemeless
  `FLEET_NTFY_URL` raises `ValueError` whose message echoes the URL, and other
  transport errors can echo a host or a token-bearing query string into a durable
  file. The class name says what broke without carrying the thing that broke.
- **`bin/mopsus`'s comment is corrected** to describe what is true after this
  change rather than what was aspired to before it.
- **The recorded key must not be derived from a credential.** `_notify_once`'s
  marker key is fine. `fleet-leak-watch`'s finding id is **not**: it is
  `f"{rel}:{finding}:{h}"` with `h = sha256(matched).hexdigest()[:16]` — a
  truncated, **unsalted** hash of the matched secret. That belongs in leak-watch's
  own private state, where it lives; record the path, the shape name and the line
  instead, which is what its alert text already carries.
- **`docs/operating.md`'s alerting table is re-measured, not transcribed.** It
  still reads `fleet-leak-watch | present, blank — print-only` and the same for
  `fleet-pin-watch`, measured 2026-09-08. Both plists carried a real URL when this
  plan was written — but that document's own discipline is that its rows are
  measurements with a date, so **run the three-state check and record what it
  returns**, rather than copying this plan's claim into it. The table has four
  rows today and this plan names seven pagers — but only the five that are
  launchd units have a plist to check; `orchestrator` and `mopsus` are not
  scheduled units and have none, so they belong in the table with a dash rather
  than a measurement. Whatever the check returns is right; this bullet is only a
  prompt to run it.
- **`tests/test_page_record.py`** — §4's rows.

## 3. Boundaries

- **Record after the attempt, never before.** *Why:* `record_page`'s own
  docstring says the page has already been attempted by the time it is called,
  and `notify()`'s exception handler exists because a marker written before
  delivery once left a consumed one-shot with nothing sent. A record written on
  intent recreates that lie in the durable file.
- **`fleet-leak-watch` alone records no body.** `record_page` always writes one,
  and `orchestrator` and `mopsus` rely on that — the durable file's value is that
  a page's text survives. A blanket "no bodies" would contradict the writer this
  plan mandates reusing and leave `fleet-watch`'s ~15 sites with two readings. The
  narrow rule: **leak-watch passes a body built from path, shape name and line**,
  never its own alert prose and nothing credential-derived, because it is the one
  pager whose subject matter is secrets. *Why:* that unit pages *about* transcripts containing
  credentials, and its own rule is that the matched text never reaches the alert,
  the log, or the state. The durable ledger is the worst of the three to break it in.
- **Do not reimplement `record_page`. Load it, as mopsus does — but not at
  import time in `fleet-leak-watch`.** *Why:* the file is one format with one
  reader (lynceus), and a second writer with its own idea of the schema forks it
  silently. But the dependency already runs the other way — `bin/orchestrator` loads
  `fleet-leak-watch` for redaction (`orchestrator:152,186`) — so a top-level load
  back from the detector closes a cycle. Import it lazily inside the record call,
  or factor the writer out, and say in the handoff which was chosen.
- **A failed record must not fail the page.** *Why:* `record_page` already
  promises never to raise, for exactly this reason — logging must not take down
  the thing it logs.
- **Do not change when anything pages.** *Why:* that is 0059's question, and
  keeping them apart is what lets 0059's effect be measured against this file.

## 4. Definition of done

`python3 -m pytest tests/test_page_record.py` passes, and so does the suite.

| case | expected |
|---|---|
| a watcher page (orphan sweep) | one `pages.jsonl` row naming the unit |
| a delivery failure | a row with `delivered: false` and a `detail` |
| a blank `FLEET_NTFY_URL` | a row with `delivered: false`, detail "no channel configured", matching today's orchestrator rows |
| a leak-watch page | a row carrying path, shape and line — and **no** hash of the matched text |
| a fleet-orphans page | the row's unit reads `fleet-orphans` |
| a page from `fleet-watch --pins-only` | the row reads **`fleet-pin-watch`**, not `fleet-watch` |
| a page from `fleet-watch --resident` | the row reads `fleet-watch` |
| a `fleet-pin-advance` page | the row reads `fleet-pin-advance` |
| an orchestrator page | **unchanged** — already attributable by its existing `session` field; this plan does not touch `bin/orchestrator` |
| a mopsus page | **unchanged** — its title already names it |
| a failure | the row carries the exception **class name**, and no URL |
| `record_page` raising | the page still goes; nothing crashes |
| `bin/mopsus`'s comment | true as written |

## 5. Handoff

Record: which paging call sites were covered and which were left, since
`fleet-watch` has ~15 `_notify_once` sites plus bare `notify` calls; how each entry point
declares its identity, since the label is mandatory and `XPC_SERVICE_NAME` is
ruled out; and a day's
row count, because the 2026-09-13 burst is the sizing case.

## 6. Resources

- `bin/orchestrator` — `PAGES`, `pages_path()`, `record_page()` at ~:447-460, and
  why it is a flat file rather than `fleet.db`.
- `bin/mopsus` — the `_load` pattern for reusing it, and the comment to correct.
- `bin/fleet-watch` — `notify()` and `_notify_once()`; no `record_page` today.
- `bin/fleet-leak-watch` — `_alert()`, and the finding-id helper whose
  `sha256(matched)[:16]` must not be recorded.
- `docs/operating.md` — "Four findings worth stating plainly".
- `~/dev/.fleet/pages.jsonl` — 24 rows on 2026-09-14, 18 of them mopsus's burst.
