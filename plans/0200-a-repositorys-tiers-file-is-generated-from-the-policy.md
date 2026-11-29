---
id: 0200-a-repositorys-tiers-file-is-generated-from-the-policy
status: ready
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/fleet-tiers"
  - "tests/test_fleet_tiers.py"
  - "docs/fleet-tiers.md"
  - "docs/declared-behaviour/fleet-tiers.md"
  - "plans/0200-a-repositorys-tiers-file-is-generated-from-the-policy.md"
depends_on:
  - "path:config/model-catalog.pin.json"
  - "path:operator/eunomia:docs/adr/0031-a-model-policy-may-scope-a-repository-group-to-paths.md"
  - "path:docs/declared-behaviour/README.md"
---

# A repository's tiers file is generated from the model policy and checked against it

*(Amended by the owner, 2026-11-12.)* This plan's declared-behaviour lease is
now `docs/declared-behaviour/fleet-tiers.md`, not
`docs/declared-behaviour.md`. Plan 0221 splits that document into one file per
program, so that plans which declare different programs stop sharing a leased
file. Where this plan says `docs/declared-behaviour.md`, read: the new `bin/fleet-tiers` entry, a new file that starts with the line `### bin/fleet-tiers`,
in `docs/declared-behaviour/`. The new `depends_on` edge,
`path:docs/declared-behaviour/README.md`, is met once plan 0221 has landed.
It is a real dependency: this plan writes into the layout 0221 creates.

The edge `path:tests/test_fleet_merge_critical_paths.py` is dropped. §6 says it
was there to make this plan wait for plan 0201 on `docs/declared-behaviour.md`,
and the two plans no longer share that file. This plan uses nothing 0201 builds.

Statements below that this plan waits for another plan on
`docs/declared-behaviour.md` no longer hold.

## 1. Goal

A new `bin/fleet-tiers` writes a repository's `tiers.yaml` from the `tier` on
the policy's repository groups, in the schema operator/loyalty already uses,
under a three-line generated header. `fleet-tiers check <repo-checkout>` fails
when the file was hand-edited or no longer matches the policy (ADR-0031 §5).

## 2. Deliverables

### Why, verified 2026-11-03

- operator/loyalty `tiers.yaml` at origin/main 28885da is hand-written:
  `default_tier: 1` and `paths:` of `{path, tier}` entries with `**` globs.
  PROVENANCE.md §3 there says the highest tier wins when a change spans tiers.
  Its own header says the file was seeded by a session and not yet reviewed.
- ADR-0031 §5: where policy groups name a repository's paths, that repository's
  `tiers.yaml` is generated from the policy and checked against it, never edited
  by hand. No such generator exists (`git ls-tree origin/main bin/` has no
  `fleet-tiers`).
- Plan 0198 adds `tier` to repository groups and `fleet-models.tier_groups(repo)`.
  `path:config/model-catalog.pin.json` holds this plan until 0198 is on `main`.

### D1. `fleet-tiers generate <owner/repo> [--out FILE]`

Writes to stdout, or to `FILE`. Never into a checkout it was not pointed at, and
it never commits or pushes. The output is exactly:

```
# generated-by: operator/eunomia bin/fleet-tiers. Do not edit; change config/model-policy.json and regenerate.
# policy-commit: <40 hex>
# body-sha256: <64 hex>
<body>
```

- **Line 1** is that text byte for byte. operator/loyalty's CI check (loyalty
  plan 0003, filed alongside this one) parses these three lines.
- **`policy-commit`** is `git log -1 --format=%H -- config/model-policy.json` in
  this eunomia checkout (`BIN.parent`). Refuse (exit 1) when the checkout is not
  a git repository, or when `config/model-policy.json` has uncommitted changes,
  because the commit would then not describe the bytes the file was made from.
- **`body-sha256`** is the sha256 of every byte after line 3.
- **The body**, deterministic so that regenerating an unchanged policy is a
  byte-for-byte no-op:

  ```
  default_tier: <n>

  paths:
    - path: "<glob>"
      tier: <n>
  ```

  `default_tier` is the highest `tier` of the whole-repository groups (no
  `paths`) naming the repository. `paths` has one entry per glob of each
  path-scoped group with a `tier`. A glob named by two groups takes the higher
  tier (PROVENANCE.md §3: highest wins). Entries are sorted by tier descending,
  then glob ascending. No path entries is `paths: []`. The file ends in one
  newline.
- No whole-repository group with a `tier` for the repository: refuse (exit 1),
  naming the missing group. Inventing a default would be a tier nobody chose.

### D2. `fleet-tiers check <repo-checkout> [--repo owner/repo]`

The repository is read from the checkout's `origin` URL (`…/<owner>/<name>(.git)`),
or from `--repo`. It reads `<repo-checkout>/tiers.yaml` and decides:

- exit 0, `in sync`: the header is well-formed, the body's sha256 equals the
  header's, and the body equals what D1 would generate now. A different
  `policy-commit` with an identical body is still in sync (printed as a note),
  because a policy commit that changed nothing for this repository is not drift;
