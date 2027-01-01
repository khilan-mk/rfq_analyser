"""One supplier reply: what is stored, what the reader is asked, and the check of its answer against the text."""
import json
import uuid
from typing import Literal

from pydantic import BaseModel, Field

from src.source_check import _numbers, _tidy, contains


class Reply(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    number: int = 0
    state: Literal["waiting", "reading", "read", "failed"] = "waiting"
    message: str = ""               # why it could not be read
    files: list[str] = []
    how: str = ""
    picture: bool = False
    text: str = ""
    answer: dict = {}               # as written by the supplier, checked against the text
    edits: dict[str, str | int | float] = {}    # the buyer's own values: price.<item>, gst.<item>, delivery, validity, supplier
    accepted: list[str] = []        # open points the buyer accepted
    checked: bool = False           # the buyer accepted the values
    comment: str = ""
    removed: bool = False
    read_by: dict[str, str] = {}


def requirements(item):
    return [item.name, *item.must_match]


def reader_text(rfq, text):
    """What the reader gets. It is not told the limits or the approved makes, so it cannot lean towards them."""
    items = [{"item": i.id, "requirements": [{"id": f"{i.id}.{n}", "text": r} for n, r in enumerate(requirements(i))]} for i in rfq.items]
    return f"RFQ ITEMS\n{json.dumps(items, ensure_ascii=False)}\nSUPPLIER REPLY\n{text}"


def check_reply(a, text, rfq):
    """Marks every value with ok: its quote is in the reply. Nothing is dropped, so the buyer sees what failed."""
    def quoted(part):
        return part | {"ok": contains(text, part.get("quote") or "")}

    def item(rfq_item, entry):
        price = quoted(entry["price"])
        price["ok"] = price["ok"] and contains(price["quote"], price["amount"] or "")
        price["gst_ok"] = contains(text, price["gst_quote"] or "")
        price["measure_ok"] = contains(text, price["measure_quote"] or "")
        if price["quantity"] not in _numbers(text):
            price["quantity"] = None
        asked = {f"{rfq_item.id}.{n}": r for n, r in enumerate(requirements(rfq_item))}
        make = _tidy(entry["make"])
        return {"status": entry["status"], "offered": _tidy(entry["offered"]), "make": make, "make_ok": contains(text, make), "price": price,
                "checks": {asked[c["id"]]: quoted(c) for c in entry["checks"] if c["id"] in asked}}

    items = {}
    for rfq_item in rfq.items:
        entries = [e for e in a["items"] if e["item"] == rfq_item.id]
        if entries:
            items[rfq_item.id] = item(rfq_item, entries[0]) | {"offers": len(entries)}
    supplier = _tidy(a["supplier"])
    return {"supplier": supplier if contains(text, supplier) else "", "quote_date": _tidy(a["quote_date"]) if contains(text, a["quote_date"] or "") else "", "items": items,
            "other": [quoted(o) for o in a["other"]]} | {k: quoted(a[k]) for k in ("delivery", "validity", "payment", "firm_price", "freight", "gst", "currency", "total")}
