"""Every visible label on the demo sites: key -> (original, after a "rename" change)."""

LABELS = {
    # shop
    "shop.home": ("Shop", "Store"),
    "shop.cart": ("Cart", "Basket"),
    "shop.search": ("Search products", "What are you looking for?"),
    "shop.search_btn": ("Search", "Find"),
    "shop.price": ("Price", "Cost"),
    "shop.qty": ("Quantity", "How many"),
    "shop.add": ("Add to cart", "Put in basket"),
    "shop.wish": ("Save to wishlist", "Keep for later"),
    "shop.rating": ("Rating", "Stars"),
    "shop.review": ("Your review", "Tell others what you think"),
    "shop.review_btn": ("Post review", "Share review"),
    "shop.coupon": ("Coupon code", "Promo code"),
    "shop.coupon_btn": ("Apply", "Redeem"),
    "shop.checkout": ("Checkout", "Proceed to delivery"),
    "shop.name": ("Full name", "Recipient"),
    "shop.address": ("Address", "Where to send it"),
    "shop.shipping": ("Shipping", "Delivery speed"),
    "shop.place": ("Place order", "Confirm purchase"),
    "shop.news": ("Newsletter email", "Where should we write to you?"),
    "shop.news_btn": ("Subscribe", "Sign me up"),
    # invoices
    "inv.home": ("Invoices", "Bills"),
    "inv.search": ("Search invoices", "Find a bill"),
    "inv.search_btn": ("Search", "Go"),
    "inv.outstanding": ("Outstanding total", "Still owed"),
    "inv.new": ("New invoice", "Start a bill"),
    "inv.client": ("Client", "Bill to"),
    "inv.amount": ("Amount", "Total due"),
    "inv.due": ("Due date", "Pay by"),
    "inv.create": ("Create invoice", "Save bill"),
    "inv.paid": ("Mark as paid", "Record payment"),
    "inv.remind": ("Send reminder", "Nudge client"),
    "inv.download": ("Download CSV", "Export file"),
    "inv.note": ("Note", "Internal comment"),
    "inv.note_btn": ("Add note", "Save comment"),
    "inv.reason": ("Reason", "Why?"),
    "inv.void": ("Void invoice", "Cancel bill"),
    # crm
    "crm.home": ("Contacts", "People"),
    "crm.search": ("Search contacts", "Find people"),
    "crm.search_btn": ("Search", "Look up"),
    "crm.new": ("Add contact", "New person"),
    "crm.name": ("Name", "Person"),
    "crm.email": ("Email", "Work email"),
    "crm.company": ("Company", "Organisation"),
    "crm.create": ("Save contact", "Create person"),
    "crm.update": ("Save changes", "Update details"),
    "crm.stage": ("Deal stage", "Pipeline step"),
    "crm.stage_btn": ("Update stage", "Move deal"),
    "crm.notes": ("Call notes", "What was discussed"),
    "crm.log": ("Log call", "Save activity"),
    "crm.owner": ("Owner", "Account manager"),
    "crm.assign": ("Assign", "Hand over"),
    "crm.archive": ("Archive contact", "Remove from list"),
}

CHANGES = ("rename", "move", "add")


def label(key: str, changes) -> str:
    return LABELS[key][1 if "rename" in changes else 0]


def element_id(key: str, changes) -> str:
    """Buttons and links get new ids when renamed. Form fields keep theirs, because
    real backends usually depend on field names."""
    slug = key.replace(".", "-").replace("_", "-")
    is_field = key.split(".")[1] in {
        "search", "qty", "rating", "review", "coupon", "name", "address", "shipping", "news",
        "client", "amount", "due", "note", "reason", "email", "company", "stage", "notes", "owner",
    }
    return slug if is_field or "rename" not in changes else "v2-" + slug[::-1]
