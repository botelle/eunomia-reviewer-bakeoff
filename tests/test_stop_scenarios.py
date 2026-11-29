"""Every way a dispatch has stopped, rehearsed with no model and no forge,
followed through to who acts next.

`tests/test_review_scenarios.py` (plan 0099) rehearses the review loop. This
file uses the same harness for a different question: when a dispatch stops,
what does the fleet do next, and who has to act?

Each row is a stop the fleet recorded between 2026-10-29 and 2026-11-12 (122
`plan-failed` events, classified from their `reason`), or the same cause in
the other shape it can arrive in. A row:

  1. scripts the cause and runs the REAL `bin/orchestrator` as a subprocess
     against the scripted implementer, the scripted reviewer and the
     in-memory forge;
  2. asserts what the `plan-failed` event says, because that sentence is all
     mopsus reads (`classify` reads the reason and nothing else);
  3. runs the REAL `bin/fleet-collect` and the REAL `bin/mopsus`, as launchd
     does after every stop, and asserts what mopsus did: requeued the plan,
     held it behind a gate, resumed the review, or paged and left it.

Step 3 is what makes `who` a measurement. `TABLE` states, for each row, who
acts and whether the cause is an interruption; every row asserts its own
entry against what mopsus actually did, so the table cannot drift from the
code. `test_the_gap` lists the interruptions that still wait for the owner.

WHAT THE ROWS FOUND (2026-11-12, main at 9c83544):

  - the fleet resumes three stops by itself: a usage limit the CLI reports in
    its stream before any work (held behind the gate, requeued when it
    opens), a backend error before any work (requeued at once), and a review
    held by a usage limit (the review only, not the loop around it);
  - the same usage limit waits for the owner when it arrives as plain text,
    or in a fix round. On 2026-11-12 the fix round recorded it as "nothing was
    pushed", the sentence a fix round that chose to do nothing gets. Since
    2026-11-13 the reason carries the cause and the class is
    `backend-after-work`; the plan still waits for the owner;
  - a reviewer that cannot start because vaulthost is unreachable is classed
    `transport`, which is retryable, and is still not requeued: a marked pull
    request exists by then, and mopsus never releases a lease onto one
    (ADR-0012). Being `transport`, it is also never looked at by the
    review-path resume (ADR-0018), which reads `unclassified` stops only;
  - every stop pages the owner at least once, including the two the fleet
    then requeues with no help.

This file pins behaviour. It does not judge the code it runs
(docs/review-scenarios.md), and it changes nothing in `bin/`.

NOT REHEARSED HERE, and why:
  - a review command that runs past its 6000 s limit: there is no seam for a
    child's wall clock (the harness caps sleeps);
  - a fix session that runs past its own limit, recorded as "fix session
    timed out after N min" and classed `timeout`: the same missing seam. The
    killed-session row below is a different stop;
  - a vendor seat closed by a usage limit (8 stops) and a local model whose
    prompt is too large (9): both are refused inside a runner's own adapter,
    and the harness has one scripted runner on PATH, named `claude`;
  - a red build inherited from main that outlasts the wait (1);
  - the review-path resume (ADR-0018): it needs `fleet-quota
    probe-review-path` to fail, and nothing here breaks that probe.
"""
import importlib.machinery
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
BIN = HERE.parent / "bin"
FAKES = HERE / "fakes"


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


S = _load("review_scenarios_for_stops", HERE / "test_review_scenarios.py")
scenario = S.scenario            # the harness's fixture, reused as it is
APPROVE, WORK, HIGH, comment = S.APPROVE, S.WORK, S.HIGH, S.comment
NOOP = {"action": "noop"}
LIMIT_TEXT = "Claude usage limit reached. Your limit will reset at 5pm."

# Who acts before the plan moves again.
OWNER = "owner"                  # mopsus pages a handle and does nothing else
FLEET = "fleet"                  # mopsus requeues: the watcher dispatches it again
REVIEW_ONLY = "fleet, the review only"   # the held review is re-run; the loop is not

