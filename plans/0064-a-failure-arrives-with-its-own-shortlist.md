---
id: 0064-a-failure-arrives-with-its-own-shortlist
status: done
repo: operator/eunomia
zone: public
tier: 2
paths:
  - "bin/mopsus"
  - "config/mopsus.conf"
  - "docs/mopsus.md"
  - "tests/test_mopsus_classify.py"
  - "plans/0064-a-failure-arrives-with-its-own-shortlist.md"
depends_on:
  - "path:bin/mopsus"
---

# A brief names the two or three actions that fit THIS failure

## 1. Goal

Every brief carries a **failure class** and the shortlist of actions that make
sense for it — so the decision is "which of these two", not "what are my
options".

## 2. Deliverables

### Twenty failures, and a fixed menu would be wrong on fourteen

Classified by hand from every brief in `~/dev/.fleet/mopsus/briefs/`, 2026-09-19:

| class | n | the right action | the tempting wrong one |
|---|---|---|---|
| **work exists, verification refused** | **7** | open the pull request — review or merge | **retry**, which rebuilds work already sitting in a PR |
| **transport — forge unreachable** | **7** | retry, unchanged | investigate; it is transient |
| timeout | 2 | retry with a longer bound, or split the plan | plain retry — same bound, same result |
| plan text refused | 1 | edit the plan in a reviewed PR | retry — it fails identically, forever |
| branch collision | 1 | clear the stale branch, then retry | retry |
| host missing a tool | 1 | fix the host | retry on the same host |
| raced CI | 1 | retry once CI is green | retry immediately |

**The two largest classes want opposite answers**, and together they are 14 of
20. A generic *retry / session / abandon / ignore* menu sends you to retry on
both — and on the seven where a pull request already holds the work, retry is
the actively harmful option.

**D1 — a `class` on every brief**, derived from `failure_reason`, which the
`dispatch` view already carries. A reason matching no rule is
`unclassified`, never a guess.

**D2 — an `actions` list per class**, ordered, each naming what it costs. The
list is **data, not code paths**: mopsus still acts on nothing.

**D3 — `open-pr` is the first action wherever a marked PR exists**, and the
brief carries the PR number and a Minos link. For the largest class this is the
whole answer.

**D4 — `--format json`** so a client can render the shortlist instead of parsing
prose. The text brief keeps its current shape; `mopsus <handle>` is unchanged.

**D5 — the `triage` mode stays unbuilt, and this plan makes it cheaper.** Once
the class is data, a model reading the failure has a shortlist to choose from
rather than an open question. That is the plan after this one, not this one.

**D6 — `docs/mopsus.md`** and **D7 — `tests/test_mopsus_classify.py`**.

## 3. Boundaries

**Mopsus still acts on nothing.** *Why it matters:* plan 0046 §3 shipped the
harmless mode first so the acting modes could be judged against a record of what
a human actually chose, and that record is now twenty rows deep and has already
changed this design. A classifier that also retried would destroy the evidence
it is generating.

**A reason that matches no rule is `unclassified`, and the brief says so.** *Why
it matters:* the seven classes come from twenty failures, and the next twenty
will contain something new. A classifier that stretches to fit puts a confident
wrong shortlist in front of a tired person at 3am; `unclassified` with the raw
reason is the honest answer and costs nothing.

**Classify from `failure_reason` only — never re-read the log or transcript.**
*Why it matters:* 0046 §3 already forbids inlining a transcript, which is 0600
and deliberately outside the fleet tree. A classifier that reaches for richer
evidence crosses that boundary to save itself a rule.

**The action list never contains a status change.** *Why it matters:* setting a
plan `abandoned` is a reviewed merge, and `docs/plan-triage.md` exists because
#292 flipped six plans on evidence proved wrong twice. The shortlist may name
the pull request where that decision gets made; it may not offer the flip.

**`open-pr` links to Minos and degrades to the forge.** *Why it matters:* Minos
is a published App Store app whose URL scheme does not exist yet, so a link that
assumes it is a link that fails silently on a phone. The brief carries both, and
the client decides which it can open.

## 4. Definition of done

- Each of the seven classes is produced from a real reason string taken from the
  existing briefs, asserted one test per class.
- A reason matching nothing is `unclassified` and the brief prints the raw
  reason — asserted with a string invented by the test.
- For a failure with a marked PR, `open-pr` is **first** in the shortlist and
  carries the PR number; `retry` is **not first**.
- For a transport failure, `retry` **is** first.
- No action in any shortlist changes a plan's status — asserted across every
  class by scanning the generated lists.
- `--format json` carries class, actions and the PR; the text brief is
  byte-identical to today's for a fixture that has no class.
- Classification reads only `failure_reason`; the test asserts no log or
  transcript path is opened, by running it with those paths absent.
- `python3 -m pytest tests/test_mopsus_classify.py tests/test_mopsus.py -q` passes.

## 5. Handoff

Record which action the owner actually takes per class. The shortlists are
derived from twenty failures and one person's reading of them, and the first
time the chosen action is not on the list is the finding that matters.

Record how often `unclassified` fires. If it is common, the rules are too narrow;
if it never fires, they are probably too broad and something is being
misclassified confidently.

## 6. Resources

- `~/dev/.fleet/mopsus/briefs/` — the twenty failures the classes come from
- `plans/0046-mopsus-escalates-with-a-handle.md` §3 — acts-on-nothing, and the
  mode ladder D5 leaves in place
- `docs/plan-triage.md` — why no action may flip a status
- `operator/minos` — the App Store app D3 hands off to
