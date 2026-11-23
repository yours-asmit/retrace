"""Three small sites (shop, invoices, CRM) used as a safe target for the agent.

Each visitor gets a "world": its own private copy of the data plus a set of page
changes. Runs are therefore isolated, and a task's outcome can be checked by
reading the world's state rather than trusting what the agent says it did.
"""
import copy
import itertools
import threading
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .labels import CHANGES, element_id, label

HERE = Path(__file__).parent
app = FastAPI(title="Retrace demo sites")
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")

SEED = {
    "products": [
        {"id": 1, "name": "Trail Mug", "price": 18.00, "blurb": "Enamel mug that survives the fire."},
        {"id": 2, "name": "Canvas Tote", "price": 24.50, "blurb": "Heavy cotton, long straps."},
        {"id": 3, "name": "Field Notebook", "price": 9.75, "blurb": "Dot grid, stitched spine."},
        {"id": 4, "name": "Wool Beanie", "price": 29.00, "blurb": "Merino, one size."},
        {"id": 5, "name": "Desk Lamp", "price": 64.00, "blurb": "Warm light, weighted base."},
        {"id": 6, "name": "Steel Bottle", "price": 32.25, "blurb": "Keeps cold for a day."},
    ],
    "cart": [], "coupon": None, "orders": [], "wishlist": [], "reviews": [], "subscribers": [],
    "invoices": [
        {"id": "INV-1001", "client": "Northwind", "amount": 1200.0, "due": "2026-11-02", "status": "Paid"},
        {"id": "INV-1002", "client": "Acme Corp", "amount": 845.5, "due": "2026-12-01", "status": "Open"},
        {"id": "INV-1003", "client": "Globex", "amount": 2310.0, "due": "2026-12-09", "status": "Open"},
        {"id": "INV-1004", "client": "Initech", "amount": 560.0, "due": "2027-01-15", "status": "Open"},
        {"id": "INV-1005", "client": "Umbrella", "amount": 99.0, "due": "2027-01-20", "status": "Open"},
    ],
    "notes": [], "reminders": [], "downloads": [],
    "contacts": [
        {"id": 11, "name": "Maya Lin", "email": "maya@northwind.test", "company": "Northwind", "stage": "Lead", "owner": "Sam"},
        {"id": 12, "name": "Omar Reyes", "email": "omar@globex.test", "company": "Globex", "stage": "Proposal", "owner": "Priya"},
        {"id": 13, "name": "Ines Costa", "email": "ines@initech.test", "company": "Initech", "stage": "Lead", "owner": "Sam"},
        {"id": 14, "name": "Theo Park", "email": "theo@acme.test", "company": "Acme Corp", "stage": "Won", "owner": "Jules"},
    ],
    "calls": [],
}
STAGES = ["Lead", "Proposal", "Won", "Lost"]
OWNERS = ["Sam", "Priya", "Jules"]
SHIPPING = ["Standard", "Express"]
COUPONS = {"SAVE10", "WELCOME5"}

worlds: "OrderedDict[str, dict]" = OrderedDict()
counter = itertools.count(1)
lock = threading.Lock()


def make_world(changes=(), world_id=None):
    with lock:
        world_id = world_id or f"w{next(counter)}"
        worlds[world_id] = {"id": world_id, "changes": [c for c in CHANGES if c in changes],
                            "data": copy.deepcopy(SEED), "flash": None}
        if "default" in worlds:
            worlds.move_to_end("default")  # the oldest are dropped first, and this one must stay
        while len(worlds) > 2000:
            worlds.popitem(last=False)
        return worlds[world_id]


make_world(world_id="default")


@app.middleware("http")
async def attach_world(request: Request, call_next):
    asked = request.query_params.get("world")
    world_id = asked or request.cookies.get("retrace_world") or "default"
    request.state.world = worlds.get(world_id) or worlds["default"]
    response = await call_next(request)
    if asked in worlds:
        response.set_cookie("retrace_world", asked, httponly=True, samesite="lax")
    return response


# ---- control API: used by the harness, never shown to the agent -----------------

@app.post("/_control/worlds")
async def control_create(request: Request):
    body = await request.json()
    bad = set(body.get("changes", [])) - set(CHANGES)
    if bad:
        raise HTTPException(400, f"unknown changes: {sorted(bad)}")
    world = make_world(body.get("changes", []))
    return {"id": world["id"], "changes": world["changes"]}


@app.get("/_control/worlds/{world_id}")
def control_state(world_id: str):
    if world_id not in worlds:
        raise HTTPException(404)
    return JSONResponse(worlds[world_id]["data"])


# ---- helpers --------------------------------------------------------------------

def page(request: Request, name: str, **ctx):
    world = request.state.world
    changes = world["changes"]
    flash, world["flash"] = world["flash"], None
    return templates.TemplateResponse(request, name, {
        "L": lambda key: label(key, changes), "I": lambda key: element_id(key, changes),
        "renamed": "rename" in changes, "moved": "move" in changes, "added": "add" in changes,
        "flash": flash, "data": world["data"], **ctx})