- exit 3, `drift: <kind>`: `missing` (no file), `header` (the three lines are
  not exactly the D1 shape), `hand-edit` (the body's sha256 is not the header's),
  or `policy` (the body is not what the policy generates now);
- exit 1: the policy or catalog is refused, the repository cannot be decided, or
  the checkout cannot be read;
- argparse's 2 for bad arguments.

### D3. Docs

- `docs/fleet-tiers.md`: what the file is, the header, the body rules, the two
  verbs, and that the owner opens the PR to a product repository (by hand, or
  through deskapp). `fleet-tiers` writes nothing there itself.
- `docs/declared-behaviour.md`: a `### bin/fleet-tiers` entry, `declared`, with
  D1/D2's exit codes and writes (stdout, or `--out`; nothing else).
  `tests/test_declared_behaviour.py` requires every CLI `fleet-bundle` finds to
  be listed, so the new program fails CI without it.

## 3. Boundaries

- **Do not parse YAML, and add no dependency.** Generation is string assembly,
  and `check` compares bytes and the three header lines. A YAML parser would
  accept a reordered or re-quoted file as equal, and the generated-file contract
  is about bytes. eunomia's programs are stdlib only.
- **Do not write into the product repository, commit, push or open a PR.**
  ADR-0031 §4 makes a policy change a reviewed PR to the owning repository, and
  `tiers.yaml` in loyalty is loyalty's file. This tool only produces the bytes.
- **Do not derive tiers from anything but the policy's `tier`.** Not from
  `critical`, not from a deny rule, and not from plan 0193's Auto "tiers", which
  are a capability ladder, not PROVENANCE.md §3 risk tiers. The names collide.
- **Do not change the header text.** operator/loyalty's CI parses it, and a
  reworded line 1 is a broken contract in another repository. It is a constant
  in one place, with a call-site comment naming loyalty plan 0003.
- **Refuse a dirty policy file rather than naming HEAD**, because a header that
  names a commit the bytes did not come from is worse than no header.
- **Do not edit `bin/fleet-models`.** It is 0198's lease, and
  `tier_groups(repo)` is the whole interface needed. Glob validity (no quotes,
  backslashes or control characters) is enforced there at load time, which is
  why D1 can quote globs without escaping.

## 4. Definition of done

- `python3 -m pytest tests/ -q` green.
- `tests/test_fleet_tiers.py`, against tmp eunomia checkouts (a git repo with a
  committed policy and catalog) and tmp product checkouts:
  - `generate` for a policy with a whole-repository group at tier 1 and
    `core/**` at tier 2 prints exactly the header and body above. Line 1
    matches the D1 constant byte for byte. `policy-commit` is the policy
    file's last commit. `body-sha256` is the sha256 of the bytes after line 3;
  - running `generate` twice gives identical bytes;
  - a glob in two groups at tiers 2 and 3 appears once at 3;
  - no whole-repository tier: exit 1, naming it. A dirty policy file: exit 1;
  - `check`: in sync (0); missing (3 `missing`); one body byte changed (3
    `hand-edit`); a policy change raising `core/**` to tier 3, after
    regenerating the body hash only (3 `policy`); a malformed header (3
    `header`); a new unrelated policy commit with the same body (0, with a note);
    the repository read from an `ssh://…/operator/x.git` origin;
  - the output parses with the header split exactly as loyalty plan 0003 states:
    three lines, then the body.
- **Prove the alarm:** in a scratch copy, make `check` skip the body-sha
  comparison, show the hand-edit test fails, and restore it. Record the result
  in `docs/fleet-tiers.md`.
- D3's documents updated.

## 5. Handoff

Record why `default_tier` comes only from a whole-repository group, why a body
match with a newer policy commit is in sync, and why there is no YAML parser.
Name the follow-ups: the owner's first generated `tiers.yaml` PR to
operator/loyalty (that needs a whole-repository group for loyalty with a tier in
the policy), and deskapp opening that PR.

## 6. Resources

- ADR-0031 §5. operator/loyalty `tiers.yaml` and `PROVENANCE.md` §3 at 28885da,
  and loyalty plan 0003 (its CI drift job).
- Plan 0198's `tier_groups`.
- Cross-repository: the output format is operator/loyalty's `tiers.yaml` schema
  plus the header loyalty's CI parses. That is evidenced by a call-site comment
  in `bin/fleet-tiers` naming operator/loyalty `tiers.yaml` at 28885da and
  loyalty plan 0003. No `contracts/` file (not a contract repository).
- Lease ordering: depends on 0198 (`path:config/model-catalog.pin.json`), which
  also orders it behind every open plan 0198 waits on for
  `docs/declared-behaviour.md`. It waits for 0201 on the same file through
  `path:tests/test_fleet_merge_critical_paths.py`. 0199 waits for this plan
  through `path:bin/fleet-tiers`.
