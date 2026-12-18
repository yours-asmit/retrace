"""Public mode: visitors are kept apart, limited, and can't reach what they shouldn't."""
import os
import time

import pytest
from fastapi.testclient import TestClient

from demo_sites.app import app as sites_app
from retrace import config
from retrace.web import public
from retrace.web.app import app

TASK = {"task_id": "shop-price", "inputs": {"product": "Desk Lamp"}}


@pytest.fixture
def visitor(monkeypatch):
    monkeypatch.setattr(config, "PUBLIC", True)
    public._active.clear()
    public._history.clear()
    return lambda: TestClient(public.PublicApp(app, sites_app), base_url="https://testserver")


def finish(client, run_id):
    for _ in range(150):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] != "running" and not public._active:
            return run
        time.sleep(0.1)
    raise AssertionError("The run did not finish")


def test_visitors_cannot_see_each_other(visitor):
    a, b = visitor(), visitor()
    run = finish(a, a.post("/api/runs", json=TASK).json()["id"])
    assert (run["status"], run["verdict"]) == ("done", "correct")
    paths = [f"/app/runs/{run['id']}", f"/api/runs/{run['id']}", f"/files/{run['id']}/1.jpg", f"/app/scripts/{run['script_id']}"]
    assert [a.get(p).status_code for p in paths] == [200] * 4
    assert [b.get(p).status_code for p in paths] == [404] * 4
    assert "Nothing saved yet" in b.get("/app").text and "Nothing saved yet" not in a.get("/app").text


def test_demo_sites_are_private_and_control_is_not_routed(visitor):
    a, b = visitor(), visitor()
    for c in (a, b):
        assert "Trail Mug" in c.get("/shop/product/1").text
    assert a.post("/shop/subscribe", data={"email": "a@example.test"}, follow_redirects=False).status_code == 303
    from demo_sites.app import worlds
    mine = [w for w in worlds if w.startswith("visitor-")]
    other = next(w for w in mine if "a@example.test" in str(worlds[w]["data"]))
    assert sum("a@example.test" in str(worlds[w]["data"]) for w in mine) == 1
    cart = b.get(f"/shop?world={other}")
    assert cart.status_code == 200 and "retrace_world" not in cart.headers.get("set-cookie", "")
    assert b.get("/demo").status_code == 200
    for path in (f"/_control/worlds/{other}", "/demo/_control/worlds/default", "/shop/../_control/worlds/default", "/docs", "/openapi.json", "/demo/openapi.json"):
        assert b.get(path).status_code == 404, path


def test_only_built_in_tasks(visitor):
    r = visitor().post("/api/runs", json={"template": "Look", "url": "http://169.254.169.254/"})
    assert r.status_code == 403
    assert "Your own task" not in visitor().get("/app").text


def test_limits(visitor, monkeypatch):
    c = visitor()
    c.get("/app")
    me = c.cookies[public.COOKIE]
    public._active.add(me)
    assert c.post("/api/runs", json=TASK).status_code == 429
    public._active.clear()
    public._history[me] = [time.time()] * public.RUNS_PER_HOUR
    assert "an hour" in c.post("/api/runs", json=TASK).json()["detail"]
    public._active.update(f"someone-{i}" for i in range(public.QUEUE))
    assert "busy" in visitor().post("/api/runs", json=TASK).json()["detail"]
    assert c.post("/api/runs", content=b"x" * 20_000).status_code == 413
    assert c.post("/api/runs", json={**TASK, "inputs": {"product": "x" * 501}}).status_code == 422


def test_files_stay_in_the_folder_and_old_visitors_go(visitor):
    c = visitor()
    c.get("/app")
    for path in ("/files/../retrace.db", "/files/%2e%2e/retrace.db", "/files//etc/passwd"):
        assert c.get(path).status_code == 404, path
    home = public.folder(c.cookies[public.COOKIE])
    assert home.exists()
    os.utime(home, (1, 1))
    public.prune()
    assert not home.exists()
    assert c.get("/app").status_code == 200  # comes back with a clean folder
