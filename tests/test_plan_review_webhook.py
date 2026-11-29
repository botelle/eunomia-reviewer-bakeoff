"""`bin/fleet-depsd`'s `pull_request` webhook handling and resident-service
integration with plan 0188's queue (plan 0189).

A `pull_request` delivery PERSISTS a `plan_review_job` row — through plan
0188's own `_enqueue()`, never a restated writer — before the handler
returns success, and never dispatches one itself: dispatch (a model call)
runs only on the resident service's separate worker loop. The handler always
re-reads the PR's CURRENT head from a fake forge rather than trusting the
delivery's own `head` field, so a replayed, duplicate, or out-of-order
delivery for one PR collapses to exactly one job for whatever the forge
says the head actually is at read time.
"""
import hashlib
import hmac
import importlib.machinery
import importlib.util
import json
import sqlite3
import urllib.error
import urllib.request
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parent.parent / "bin"


def _load_depsd():
    loader = importlib.machinery.SourceFileLoader("fleet_depsd_webhook", str(BIN / "fleet-depsd"))
    spec = importlib.util.spec_from_loader("fleet_depsd_webhook", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


DEPSD = _load_depsd()


@pytest.fixture(autouse=True)
def _isolated_fleet_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("EUNOMIA_FLEET_DIR", str(tmp_path / "fleet-dir"))
    monkeypatch.setenv("FLEET_DB", str(tmp_path / "fleet.db"))


@pytest.fixture(autouse=True)
def _reload_depsd(_isolated_fleet_dir):
    global DEPSD
    DEPSD = _load_depsd()


def _db(tmp_path):
    path = Path(DEPSD.os.environ.get("FLEET_DB") or (tmp_path / "fleet.db"))
    con = sqlite3.connect(path)
    con.executescript(DEPSD.SCHEMA)
    con.executescript(DEPSD.planreview.SCHEMA)
    con.commit()
    con.close()
    return path


# --------------------------------------------------------------------------
# A fake forge, the subset of `fleetforge.Forge`'s surface this file's own
# functions call: `get_pull`, `list_pull_files` (via `changed_paths_for_position`),
# `list_pulls` (reconciliation only).
# --------------------------------------------------------------------------

class FakeForge:
    def __init__(self):
        self.pulls = {}     # (repo, pr) -> body
        self.files = {}     # (repo, pr) -> [file entries]

    def set_pull(self, repo, pr, head_sha, state="open", draft=False, merged=False):
        self.pulls[(repo, pr)] = {
            "number": pr, "state": state, "draft": draft, "merged": merged,
            "head": {"sha": head_sha}}

    def set_files(self, repo, pr, files):
        self.files[(repo, pr)] = files

    def get_pull(self, repo, pr):
        body = self.pulls.get((repo, pr))
        return (200, body) if body is not None else (404, None)

    def list_pull_files(self, repo, pr, page_cap=20, limit=50):
        body = self.files.get((repo, pr))
        return (200, body) if body is not None else (0, None)

    def list_pulls(self, repo, state="all", page=1, limit=50, sort=None):
        rows = [b for (r, _n), b in self.pulls.items()
                if r == repo and (state in ("all", b.get("state")))]
        return 200, rows


@pytest.fixture
def world(tmp_path, monkeypatch):
    db = _db(tmp_path)
    forge = FakeForge()
    monkeypatch.setattr(DEPSD.planreview, "_forge", lambda: forge)
    monkeypatch.setattr(DEPSD.planreview, "_FORGE", forge)
    repos_conf = tmp_path / "repos.conf"
    repos_conf.write_text("repo: operator/x\n")
    monkeypatch.setattr(DEPSD.planreview.fleet_repo, "CONF", repos_conf)

    class W:
        pass
    w = W()
    w.db, w.forge, w.tmp_path = db, forge, tmp_path

    def connect():
        return DEPSD.planreview._connect(str(db))
    w.connect = connect
    return w


def _jobs(world):
    con = world.connect()
    rows = con.execute(
        "SELECT repo, pr, head_sha, state, reason, actor FROM plan_review_job j "
        "JOIN (SELECT job_id, actor FROM plan_review_job_change "
        "WHERE action='enqueue') c ON c.job_id=j.id ORDER BY j.created_at").fetchall()
    con.close()
    return rows


def _sign(secret, body):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _server(world, secret="s3cret"):
    import threading
    from http.server import ThreadingHTTPServer
    ctx = DEPSD._Ctx(str(world.db), "127.0.0.1")
    ctx.secret = secret
    ctx.lease_id = "lease-test"
    srv = ThreadingHTTPServer(("127.0.0.1", 0), DEPSD.make_handler_class(ctx))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    host, port = srv.server_address
    return srv, ctx, f"http://{host}:{port}"


def _pr_payload(repo, pr, action, head_sha="deadbeef" * 5):
    return json.dumps({
        "action": action,
        "number": pr,
        "pull_request": {"number": pr, "head": {"sha": head_sha}},
        "repository": {"full_name": repo},
    }).encode()


def _post_webhook(base, body, secret="s3cret", event="pull_request", sig=None):
    headers = {"X-Forgejo-Event": event}
    if sig is not False:
        headers["X-Forgejo-Signature"] = sig if sig else _sign(secret, body)
    req = urllib.request.Request(base + "/webhook/forgejo", data=body, method="POST",
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            parsed = json.loads(e.read().decode() or "{}")
        except Exception:
            parsed = {}
        return e.code, parsed


# --------------------------------------------------------------------- D1

def test_a_signed_opened_delivery_persists_a_job_before_returning_202(world):
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 7, "opened"))
        assert status == 202
        assert ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert len(rows) == 1
    repo, pr, head_sha, state, reason, actor = rows[0]
    assert (repo, pr, head_sha, state) == ("operator/x", 7, "a" * 40, "queued")
    assert actor == "fleet-depsd"
    assert "pull_request opened" in reason