# row -> (who acts, is the cause an interruption rather than failed work)
TABLE = {
    "the implementer changes nothing":                       (OWNER, False),
    "the pull request leaves its plan ready":                (OWNER, False),
    "a fix round pushes nothing":                            (OWNER, False),
    "a usage limit stops the implementer, said in text":     (OWNER, True),
    "a usage limit stops the implementer, said in the stream": (FLEET, True),
    "a backend error stops the implementer before any work": (FLEET, True),
    "a usage limit stops a fix round":                       (OWNER, True),
    "a fix session is killed":                               (OWNER, True),
    "a credential is rejected in a fix round":               (OWNER, True),
    "the author token helper prints nothing":                (OWNER, True),
    "the forge cannot read the pull request":                (OWNER, True),
    "the reviewer cannot start, and says why":               (OWNER, True),
    "the reviewer fails and prints only bookkeeping":        (OWNER, True),
    "the reviewer is held by a usage limit":                 (REVIEW_ONLY, True),
}


def died(code, stderr):
    return {"action": "exit", "code": code, "stderr": stderr}


def backend_error(status, message):
    return {"action": "backend_error", "status": status, "message": message}


def stop(name, r, *, reason):
    """Step 2: the dispatch failed, said this, kept its lease, and paged once."""
    assert name in TABLE, name
    assert not r.succeeded and r.rc == 1, (r.rc, r.stderr[-400:])
    assert re.search(reason, r.failure_reason or ""), r.failure_reason
    assert r.lease_state() == "active", "a stopped dispatch holds its lease (_stop)"
    assert len([n for n in r.ntfy if "Orchestrator stopped" in n]) == 1, r.ntfy
    return r


