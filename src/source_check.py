"""Gets the text out of the file, and checks the AI's answer against that text.

A passed check means "these words are in the RFQ". It does not mean the value is right.
"""
import io
import re
import unicodedata
from datetime import datetime

from pypdf import PdfReader

from src.schema import NOTE_ONLY, RULES, RFQ, Item, Rule, Settings, Term, whole

MAX_MB, MAX_CHARACTERS, MAX_PAGES = 5, 200_000, 100


class InputError(Exception):
    """The file or text cannot be used. The message is shown to the buyer."""


# ---------- text ----------

def read_file(name, data):
    """Returns the text, and the numbers of the pages that had no text."""
    kind = name.lower().rsplit(".", 1)[-1]
    if kind not in ("pdf", "txt"):
        raise InputError(f"{name} is not a PDF or text file. Upload a PDF or .txt file, or paste the RFQ below.")
    size = len(data) / 1024 / 1024
    if size > MAX_MB:
        raise InputError(f"{name} is {size:.1f} MB. The limit is {MAX_MB} MB. Paste the RFQ below instead.")
    pages = [data]
    if kind == "txt":
        try:
            pages = [data.decode("utf-8-sig")]
        except UnicodeDecodeError:
            raise InputError("This file could not be opened. Paste the RFQ below instead.") from None
    else:
        try:
            reader = PdfReader(io.BytesIO(data))
            count = len(reader.pages)
            pages = [p.extract_text() or "" for p in reader.pages] if count <= MAX_PAGES else []
        except Exception:  # pypdf raises many kinds of error for a damaged or locked file
            raise InputError("This PDF could not be opened. Paste the RFQ below instead.") from None
        if count > MAX_PAGES:
            raise InputError(f"This RFQ is too long to read ({count} pages, the limit is {MAX_PAGES}). Paste only the RFQ part.")
    if not any(p.strip() for p in pages):
        raise InputError(f"No text found in {name}. It may be a scanned image. Paste the RFQ below instead.")
    text = "\n".join(pages)
    check_length(text)
    return text, [n for n, p in enumerate(pages, 1) if not p.strip()]


def check_length(text):
    if len(text) > MAX_CHARACTERS:
        raise InputError(f"This RFQ is too long to read ({len(text):,} characters, the limit is {MAX_CHARACTERS:,}). Paste only the RFQ part.")


# ---------- comparing ----------

_WORD = re.compile(r"\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?|[^\W\d_]+")


