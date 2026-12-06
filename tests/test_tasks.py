"""Every task on the stub: learn, replay with other inputs, break, repair, and replay for free."""
import pytest

from retrace import db, demo
from retrace.engine import execute
from retrace.stub import StubProvider
from retrace.tasks import TASKS


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_learn_replay_repair(task, browser):
    def go(n, changes=(), mode="auto", script=None):
        return demo.run_task(task, task.inputs[n], changes, mode, provider=StubProvider(), browser=browser, script=script, save=False)

    learned = go(0, mode="learn")
    assert (learned["status"], learned["verdict"], learned["error"]) == ("done", "correct", None)
    original = {"steps": learned["steps"]}

    replayed = go(1, mode="replay", script=original)
    assert (replayed["verdict"], replayed["llm_calls"]) == ("correct", 0)

    script = original
    for change in ("rename", "move", "add"):
        alone = go(1, [change], "replay", original)
        assert alone["verdict"] == "correct" or alone["status"] == "failed", "replay finished with a wrong result"
        fixed = go(1, [change], "auto", script)
        assert (fixed["verdict"], fixed["error"]) == ("correct", None)
        script = {"steps": fixed["steps"] or script["steps"]}

    # One script now copes with every version of the page, with no LLM at all.
    for changes in ([], ["rename"], ["move"], ["add"], ["rename", "move", "add"]):
        again = go(0, changes, "replay", script)
        assert (again["verdict"], again["llm_calls"]) == ("correct", 0), changes


def test_check_rejects_wrong_record_and_side_effects():
    task = next(t for t in TASKS if t.id == "inv-paid")
    world = demo.new_world()
    assert not task.check(demo.world_state(world), task.inputs[0], None)
    state = demo.world_state(world)
    state["invoices"][2]["status"] = "Paid"
    assert task.check(state, {"invoice": "INV-1003"}, None)
    assert not task.check(state, {"invoice": "INV-1002"}, None)
    state["reminders"].append("INV-1003")
    assert not task.check(state, {"invoice": "INV-1003"}, None)


def test_finishing_with_the_wrong_result_is_reported(browser):
    """A script that skips the last step still 'finishes', and the check has to catch it."""
    task = next(t for t in TASKS if t.id == "crm-stage")
    learned = demo.run_task(task, task.inputs[0], mode="learn", provider=StubProvider(), browser=browser, save=False)
    row = demo.run_task(task, task.inputs[0], mode="replay", browser=browser, script={"steps": learned["steps"][:-1]}, save=False)
    assert (row["status"], row["verdict"]) == ("done", "wrong")


def test_saved_script_is_versioned_and_deletable(browser):
    task = next(t for t in TASKS if t.id == "shop-wishlist")
    first = demo.run_task(task, task.inputs[0], provider=StubProvider(), browser=browser)
    fixed = demo.run_task(task, task.inputs[1], ["rename"], provider=StubProvider(), browser=browser)
    assert (first["kind"], fixed["kind"], fixed["repairs"]) == ("learn", "replay", 1)
    script = db.one("select * from scripts where id=?", first["script_id"])
    assert script["version"] == 2 and "Wool Beanie" not in str(script["steps"])
    db.delete_script(script["id"])
    assert not db.rows("select * from versions where script_id=?", script["id"])


def test_failed_repair_does_not_change_the_script(browser):
    task = next(t for t in TASKS if t.id == "shop-wishlist")
    row = demo.run_task(task, {"product": "Unknown Thing"}, provider=StubProvider(), browser=browser)
    assert row["status"] == "failed" and row["script_id"] is None


def test_stub_refuses_unknown_tasks(sites, browser):
    row = execute("Buy a car", {}, f"{sites}/shop", provider=StubProvider(), browser=browser)
    assert row["status"] == "failed" and "Demo mode only knows" in row["error"]


def test_missing_input_is_reported(sites):
    assert "Missing input: thing" in execute("Buy {thing}", {}, f"{sites}/shop", provider=StubProvider())["error"]


def test_dialog_met_while_learning_is_optional_later(browser):
    task = next(t for t in TASKS if t.id == "inv-paid")
    learned = demo.run_task(task, task.inputs[0], ["add"], "learn", provider=StubProvider(), browser=browser, save=False)
    assert learned["steps"][0]["optional"] and learned["steps"][0]["intent"] == "Press Got it"
    plain = demo.run_task(task, task.inputs[1], mode="replay", browser=browser, script={"steps": learned["steps"]}, save=False)
    assert (plain["status"], plain["verdict"]) == ("done", "correct")