def test_an_unsigned_pull_request_delivery_is_401_and_persists_nothing(world):
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, ctx, base = _server(world)
    try:
        body = _pr_payload("operator/x", 7, "opened")
        status, _ = _post_webhook(base, body, sig=False)
        assert status == 401
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_a_wrong_signature_pull_request_delivery_is_401(world):
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, _ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 7, "opened"), sig="0" * 64)
        assert status == 401
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


@pytest.mark.parametrize("action", ["labeled", "assigned", "closed", "edited"])
def test_an_action_outside_the_lifecycle_allowlist_is_204_and_persists_nothing(world, action):
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 7, action))
        assert status == 204
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_a_delivery_for_an_unenrolled_repo_is_204(world):
    world.forge.set_pull("operator/not-enrolled", 1, "a" * 40)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/not-enrolled", 1, "opened"))
        assert status == 204
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_a_delivery_for_a_draft_pr_is_204_and_persists_nothing(world):
    world.forge.set_pull("operator/x", 15, "a" * 40, draft=True)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 15, "opened"))
        assert status == 204
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_a_delivery_for_a_closed_pr_is_204_and_persists_nothing(world):
    world.forge.set_pull("operator/x", 16, "a" * 40, state="closed")
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 16, "synchronize"))
        assert status == 204
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_a_draft_delivery_leaves_the_same_head_recoverable_once_ready(world):
    """The whole point of checking draft/open BEFORE writing a row: no
    `skipped` terminal row is ever written for a head that was never
    reviewable, so a LATER delivery for that identical head — the PR taken
    out of draft with no new commit, `ready_for_review`/`reopened` — still
    gets a fresh `queued` row rather than finding a dead end `_claim_jobs`
    will never reclaim."""
    world.forge.set_pull("operator/x", 17, "a" * 40, draft=True)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 17, "opened"))
        assert status == 204
        assert _jobs(world) == []

        world.forge.set_pull("operator/x", 17, "a" * 40, draft=False)
        status, _ = _post_webhook(base, _pr_payload("operator/x", 17, "synchronize"))
        assert status == 202
        assert ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert len(rows) == 1
    assert rows[0][:3] == ("operator/x", 17, "a" * 40)


