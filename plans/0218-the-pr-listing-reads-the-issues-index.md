---
id: 0218-the-pr-listing-reads-the-issues-index
status: done
repo: operator/eunomia
zone: public
tier: 1
paths:
  - "bin/fleet-watch"
  - "bin/fleetforge.py"
  - "tests/test_pr_listing_issues_index.py"
  - "tests/test_fleet_watch.py"
  - "tests/test_fleet_watch_forge_reads.py"
  - "tests/test_meeting_status.py"
  - "tests/test_plan_ledger.py"
  - "tests/test_fleet_orphans.py"
  - "tests/test_meeting_sweep.py"
  - "docs/requeue.md"
  - "docs/plan-dispatch.md"
  - "plans/0218-the-pr-listing-reads-the-issues-index.md"
depends_on: []
---

# The marked-PR check reads the issues index, not the pull-request listing

## 1. Goal

Finding a plan's marked pull request takes seconds instead of about ten
minutes, so `fleet-requeue`, Lynceus's Requeue button, mopsus's retries and
each `fleet-watch` cycle stop waiting on the forge.

## 2. Deliverables

### Why, measured 2026-11-08 on operator/eunomia (832 pull requests)

- `marked_pr` lists every pull request through `GET /pulls?state=all`,
  50 a page, `sort=oldest` (`_pull_pages`). Each page took 23–33 s
  (page 1: 28.5 s, 551 KB). The full walk is 17 pages, about 9 minutes.
- `fleet-requeue --dry-run` on 0215 took 9 min 53 s, of which 0.4 s was CPU.
  Lynceus runs that same verb with a 90 s timeout, so its Requeue button has
  never been able to answer for a eunomia plan. Each `fleet-watch` cycle
  spends 800–1,000 s, most of it on this listing.
- `GET /issues?type=pulls&state=all`, 50 a page, returned the same 832 pull
  requests in 3 s for all 17 pages. Each item carries `number`, `user`,
  `body`, `state`, `created_at`, `closed_at` and `pull_request.merged` /
  `merged_at`, which is every field `marked_pr` and
  `newest_closed_marked_pr` read. It has no `head`.