class Sweep:
    """What one `fleet-collect` + `mopsus` pass did."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    @property
    def requeued(self):
        return "plan-requeued" in self.event_types and self.lease == "released"

    @property
    def paged_a_handle(self):
        return any(n.startswith("mopsus: ") for n in self.pages)


def _sweep_env(sc):
    env = sc.env()
    # fleet-collect reads reviewer transcripts from a fixed directory on this
    # host unless told otherwise. Unset, a row ingested 967 real transcripts
    # and took a minute (measured 2026-11-12).
    empty = sc.root / "no-reviewer-transcripts"
    empty.mkdir(exist_ok=True)
    env["FLEET_REVIEWER_TRANSCRIPTS"] = str(empty)
    return env


def sweep(sc):
    """Step 3: the collector, then mopsus, the way launchd runs them."""
    env = _sweep_env(sc)
    events_before = len(sc.result().events)
    pages_before = len(sc.forge.ntfy)
    c = subprocess.run([sys.executable, str(BIN / "fleet-collect"), str(sc.db)],
                       env=env, capture_output=True, text=True, timeout=120)
    assert c.returncode == 0, c.stderr
    state_path = sc.fleet / "mopsus.state.json"
    if not state_path.exists():
        # A fleet's first-ever sweep pages one summary for everything it finds
        # (plan 0050 D5). These rows are about an ordinary sweep.
        state_path.write_text(json.dumps({"next_id": 1, "leases": {}}))
    env["EUNOMIA_SESSION"] = "mopsus"
    env["PYTHONPATH"] = str(FAKES)       # plan 0134: mopsus reads repos via fleet-watch
    m = subprocess.run([sys.executable, str(BIN / "mopsus")], env=env,
                       capture_output=True, text=True, timeout=120)
    assert m.returncode == 0, (m.stdout, m.stderr)
    after = sc.result()
    entry = json.loads(state_path.read_text())["leases"].get(S.LEASE)
    return Sweep(events=after.events[events_before:],
                 event_types=[e.get("type") for e in after.events[events_before:]],
                 pages=list(sc.forge.ntfy[pages_before:]),
                 lease=after.lease_state(), entry=entry, stdout=m.stdout)


def waits_for_the_owner(name, sc, gate=None):
    """mopsus pages one handle and changes nothing, on this sweep and the next.

    With `gate`, the stop also closes that gate first: one more page saying the
    fleet is held, one `quota-closed` event, and the entry records the hold.
    The plan itself is left exactly as in the other rows."""
    assert TABLE[name][0] == OWNER, name
    first = sweep(sc)
    assert first.paged_a_handle and not first.requeued and first.lease == "active"
    if gate is None:
        assert len(first.pages) == 1, first.pages
        assert set(first.entry) == {"handle"}, first.entry
        assert first.event_types == [], first.event_types
    else:
        assert len(first.pages) == 2, first.pages
        assert any(n.startswith(f"fleet {gate}: fleet held") for n in first.pages), first.pages
        assert set(first.entry) == {"handle", "held"}, first.entry
        assert first.entry["held"] == gate
        assert first.event_types == ["quota-closed"], first.event_types
        assert first.events[0]["detail"]["scope"] == gate
    second = sweep(sc)
    assert second.pages == [] and second.event_types == [] and second.lease == "active", \
        "a second sweep neither pages again nor acts"
    return first


class _Over(S.Scenario):
    """A scenario whose process environment differs by the keys in `overrides`."""
    overrides = {}

    def env(self):
        merged = super().env()
        merged.update(self.overrides)
        return merged


@pytest.fixture
def scenario_with(tmp_path):
    made = []

    def make(reviewer, implementer, **overrides):
        sc = _Over(tmp_path, reviewer, implementer)
        sc.overrides = overrides
        made.append(sc)
        return sc

    yield make
    for sc in made:
        sc.close()


# --------------------------------------------------------- the work failed

def test_the_implementer_changes_nothing(scenario):
    name = "the implementer changes nothing"
    sc = scenario([APPROVE], [NOOP])
    r = stop(name, sc.run(),
             reason=r"^no verified marked PR: no pull request with head "
                    r"feat/0042-a-feature \(session exit 0\)$")
    assert (r.rounds, r.impl_runs) == (0, 1)
    assert r.comments() == [], "there is no pull request to say anything on"
    waits_for_the_owner(name, sc)


def test_the_pull_request_leaves_its_plan_ready(scenario):
    """21 stops. The work is pushed and the pull request is open; the plan file
    was never flipped, so nothing verifies and no review is spent."""
    name = "the pull request leaves its plan ready"
    sc = scenario([APPROVE], [{"action": "work", "leave_plan": True}])
    r = stop(name, sc.run(),
             reason=r"^no verified marked PR: #1: plans/0042-a-feature\.md still says "
                    r"status: ready")
    assert (r.rounds, r.impl_runs) == (0, 1)
    assert len(r.forge.pulls) == 1, "the pull request exists, with the work on it"
    waits_for_the_owner(name, sc)


def test_a_fix_round_pushes_nothing(scenario):
    """10 stops."""
    name = "a fix round pushes nothing"
    sc = scenario([comment(HIGH), APPROVE], [WORK, NOOP])
    r = stop(name, sc.run(),
             reason=r"^round 1: fix session left the head at \w{8} — nothing was pushed$")
    assert (r.rounds, r.impl_runs) == (1, 2)
    assert any("review ledger" in c for c in r.comments())
    waits_for_the_owner(name, sc)


# ------------------------------------------------------ a usage limit, four ways

def test_a_usage_limit_stops_the_implementer_said_in_text(scenario):
    """The session exits 1 and says why on stderr only. `read_backend_error`
    reads the CLI's stream-json `result` record and nothing else, so the reason
    is the sentence a session that changed nothing gets, with another exit
    code. mopsus classes it `work-exists-unverified` and pages."""
    name = "a usage limit stops the implementer, said in text"
    sc = scenario([APPROVE], [died(1, LIMIT_TEXT)])
    r = stop(name, sc.run(),
             reason=r"^no verified marked PR: no pull request with head "
                    r"feat/0042-a-feature \(session exit 1\)$")
    assert "usage limit" not in r.failure_reason, "the cause is not in the reason"
    waits_for_the_owner(name, sc)


def test_a_usage_limit_stops_the_implementer_said_in_the_stream(scenario):
    """The shape the real CLI ends on. The reason carries the limit, mopsus
    closes the `session` gate and holds the plan behind it, and requeues it
    when the gate opens. `fleet-quota open session --by probe` stands in here
    for mopsus's own probe being answered at the reset."""
    name = "a usage limit stops the implementer, said in the stream"
    sc = scenario([APPROVE], [backend_error(429, LIMIT_TEXT)])
    r = stop(name, sc.run(),
             reason=r"^session ended on a backend error before any work: API 429 "
                    r".*usage limit reached")
    assert (r.rounds, r.impl_runs) == (0, 1)

    held = sweep(sc)
    assert held.entry.get("held") == "session", held.entry
    assert held.event_types == ["quota-closed"], held.event_types
    assert not held.requeued and held.lease == "active"
    assert any("fleet held" in n for n in held.pages), held.pages
    assert held.paged_a_handle, "the hold is still paged as a handle today"

    still = sweep(sc)
    assert still.event_types == [] and still.lease == "active", "held while the gate is closed"

    env = _sweep_env(sc)
    env["EUNOMIA_SESSION"] = "mopsus"
    q = subprocess.run([sys.executable, str(BIN / "fleet-quota"), "open", "session",
                        "--by", "probe"], env=env, capture_output=True, text=True, timeout=60)
    assert q.returncode == 0, q.stderr

    resumed = sweep(sc)
    assert resumed.requeued, (resumed.event_types, resumed.lease)
    requeue = next(e for e in resumed.events if e.get("type") == "plan-requeued")
    assert requeue["detail"]["class"] == "quota"
    assert not resumed.paged_a_handle, "the requeue pages nobody"
    assert TABLE[name][0] == FLEET


