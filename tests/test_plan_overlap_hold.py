"""Plan 0171: a plan whose `paths:` overlap an in-flight plan's is held until
that plan's pull request merges or closes."""
import test_fleet_watch as tw
from test_plan_dependencies import _api_factory_multi

REPO = "operator/sniff"


def _plan(pid, paths, status="ready"):
    lines = "\n".join(f'  - "{p}"' for p in paths)
    return (f"---\nid: {pid}\nstatus: {status}\nrepo: {REPO}\nzone: public\n"
            f"tier: 2\npaths:\n{lines}\ndepends_on: []\n---\n# {pid}\n")


def _pr(n, pid, state="open"):
    return {"number": n, "state": state, "merged": state == "merged",
            "user": {"id": 0, "login": "implbot"},
            "body": f"body\n\nPlan: {pid}\n"}


def _run(tmp_path, plans, pulls, cap="3"):
    """One cycle; returns (spawn count, events, module)."""
    orch, log = tw._stub_orchestrator(tmp_path)
    mod = tw._load(tmp_path / "fleet", FLEET_WATCH_REPOS=REPO,
                   FLEET_WATCH_CAP=cap)
    texts = {f"{pid}.md": _plan(pid, paths, st)
             for pid, (paths, st) in plans.items()}
    tw._wire(mod, _api_factory_multi(plan_texts=texts, pulls=pulls), orch)
    n = mod.cycle()
    return n, tw._events(tmp_path / "fleet", "plan-blocked"), mod


P = "0200-p"
Q = "0100-q"
OWN = lambda pid: f"plans/{pid}.md"


def _two(p_paths, q_paths, q_status="done"):
    return {P: (p_paths + [OWN(P)], "ready"), Q: (q_paths + [OWN(Q)], q_status)}


def test_open_pr_holds_and_names_plan_and_path(tmp_path):
    n, ev, _ = _run(tmp_path, _two(["bin/orchestrator"], ["bin/orchestrator"]),
                    [_pr(7, Q)])
    assert n == 0
    assert len(ev) == 1
    e = ev[0]["detail"]
    assert e["plan"] == P and e["form"] == "overlap"
    assert e["dependency"] == f"overlap:{Q}"
    assert "bin/orchestrator" in e["detail"] and "#7" in e["detail"]


def test_merged_pr_releases_the_hold(tmp_path):
    n, ev, _ = _run(tmp_path, _two(["bin/orchestrator"], ["bin/orchestrator"]),
                    [_pr(7, Q, "merged")])
    assert n == 1 and ev == []


def test_closed_unmerged_pr_releases_the_hold(tmp_path):
    n, ev, _ = _run(tmp_path, _two(["bin/orchestrator"], ["bin/orchestrator"]),
                    [_pr(7, Q, "closed")])
    assert n == 1 and ev == []


def test_glob_against_file_overlaps(tmp_path):
    n, _, _ = _run(tmp_path, _two(["tests/**"], ["tests/test_x.py"]), [_pr(7, Q)])
    assert n == 0


def test_directory_prefix_overlaps(tmp_path):
    n, _, _ = _run(tmp_path, _two(["docs/"], ["docs/a.md"]), [_pr(7, Q)])
    assert n == 0


def test_disjoint_paths_do_not_hold(tmp_path):
    n, ev, _ = _run(tmp_path, _two(["bin/a"], ["bin/b"]), [_pr(7, Q)])
    assert n == 1 and ev == []


def test_own_plan_file_alone_never_overlaps(tmp_path):
    n, _, _ = _run(tmp_path, _two([], []), [_pr(7, Q)])
    assert n == 1


def test_two_ready_overlapping_plans_dispatch_only_the_lower_id(tmp_path):
    plans = {P: (["bin/x", OWN(P)], "ready"), Q: (["bin/x", OWN(Q)], "ready")}
    n, ev, _ = _run(tmp_path, plans, [])
    assert n == 1
    assert [e["detail"]["plan"] for e in ev] == [P]


def test_a_reland_pr_keeps_the_plan_in_flight(tmp_path):
    pulls = [_pr(7, Q, "merged"), _pr(9, Q, "open")]
    n, ev, _ = _run(tmp_path, _two(["bin/x"], ["bin/x"]), pulls)
    assert n == 0 and len(ev) == 1


def test_a_plan_in_another_repository_never_holds(tmp_path):
    plans = _two(["bin/x"], ["bin/x"])
    texts = {f"{pid}.md": _plan(pid, paths, st)
             for pid, (paths, st) in plans.items()}
    texts[f"{Q}.md"] = texts[f"{Q}.md"].replace(f"repo: {REPO}",
                                                "repo: operator/other")
    orch, log = tw._stub_orchestrator(tmp_path)
    mod = tw._load(tmp_path / "fleet", FLEET_WATCH_REPOS=REPO,
                   FLEET_WATCH_CAP="3")
    tw._wire(mod, _api_factory_multi(plan_texts=texts, pulls=[_pr(7, Q)]), orch)
    assert mod.cycle() == 1