def go(request: Request, url: str, text: str, kind: str = "status"):
    request.state.world["flash"] = {"kind": kind, "text": text}
    return RedirectResponse(url, status_code=303)


def data(request):
    return request.state.world["data"]


def find(items, key, value):
    for item in items:
        if item[key] == value:
            return item
    raise HTTPException(404)


def matching(items, q, *fields):
    q = (q or "").strip().lower()
    return [i for i in items if not q or any(q in str(i[f]).lower() for f in fields)]


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return page(request, "index.html")


# ---- shop -----------------------------------------------------------------------

@app.get("/shop", response_class=HTMLResponse)
def shop(request: Request, q: str = ""):
    return page(request, "shop_home.html", q=q, products=matching(data(request)["products"], q, "name"))


@app.get("/shop/product/{pid}", response_class=HTMLResponse)
def shop_product(request: Request, pid: int):
    return page(request, "shop_product.html", p=find(data(request)["products"], "id", pid))


@app.post("/shop/product/{pid}/add")
def shop_add(request: Request, pid: int, qty: int = Form(1)):
    product = find(data(request)["products"], "id", pid)
    if not 1 <= qty <= 20:
        return go(request, f"/shop/product/{pid}", "Choose between 1 and 20", "alert")
    cart = data(request)["cart"]
    for line in cart:
        if line["product"] == product["name"]:
            line["qty"] += qty
            break
    else:
        cart.append({"product": product["name"], "qty": qty, "price": product["price"]})
    return go(request, "/shop/cart", f"Added {qty} × {product['name']}")


@app.post("/shop/product/{pid}/wish")
def shop_wish(request: Request, pid: int):
    product = find(data(request)["products"], "id", pid)
    if product["name"] not in data(request)["wishlist"]:
        data(request)["wishlist"].append(product["name"])
    return go(request, f"/shop/product/{pid}", f"Saved {product['name']}")


@app.post("/shop/product/{pid}/review")
def shop_review(request: Request, pid: int, rating: int = Form(...), review: str = Form("")):
    product = find(data(request)["products"], "id", pid)
    if not review.strip():
        return go(request, f"/shop/product/{pid}", "Write a few words first", "alert")
    data(request)["reviews"].append({"product": product["name"], "rating": rating, "text": review.strip()})
    return go(request, f"/shop/product/{pid}", "Thanks for the review")


@app.get("/shop/cart", response_class=HTMLResponse)
def shop_cart(request: Request):
    total = sum(l["qty"] * l["price"] for l in data(request)["cart"])
    return page(request, "shop_cart.html", total=total)


@app.post("/shop/cart/coupon")
def shop_coupon(request: Request, code: str = Form("")):
    code = code.strip().upper()
    if code not in COUPONS:
        return go(request, "/shop/cart", "That code is not valid", "alert")
    data(request)["coupon"] = code
    return go(request, "/shop/cart", f"Code {code} is active")


@app.get("/shop/checkout", response_class=HTMLResponse)
def shop_checkout(request: Request):
    return page(request, "shop_checkout.html", shipping=SHIPPING)


@app.post("/shop/checkout")
def shop_order(request: Request, name: str = Form(""), address: str = Form(""), shipping: str = Form("Standard")):
    d = data(request)
    if not d["cart"]:
        return go(request, "/shop/cart", "There is nothing to order yet", "alert")
    if not name.strip() or not address.strip():
        return go(request, "/shop/checkout", "Fill in who and where", "alert")
    order = {"id": 5000 + len(d["orders"]) + 1, "name": name.strip(), "address": address.strip(), "shipping": shipping,
             "items": [{"product": l["product"], "qty": l["qty"]} for l in d["cart"]], "coupon": d["coupon"]}
    d["orders"].append(order)
    d["cart"], d["coupon"] = [], None
    return go(request, f"/shop/order/{order['id']}", "Order received")


@app.get("/shop/order/{oid}", response_class=HTMLResponse)
def shop_done(request: Request, oid: int):
    return page(request, "shop_order.html", order=find(data(request)["orders"], "id", oid))


@app.post("/shop/subscribe")
def shop_subscribe(request: Request, email: str = Form("")):
    if "@" not in email:
        return go(request, "/shop", "That email looks wrong", "alert")
    data(request)["subscribers"].append(email.strip())
    return go(request, "/shop", f"{email.strip()} is on the list")


# ---- invoices -------------------------------------------------------------------

@app.get("/invoices", response_class=HTMLResponse)
def invoices(request: Request, q: str = ""):
    items = data(request)["invoices"]
    owed = sum(i["amount"] for i in items if i["status"] == "Open")
    return page(request, "inv_home.html", q=q, owed=owed, invoices=matching(items, q, "id", "client"))


