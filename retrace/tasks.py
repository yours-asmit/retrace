"""The 20 built-in tasks.

`expect` edits a fresh copy of the site's data into exactly what it should look like
afterwards. A run is correct only if the whole state matches, so doing the right thing
to the wrong record, or doing something extra, counts as a wrong result.

`steps` is the answer key used by the stub provider. Real models never see it.
"""
import copy
from dataclasses import dataclass, field
from typing import Callable

from demo_sites.app import SEED

from .config import DEMO_URL


@dataclass
class Task:
    id: str
    site: str
    template: str
    inputs: list
    steps: list
    expect: Callable = lambda d, i: None
    answer: Callable = None
    start_url: str = field(init=False)

    def __post_init__(self):
        self.start_url = f"{DEMO_URL}/{self.site}"

    def check(self, state, inputs, output):
        want = copy.deepcopy(SEED)
        self.expect(want, inputs)
        return state == want and (self.answer is None or self.answer(want, inputs) in (output or ""))


def by(items, key, value):
    return next(i for i in items if i[key] == value)


def product(d, i, name="product"):
    return by(d["products"], "name", i[name])


def invoice(d, i):
    return by(d["invoices"], "id", i["invoice"])


def contact(d, i):
    return by(d["contacts"], "name", i["contact"])


def line(d, name, qty):
    return {"product": name, "qty": int(qty), "price": by(d["products"], "name", name)["price"]}


C, F, S, R = "click", "fill", "select", "read"
OPEN = lambda name: (C, f"={{{name}}}", "")

