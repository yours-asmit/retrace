"""The real provider against a fake local API, spending limits, and the web app."""
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import anthropic
import pytest
from fastapi.testclient import TestClient

from retrace import bench, config, db
from retrace.engine import execute
from retrace.llm import AnthropicProvider, LLMError, Meter, get_provider


class FakeAPI(BaseHTTPRequestHandler):
    requests, stop_reason = [], "end_turn"

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append(body)
        prompt = body["messages"][0]["content"]
        # Works only from the prompt text, so this also proves the prompt carries enough to act on.
        done = "Click the product" in prompt, "Click save" in prompt
        link = re.search(r'\[(e\d+)\] link "Desk Lamp"', prompt)
        save = re.search(r'\[(e\d+)\] button "Save to wishlist"', prompt)
        move = {"action": "done", "ref": "", "value": "", "intent": "Finished"}
        if not done[0]:
            move = {"action": "click", "ref": link[1], "value": "", "intent": "Click the product Desk Lamp"}
        elif not done[1]:
            move = {"action": "click", "ref": save[1], "value": "", "intent": "Click save"}
        reply = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": body["model"], "stop_reason": self.stop_reason,
                            "stop_sequence": None, "content": [{"type": "text", "text": json.dumps(move)}],
                            "usage": {"input_tokens": 1000, "output_tokens": 100}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *_):
        pass


@pytest.fixture
def fake():
    server = HTTPServer(("127.0.0.1", 0), FakeAPI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeAPI.requests, FakeAPI.stop_reason = [], "end_turn"
    yield lambda cap: AnthropicProvider(max_spend=cap, client=anthropic.Anthropic(
        api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", max_retries=0))
    server.shutdown()


def test_real_adapter_learns_a_custom_task_and_logs_cost(fake, sites, browser):
    row = execute("Keep {item} on my list", {"item": "Desk Lamp"}, f"{sites}/shop", provider=fake(5), browser=browser)
    assert (row["status"], row["llm_calls"], row["tokens_in"]) == ("done", 3, 3000)
    assert row["cost"] == pytest.approx(3 * (1000 * 4 + 100 * 20) / 1e6)
    sent = FakeAPI.requests[0]
    assert sent["model"] == "claude-opus-5-5" and sent["output_config"]["format"]["type"] == "json_schema"
    again = execute("Keep {item} on my list", {"item": "Trail Mug"}, f"{sites}/shop", browser=browser)
    assert (again["status"], again["llm_calls"], again["cost"]) == ("done", 0, 0)


def test_cap_blocks_the_call_before_it_is_made(fake):
    with pytest.raises(LLMError, match="Spending cap"):
        Meter(fake(0.0001)).ask("learn", "s", "p", {}, {})
    assert not FakeAPI.requests


def test_unusable_reply_is_still_billed(fake):
    FakeAPI.stop_reason = "refusal"
    meter = Meter(fake(5))
    with pytest.raises(LLMError, match="usable"):
        meter.ask("learn", "s", "[e1] link \"Desk Lamp\"", {}, {})
    assert meter.cost > 0


def test_provider_choice(monkeypatch):
    assert get_provider().name == "stub"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("RETRACE_PROVIDER", "anthropic")
    with pytest.raises(LLMError, match="RETRACE_MAX_SPEND_USD"):
        get_provider()


@pytest.fixture(scope="module")
def web():
    from retrace.web.app import app
    return TestClient(app)


def test_pages_label_the_stub_and_the_small_trial(web):
    assert "Demo mode" in web.get("/app").text
    for page in ("/", "/app/benchmark"):
        text = web.get(page).text
        assert "This is a small trial" in text and "15/15" in text and "$0.0099" in text


def test_the_published_trial_matches_its_own_runs():
    report = bench.published()
    assert not report["stub"] and report["complete"]
    assert bench.summarise(report["rows"]) == report["summary"]
    assert report["saved"] == {"cost_per_run": 66, "llm_calls": 69, "seconds_mean": 53}


def test_stub_benchmark_is_never_shown_as_a_result(web):
    from retrace.tasks import TASKS
    path = config.RESULTS / "benchmark-19990101-000000.json"
    path.write_text(json.dumps({"stub": True, "complete": True, "tasks": len(TASKS)}))
    assert bench.latest() is None and not bench.published()["stub"]
    path.unlink()


def test_run_from_the_web_app(web):
    r = web.post("/api/runs", json={"task_id": "shop-price", "inputs": {"product": "Desk Lamp"}})
    for _ in range(100):
        run = web.get(f"/api/runs/{r.json()['id']}").json()
        if run["status"] != "running" and run["verdict"]:
            break
        time.sleep(0.1)
    assert (run["status"], run["verdict"], run["output"]) == ("done", "correct", "$64.00")
    assert run["shots"] >= 3 and web.get(f"/files/{run['id']}/1.jpg").status_code == 200
    assert web.get(f"/app/runs/{run['id']}").status_code == web.get(f"/app/scripts/{run['script_id']}").status_code == 200


@pytest.mark.parametrize("body, message", [
    ({"task_id": "shop-price", "inputs": {}}, "Fill in: product"),
    ({"template": "Do it", "url": "file:///etc/passwd"}, "full address"),
    ({"template": "", "url": "https://example.com"}, "Describe the task"),
    ({"task_id": "shop-price", "inputs": {"product": "x"}, "changes": ["explode"]}, "Unknown page change"),
])
def test_bad_requests(web, body, message):
    r = web.post("/api/runs", json=body)
    assert r.status_code == 422 and message in r.json()["detail"]


def test_summary_counts_every_outcome():
    base = {"task": "t", "changes": [], "seconds": 1, "repairs": 0, "llm_calls": 1}
    rows = [{**base, "arm": a, "outcome": o, "cost": c} for a in bench.ARMS for o, c in (("correct", .02), ("wrong", .01), ("stopped", .03))]
    s = bench.summarise(rows)["repair"]
    assert (s["correct"], s["wrong"], s["stopped"]) == (1, 1, 1)
    assert s["cost_per_run"] == pytest.approx(.02) and s["cost_per_correct"] == pytest.approx(.06)