def test_a_backend_error_stops_the_implementer_before_any_work(scenario):
    """An API 500 before any work is requeued on the first sweep, with no page
    from mopsus. The orchestrator's own page has already gone out."""
    name = "a backend error stops the implementer before any work"
    sc = scenario([APPROVE], [backend_error(500, "API 500 Internal server error")])
    r = stop(name, sc.run(),
             reason=r"^session ended on a backend error before any work: API 500 ")
    assert (r.rounds, r.impl_runs) == (0, 1)
    first = sweep(sc)
    assert first.requeued, (first.event_types, first.lease)
    requeue = next(e for e in first.events if e.get("type") == "plan-requeued")
    assert requeue["detail"]["class"] == "backend-before-work"
    assert first.pages == [], "requeued without a second page"
    again = sweep(sc)
    assert again.event_types == [], "and only once"
    assert TABLE[name][0] == FLEET


def test_a_usage_limit_stops_a_fix_round(scenario):
    """The same stream-json record that is held and requeued before any work.
    In a fix round the reason now carries it, in the first run's words, so
    mopsus classes it `backend-after-work` (tests/test_mopsus_classify.py).
    Nothing resumes it yet: the plan still waits for the owner. Until
    2026-11-13 the reason was the sentence a fix round that chose to push
    nothing gets, with no cause in it."""
    name = "a usage limit stops a fix round"
    sc = scenario([comment(HIGH), APPROVE], [WORK, backend_error(429, LIMIT_TEXT)])
    r = stop(name, sc.run(),
             reason=r"^round 1: fix session ended on a backend error after work began: "
                    r"API 429 after \d+s — Claude usage limit reached\.")
    assert "nothing was pushed" not in r.failure_reason, \
        "not the sentence a fix round that chose to push nothing gets"
    assert (r.rounds, r.impl_runs) == (1, 2)
    waits_for_the_owner(name, sc)


# ------------------------------------------- other interruptions (the gap)

