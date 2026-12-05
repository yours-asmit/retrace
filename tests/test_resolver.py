"""The rules that keep a replay from acting on the wrong element."""
import pytest

from retrace.browser import Browser
from retrace.script import expectation, fill_target, generalise, mismatch, target


@pytest.fixture
def page(browser):
    p = browser.new_page()
    yield Browser(p)
    p.close()


def find(b, before, after, pick, inputs=None, replay=None):
    """Record the element `pick` on one version of a page, then look for it on another."""
    b.page.set_content(before)
    desc = target(b.describe(b.page.query_selector(pick)), inputs or {})
    b.page.set_content(after)
    handle, how = b.resolve([fill_target(desc, replay or inputs or {})])
    return (handle.get_attribute("data-x"), how) if handle else (None, None)


def test_unique_name_wins_over_position(page):
    assert find(page, "<button>Save</button>", "<button>Cancel</button><div><button data-x=ok>Save</button></div>", "button") == ("ok", "name in context")


def test_two_matches_are_not_guessed(page):
    assert find(page, "<button>Save</button>", "<p><button>Save</button></p><p><button>Save</button></p>", "button")[0] is None


def test_renamed_button_with_same_id_needs_repair(page):
    assert find(page, "<button id=a>Archive</button>", "<button id=a data-x=no>Delete forever</button>", "button")[0] is None


def test_relabelled_field_with_same_id_is_fine(page):
    assert find(page, "<label>Name<input id=n></label>", "<label>Recipient<input id=n data-x=ok></label>", "input") == ("ok", "id")


def test_row_is_chosen_by_input_not_position(page):
    rows = "<table>" + "".join(f"<tr><td>{n}</td><td><button data-x={n}>Pay</button></td></tr>" for n in ("INV-1", "INV-2")) + "</table>"
    assert find(page, rows, rows, "button", {"invoice": "INV-1"}, {"invoice": "INV-2"})[0] == "INV-2"
    assert find(page, rows, rows, "button", {"invoice": "INV-1"}, {"invoice": "INV-9"})[0] is None


def test_hidden_elements_do_not_count(page):
    assert find(page, "<button>Go</button>", "<button hidden>Go</button><details><summary>More</summary><button>Go</button></details>", "button")[0] is None


def test_only_the_open_dialog_is_reachable(page):
    html = "<button data-x=behind>OK</button><dialog><button data-x=front>OK</button></dialog><script>document.querySelector('dialog').showModal()</script>"
    assert find(page, "<button>OK</button>", html, "button")[0] == "front"


def test_values_are_read_by_label(page):
    assert find(page, "<dl><dt>Price<dd>$5</dl>", "<dl><dt>Member price<dd>$4<dt>Price<dd data-x=ok>$6</dl>", "dd")[0] == "ok"


def test_generalise_is_careful_with_short_and_partial_values():
    assert generalise("Added 2 x Trail Mug", {"qty": "2", "product": "Trail Mug"}) == "Added 2 x {product}"
    assert generalise("2", {"qty": "2"}) == "{qty}"
    assert generalise("Trail Mugs", {"product": "Trail Mug"}) == "Trail Mugs"


def state(url="http://x.test/orders/17", heading="", status=None, dialog=False):
    return {"url": url, "heading": heading, "status": status, "dialog": dialog}


def test_expected_outcome():
    ok = {"kind": "status", "text": "Order for Ana placed"}
    want = [expectation(state(status=ok), {"name": "Ana"})]
    assert want[0]["path"] == "/orders/*"
    assert mismatch(want, state("http://x.test/orders/99", status={"kind": "status", "text": "Thanks, Joon!"}), {"name": "Joon"}) is None
    assert "does not mention" in mismatch(want, state(status=ok), {"name": "Joon"})
    assert "did not appear" in mismatch(want, state(), {"name": "Ana"})
    assert "different kind" in mismatch(want, state(status={"kind": "alert", "text": "Card declined, Ana"}), {"name": "Ana"})
    assert "dialog" in mismatch(want, state(status=ok, dialog=True), {"name": "Ana"})
    assert "expected to reach" in mismatch(want, state("http://x.test/login", status=ok), {"name": "Ana"})
