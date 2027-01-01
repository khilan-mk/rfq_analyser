"""What the reply reader returns for the five sample replies. Written by hand, so the tests need no AI."""
import json
from datetime import date
from pathlib import Path

from src import reply, reply_files, schema

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 11, 16)
BENCHMARK = json.loads((ROOT / "benchmark/replies.json").read_text(encoding="utf-8"))
SCAN_TEXT = """SUNRISE ENGINEERING WORKS
Quotation no. SE/114/26 Date: 11 Nov 2026
1 Hydraulic hose assy 1in x 2m 120 3,99O 4,78,800
2 Bearing 22320 EK (NSK) 40 13,950 5,58,000
3 Grease Li complex EP2 18kg 60 9,650 5,79,000
TOTAL (excl GST) : 15,61,800
GST 18% extra. Freight included.
Delivery: 5 weeks from PO. Validity: 30 days.
Payment: 30 days. Authorised signatory (stamp)"""


def benchmark_rfq():
    return schema.RFQ.model_validate_json((ROOT / "benchmark/rfq.json").read_text(encoding="utf-8"))


def price(amount, quote=None, **over):
    return {"amount": amount, "quote": quote or amount, "per": "item", "pack_size": None, "measure_per_item": None, "measure_unit": None, "measure_quote": None,
            "quantity": None, "line_total": None, "gst": "not_stated", "gst_quote": None} | over


def item(n, offered, checks, cost, make=None, status="quoted"):
    """checks: one (result, quote) for the name and for each must-match value, in the RFQ's order."""
    return {"item": str(n), "status": status, "offered": offered, "make": make, "price": cost,
            "checks": [{"id": f"{n}.{k}", "result": r, "quote": q} for k, (r, q) in enumerate(checks)]}


def terms(supplier, day, delivery, validity, credit, freight_words, gst="GST 18% extra", **over):
    return {"supplier": supplier, "quote_date": day,
            "delivery": {"number": delivery[0], "unit": delivery[1], "start": "as_asked", "quote": delivery[2]},
            "validity": {"number": validity[0], "unit": "days", "start": "as_asked", "quote": validity[1]},
            "payment": {"kind": "credit", "days": credit[0], "advance_percent": None, "quote": credit[1]},
            "firm_price": {"stated": "not_stated", "quote": None},
            "freight": {"stated": "included", "percent": None, "estimate": False, "quote": freight_words},
            "gst": {"stated": "extra", "rate": 18, "quote": gst}, "currency": {"code": "INR", "quote": None},
            "total": {"amount": None, "quote": None}, "other": []} | over