- The `q=` search on that endpoint works for a bare plan id (one call
  found #1422 for 0185 and #1427 for 0217), but `q=Plan: <id>` returned the
  50 newest pull requests unfiltered, and a search index can answer empty
  while it rebuilds. A full walk at 3 s needs neither.
- `PAGE_CAP` (`FLEET_PR_PAGE_CAP`) is 20 pages of 50, so 1,000 pull requests. eunomia has 832 and
  opens dozens a week, so the cap is weeks away. At the cap `marked_pr`
  cannot prove a plan has no marked PR.
- `GET /pulls/{n}` for one pull request took 0.6 s.

### D1. A forge method lists pull requests through the issues index

Add `list_pull_issues(repo, state, page, limit)` to each backend in
`bin/fleetforge.py`, beside `list_pulls`, returning the issues endpoint's
raw items. On the Forgejo backend that is
`GET /repos/{repo}/issues?type=pulls&state=…&page=…&limit=…`; on the second
backend, the equivalent issues listing. The backends only shape the request,
as `list_pulls` does; filtering happens in `_pull_pages` (D2). Keep
`list_pulls` unchanged; other callers use it.

### D2. `_pull_pages` reads the issues index

`_pull_pages` calls `list_pull_issues` instead of `list_pulls`, and keeps its
contract: pages, then exactly one of `"end"`, `"unreadable"`, `"capped"`,
with the same per-cycle memo and its own page cap (below).

- **One shape for every reader.** `_pull_pages` turns each issues item into
  the shape callers read today: `merged` and `merged_at` lifted from
  `pull_request` to the top level, and every other field the existing
  readers use (`number`, `user`, `body`, `state`, `closed_at`,
  `created_at`, `updated_at`) kept with the same values. `head` is absent;
  D3 covers its readers. Every reader
  of a `marked_pr` or `newest_closed_marked_pr` result, including
  `meeting_sweep`, `_stuck_form` and `_redispatch_comment`, gets the same
  values it got from `list_pulls` for the same pull request. A test checks
  every one of those fields for a merged, a closed-unmerged and an open
  pull request.
- **Oldest-first answers stay oldest-first.** Every consumer of the walk
  that picks one PR per plan keeps the answer it gives today:
  `marked_pr` (oldest marked PR, an open one preferred),
  `newest_closed_marked_pr`, and `_open_marked_plans`, whose `setdefault`
  records the first PR it meets per plan and would record the newest one
  under newest-first pages. Each gets a test that feeds the same PRs in
  both orders and gets the same answer.
- **End of listing.** Only an empty raw page is `"end"`. A page whose items
  are all dropped as non-pull-requests (possible on the second backend) is
  not the end.
- **Ordering.** The issues index returns newest-created first and cannot be
  sorted oldest-first. That order must be by an immutable key (creation, or
  number). The DoD checks it live; if the instance orders by anything else,
  stop and say so rather than ship. A pull request opened mid-walk lands on page 1 after
  page 1 was read, so this walk misses it and the next one sees it; it also
  pushes older items one place later, so an item can appear twice. Older
  items are never skipped, because pull requests are never deleted. A pull
  request opened mid-walk belongs to an orchestrator that holds the plan's
  lease, and the lease already stops a second dispatch. Say this in the
  comment that replaces the `sort="oldest"` one, and make the walk tolerate
  a repeated number.
- **The page cap.** The issues walk gets its own bound,
  `FLEET_PR_ISSUE_PAGE_CAP`, default 200 pages (10,000 pull requests),
  because a page now costs about 0.2 s, not 30 s. `PAGE_CAP` keeps its
  default of 20, because `bin/fleet-deps` still walks the slow `/pulls`
  listing with it. The walk keeps its cap warning and page, naming the new
  variable.
- **First-match semantics.** `marked_pr` today returns the oldest marked PR,
  preferring an open one (r12). With newest-first pages it must read to the
  end before choosing, and choose the same PR the old code chose for the
  same set of PRs. A test feeds both orders and checks the answer is equal.
- **The `pull_request` key.** Treat an item without a `pull_request` object
  as not a pull request, and skip it.

### D3. A caller that needs `head` fetches that one pull request

Every caller of `marked_pr` and `newest_closed_marked_pr` that reads `head`
(today the one near `impl.get("head")`, which reads the head SHA) calls
`get_pull` for that number and reads it there. `marked_pr` returns the issues
item; a caller that needs the full pull request asks for it. A failed
`get_pull` is `"unreadable"` for that caller, as a failed page is now.

### D4. The docs say how dedupe reads the forge

In `docs/plan-dispatch.md`, replace the description of the listing with the
issues index, the ordering argument from D2, the new cap and the measured
cost. In `docs/requeue.md`, correct anything that describes the listing or
its cost.

## 3. Boundaries

- **Do not use the issues endpoint's `q=` search**, because its answer
  depends on the query form and on a search index, and an empty answer is
  the one that dispatches. `q=Plan: <id>` returned the 50 newest pull
  requests unfiltered, and a rebuilding index answers empty. A full walk
  in 3 s is complete by construction.
- **Do not change what counts as a marked PR**: a PR by an implementer
  identity whose body has `Plan: <id>` on its own line, in any state, an
  open one preferred. The dedupe rules are a contract that mopsus,
  `fleet-requeue`, `fleet-plan` and the orphan sweep all depend on, and this
  plan changes only how the list is read.
- **Do not touch `bin/mopsus`, `bin/fleet-requeue` or `bin/fleet-plan`**,
  because they reach the listing only through `marked_pr`, and D2 keeps the
  fields they read (`number`, `state`, `merged`, `head` only via D3). The
  PR body lists each field each of them reads and shows it is covered.
- **Do not touch `bin/orchestrator`**, because 0215 leases it.
  `verify_marked_pr` there has its own `read_pulls` listing, which stays on
  the slow endpoint; moving it is a follow-up after 0215 merges, and the
  handoff says so.
- **Do not remove `list_pulls`**, because other tools (`fleet-merge`, the
  orchestrator) use it with `head` and that is a separate change.
- **Do not add a ledger, cache table or service**, because a 3 s walk does
  not need one. Plan 0209 proposes a webhook-fed ledger for the same cost;
  whether that plan is still wanted is the owner's call, not this plan's.

## 4. Definition of done

- `python3 -m pytest tests/test_pr_listing_issues_index.py -q` passes. It
  covers, against a fake forge: newest-first pages give the same
  `marked_pr` answer as oldest-first pages for the same PRs, including an
  older closed and a newer open marked PR; a repeated item across pages;
  an item with no `pull_request` key is skipped; a page of only skipped
  items is not the end; a failed page is `"unreadable"`; merged,
  closed-unmerged and open items give the same `merged`, `merged_at` and
  `state` as the `list_pulls` shape; a caller needing `head` gets it from
  `get_pull`; the default cap is 200.
- `tests/test_fleet_watch.py`, `tests/test_fleet_watch_forge_reads.py`,
  `tests/test_meeting_status.py`, `tests/test_plan_ledger.py`,
  `tests/test_fleet_orphans.py` and `tests/test_meeting_sweep.py` fake
  `list_pulls` or assert `sort="oldest"`. Update their fakes to the issues
  listing, and they pass.
  Name every other test touching `marked_pr` or `_pull_pages` in the PR
  body, and show it passes.
- Against the live forge, walk eunomia's issues listing and show the
  numbers on every page are strictly descending, so the order is by an
  immutable key. Record it in the PR body.
- Run `fleet-requeue operator/eunomia <a plan with a dead lease, or any
  ready plan> --dry-run` against the live forge from the branch (with
  `FLEET_*` pointing at the branch's `bin/`) and record its wall time in the
  PR body. It must be under 60 s. If no plan qualifies, time
  `marked_pr("operator/eunomia", "0217-an-implementer-tests-within-its-budget", token)`
  instead and show it returns #1427.

## 5. Handoff

In the pull request body, record:

- the wall time before (about 10 min) and after, from §4;
- which callers read `head` and now call `get_pull`;
- that `bin/orchestrator`'s `verify_marked_pr` still uses the slow
  listing, as a follow-up after 0215 merges;
- that Lynceus's Requeue for eunomia plans should now answer inside its
  90 s timeout, and that the owner should try it on the next failed plan.

## 6. Resources

- `bin/fleet-watch`: `_pull_pages`, `marked_pr`, `newest_closed_marked_pr`,
  `_open_marked_plans`, and their callers.
- `bin/fleetforge.py`: `list_pulls`, `get_pull` in each backend.
- `bin/fleet-requeue`, `bin/mopsus` `_marked_pr_check`: read only.
- `docs/requeue.md`, `docs/plan-dispatch.md` §Dedupe.
