---
id: 0059-a-self-healing-condition-does-not-page
status: done
repo: operator/eunomia
zone: public
tier: 2
paths: ["bin/fleet-watch", "launchd/org.eunomia.fleet-pin-watch.plist", "bin/fleet-pin-advance", "bin/fleetlib.py", "tests/test_fleet_watch.py", "tests/test_pin_paging.py", "plans/0059-a-self-healing-condition-does-not-page.md"]
depends_on: [0056-author-reviewer-merger-are-roles, path:tests/test_page_record.py]
---

# A self-healing condition does not page

## 1. Goal

A pin that is stale only because a merge just landed, and that
`fleet-pin-advance` will re-point unaided, does not wake anyone. A pin that is
stale because advancing is broken still does.

## 2. Deliverables

**This is prospective, not a post-mortem, and the distinction is load-bearing.**
`org.eunomia.fleet-pin-watch.plist` gained a live `FLEET_NTFY_URL` on
2026-09-13 at 20:50. Before that it was blank, and `notify()` prints a plain
`NOTIFY` line only when the URL **is** blank — so the 40 `Pin stale` lines in
`pin-watch.log` that day were printed and never sent. They did not reach anyone.
An earlier draft of this plan cited them as a phone burst; that was wrong, and
the real burst was mopsus's (see 0058).

What is true is forward-looking: the unit now has a working channel, and
`check_pins` is transition-gated on the everyday cycle its own docstring names —
*"merge -> stale -> re-point -> merge -> stale"*. Every merge to a pinned repo
now produces a page. On an ordinary day that is a handful; on 2026-09-13, with
several plan merges landing in hours, it would have been 40.

The defect is that the page is **not actionable**. `fleet-pin-advance` re-points
every 1800s with no human involved, so `Pin stale` reports a condition that fixes
itself — usually before the reader finishes it. An alert whose correct response
is "do nothing" trains the reader to ignore a channel that also carries
`Watcher cannot scan` and `secret-shape in transcript`.

- **`Pin stale` pages only once staleness has outlived the advance window.**
  Within it: `pin-drift` event, no page.
- **The delay applies to `stale` only, and only to the stale pins the advancer
  will actually fix.** `dirty`, `attached` and `missing` page as they do today.
  So does a **diverged** stale pin: `bin/fleet-pin-advance` refuses a
  non-fast-forward move — its refusal message is *"refusing a non-fast-forward
  move"*, and its module docstring names the case: a stale pin whose HEAD is not
  an ancestor of its target. (Locate these by name; this plan's Resources section
  says so, and an earlier draft cited line numbers anyway.) Such
  a pin **never self-heals**, so delaying its page buys nothing and costs an
  hour. The rule is therefore: **delay only what the advancer would actually
  move.** Non-fast-forward is one refusal among several — it also refuses a
  worktree with uncommitted changes, an `origin` it cannot parse into owner/repo,
  and a broker verdict that declines. **But split those by whether they heal.**
  A diverged head, uncommitted changes and an unparseable `origin` are *standing*
  conditions: nothing clears them but a person, so page immediately. A broker that
  cannot be **reached** — `PROT_UNKNOWN`, a tunnel blip — is *transient*: the
  advancer will move the pin on its next run, so keep delaying, exactly as for an
  ordinary stale pin. A broker that answers and **refuses** — `PROT_REFUSED`,
  `main` is not protected — is *standing*: nothing clears it but a person
  protecting the branch, so page immediately. Unreachable and refused are
  opposite cases and an earlier draft collapsed them into one. Paging on a tunnel blip would recreate the
  noise this plan exists to remove, one layer down.
- **`Pin unfetchable` is untouched.** A failed fetch means the watcher is
  refusing to judge; waiting fixes nothing.
- **The clock resets when the pin's head moves.** Three merges in quick
  succession, each healed in seconds, must not accumulate into a page on the
  third. First-seen-stale is per *head*, not per stale episode, and the margin
  must exceed the watcher's own cycle jitter.
- **Share the refusal test by extracting it, not by calling across.** The
  advancer's decision lives inside `bin/fleet-pin-advance`, and both ways to reach
  it from the watcher cost something: calling its `plan_pin` re-fetches and loads
  a second copy of the `fleet-watch` module, and mirroring the list leaves two
  implementations to drift. So **move the predicate into `bin/fleetlib.py`** and
  have both read it — which is why `bin/fleet-pin-advance` and `bin/fleetlib.py`
  are in this plan's lane. If that proves impossible, mirror it and say so in the
  handoff; do not call across.
- **The window is read from `org.eunomia.fleet-pin-advance`'s `StartInterval`**,
  not a second hard-coded 1800. Name the default explicitly:
  `~/Library/LaunchAgents/org.eunomia.fleet-pin-advance.plist` — the **installed**
  copy, not the repo's `launchd/` copy, because the installed one is what runs and
  the two can differ. **The path is overridable**, and the suite always overrides
  it, so a result never depends on whether the developer's machine has the unit.
- **If the advancer is not installed, page on today's schedule.** The whole
  justification for waiting is that something else will fix it.