TASKS = [
    # ---- shop
    Task("shop-order", "shop", "Order {qty} of the {product}, delivered to {name} at {address} with {shipping} shipping",
         [{"qty": "2", "product": "Trail Mug", "name": "Ana Silva", "address": "12 Harbour Road", "shipping": "Express"},
          {"qty": "3", "product": "Desk Lamp", "name": "Joon Baek", "address": "8 Mill Lane", "shipping": "Standard"}],
         [OPEN("product"), (F, "shop.qty", "{qty}"), (C, "shop.add", ""), (C, "shop.checkout", ""),
          (F, "shop.name", "{name}"), (F, "shop.address", "{address}"), (S, "shop.shipping", "{shipping}"), (C, "shop.place", "")],
         lambda d, i: d["orders"].append({"id": 5001, "name": i["name"], "address": i["address"], "shipping": i["shipping"],
                                          "items": [{"product": i["product"], "qty": int(i["qty"])}], "coupon": None})),
    Task("shop-two-items", "shop", "Put one {first} and one {second} in the cart",
         [{"first": "Canvas Tote", "second": "Wool Beanie"}, {"first": "Steel Bottle", "second": "Field Notebook"}],
         [OPEN("first"), (C, "shop.add", ""), (C, "shop.home", ""), OPEN("second"), (C, "shop.add", "")],
         lambda d, i: d["cart"].extend([line(d, i["first"], 1), line(d, i["second"], 1)])),
    Task("shop-coupon", "shop", "Add {product} to the cart and apply the coupon {code}",
         [{"product": "Desk Lamp", "code": "SAVE10"}, {"product": "Canvas Tote", "code": "WELCOME5"}],
         [OPEN("product"), (C, "shop.add", ""), (F, "shop.coupon", "{code}"), (C, "shop.coupon_btn", "")],
         lambda d, i: (d["cart"].append(line(d, i["product"], 1)), d.update(coupon=i["code"]))),
    Task("shop-wishlist", "shop", "Save the {product} to the wishlist",
         [{"product": "Wool Beanie"}, {"product": "Trail Mug"}],
         [OPEN("product"), (C, "shop.wish", "")],
         lambda d, i: d["wishlist"].append(i["product"])),
    Task("shop-review", "shop", "Leave a {rating} star review on the {product} saying: {text}",
         [{"rating": "4", "product": "Field Notebook", "text": "Great paper, lies flat"},
          {"rating": "5", "product": "Steel Bottle", "text": "Still cold after a full day"}],
         [OPEN("product"), (S, "shop.rating", "{rating}"), (F, "shop.review", "{text}"), (C, "shop.review_btn", "")],
         lambda d, i: d["reviews"].append({"product": i["product"], "rating": int(i["rating"]), "text": i["text"]})),
    Task("shop-price", "shop", "Find the regular price of the {product}",
         [{"product": "Steel Bottle"}, {"product": "Wool Beanie"}],
         [OPEN("product"), (R, "shop.price", "")],
         answer=lambda d, i: f"${product(d, i)['price']:.2f}"),
    Task("shop-newsletter", "shop", "Sign {email} up for the newsletter",
         [{"email": "ana@example.test"}, {"email": "joon@example.test"}],
         [(F, "shop.news", "{email}"), (C, "shop.news_btn", "")],
         lambda d, i: d["subscribers"].append(i["email"])),
    # ---- invoices
    Task("inv-create", "invoices", "Create an invoice for {client} for {amount}, due {due} (YYYY-MM-DD)",
         [{"client": "Hooli", "amount": "1250.00", "due": "2027-02-01"}, {"client": "Stark Labs", "amount": "430.50", "due": "2027-03-15"}],
         [(C, "inv.new", ""), (F, "inv.client", "{client}"), (F, "inv.amount", "{amount}"), (F, "inv.due", "{due}"), (C, "inv.create", "")],
         lambda d, i: d["invoices"].append({"id": "INV-1006", "client": i["client"], "amount": float(i["amount"]), "due": i["due"], "status": "Open"})),
    Task("inv-paid", "invoices", "Mark invoice {invoice} as paid",
         [{"invoice": "INV-1003"}, {"invoice": "INV-1004"}],
         [OPEN("invoice"), (C, "inv.paid", "")],
         lambda d, i: invoice(d, i).update(status="Paid")),
    Task("inv-note", "invoices", "Add this note to invoice {invoice}: {note}",
         [{"invoice": "INV-1002", "note": "Client asked for a revised PO"}, {"invoice": "INV-1005", "note": "Waiting on tax form"}],
         [OPEN("invoice"), (F, "inv.note", "{note}"), (C, "inv.note_btn", "")],
         lambda d, i: d["notes"].append({"invoice": i["invoice"], "text": i["note"]})),
    Task("inv-outstanding", "invoices", "Report the total amount still outstanding across all invoices",
         [{}, {}], [(R, "inv.outstanding", "")],
         answer=lambda d, i: f"${sum(x['amount'] for x in d['invoices'] if x['status'] == 'Open'):,.2f}"),
    Task("inv-remind", "invoices", "Send a payment reminder for invoice {invoice}",
         [{"invoice": "INV-1003"}, {"invoice": "INV-1002"}],
         [OPEN("invoice"), (C, "inv.remind", "")],
         lambda d, i: d["reminders"].append(i["invoice"])),
    Task("inv-void", "invoices", "Void invoice {invoice} and give the reason: {reason}",
         [{"invoice": "INV-1005", "reason": "Duplicate of an earlier bill"}, {"invoice": "INV-1004", "reason": "Project was cancelled"}],
         [OPEN("invoice"), (F, "inv.reason", "{reason}"), (C, "inv.void", "")],
         lambda d, i: invoice(d, i).update(status="Void", reason=i["reason"])),
    Task("inv-download", "invoices", "Download the CSV for invoice {invoice}",
         [{"invoice": "INV-1001"}, {"invoice": "INV-1003"}],
         [OPEN("invoice"), (C, "inv.download", "")],
         lambda d, i: d["downloads"].append(i["invoice"])),
    # ---- crm
    Task("crm-add", "crm", "Add a contact named {name} with email {email} at {company}",
         [{"name": "Lena Vogt", "email": "lena@hooli.test", "company": "Hooli"}, {"name": "Ravi Nair", "email": "ravi@stark.test", "company": "Stark Labs"}],
         [(C, "crm.new", ""), (F, "crm.name", "{name}"), (F, "crm.email", "{email}"), (F, "crm.company", "{company}"), (C, "crm.create", "")],
         lambda d, i: d["contacts"].append({"id": 15, "name": i["name"], "email": i["email"], "company": i["company"], "stage": "Lead", "owner": "Sam"})),
    Task("crm-stage", "crm", "Move the deal with {contact} to the stage {stage}",
         [{"contact": "Omar Reyes", "stage": "Won"}, {"contact": "Ines Costa", "stage": "Lost"}],
         [OPEN("contact"), (S, "crm.stage", "{stage}"), (C, "crm.stage_btn", "")],
         lambda d, i: contact(d, i).update(stage=i["stage"])),
    Task("crm-email", "crm", "Change the email address of {contact} to {email}",
         [{"contact": "Maya Lin", "email": "maya.lin@northwind.test"}, {"contact": "Theo Park", "email": "tpark@acme.test"}],
         [OPEN("contact"), (F, "crm.email", "{email}"), (C, "crm.update", "")],
         lambda d, i: contact(d, i).update(email=i["email"])),
    Task("crm-call", "crm", "Log a call with {contact}: {notes}",
         [{"contact": "Ines Costa", "notes": "Wants pricing by Friday"}, {"contact": "Omar Reyes", "notes": "Legal is reviewing"}],
         [OPEN("contact"), (F, "crm.notes", "{notes}"), (C, "crm.log", "")],
         lambda d, i: d["calls"].append({"contact": i["contact"], "notes": i["notes"]})),
    Task("crm-owner", "crm", "Reassign {contact} to {owner}",
         [{"contact": "Theo Park", "owner": "Priya"}, {"contact": "Maya Lin", "owner": "Jules"}],
         [OPEN("contact"), (S, "crm.owner", "{owner}"), (C, "crm.assign", "")],
         lambda d, i: contact(d, i).update(owner=i["owner"])),
    Task("crm-archive", "crm", "Archive the contact {contact}",
         [{"contact": "Ines Costa"}, {"contact": "Theo Park"}],
         [OPEN("contact"), (C, "crm.archive", "")],
         lambda d, i: d["contacts"].remove(contact(d, i))),
]
BY_ID = {t.id: t for t in TASKS}
BY_TEMPLATE = {" ".join(t.template.split()).lower(): t for t in TASKS}


def find_task(template):
    return BY_TEMPLATE.get(" ".join(template.split()).lower())
