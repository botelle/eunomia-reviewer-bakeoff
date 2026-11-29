---
id: 0126-the-recorder-pushes-as-itself-on-every-default-branch
status: done
repo: operator/eunomia
zone: public
tier: 2
spec_impact: "none: fixes fleet-record's remote, adds an ssh identity check, reads each repo's default branch; no event, lease or schema change"
paths:
  - "bin/fleet-record"
  - "tests/test_fleet_record.py"
  - "docs/fleet-record.md"
  - "plans/0126-the-recorder-pushes-as-itself-on-every-default-branch.md"
depends_on: []
repairs: [0119-merge-recorder:scope]
---

# The recorder pushes only as recordbot, and records merges on every repository's default branch

## 1. Goal

`fleet-record` is fixed before plan 0121's units start it. It can push. It
refuses to push unless the ssh login is the recorder's own account. It
records merges to each repository's default branch, which is not always
`main`.

## 2. Deliverables

- **D1. The remote.** `remote_url()` defaults to
  `ssh://git-recordbot/operator/recordstore.git`, the host alias. The
  current default, `ssh://recordbot@forge.example:2222/…`, is refused by
  the forge ("Permission denied (publickey)", probed 2026-10-09). Forgejo's
  ssh user is `operator`, and the key, not the username, picks the account.
  Make the alias configurable as `FLEET_RECORD_SSH_HOST` (default
  `git-recordbot`), and keep `FLEET_RECORD_REMOTE` as the full override.
- **D2. The ssh identity check.** Before any push, run `ssh -T -o
  BatchMode=yes <host>` and require the greeting to name
  `FLEET_RECORDER_ACCOUNT`. Any other name, or no greeting, writes nothing
  and pages (D6 of plan 0119), naming the account the forge reported. Run
  it once per process, next to the `GET /user` check.
- **D3. The default branch.** For each repository, read `default_branch`
  from `GET /repos/<r>`. Use it wherever the code now says `main`:
  - the merged-PR filter (`base.ref`);
  - `required_contexts` (`get_branch(repo, <default>)`).

  The evidence repository's own branch stays `main`, because ADR-0020 and
  its protection rule name it.
- **D4. A refused spool file stops paging.** `publish` moves a refused file
  to `<spool>/rejected/`, keeping its path, and pages once for it. A file
  already under `rejected/` is never re-read.
- **D5. `docs/fleet-record.md`** documents:
  - the host alias, and the `Host * !git-recordbot` exclusion a catch-all
    ssh block needs;
  - the greeting check;
  - default branches.

## 3. Boundaries

- **Never fall back to another key or remote when the greeting check
  fails.** *Why it matters:* on 2026-10-07, a `Host *` block made
  `git-recordbot` authenticate as `operator`. A recorder pushing as the
  owner breaks ADR-0020 §2's separation of witness and party. Worse, the
  record looks fine, so nothing downstream would notice. A refusal and a
  page is the only safe outcome.
- **Do not read or name the key file from code.** Go through the ssh
  alias. *Why it matters:* the secret-guard protects `~/.ssh`, and the
  alias is where the owner controls which key is used. Code that picks a
  key file duplicates that control and can drift from it.
- **Do not change the record schema or any existing record.** *Why it
  matters:* records are immutable (ADR-0020 §3). Default-branch support
  adds coverage. It does not reinterpret records already written.
- **Do not rename `main` in the evidence-repository paths.** *Why it
  matters:* D3 is about the fleet repositories being observed. The
  evidence repository's protection rule is on `main`, and moving it would
  make the rule protect nothing.

## 4. Definition of done

`tests/test_fleet_record.py` proves:

- the default remote is the alias form;
- a greeting naming `operator`, an empty greeting, or a failing `ssh -T`
  each write nothing and page;
- a greeting naming `recordbot` lets the push proceed;
- a fixture repository whose default branch is `master` has its merged PR
  recorded, and a PR merged into a non-default branch is not;
- `required_contexts` is read from the default branch;
- a refused spool file pages once across two `publish` runs and ends up
  under `rejected/`.

Also: `python3 -m pytest tests/test_fleet_record.py -q` passes.

## 5. Handoff

Tell the owner to run `fleet-record once` by hand on opshost before plan
0121's units load. Its log must show a push accepted as recordbot. Name
`operator/evalset` as the repository D3 newly covers.

## 6. Resources

- lease: branch `feat/0126-…`; the paths above
- eunomia ADR-0020; plans 0119, 0121; issue #788 (its `master` comment)