- **`launchd/org.eunomia.fleet-pin-watch.plist`'s install-verification recipe is
  rewritten.** It currently says to move a pin backwards and *"confirm the next
  run logs `pin stale:` and pages"*. After this change that recipe **fails** —
  the next run is inside the window — and an installer following it concludes the
  unit is broken. **Avoid `--` inside the XML comment**, or `test_units_parse_strictly`
  fails.
- **`tests/test_fleet_watch.py:test_a_pin_that_goes_stale_twice_pages_twice`
  must be re-pointed, not deleted**: two stalings *both outside the window* still
  page twice.
- **`tests/test_pin_paging.py`** — §4's rows.

## 3. Boundaries

- **Do not silence the condition, only the page.** Every transition still emits
  `pin-drift`. *Why:* those events are how the 2026-09-13 sequence was
  reconstructed at all; a quiet phone bought with a quiet ledger is a worse trade.
- **Existing pin `.state` files are one line and carry neither first-seen nor
  head — say what happens to them.** A pin already recorded `stale` must not page
  spuriously on the first run after the upgrade, nor be treated as freshly stale
  and delayed a full window. Treat a legacy file as "state known, first-seen
  unknown, **already paged**" — set first-seen to now *and* the paged flag true.
  Setting first-seen alone, as an earlier draft said, re-arms a pin that has
  already woken someone and pages it again, contradicting this bullet's own first
  sentence. The cost is one *missed* page if that pin was in fact un-paged; that
  is the safer direction, and the handoff records how many files were upgraded.
  **Record the head observed at upgrade time** as that file's head — it is the
  only one available, and it lets the next head move reset the clock normally.
- **The delay is state beside the transition, not a replacement for it.** Record
  first-seen-stale and the head it was seen at, plus whether a page has gone. A
  steady stale state therefore pages once after the window — a page from an
  unchanged state, which is the one place this goes beyond pure transition-gating.
  Say it out loud. *Why:* `check_pins`' docstring records three bugs its current
  shape fixed, and a reader who thinks nothing changed will reintroduce one.
- **A delayed page that fails to deliver does not set the paged flag.** *Why:*
  delivery already consumes the transition today precisely so a five-second ntfy
  outage cannot swallow a signal permanently; a new timer must not become a second
  way to lose it.
- **Do not shell out to `launchctl` every cycle.** Read the plist once per
  process. *Why:* `org.eunomia.fleet-pin-watch` is a `StartInterval` one-shot, not
  a resident loop — an earlier draft said "the watcher runs forever", which is
  true of `--resident` and false here. And do not spawn anything at all:
  `plistlib` reads the file directly, so the correct cost is **zero**
  subprocesses, once at startup. An earlier draft argued "one subprocess per run,
  forty-eight times a day", conceding a cost that need not exist.

## 4. Definition of done

`python3 -m pytest tests/test_pin_paging.py` passes, and so does the suite.

| case | expected |
|---|---|
| stale, advancer re-points within its interval | `pin-drift`, **no page** |
| still stale after window + margin | one page, once |
| three merges in quick succession, each healed | **no page** — the clock resets on the new head |
| `dirty` / `attached` / `missing` | page immediately, unchanged |
| **stale but diverged** (HEAD not an ancestor of target) | pages **immediately** — the advancer would refuse it |
| stale, worktree has uncommitted changes | pages immediately — likewise refused |
| stale, `origin` unparseable | pages immediately — a standing refusal |
| stale, broker unreachable (`PROT_UNKNOWN`) | **keeps waiting** — transient; the advancer moves it next run |
| stale, broker refuses (`PROT_REFUSED`, main unprotected) | pages **immediately** — standing; only a person clears it |
| `unfetchable` | pages immediately, unchanged |
| back to `current` | re-armed, as today |
| advancer plist absent | today's transition-gated schedule |
| delayed page fails to deliver | flag unset; retried next cycle |
| `--dry-run` | reports, writes nothing, pages nothing |
| `test_a_pin_that_goes_stale_twice_pages_twice` | re-pointed: both stalings outside the window still page twice |
| the plist comment | contains no `--`; `test_units_parse_strictly` passes |

## 5. Handoff

Record: the window used and where it was read from; how many pages 2026-09-13
would have produced under this rule — and say how you counted, because
the watcher's `pin-drift` fires on a **state** transition, so a head that moves
while the pin stays `stale` emits nothing there — but the **advancer** emits
`pin-drift` carrying from/to since 2026-09-10, and those do capture each move.
Count from the advancer's events, and say plainly that the new per-pin state
cannot reconstruct 2026-09-13 retrospectively because it did not exist then;
and whether any pin
was ever stale long enough to page — if none was, say so, because that is
evidence the advancer is healthy and these pages are pure noise.

**Implementation record (2026-09-18).**