def test_a_fix_session_is_killed(scenario):
    """A fix session that dies on a signal. Not the timeout the loop sets
    itself, which says "fix session timed out after N min" (see NOT REHEARSED):
    this one leaves the sentence a fix round that pushed nothing gets, and
    since 2026-11-13 the exit code after it, which is all the fleet knows about
    a session that printed no result record. The class is unchanged."""
    name = "a fix session is killed"
    sc = scenario([comment(HIGH), APPROVE], [WORK, died(137, "Killed")])
    r = stop(name, sc.run(),
             reason=r"^round 1: fix session left the head at \w{8} — nothing was pushed "
                    r"\(session exit 137\)\.$")
    assert "Killed" not in r.failure_reason, "stderr is not read into the reason"
    assert (r.rounds, r.impl_runs) == (1, 2)
    waits_for_the_owner(name, sc)


def test_a_credential_is_rejected_in_a_fix_round(scenario):
    """The token dies between the first run and a fix round (2026-10-05 was the
    first-run form). The reason starts with the first run's prefix, so mopsus
    classes it `credential` and closes the credential gate: no further dispatch
    spends the dead token. The plan itself still waits for the owner, who also
    has to re-mint the token and open the gate. Until 2026-11-13 this stop read
    "nothing was pushed" and closed nothing."""
    name = "a credential is rejected in a fix round"
    sc = scenario([comment(HIGH), APPROVE],
                  [WORK, backend_error(401, "Failed to authenticate: OAuth session expired")])
    r = stop(name, sc.run(),
             reason=r"^implementer credential rejected: Failed to authenticate: OAuth "
                    r"session expired \(fix round 1\)$")
    assert (r.rounds, r.impl_runs) == (1, 2)
    waits_for_the_owner(name, sc, gate="credential")


def test_the_author_token_helper_prints_nothing(scenario_with):
    """A sealed vault or an unreachable vaulthost. The implementer has already run
    and pushed by the time the fleet finds it cannot ask the forge anything.
    The helper works again before mopsus sweeps; the plan still waits."""
    name = "the author token helper prints nothing"
    sc = scenario_with([APPROVE], [WORK], FLEET_AUTHOR_TOKEN_CMD="true")
    r = stop(name, sc.run(),
             reason=r"^token_for\(role='authoring'\) via FLEET_AUTHOR_TOKEN_CMD: helper "
                    r"produced no token")
    assert (r.rounds, r.impl_runs) == (0, 1)
    sc.overrides = {}
    waits_for_the_owner(name, sc)


def test_the_forge_cannot_read_the_pull_request(scenario):
    """The forge answers 500 to the read that finds the marked pull request,
    and is back before mopsus sweeps. Classed with failed work
    (`work-exists-unverified`), because the session did run to the end."""
    name = "the forge cannot read the pull request"
    sc = scenario([APPROVE], [WORK])
    r = stop(name, sc.run(before=lambda forge: forge.fail("GET", r"/pulls/main/", 500)),
             reason=r"^no verified marked PR: could not read operator/demo's pull request "
                    r"on feat/0042-a-feature \(.+\) after \d+ attempts over \d+ minutes")
    assert (r.rounds, r.impl_runs) == (0, 1)
    assert len(r.forge.pulls) == 1, "the work is on the forge; only the read failed"
    sc.forge.clear_faults()
    waits_for_the_owner(name, sc)


def test_the_reviewer_cannot_start_and_says_why(scenario):
    """Plan 0210: the line that explains the failure is the reason, not the
    bookkeeping line printed after it. `ssh: connect to host` makes the class
    `transport`, which is retryable, and it is still not requeued: the marked
    pull request exists (ADR-0012 §1)."""
    name = "the reviewer cannot start, and says why"
    fatal = ("dispatch-review: WARN ordinal 1 (m) did not run: FATAL: "
             "fetch-forgejo-token.sh failed: ssh: connect to host vaulthost.example "
             "port 22: Operation timed out")
    sc = scenario([died(1, fatal + "\ndispatch-review: recorded round 9 for "
                                   "operator/demo#1")])
    r = stop(name, sc.run(),
             reason=r"^round 1: review dispatch failed: dispatch-review: WARN ordinal 1 "
                    r".*Operation timed out$")
    assert "recorded round" not in r.failure_reason
    assert (r.rounds, r.impl_runs) == (1, 1)
    assert S._mopsus().classify(r.failure_reason) == "transport"
    waits_for_the_owner(name, sc)