@app.get("/invoices/new", response_class=HTMLResponse)
def invoice_new(request: Request):
    return page(request, "inv_new.html")


@app.post("/invoices/new")
def invoice_create(request: Request, client: str = Form(""), amount: str = Form(""), due: str = Form("")):
    try:
        value = round(float(amount.replace(",", "")), 2)
    except ValueError:
        value = 0
    if not client.strip() or value <= 0 or not due:
        return go(request, "/invoices/new", "Client, amount and date are required", "alert")
    items = data(request)["invoices"]
    inv = {"id": f"INV-{1001 + len(items)}", "client": client.strip(), "amount": value, "due": due, "status": "Open"}
    items.append(inv)
    return go(request, f"/invoices/{inv['id']}", f"{inv['id']} created for {inv['client']}")


@app.get("/invoices/{iid}", response_class=HTMLResponse)
def invoice_detail(request: Request, iid: str):
    d = data(request)
    return page(request, "inv_detail.html", inv=find(d["invoices"], "id", iid),
                notes=[n for n in d["notes"] if n["invoice"] == iid])


@app.get("/invoices/{iid}/csv")
def invoice_csv(request: Request, iid: str):
    inv = find(data(request)["invoices"], "id", iid)
    data(request)["downloads"].append(iid)
    return PlainTextResponse(",".join(inv) + "\n" + ",".join(map(str, inv.values())) + "\n",
                             headers={"Content-Disposition": f'attachment; filename="{iid}.csv"'})


@app.post("/invoices/{iid}/{action}")
def invoice_action(request: Request, iid: str, action: str, note: str = Form(""), reason: str = Form("")):
    d = data(request)
    inv = find(d["invoices"], "id", iid)
    url = f"/invoices/{iid}"
    if action == "paid":
        inv["status"] = "Paid"
        return go(request, url, f"{iid} is settled")
    if action == "remind":
        d["reminders"].append(iid)
        return go(request, url, f"{inv['client']} was notified about {iid}")
    if action == "note":
        if not note.strip():
            return go(request, url, "The text is empty", "alert")
        d["notes"].append({"invoice": iid, "text": note.strip()})
        return go(request, url, f"Saved on {iid}")
    if action == "void":
        if not reason.strip():
            return go(request, url, "Say why first", "alert")
        inv["status"], inv["reason"] = "Void", reason.strip()
        return go(request, url, f"{iid} is now void")
    raise HTTPException(404)


# ---- crm ------------------------------------------------------------------------

@app.get("/crm", response_class=HTMLResponse)
def crm(request: Request, q: str = ""):
    return page(request, "crm_home.html", q=q, contacts=matching(data(request)["contacts"], q, "name", "company"))


@app.get("/crm/new", response_class=HTMLResponse)
def crm_new(request: Request):
    return page(request, "crm_new.html")


@app.post("/crm/new")
def crm_create(request: Request, name: str = Form(""), email: str = Form(""), company: str = Form("")):
    if not name.strip() or "@" not in email:
        return go(request, "/crm/new", "A name and a valid email are required", "alert")
    items = data(request)["contacts"]
    contact = {"id": max(c["id"] for c in items) + 1, "name": name.strip(), "email": email.strip(),
               "company": company.strip(), "stage": "Lead", "owner": "Sam"}
    items.append(contact)
    return go(request, f"/crm/{contact['id']}", f"{contact['name']} was added")


@app.get("/crm/{cid}", response_class=HTMLResponse)
def crm_detail(request: Request, cid: int):
    d = data(request)
    c = find(d["contacts"], "id", cid)
    return page(request, "crm_detail.html", c=c, stages=STAGES, owners=OWNERS,
                calls=[x for x in d["calls"] if x["contact"] == c["name"]])


@app.post("/crm/{cid}/{action}")
def crm_action(request: Request, cid: int, action: str, email: str = Form(""), stage: str = Form(""),
               owner: str = Form(""), notes: str = Form("")):
    d = data(request)
    c = find(d["contacts"], "id", cid)
    url = f"/crm/{cid}"
    if action == "email":
        if "@" not in email:
            return go(request, url, "That email looks wrong", "alert")
        c["email"] = email.strip()
        return go(request, url, f"{c['name']} now uses {c['email']}")
    if action == "stage" and stage in STAGES:
        c["stage"] = stage
        return go(request, url, f"{c['name']} is at {stage}")
    if action == "owner" and owner in OWNERS:
        c["owner"] = owner
        return go(request, url, f"{c['name']} belongs to {owner}")
    if action == "call":
        if not notes.strip():
            return go(request, url, "The text is empty", "alert")
        d["calls"].append({"contact": c["name"], "notes": notes.strip()})
        return go(request, url, f"Call with {c['name']} recorded")
    if action == "archive":
        d["contacts"].remove(c)
        return go(request, "/crm", f"{c['name']} is gone")
    raise HTTPException(404)
