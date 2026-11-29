---
id: 0017-extlane-flag
status: done
repo: operator/eunomia
zone: public
tier: 1
paths: ["bin/fleet-repo", "config/repos.conf", "tests/test_repo.py", "ROADMAP.md", "plans/0017-extlane-flag.md"]
depends_on: [0013-fleet-repo-enable]
---

# A repository consents to an external test lane, or refuses one, on the record

**Number 0017, not 0015 or 0016** — `plans/0015-ignition-gate.md` is claimed by
`feat/plan-ignition-gate` and `plans/0016-independent-test-lane.md` by
`feat/plan-test-lane`; neither is on `main`, and both would collide silently
because the number is only unique per branch. ADR-0006 hit the same hazard on
the ADR track and renumbered itself; this follows it.

## 1. Goal

`config/repos.conf` — the enrolment record `bin/fleet-repo` already writes —
carries a third flag beside `enforce` and `dispatch`, recording whether a
repository has opted in to an external (third-party) test lane. The default is
off, a refusal is written down as a refusal, and `fleet-repo list` shows all
three states.

This is ADR-0006 §1 and nothing else in that ADR: the flag, not the lane, not
the bundle builder, and not the reader that would make either of them fire.

## 2. Deliverables

**A third flag, `extlane`, that is tri-state.** `enforce` and `dispatch` are
booleans whose off state is absence. `extlane` is not, because ADR-0006 §1
requires a decline to be *legible as a decline*:

```
repo: operator/eunomia    enforce dispatch            # undecided about extlane
repo: operator/ares       enforce dispatch extlane    # opted in
repo: operator/speakhush  no-extlane                  # refused, on the record
```

| written | means |
|---|---|
| `extlane` | this repository consents to its generated contract going to third-party lanes |
| `no-extlane` | this repository has considered it and refuses |
| neither | nobody has decided yet |

The parser keeps the narrow-reader idiom it already has — known keys, `#`
comments, no nesting, no YAML dependency in a control-plane binary that has to
run when things are already broken. A `no-` prefix on a known negatable flag is
one more known key, not a grammar.

**`bin/fleet-repo`:**

```
fleet-repo enable  <owner/repo> --extlane     # records `extlane`
fleet-repo disable <owner/repo> --extlane     # records `no-extlane` — a refusal, not a deletion
fleet-repo list                               # shows all three states
fleet-repo check   <owner/repo>               # unchanged verdict; honest footer
```

**`config/repos.conf`, created, carrying ADR-0006 §1's roster** — "eunomia and
ares are the first two; speakhush declines", which is all three states in one
file. speakhush also declines in its own repository
(`design/adr/0012-no-external-test-lanes.md`); this is the fleet-side half of
that same decision, in the place the fleet actually looks.

**A footer on `list` and `check` that stays true.** Both say, on stderr, that
`fleet-watch` still builds its allowlist from `FLEET_WATCH_REPOS` and nothing
else, and that `extlane` additionally has no consumer at this head.

## 3. Boundaries

- **Do not add a reader.** `bin/fleet-watch:134` builds its allowlist from
  `FLEET_WATCH_REPOS` alone. Making `fleet-watch` read this file is plan 0013's
  unbuilt second half, and it is a hard prerequisite of ADR-0006 §1 rather than
  a convenience: the whole default-off claim is that an unflagged repository
  sends nothing, and a flag nothing consults cannot make that true. A session
  that "finishes the job" by wiring the read here ships the read path without
  0013's 404-is-not-absence handling — the exact failure that lets a private
  repo's allowlist silently empty and the blind page never arm.

- **Do not let the footer drift into a promise.** `fleet-repo enable` already
  refuses to tell the operator the record "takes effect when merged", because
  it does not. `list` and `check` are the other two places an operator asks
  "what is the fleet doing", and a flag with no reader shown without that
  sentence is a false green with extra steps. The three commands take the
  sentence from one constant so a future edit cannot fix one and leave two.

- **Do not implement `disable --extlane` as a deletion.** For `enforce` and
  `dispatch`, removing the token is correct — their off state is absence.
  For `extlane` it destroys the only thing ADR-0006 §1 asked for. A silent
  absence cannot be told from an oversight, which is precisely why speakhush
  writes an ADR rather than just not enrolling.