- **Window and where it comes from.** `bin/fleet-watch:pin_advance_window()`
  reads `StartInterval` from the INSTALLED
  `~/Library/LaunchAgents/org.eunomia.fleet-pin-advance.plist` via `plistlib`,
  once per process, zero subprocesses (path overridable via
  `FLEET_PIN_ADVANCE_PLIST`, which the test suite always sets to a
  nonexistent path so a result never depends on whether the machine running
  it has the unit installed). On this host that plist's `StartInterval` is
  `1800`. A page threshold is `window + pin_page_margin()`,
  `FLEET_PIN_PAGE_MARGIN` defaulting to `600` — comfortably past ordinary
  launchd StartInterval jitter. If the plist is absent, unreadable, or its
  `StartInterval` is not a positive integer, `pin_advance_window()` reads
  `None` and a stale pin pages on today's (unwindowed) schedule, per this
  plan's own instruction.
- **How many pages 2026-09-13 would have produced, and how that was
  counted.** Zero, by reconstruction from `~/dev/.fleet/events.jsonl`'s
  `fleet-pin-advance`-authored `pin-drift` rows (`detail.action ==
  "advanced"`, carrying `from`/`to` since 2026-09-11 — the earliest such row
  on this host, inside the plan's "since 2026-09-10" window) rather than the
  watcher's own `pin-drift` rows: the watcher emits on a STATE transition, so
  a head that moves again while the pin stays `stale` produces nothing there,
  while the advancer's own event fires on every move and so captures each
  one. Per the pin's own `path`, each advance was matched to the watcher's
  most recent preceding `pin-drift` whose `detail.target` equals that
  advance's `to` SHA (i.e., the watcher observation that told the advancer
  what to move to), and the gap between the two timestamped. 47 advance
  events exist since 2026-09-11 across the two configured pins
  (`~/.local/share/pins/eunomia`, `~/.local/share/pins/techne`); 26 matched a
  preceding watcher observation unambiguously (the rest predate a watcher
  cycle that recorded the same target, or landed between --pins-only
  cycles — evidence of a gap in the historical record, not of a slow
  advance). Across the 26 matched pairs the LARGEST gap was 1824 seconds —
  under the 2400-second (1800 + 600) threshold this plan installs, and itself
  mostly explained by the pin's own 1800s poll cadence rather than any
  advance delay. **No stale episode in the reconstructed history would have
  crossed the page threshold.** This is evidence the advancer is healthy and
  that 2026-09-13's `pin-watch.log` lines (see Goal, ~40 `Pin stale` prints
  reaching only stderr, per that section's own correction of an earlier
  draft) were pure noise, not a backlog of episodes this plan would still
  page on. The new per-pin `.state` record (head, first-seen, paged) did not
  exist on 2026-09-13 and cannot reconstruct that day directly; this counts
  from the advancer's own durable event log instead, as the plan's own
  Handoff text anticipates.
- **Legacy `.state` file upgrade.** No count is recorded here because none
  ship in this PR — `~/dev/.fleet/pins/*.state` on the production host is a
  deployment-time artifact this change does not touch, and the upgrade path
  (`bin/fleet-watch:_read_pin_record`) runs the first time `check_pins`
  reads each file after this lands, on whichever host and cadence that
  actually happens. `tests/test_pin_paging.py` covers the upgrade directly
  (state known, first-seen unknown, already paged; head recorded as the head
  observed at upgrade time).
- **Sharing the refusal predicate.** Landed as planned, not mirrored:
  `bin/fleetlib.py` gained `pin_origin_repo`, `pin_advance_local_refusal`
  (the non-fast-forward and dirty-tree checks) and `pin_advance_category`
  (the full heals/standing categorization, broker call injected by the
  caller). `bin/fleet-pin-advance`'s `plan_pin` and `_origin_repo` now read
  those; `bin/fleet-watch`'s `_pin_heal_category` reads the same
  `pin_advance_category` with its own broker call injected. Neither file
  imports the other.

## 6. Resources

- `bin/fleet-watch` — `check_pins()` and its docstring on transition-gating and
  the three bugs behind it; `pin_status()` for
  the full state set — `current`, `stale`, `dirty`, `attached`, `missing`,
  `unfetchable`, and whatever it returns for a path that is not a repository at
  all. Read the function rather than trusting this list; an earlier draft replaced
  a correct catch-all hedge with an enumeration and dropped a case doing it. **Locate these by name, not by line** — an earlier draft's
  numbers were already 120-170 lines stale by the time it was reviewed.
- `launchd/org.eunomia.fleet-pin-advance.plist` — `StartInterval`, the window.
- `launchd/org.eunomia.fleet-pin-watch.plist` — the verification recipe this
  invalidates; also the record that this unit is `fleet-watch --pins-only`, not a
  separate binary.
- Plan 0058, a `depends_on` edge because it shares `bin/fleet-watch` and because
  its records are how a future burst gets attributed. The edge is written as
  `path:tests/test_page_record.py` — the file 0058 creates — rather than as its
  plan id. 0058 has since merged (2026-09-16), so a plan-id edge would now lint —
  but the `path:` form is kept deliberately. A plan-id edge satisfies when that
  plan's `status` is `done` on `main` — not when its plan file merges, as an
  earlier draft of this bullet said — and `done` is set by the implementing pull
  request. The `path:` form keys on the file that request creates, which is the
  same moment expressed as a fact about the tree rather than about a status
  field.