SAME = "same"
HOSE = '1" x 2 m'
ANSWERS = {
    "Apex": terms("Apex Industrial Supplies", "12 Nov 2026", (18, "days", "18 days from PO"), (45, "Validity: 45 days"), (30, "30 days from receipt"), "Freight: included",
        total={"amount": "16,18,000", "quote": "Total (excl. GST): Rs 16,18,000"}, items=[
        item(1, 'Hydraulic hose assy 1" x 2 m', [(SAME, "Hydraulic hose assy"), (SAME, HOSE), (SAME, HOSE), ("not_mentioned", None)], price("3,850", quantity=120, line_total="4,62,000")),
        item(2, "SKF 22320 EK", [(SAME, "SKF 22320 EK"), (SAME, "SKF 22320 EK"), (SAME, "22320 EK")], price("14,200", quantity=40, line_total="5,68,000"), "SKF"),
        item(3, "Lithium complex EP2 grease 18 kg", [(SAME, "Lithium complex EP2 grease"), (SAME, "EP2"), (SAME, "18 kg")], price("9,800", quantity=60, line_total="5,88,000"))]),
    "Bharat": terms("Bharat Bearings and Hose Co.", "12 Nov 2026", (15, "days", "Can deliver in 15 days"), (7, "Prices valid for 7 days only"), (30, "Payment 30 days"), "",
        freight={"stated": "extra", "percent": 3, "estimate": True, "quote": "freight extra at actuals (approx 3% of basic)"}, items=[
        item(1, "Hose assembly 1 inch, 2 metre assembly", [(SAME, "Hose assembly"), (SAME, "1 inch"), (SAME, "2 metre assembly"), ("not_mentioned", None)],
             price("1,950", "Rs 1,950 per metre", per="measure", measure_per_item=2, measure_unit="metre", measure_quote="2 metre assembly")),
        item(2, "FAG 22320 EK", [(SAME, "FAG 22320 EK bearings"), (SAME, "22320 EK"), (SAME, "22320 EK")], price("1,38,000", "Rs 1,38,000 per 10 pcs", per="pack", pack_size=10), "FAG"),
        item(3, "Grease lithium EP 2, 18kg pail", [("unclear", "Grease lithium EP 2"), (SAME, "EP 2"), (SAME, "18kg pail")], price("9,400", "Rs 9,400 per pail"))]),
    "Kalinga": terms("Kalinga Traders", "13 Nov 2026", (20, "days", "Delivery 20 days"), (30, "Validity 30 days"), (30, "Payment 30 days"), "FOR destination", "GST 18% extra where not included", items=[
        item(1, 'Hydraulic hose assembly 1" x 2 m', [(SAME, "Hydraulic hose assembly"), (SAME, HOSE), (SAME, HOSE), ("not_mentioned", None)], price("3,700", quantity=120, gst="extra", gst_quote="excl. GST")),
        item(2, "SKF 22320 EK", [(SAME, "SKF 22320 EK"), (SAME, "22320 EK"), (SAME, "22320 EK")], price("14,750", quantity=40, gst="included", gst_quote="incl. GST"), "SKF"),
        item(3, "Item 3 we do not deal in", [], price(None), status="declined")]),
    "Sunrise": terms("SUNRISE ENGINEERING WORKS", "11 Nov 2026", (5, "weeks", "5 weeks from PO"), (30, "Validity: 30 days"), (30, "Payment: 30 days"), "Freight included",
        total={"amount": "15,61,800", "quote": "TOTAL (excl GST) : 15,61,800"}, items=[
        item(1, "Hydraulic hose assy 1in x 2m", [(SAME, "Hydraulic hose assy"), (SAME, "1in"), (SAME, "2m"), ("not_mentioned", None)], price("3,99O", quantity=120, line_total="4,78,800")),
        item(2, "Bearing 22320 EK (NSK)", [(SAME, "Bearing 22320 EK (NSK)"), (SAME, "22320 EK"), (SAME, "22320 EK")], price("13,950", quantity=40, line_total="5,58,000"), "NSK"),
        item(3, "Grease Li complex EP2 18kg", [(SAME, "Grease Li complex EP2"), (SAME, "EP2"), (SAME, "18kg")], price("9,650", quantity=60, line_total="5,79,000"))]),
    "Meridian": terms("Meridian Supply Co.", "14 Nov 2026", (14, "days", "Delivery 14 days"), (60, "Validity 60 days"), (None, ""), "Freight included",
        payment={"kind": "advance", "days": None, "advance_percent": 100, "quote": "Payment terms: 100% advance against proforma invoice"},
        firm_price={"stated": "no", "quote": "Prices subject to revision on PO date"}, items=[
        item(1, 'Hydraulic hose assembly 1" x 2 m', [(SAME, "Hydraulic hose assembly"), (SAME, HOSE), (SAME, HOSE), ("not_mentioned", None)], price("3,600", "Rs 3,600 each")),
        item(2, "22320 CC/W33 of TQ make", [(SAME, "Bearing"), ("different", "22320 CC/W33"), ("different", "22320 CC/W33")], price("9,900", "Rs 9,900 each"), "TQ"),
        item(3, "Lithium EP grease 18 kg pail, NLGI 3", [("unclear", "Lithium EP grease"), ("different", "NLGI 3"), (SAME, "18 kg pail")], price("8,700", "Rs 8,700 each"))]),
}


def sample(supplier):
    """The text of a sample reply, as the reader sees it."""
    folder = ROOT / "samples/replies"
    files = reply_files.read_files([(n, (folder / n).read_bytes()) for n in BENCHMARK[supplier]["files"]])
    return reply_files.join(files, [SCAN_TEXT] * len(files.pictures)), files


def make_reply(rfq, supplier, number, answer=None, text=None, **over):
    source, files = sample(supplier)
    text = text or source
    return reply.Reply(number=number, state="read", files=BENCHMARK[supplier]["files"], how=files.how, picture=bool(files.pictures), text=text,
                       answer=reply.check_reply(answer or ANSWERS[supplier], text, rfq), **over)


def five(rfq, **over):
    return [make_reply(rfq, s, n, **over) for n, s in enumerate(ANSWERS, 1)]