def test_a_ready_for_review_delivery_queues_the_now_eligible_head(world):
    """`ready_for_review` — Gitea/Forgejo's own name for taking a PR out of
    draft — is in `_PR_LIFECYCLE_ACTIONS`: the one delivery a draft PR's
    filing session cannot itself end on, since the PR is not reviewable
    until an owner or a later push marks it ready, routinely well after the
    filing session that opened it has ended."""
    world.forge.set_pull("operator/x", 18, "a" * 40, draft=True)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 18, "opened"))
        assert status == 204
        assert _jobs(world) == []

        world.forge.set_pull("operator/x", 18, "a" * 40, draft=False)
        status, _ = _post_webhook(base, _pr_payload("operator/x", 18, "ready_for_review"))
        assert status == 202
        assert ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert len(rows) == 1
    assert rows[0][:3] == ("operator/x", 18, "a" * 40)


def test_a_pull_unreadable_from_the_forge_is_503_and_persists_nothing(world):
    # No set_pull() call at all: the fake forge answers 404, as an unreadable
    # or not-yet-visible PR would.
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 9, "opened"))
        assert status == 503
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_an_unreadable_queue_database_is_503_not_a_dropped_connection(world, monkeypatch):
    """The documented 503 for "the queue database could not be read"
    (docs/depsd.md) is answered even when the forge read succeeds and only
    the persist step fails — a `sqlite3.Error` from `_enqueue` must not
    propagate out of the HTTP handler and abort the connection with no
    response at all."""
    world.forge.set_pull("operator/x", 19, "a" * 40)

    def boom_enqueue(con, repo, pr, head_sha, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(DEPSD.planreview, "_enqueue", boom_enqueue)
    srv, ctx, base = _server(world)
    try:
        status, _ = _post_webhook(base, _pr_payload("operator/x", 19, "opened"))
        assert status == 503
        assert not ctx.review_dirty.is_set()
    finally:
        srv.shutdown()
        srv.server_close()
    assert _jobs(world) == []


def test_the_payloads_own_head_field_is_never_trusted(world):
    """D1/Boundaries: "the payload is a trigger, never a fact". The delivery
    claims a head the forge does not agree with; the persisted job names the
    forge's own head, not the payload's."""
    world.forge.set_pull("operator/x", 7, "c" * 40)
    srv, _ctx, base = _server(world)
    try:
        status, _ = _post_webhook(
            base, _pr_payload("operator/x", 7, "opened", head_sha="b" * 40))
        assert status == 202
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert len(rows) == 1 and rows[0][2] == "c" * 40


def test_replaying_the_same_delivery_twice_writes_one_job(world):
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, _ctx, base = _server(world)
    try:
        body = _pr_payload("operator/x", 7, "opened")
        assert _post_webhook(base, body)[0] == 202
        assert _post_webhook(base, body)[0] == 202   # Forgejo's own redelivery
    finally:
        srv.shutdown()
        srv.server_close()
    assert len(_jobs(world)) == 1


def test_out_of_order_deliveries_at_one_head_still_write_one_job(world):
    """`opened` then a later `synchronize` whose own payload embeds an OLDER
    head than `opened`'s (an out-of-order delivery, or one simply slower in
    transit) — since both reads go straight to the forge's CURRENT head,
    both collapse to the one row for whatever that head actually was at
    read time, never two rows disagreeing about it."""
    world.forge.set_pull("operator/x", 7, "a" * 40)
    srv, _ctx, base = _server(world)
    try:
        assert _post_webhook(
            base, _pr_payload("operator/x", 7, "opened", head_sha="a" * 40))[0] == 202
        assert _post_webhook(
            base, _pr_payload("operator/x", 7, "synchronize", head_sha="00" * 20))[0] == 202
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert len(rows) == 1 and rows[0][2] == "a" * 40


def test_a_real_head_move_between_deliveries_writes_a_second_job(world):
    """Ground truth itself changing between two deliveries (a genuine push)
    is NOT collapsed — it is the normal case this queue's own `superseded`
    state (plan 0188) exists for; a later claim resolves which row stands."""
    srv, _ctx, base = _server(world)
    try:
        world.forge.set_pull("operator/x", 7, "a" * 40)
        assert _post_webhook(base, _pr_payload("operator/x", 7, "opened"))[0] == 202
        world.forge.set_pull("operator/x", 7, "b" * 40)
        assert _post_webhook(base, _pr_payload("operator/x", 7, "synchronize"))[0] == 202
    finally:
        srv.shutdown()
        srv.server_close()
    rows = _jobs(world)
    assert {r[2] for r in rows} == {"a" * 40, "b" * 40}


# --------------------------------------------------------------------- D2

def test_reconcile_recovers_a_lost_delivery(world):
    """No webhook ever arrived for this PR (the delivery lost, the repo
    enrolled before any hook existed, or the owner has not confirmed the
    pull_request action names yet — see docs/depsd.md); the bounded sweep
    alone finds it."""
    world.forge.set_pull("operator/x", 11, "d" * 40)
    world.forge.set_files("operator/x", 11, [{"filename": "plans/0011-x.md", "status": "added"}])
    DEPSD._reconcile_plan_reviews(str(world.db))
    rows = _jobs(world)
    assert len(rows) == 1
    assert rows[0][:3] == ("operator/x", 11, "d" * 40)
    assert "reconcile" in rows[0][4]


def test_reconcile_skips_a_non_plan_filing(world):
    """A code change is not this queue's business — talos's own
    `reviewer_position` would hand it to `code_reviewer`."""
    world.forge.set_pull("operator/x", 12, "e" * 40)
    world.forge.set_files("operator/x", 12, [{"filename": "bin/fleet-thing", "status": "modified"}])
    DEPSD._reconcile_plan_reviews(str(world.db))
    assert _jobs(world) == []


def test_reconcile_skips_a_draft(world):
    world.forge.pulls[("operator/x", 13)] = {
        "number": 13, "state": "open", "draft": True, "merged": False,
        "head": {"sha": "f" * 40}}
    world.forge.set_files("operator/x", 13, [{"filename": "plans/0013-x.md", "status": "added"}])
    DEPSD._reconcile_plan_reviews(str(world.db))
    assert _jobs(world) == []


def test_reconcile_excludes_an_already_completed_current_head(world):
    """`_enqueue`'s own idempotence on (repo, pr, head_sha) IS "exclude
    completed current heads": a row already standing for this exact head —
    whatever its state — is never duplicated by the sweep."""
    world.forge.set_pull("operator/x", 14, "9" * 40)
    world.forge.set_files("operator/x", 14, [{"filename": "plans/0014-x.md", "status": "added"}])
    con = world.connect()
    job_id, _ = DEPSD.planreview._enqueue(con, "operator/x", 14, "9" * 40)
    DEPSD.planreview._transition(con, job_id, "done", actor="test", action="done",
                                 reason="already reviewed")
    con.close()
    DEPSD._reconcile_plan_reviews(str(world.db))
    rows = _jobs(world)
    assert len(rows) == 1   # still the one row — no duplicate written


def test_reconcile_cursor_advances_and_wraps_across_passes(world):
    """The sweep is BOUNDED per pass (D2: "avoid flooding ... on initial
    enrollment") and resumes from a persisted cursor rather than restarting
    from the registry's first repo every time."""
    repos_conf = world.tmp_path / "repos.conf"
    names = [f"operator/r{i}" for i in range(5)]
    repos_conf.write_text("".join(f"repo: {n}\n" for n in names))
    for i, n in enumerate(sorted(names)):
        world.forge.set_pull(n, 1, f"{i:02x}" * 20)
        world.forge.set_files(n, 1, [{"filename": "plans/x.md", "status": "added"}])

    DEPSD._reconcile_plan_reviews(str(world.db), repos_per_pass=2, prs_per_repo=5)
    first_pass_repos = {r[0] for r in _jobs(world)}
    assert len(first_pass_repos) == 2

    DEPSD._reconcile_plan_reviews(str(world.db), repos_per_pass=2, prs_per_repo=5)
    second_pass_repos = {r[0] for r in _jobs(world)} - first_pass_repos
    assert len(second_pass_repos) == 2
    assert first_pass_repos.isdisjoint(second_pass_repos)

    con = world.connect()
    cur = DEPSD._reconcile_cursor(con)
    con.close()
    assert cur == 4   # 2 + 2, not yet wrapped

    DEPSD._reconcile_plan_reviews(str(world.db), repos_per_pass=2, prs_per_repo=5)
    con = world.connect()
    cur = DEPSD._reconcile_cursor(con)
    con.close()
    assert cur == 1   # (4 + 2) % 5 — wrapped around the registry


def test_reconcile_with_no_enrolled_repos_does_nothing(world, monkeypatch):
    monkeypatch.setattr(DEPSD.planreview.fleet_repo, "CONF", world.tmp_path / "missing.conf")
    DEPSD._reconcile_plan_reviews(str(world.db))   # must not raise
    assert _jobs(world) == []


# ------------------------------------------------------------ worker wake

def test_the_bounded_worker_wake_claims_and_dispatches_through_plan_0188(world, monkeypatch):
    """`_run_plan_review_worker` is a thin caller: it claims through plan
    0188's own `_claim_jobs()` and dispatches through its own
    `_dispatch_one()` — never a restated version of either."""
    world.forge.set_pull("operator/x", 20, "1" * 40)
    con = world.connect()
    DEPSD.planreview._enqueue(con, "operator/x", 20, "1" * 40)
    con.close()

    calls = []

    def fake_dispatch_one(con, job, holder):
        calls.append((job["repo"], job["pr"], job["head_sha"], holder))
        DEPSD.planreview._fenced(con, job, holder, "done", "done", "fake dispatch")

    monkeypatch.setattr(DEPSD.planreview, "_dispatch_one", fake_dispatch_one)
    DEPSD._run_plan_review_worker(str(world.db))

    assert calls and calls[0][:3] == ("operator/x", 20, "1" * 40)
    con = world.connect()
    state = con.execute("SELECT state FROM plan_review_job WHERE repo='operator/x' AND pr=20"
                        ).fetchone()[0]
    con.close()
    assert state == "done"


def test_the_worker_wake_claims_nothing_when_the_forge_is_unavailable(world, monkeypatch):
    """A token-helper failure surfaces as `_forge()`'s own `sys.exit()` —
    `SystemExit`, a `BaseException` no `except Exception` catches. Resolved
    BEFORE claiming (the same ordering, and the same reason, as
    `fleet-plan-review`'s own `cmd_worker`): the call must not raise out of
    this function, the job must stay untouched (never claimed, so never
    stranded for the full claim TTL), and no job-claim code may run at
    all — proven by making `_claim_jobs` itself an error if reached."""
    world.forge.set_pull("operator/x", 22, "3" * 40)
    con = world.connect()
    DEPSD.planreview._enqueue(con, "operator/x", 22, "3" * 40)
    con.close()

    def boom_forge():
        raise SystemExit("fleet-plan-review: token helper failed")

    def boom_claim(*a, **k):
        raise AssertionError("must not claim jobs when the forge is unavailable")

    monkeypatch.setattr(DEPSD.planreview, "_forge", boom_forge)
    monkeypatch.setattr(DEPSD.planreview, "_claim_jobs", boom_claim)

    DEPSD._run_plan_review_worker(str(world.db))   # must not raise

    con = world.connect()
    state = con.execute("SELECT state FROM plan_review_job WHERE repo='operator/x' AND pr=22"
                        ).fetchone()[0]
    con.close()
    assert state == "queued"


def test_the_worker_wake_releases_a_job_whose_dispatch_raised(world, monkeypatch):
    """One job's exception must not strand it `claimed` forever — the same
    recovery `fleet-plan-review worker`'s own entry point gives it."""
    world.forge.set_pull("operator/x", 21, "2" * 40)
    con = world.connect()
    DEPSD.planreview._enqueue(con, "operator/x", 21, "2" * 40)
    con.close()

    def boom(con, job, holder):
        raise RuntimeError("simulated crash mid-dispatch")

    monkeypatch.setattr(DEPSD.planreview, "_dispatch_one", boom)
    DEPSD._run_plan_review_worker(str(world.db))

    con = world.connect()
    state, reason = con.execute(
        "SELECT state, reason FROM plan_review_job WHERE repo='operator/x' AND pr=21"
        ).fetchone()
    con.close()
    assert state == "held" and "RuntimeError" in reason


def test_the_worker_wake_releases_a_job_whose_dispatch_raised_systemexit(world, monkeypatch):
    """A `SystemExit` raised from anywhere inside `_dispatch_one` — not only
    from `_forge()`'s own, already-guarded call — is a `BaseException` no
    `except Exception` stops. It must be caught per job, the same as any
    other exception, rather than propagating out of the worker and killing
    the resident service's review thread silently."""
    world.forge.set_pull("operator/x", 23, "4" * 40)
    con = world.connect()
    DEPSD.planreview._enqueue(con, "operator/x", 23, "4" * 40)
    con.close()

    def boom(con, job, holder):
        raise SystemExit("an unanticipated sys.exit() deep in dispatch_review")

    monkeypatch.setattr(DEPSD.planreview, "_dispatch_one", boom)
    DEPSD._run_plan_review_worker(str(world.db))   # must not raise

    con = world.connect()
    state, reason = con.execute(
        "SELECT state, reason FROM plan_review_job WHERE repo='operator/x' AND pr=23"
        ).fetchone()
    con.close()
    assert state == "held" and "SystemExit" in reason


def test_the_worker_claims_one_job_at_a_time_not_a_batch(world, monkeypatch):
    """`DEFAULT_CLAIM_TTL` is sized for exactly one in-flight dispatch's own
    headroom, never for `limit` of them claimed in one batch and dispatched
    sequentially — claiming one at a time, immediately before dispatching
    it, keeps every job's `claimed_at` fresh relative to its own dispatch
    regardless of how many jobs a pass works through."""
    for pr in (30, 31, 32):
        world.forge.set_pull("operator/x", pr, f"{pr:02x}" * 20)
        con = world.connect()
        DEPSD.planreview._enqueue(con, "operator/x", pr, f"{pr:02x}" * 20)
        con.close()

    calls = []
    real_claim_jobs = DEPSD.planreview._claim_jobs

    def spy_claim_jobs(con, holder, limit, claim_ttl):
        calls.append(limit)
        return real_claim_jobs(con, holder, limit, claim_ttl)

    def fake_dispatch_one(con, job, holder):
        DEPSD.planreview._fenced(con, job, holder, "done", "done", "fake dispatch")

    monkeypatch.setattr(DEPSD.planreview, "_claim_jobs", spy_claim_jobs)
    monkeypatch.setattr(DEPSD.planreview, "_dispatch_one", fake_dispatch_one)
    DEPSD._run_plan_review_worker(str(world.db), limit=3)

    assert calls == [1, 1, 1]   # three separate claims of one job each, never a single claim of three
    con = world.connect()
    states = con.execute(
        "SELECT state FROM plan_review_job WHERE repo='operator/x'").fetchall()
    con.close()
    assert [s for (s,) in states] == ["done", "done", "done"]


# ----------------------------------------------------------- resident wiring

def test_review_dirty_is_a_separate_flag_from_dependency_dirty(world):
    """Boundaries: "do not replace dependency recomputation with review
    work" — the two triggers must stay independent flags, each woken by its
    own source, so a slow review pass can never suppress or stand in for a
    pending dependency recompute."""
    ctx = DEPSD._Ctx(str(world.db), "127.0.0.1")
    assert ctx.dirty is not ctx.review_dirty
    ctx.review_dirty.set()
    assert not ctx.dirty.is_set()
