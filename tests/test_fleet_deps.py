"""Tests for bin/fleet-deps (plan 0107), against a fake forge.

The fake stands in for `fleetforge.Forge` at the two places the program builds
one (`fleet-deps` and `fleet-watch`'s `_forge`), so `plan_files`,
`_plan_dependency_block` and the status verbs all run for real over it.
"""
import base64
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

BIN = Path(__file__).resolve().parent.parent / "bin"


def _load(name, path):
    ldr = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ldr))
    ldr.exec_module(mod)
    return mod


deps = _load("fleet_deps_under_test", BIN / "fleet-deps")
REPO = "operator/x"


def plan_text(pid, status="ready", depends=()):
    dep = "".join(f'  - "{d}"\n' for d in depends)
    block = f"depends_on:\n{dep}" if depends else ""
    return f"---\nid: {pid}\nstatus: {status}\n{block}---\n\n# {pid}\n"


class FakeForge:
    def __init__(self):
        self.login = "mergebot"
        self.plans = {}            # id -> text, or None for "unreadable"
        self.paths = set()
        self.prs = []              # dicts: number, body, sha
        self.statuses = {}         # sha -> list of status dicts (newest first)
        self.posts = []
        self.list_ok = True

    def deps_posts(self):
        return [p for p in self.posts if p[3] == deps.CONTEXT]

    def get_user(self):
        return 200, {"login": self.login}

    def list_pulls(self, repo, state="all", page=1, limit=50, sort=None):
        if not self.list_ok:
            return 500, None
        if page > 1:
            return 200, []
        return 200, [{"number": p["number"], "body": p["body"],
                      "base": {"ref": "main"}, "head": {"sha": p["sha"]}}
                     for p in self.prs]

    def list_pull_files(self, repo, n, page_cap=20, limit=50):
        return 200, []

    def get_pull(self, repo, n):
        return 404, None

    def list_contents(self, repo, d, ref=None):
        assert d == "plans"
        return 200, [{"name": f"{i}.md"} for i in self.plans]

    def get_contents(self, repo, path, ref=None):
        if path.startswith("plans/"):
            pid = path[len("plans/"):-len(".md")]
            if pid not in self.plans:
                return 404, None
            text = self.plans[pid]
            if text is None:
                return 500, None
            return 200, {"content": base64.b64encode(text.encode()).decode()}
        return (200, {}) if path in self.paths else (404, None)

    def list_statuses(self, repo, sha, page=1, limit=50):
        return 200, (self.statuses.get(sha, []) if page == 1 else [])

    def post_status(self, repo, sha, state, description, context):
        self.posts.append((sha, state, description, context))
        n = len(self.posts) + 100
        self.statuses.setdefault(sha, []).insert(0, {
            "id": n, "context": context, "status": state,
            "description": description, "creator": {"login": self.login}})
        return 201, {}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("EUNOMIA_FLEET_DIR", str(tmp_path))
    fake = FakeForge()
    pages = []
    monkeypatch.setattr(deps, "_forge", lambda token: fake)
    monkeypatch.setattr(deps.watch, "_forge", lambda token: fake)
    monkeypatch.setattr(deps, "_token", lambda: ("tok", ""))
    monkeypatch.setattr(deps.watch, "conf_repos", lambda: ([REPO], [REPO]))
    monkeypatch.setattr(deps.watch, "notify",
                        lambda title, body, label=None: pages.append((title, body)) or True)
    fake.pages = pages
    return fake


def pr(fake, number, body, sha=None):
    fake.prs.append({"number": number, "body": body, "sha": sha or f"sha{number}"})


def last(fake, sha):
    s = [p for p in fake.deps_posts() if p[0] == sha]
    return s[-1][1:3] if s else None


def test_plan_absent_then_draft_is_failure(env):
    pr(env, 1, "Plan: 0999-x")
    assert deps.once() == 0
    assert last(env, "sha1")[0] == "failure"
    env.plans["0999-x"] = plan_text("0999-x", "draft")
    deps.once()
    assert last(env, "sha1")[0] == "failure"
    assert "draft" in last(env, "sha1")[1]


def test_dependency_then_success_without_push(env):
    env.plans["0998-dep"] = plan_text("0998-dep", "ready")
    env.plans["0999-x"] = plan_text("0999-x", "ready", ["0998-dep"])
    pr(env, 1, "Plan: 0999-x")
    deps.once()
    assert last(env, "sha1")[0] == "failure"
    assert "0998-dep" in last(env, "sha1")[1]
    env.plans["0998-dep"] = plan_text("0998-dep", "done")
    deps.once()
    assert last(env, "sha1")[0] == "success"


def test_pr_adding_two_plans_is_success(env):
    # a plan PR names no plan: it adds plans/ files, none on main yet
    pr(env, 1, "Adds 0997-a and 0998-b (b depends on a).")
    deps.once()
    assert last(env, "sha1") == ("success", "no plan named")


def test_no_plan_line_is_success(env):
    pr(env, 1, "just docs")
    deps.once()
    assert last(env, "sha1") == ("success", deps.NO_PLAN)


def test_unreadable_plan_is_pending_and_pages_once(env):
    env.plans["0999-x"] = None
    pr(env, 1, "Plan: 0999-x")
    deps.once()
    deps.once()
    assert last(env, "sha1")[0] == "pending"
    assert len(env.pages) == 1


def test_pending_page_rearms_after_decision(env):
    env.plans["0999-x"] = None
    pr(env, 1, "Plan: 0999-x")
    deps.once()
    env.plans["0999-x"] = plan_text("0999-x")
    deps.once()
    env.plans["0999-x"] = None
    deps.once()
    assert len(env.pages) == 2


def test_unreadable_pr_list_pages_and_posts_nothing(env):
    env.list_ok = False
    deps.once()
    assert env.posts == []
    assert len(env.pages) == 1


def test_wrong_identity_refuses_run(env):
    env.login = "implbot"
    pr(env, 1, "plain")
    assert deps.once() == 2
    assert env.posts == []
    assert len(env.pages) == 1


def test_second_pass_posts_nothing(env):
    pr(env, 1, "plain")
    deps.once()
    deps.once()
    assert len(env.deps_posts()) == 1


def test_other_accounts_status_does_not_suppress(env):
    pr(env, 1, "plain")
    env.statuses["sha1"] = [{"id": 5, "context": deps.CONTEXT, "status": "success",
                             "description": deps.NO_PLAN,
                             "creator": {"login": "implbot"}}]
    deps.once()
    assert len(env.deps_posts()) == 1


def test_no_fallback_to_default_token_cmd():
    assert "mergebot" in deps.TOKEN_CMD or deps.os.environ.get("FLEET_DEPS_TOKEN_CMD")


def test_list_pull_files_fails_rather_than_truncating():
    full = [{"filename": "a"}]

    class Scripted(deps.fleetforge.Forge):
        __slots__ = ("replies",)

        def _dispatch(self, spec):
            return self.replies()

    forge = Scripted("http://x", "t")
    forge.replies = lambda: (200, full)
    assert forge.list_pull_files(REPO, 1, page_cap=3) == (0, None)
    seq = iter([(200, full), (200, full), (200, [])])
    forge.replies = lambda: next(seq)
    assert forge.list_pull_files(REPO, 1, page_cap=3) == (200, full + full)


def test_token_command_with_arguments_runs_through_a_shell(monkeypatch):
    monkeypatch.setattr(deps, "TOKEN_CMD", "printf 'tok'")
    assert deps._token() == ("tok", "")