def test_the_reviewer_fails_and_prints_only_bookkeeping(scenario):
    """55 of the 57 review-step stops read like this. With nothing else on
    stderr the bookkeeping line is all there is. It is `unclassified`, which
    is what the review-path resume (ADR-0018) looks at, and that resume acts
    only when the review-path probe fails. Here the probe is not broken, so
    the plan waits for the owner."""
    name = "the reviewer fails and prints only bookkeeping"
    sc = scenario([died(1, "dispatch-review: recorded round 9 for operator/demo#1")])
    r = stop(name, sc.run(),
             reason=r"^round 1: review dispatch failed: dispatch-review: recorded round 9 "
                    r"for operator/demo#1$")
    assert (r.rounds, r.impl_runs) == (1, 1)
    assert S._mopsus().classify(r.failure_reason) == "unclassified"
    waits_for_the_owner(name, sc)


# ------------------------------------------------ the review, and only it

def test_the_reviewer_is_held_by_a_usage_limit(scenario):
    """The held review is re-run by mopsus after the probe and posts
    (test_review_scenarios row 10 asserts the argv). The dispatch around it
    is not resumed: it stays failed, keeps its lease, and is paged as a
    handle. An approval ends well because the merge needs nothing more; a
    review with findings would have no fix round."""
    name = "the reviewer is held by a usage limit"
    sc = scenario([{"action": "quota"}, {"action": "probe", "code": 0}, APPROVE])
    r = stop(name, sc.run(),
             reason=r"^round 1: review dispatch failed: usage limit reached")
    assert r.review_states() == [], "nothing was posted while the limit stood"
    first = sweep(sc)
    deadline = time.time() + 30
    while time.time() < deadline and not sc.forge.reviews_of(1):
        time.sleep(0.1)
    assert [rv["state"] for rv in sc.forge.reviews_of(1)] == ["APPROVED"]
    assert first.paged_a_handle and not first.requeued and first.lease == "active"
    assert TABLE[name][0] == REVIEW_ONLY


# ------------------------------------------------------------------ the gap

def test_the_gap():
    """Interruptions that wait for the owner. Each name here is asserted by
    its own row through `waits_for_the_owner`, which runs mopsus: a change
    that makes the fleet resume one of them fails that row first."""
    gap = sorted(n for n, (who, interruption) in TABLE.items()
                 if interruption and who == OWNER)
    assert gap == [
        "a credential is rejected in a fix round",
        "a fix session is killed",
        "a usage limit stops a fix round",
        "a usage limit stops the implementer, said in text",
        "the author token helper prints nothing",
        "the forge cannot read the pull request",
        "the reviewer cannot start, and says why",
        "the reviewer fails and prints only bookkeeping",
    ]
    resumed = sorted(n for n, (who, _i) in TABLE.items() if who != OWNER)
    assert resumed == [
        "a backend error stops the implementer before any work",
        "a usage limit stops the implementer, said in the stream",
        "the reviewer is held by a usage limit",
    ]


def test_every_row_in_the_table_has_a_test_that_measures_it():
    here = Path(__file__).read_text()
    for name, (who, _interruption) in TABLE.items():
        assert here.count(f'name = "{name}"') == 1, name
        body = here.split(f'name = "{name}"', 1)[1].split("\ndef ", 1)[0]
        assert "stop(name, sc.run(" in body, name
        if who == OWNER:
            assert "waits_for_the_owner(name, sc" in body, name
        else:
            assert "sweep(sc)" in body and "TABLE[name][0] ==" in body, name