def words(text):
    """Words and whole numbers only: 1,00,000 is one number, and 1.5 is not 5."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return [w.replace(",", "") for w in _WORD.findall(text)]


def _forms(text):
    # A hyphen at a line end may split a word (fit-/tings) or belong there (22320-/EK), so try both.
    return {" " + " ".join(words(t)) + " " for t in (text, re.sub(r"[-\u2010\u00ad]\s*\n\s*", "", text))}


def contains(text, quote):
    return bool(quote and words(quote)) and any(q in t for q in _forms(quote) for t in _forms(text))


def _tidy(value):
    """One line, for the form. A PDF breaks lines in the middle of a value."""
    return " ".join((value or "").split())


def _numbers(text):
    return [float(w) for w in words(text) if w[0].isdigit()]


# ---------- the answer ----------

def _item(number, a, text):
    quotes = [q for q in a["quotes"] if contains(text, q)]
    item = Item(id=str(number), name=_tidy(a["name"]), quotes=quotes)
    inside = lambda value: any(contains(q, value) for q in quotes)

    for value in a["must_match"]:
        (item.must_match if inside(value) else item.removed).append(_tidy(value))
    if a["makes"] and all(inside(m) for m in a["makes"]):
        item.makes, item.makes_state = [_tidy(m) for m in a["makes"]], "listed"
    elif a["makes"] or not quotes:
        item.makes_state = "not_verified"
    if a["unit"] and inside(a["unit"]):
        item.unit = _tidy(a["unit"])

    written, found = a["quantity_text"] or "", _numbers(a["quantity_text"] or "")
    # Without its unit, a number that is part of the specification (22320 EK) is not a quantity.
    in_spec = found and found[0] in _numbers(" ".join([a["name"], *a["must_match"]]))
    if inside(written) and len(found) == 1 and (contains(written, item.unit) or not (in_spec or re.search(r"[^\W\d_]", written))):
        item.quantity = whole(found[0])
    else:
        item.reason = "number_missing" if quotes else "quote_missing"
    return item


def _limit_rule(key, a, text):
    info, quote = RULES[key], a["quote"] or ""
    rule = Rule(action=info.start)
    if not quote and a["limit"] is None:
        rule.status = "not_stated"
        return rule
    if not contains(text, quote):
        rule.reason = "quote_missing"
    else:
        rule.quotes = [quote.strip()]
        if a["problem"] != "none":
            rule.reason = a["problem"]
        elif a["limit"] is None or a["limit"] not in _numbers(quote):
            rule.reason = "number_missing"
        elif key != "gst" and not {"day", "days"} & set(words(quote)):
            rule.reason = "not_days"
        elif a["limit"] < info.lowest or (key != "gst" and whole(float(a["limit"])) != int(a["limit"])):
            rule.reason = "number_missing"
        else:
            rule.limit = whole(float(a["limit"]))
            return rule
    rule.status = "not_verified"
    return rule


def _stated_rule(key, a, text):
    info = RULES[key]
    if a["stated"] == "not_stated":
        return Rule(status="not_stated", action=info.unstated)
    if not contains(text, a["quote"] or ""):
        # The items are the specification, so that rule always has a starting choice.
        return Rule(status="not_verified", reason="quote_missing", action=info.start if key == "specification" else None)
    return Rule(quotes=[a["quote"].strip()], action=info.start if a["stated"] == "yes" else NOTE_ONLY)


def _firm_price(firm, currency, text):
    """Two facts in one row: is the price firm, and is it in INR."""
    rule = _stated_rule("firm_price", firm, text)
    code = (currency["code"] or "").strip().upper()
    if firm["stated"] != "not_stated" and rule.status == "ok":
        rule.firm = firm["stated"] == "yes"
    if not code:
        return rule
    if not contains(text, currency["quote"] or ""):
        return Rule(status="not_verified", reason="quote_missing")
    quote = currency["quote"].strip()
    if not any(contains(q, quote) for q in rule.quotes):
        rule.quotes = [q for q in rule.quotes if not contains(quote, q)] + [quote]
    rule.currency = code
    if code != "INR":
        rule.status, rule.reason, rule.action = "not_verified", "other_currency", None
    elif rule.status == "not_stated":
        rule.status, rule.action = "ok", RULES["firm_price"].start
    return rule


def check_answer(a, text, missing_pages=(), read_by=None, levels=None):
    """Builds the form from the AI's answer. Whatever cannot be found in the text is left blank."""
    number = _tidy(a["rfq_number"])
    known = contains(text, number)
    split, split_ok = a["split"], contains(text, a["split"]["quote"] or "")
    items = [_item(n, i, text) for n, i in enumerate(a["items"], 1)]
    rfq = RFQ(
        name=_tidy(a["name"]), name_by_ai=True, description=a["description"].strip(), description_by_ai=True,
        number=number if known else "", number_reason="quote_missing" if number and not known else "",
        items=items, next_item=len(items) + 1,
        rules={
            "delivery": _limit_rule("delivery", a["delivery"], text),
            "validity": _limit_rule("validity", a["validity"], text),
            "payment": _limit_rule("payment", a["payment"], text),
            "firm_price": _firm_price(a["firm_price"], a["currency"], text),
            "specification": _stated_rule("specification", a["specification"], text),
            "freight": _stated_rule("freight", a["freight"], text),
            "gst": _limit_rule("gst", a["gst"], text),
        },
        settings=Settings(
            split="no" if split["stated"] == "not_stated" else split["stated"] if split_ok else None,
            split_quote=split["quote"].strip() if split_ok else ""),
        other_terms=[Term(text=t["text"], quote=t["quote"] if contains(text, t["quote"]) else "", verified=contains(text, t["quote"])) for t in a["other_terms"]],
        pages_without_text=list(missing_pages),
        read_by=read_by or {"time": datetime.now().isoformat(timespec="seconds")},
    )
    for key, level in (levels or {}).items():
        rule = rfq.rules[key]
        # Only a rule still at its usual level: not one that is off, unclear, or the opposite in the RFQ.
        opposite = key in ("firm_price", "specification", "freight") and a[key]["stated"] == "no"
        if rule.action == RULES[key].start and not opposite:
            rule.action = level
    return rfq