- **Do not add `no-enforce` or `no-dispatch` for symmetry.** Only `extlane` is
  negatable. A negative that carries no information invites a future reader to
  branch on it, and then three states exist where the tool only ever meant two.
  They parse as unknown flags, which reports and preserves the line rather than
  guessing.

- **There is deliberately no CLI gesture that returns `extlane` to undecided.**
  Un-deciding is a review-worthy act on a reviewed file: edit the token and
  send the PR. A one-command path from "refused" back to "nobody said" sitting
  next to the refusal is how the refusal quietly stops being one.

  *(ADR-0006 §1, amended 2026-09-13: recording an answer — `extlane` or
  `no-extlane` — is now a configuration change rather than a reviewed merge.
  **This bullet is unchanged by that.** Erasing an answer is not the same act as
  giving one, and it is the one that makes a refusal stop being a refusal.)*

- **Consent and refusal are not equally safe to record, and the record should
  say so.** "May this repository's generated contract be sent to Google and
  OpenAI" is a disclosure decision; a refusal is not. A first draft of this plan
  split the opt-ins into a second PR for that reason. The owner's call is that
  they land together — and the reasoning that survives is the part worth
  carrying: what merges to `main` is the authorisation, so the split bought
  nothing that the review of this PR does not already buy. The asymmetry still
  holds for the *default*, which is why absence is neither.

  *(ADR-0006 §1, amended 2026-09-13. The sentence above — "what merges to `main`
  is the authorisation" — no longer describes how an answer is recorded: the
  fleet control app writes it and the app's change record is the trail. The
  asymmetry this bullet is actually about survived that amendment and is the
  reason it did: the **default did not move**, because an unreviewed write is
  still a positive act by someone looking at the repository, while an inverted
  default would enrol 38 repositories nobody has looked at.)*

- **Do not widen `check`'s meaning.** `check` answers one question — is `main`
  protected — and its three exit codes are spoken for. `extlane` is not a
  protection property and must not become a fourth answer or shift an existing
  one.

## 4. Definition of done

`python3 -m pytest tests/ -q` green, with `tests/test_repo.py` proving:

- `no-extlane` parses to an explicit negative and survives a write→read round
  trip unchanged (the refusal is not lost by the rewrite that regenerates the
  file from the parse).
- `extlane` and `no-extlane` on one line is a contradiction: reported, carried
  through verbatim, and not enrolled either way.
- `no-enforce` and `no-dispatch` are unknown flags, not silent negatives.
- `disable --extlane` on a repository with no other flags **creates** the row
  and leaves `no-extlane` in the file — the speakhush case, which is the only
  way that refusal can be recorded at all.
- `disable --extlane` on a repository that also has `enforce`/`dispatch` clears
  nothing else.
- `list` renders a refusal as `no-extlane` rather than as a blank.
- `list` and `check` both emit the `FLEET_WATCH_REPOS` sentence.
- The shipped `config/repos.conf` parses with no errors and carries all three
  of ADR-0006 §1's states: eunomia and ares opted in, speakhush an explicit
  negative. Each fails silently in a different direction if dropped.

## 5. Handoff

The tri-state lives in two places and they have to agree: `read_conf` produces
`{flag: True|False}` where a key's *absence* is the third state, and everything
downstream asks `.get(flag)` for "is it on". A future flag that is negatable
goes in `NEGATABLE`; one that is not, does not — and the `no-` prefix is only
meaningful for the former.

What this deliberately leaves unbuilt, in the order ADR-0006 needs it: plan
0013's `main`-via-contents-API read (the prerequisite), the bundle builder, the
two lanes and their credentialed wrapper, the meeting step. Until the read
lands, every value of this flag — positive, negative, absent — dispatches
exactly the same amount of nothing, and `list` says so.

Also unsettled and not this plan's to settle: ADR-0006 is `Status: Proposed` and
lives on `docs/adr-0004-blackbox-test-lanes`, unmerged. Merging this plan
records the flag; it does not ratify the ADR.

## 6. Resources
- lease: `branch:feat/extlane-flag`, `bin/fleet-repo`, `config/repos.conf`,
  `tests/test_repo.py`
