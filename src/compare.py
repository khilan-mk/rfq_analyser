"""Converts the prices, applies the saved rules, and builds the three sheets. Plain code: no AI, no guessing."""
import re
from collections import Counter
from datetime import date, datetime, timedelta
from statistics import median
from typing import NamedTuple

from src.reply import requirements
from src.schema import CONFIRM as CONFIRM_FIRST, DO_NOT_CHECK, NOT_QUALIFIED, NOTE_ONLY, _plural, whole
from src.source_check import _numbers, contains

FAIL, CONFIRM, WARNING, NOTE, NO_QUOTE, ACCEPTED = LEVELS = ["Fail", "Confirm", "Warning", "Note", "No quote", "Accepted"]
LEVEL_OF = {NOT_QUALIFIED: FAIL, CONFIRM_FIRST: CONFIRM, NOTE_ONLY: NOTE, DO_NOT_CHECK: None}
QUALIFIED, OPEN, OUT = "Qualified", "Confirm", "Not qualified"
DAYS = {"days": 1, "weeks": 7, "months": 30}


# ---------- numbers ----------

def amount(written):
    """The number as written, and whether letters were read as digits. None if it is not one plain number."""
    text = re.sub(r"^(rs\.?|inr|\u20b9)\s*|\s*/-$", "", (written or "").strip(), flags=re.I)
    if not re.fullmatch(r"[\dOolI][\d,OolI]*(\.\d+)?", text) or not re.search(r"\d", text):
        return None, False
    digits = text.translate(str.maketrans("OolI", "0011"))
    if "," in digits and not re.fullmatch(r"\d{1,3}(,\d{2,3})*,\d{3}(\.\d+)?", digits):
        return None, False      # 3,99 has lost a digit
    return whole(float(digits.replace(",", ""))), digits != text


def inr(number):
    """1618000 as 16,18,000."""
    if number is None:
        return ""
    head, _, cents = f"{number:.2f}".partition(".")
    if len(head) > 3:
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head[:-3]) + "," + head[-3:]
    return head + ("." + cents if cents != "00" else "")


def day(written):
    """A date as written. Day before month, as in India."""
    text = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", written or "").replace(",", " ")
    for form in ("%d %b %Y", "%d %B %Y", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d-%b-%Y", "%d %b %y", "%d/%m/%y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(" ".join(text.split()), form).date()
        except ValueError:
            pass


def show_day(d):
    return f"{d.day} {d:%b %Y}" if d else ""


# ---------- results ----------

class Issue(NamedTuple):
    supplier: str
    item: str           # item id, or "" for all items
    row: str            # the line on the check screen it belongs to
    level: str
    text: str
    words: str = ""
    about: str = ""     # "price", or "" for the product and the terms
    found: str = ""     # the level before the buyer resolved it
    resolved: bool = False
    reply: str = ""     # reply id

    @property
    def key(self):
        """Holds the facts, so an accepted point opens again when a fact or a limit changes."""
        return f"{self.item}|{self.text}"


def sort_issues(issues, by, rfq):
    """By "urgent" (open ones first), "supplier" or "item". The most urgent comes first inside each group."""
    order = {"": 0} | {i.id: n for n, i in enumerate(rfq.items, 1)}
    first = {"urgent": lambda i: 0, "supplier": lambda i: i.supplier, "item": lambda i: order[i.item]}[by]
    return sorted(issues, key=lambda i: (first(i), i.resolved, LEVELS.index(i.found)))


def _met(issues, otherwise):
    """What to say when nothing is open: a point the buyer let through is named, never hidden."""
    accepted = ". ".join(dict.fromkeys(i.text for i in issues if i.level == ACCEPTED))
    return f"Accepted by you: {accepted}" if accepted else otherwise


class Offer(NamedTuple):
    item: str
    offered: str
    written: str        # price as quoted
    price: float | None
    how: str            # the calculation
    status: str         # Yes, Confirm, No
    text: str
    matches: bool


class Supplier(NamedTuple):
    reply: object
    name: str
    short: str
    offers: list
    issues: list
    quote_date: date | None
    delivery: int | None
    validity: int | None
    valid_until: date | None
    payment: str
    firm: str
    freight: str
    matching: int
    qualified: int
    status: str
    note: str
    total: float | None
    total_note: str
    reason: str

    @property
    def code(self):
        return f"R-{self.reply.number:02}"


class Lowest(NamedTuple):
    item: object
    names: list         # the suppliers with the lowest qualified price
    price: float | None
    ask: list           # who must be settled first


class Result(NamedTuple):
    suppliers: list
    issues: list
    lowest: list
    undecided: int
    line: str


# ---------- one reply ----------

class _Reader:
    """Works through one reply and collects its issues."""

    def __init__(self, rfq, reply):
        self.rfq, self.reply, self.a, self.issues = rfq, reply, reply.answer, []

    def add(self, level, row, text, words="", item="", about=""):
        if level:
            issue = Issue("", item, row, level, text, " ".join((words or "").split()), about, level)
            resolved = issue.key in self.reply.accepted
            # only a failure or a question changes the result when it is resolved
            self.issues.append(issue._replace(resolved=resolved, level=ACCEPTED if resolved and level in (FAIL, CONFIRM) else level))

    def level(self, rule):
        return LEVEL_OF[self.rfq.rules[rule].action]

    def unstated(self, rule):
        """Silence is a question, never a failure."""
        return CONFIRM if self.level(rule) == FAIL else self.level(rule)

    # terms

    def days(self, rule):
        name, part = {"delivery": "Delivery", "validity": "Price validity"}[rule], self.a[rule]
        if rule in self.reply.edits:
            return self.reply.edits[rule]
        if part["unit"] == "not_stated" and not part["quote"]:
            self.add(self.unstated(rule), rule, f"{name} is not stated")
        elif part["unit"] not in DAYS or not part["ok"] or part["number"] not in _numbers(part["quote"]):
            self.add(self.unstated(rule), rule, f"{name} is not clear. Enter the days", part["quote"])
        else:
            if part["start"] == "other":
                self.add(self.unstated(rule), rule, f"{name} does not count from {'the PO' if rule == 'delivery' else 'the quote date'}", part["quote"])
            return whole(part["number"] * DAYS[part["unit"]])

    def terms(self):
        rules, a = self.rfq.rules, self.a
        delivery, validity = self.days("delivery"), self.days("validity")
        limit = rules["delivery"].limit
        if delivery is not None and limit is not None and delivery > limit:
            self.add(self.level("delivery"), "delivery", f"Delivery {delivery} days, limit {limit}", a["delivery"]["quote"])
        limit = rules["validity"].limit
        if validity is not None and limit is not None and validity < limit:
            self.add(self.level("validity"), "validity", f"Valid {validity} days, needs {limit}", a["validity"]["quote"])

        pay, limit, payment = a["payment"], rules["payment"].limit, ""
        value = pay["days"] if pay["kind"] == "credit" else pay["advance_percent"]
        if pay["kind"] == "not_stated":
            self.add(self.unstated("payment"), "payment", "Payment is not stated")
        elif pay["kind"] == "other" or not pay["ok"] or value not in _numbers(pay["quote"]):
            payment = pay["quote"] or ""
            self.add(self.unstated("payment"), "payment", "Payment is not clear", pay["quote"])
        elif pay["kind"] == "advance":
            payment = f"{whole(value)}% advance"
            self.add(self.level("payment"), "payment", f"{payment} payment", pay["quote"])
        else:
            payment = f"{whole(value)} days"
            if limit is not None and value < limit:
                self.add(self.level("payment"), "payment", f"Payment {payment}, needs {limit}", pay["quote"])

        firm = a["firm_price"]
        if firm["stated"] == "no":
            self.add(self.level("firm_price"), "firm_price", "Price is not firm", firm["quote"])
        elif firm["stated"] == "not_stated" or not firm["ok"]:
            self.add(self.unstated("firm_price"), "firm_price", "Firm price is not mentioned")

        freight, self.percent = a["freight"], 0
        shown = {"included": "Included", "extra": "Extra", "not_stated": "Not stated"}[freight["stated"]]
        if freight["stated"] == "extra":
            if freight["percent"] and freight["ok"] and freight["percent"] in _numbers(freight["quote"]):
                self.percent = freight["percent"]
                shown = f"Extra, {'approx ' * freight['estimate']}{self.percent:g}%. Added to prices"
                self.add(self.level("freight"), "freight", "Freight is extra, and an estimate" if freight["estimate"] else f"Freight is extra, {self.percent:g}%", freight["quote"])
            elif self.level("freight"):     # without freight the price cannot be compared, whatever the level
                self.add(CONFIRM, "freight", "Freight is extra, amount not stated", freight["quote"])
        elif freight["stated"] == "not_stated" or not freight["ok"]:
            self.add(self.unstated("freight"), "freight", "Freight is not stated", freight["quote"])

        gst, limit = a["gst"], rules["gst"].limit
        known = gst["ok"] and gst["rate"] in _numbers(gst["quote"])
        self.rate = limit if limit is not None else gst["rate"] if known else None
        if known and limit is not None and gst["rate"] != limit:
            self.add(self.level("gst"), "gst", f"GST {gst['rate']:g}%, RFQ says {limit:g}%", gst["quote"])

        self.currency = (a["currency"]["code"] or "INR").upper()
        if self.currency != "INR":
            self.add(CONFIRM, "currency", f"Prices are in {self.currency}, not INR", a["currency"]["quote"])
        for other in a["other"]:
            self.add(NOTE, "other", other["text"], other["quote"] if other["ok"] else "")
        firm_text = {"yes": "Firm", "no": "Not firm", "not_stated": "Not stated"}[firm["stated"]]
        return delivery, validity, payment, firm_text, shown

    # items

    def price(self, item, p):
        """Price for one item, before GST, delivered. And the calculation in words."""
        edits, row = self.reply.edits, f"item.{item.id}"
        add = lambda level, text, words=p["quote"]: self.add(level, row, text, words, item.id, "price")
        if f"price.{item.id}" in edits:
            return edits[f"price.{item.id}"], "Entered by you"
        if self.currency != "INR":
            return None, ""
        number, letters = amount(p["amount"])
        if number is None or not p["ok"]:
            add(CONFIRM, "Price could not be read. Enter it")
            return None, ""
        value, how = number, []
        if p["per"] == "pack" and p["pack_size"] and p["pack_size"] in _numbers(p["quote"]):
            value, how = number / p["pack_size"], [inr(number), f"/ {p['pack_size']:g}"]
        elif p["per"] == "measure" and p["measure_per_item"] and p["measure_ok"] and p["measure_per_item"] in _numbers(p["measure_quote"]):
            value, how = number * p["measure_per_item"], [inr(number), f"x {p['measure_per_item']:g} {p['measure_unit'] or ''}".strip() + "s" * (p["measure_per_item"] != 1 and not (p["measure_unit"] or "s").endswith("s"))]
        elif p["per"] != "item":
            add(CONFIRM, "Price is not for one item. Enter the price for one")
            return None, ""

        quantity = p["quantity"] or item.quantity
        if p["quantity"] and p["quantity"] != item.quantity:
            add(CONFIRM, f"Quoted for {p['quantity']:g}, RFQ needs {item.quantity:g}")
        line, _ = amount(p["line_total"])
        agrees = line is not None and abs(value * quantity - line) <= max(1, line * 0.0005)
        if line is not None and not agrees:
            add(CONFIRM, f"{inr(value)} x {quantity:g} is not {inr(line)}")
        if letters:
            add(WARNING if agrees else CONFIRM, "Letter O read as zero" if re.search("[Oo]", p["amount"]) else "Letter read as 1")
            if agrees:
                how = [f"{inr(line)} / {quantity:g} agrees"]

        choice = edits.get(f"gst.{item.id}")
        stated = p["gst"] if p["gst"] != "not_stated" and p["gst_ok"] else self.a["gst"]["stated"] if self.a["gst"]["ok"] else "not_stated"
        if not choice and stated != "extra":
            add(self.level("gst") if stated == "included" else self.unstated("gst"), f"Ask if \u20b9{inr(number)} includes GST", p["gst_quote"] or p["quote"])
        if (choice or stated) == "included":
            if self.rate is None:
                add(CONFIRM, "GST is included, but the rate is not known. Enter the price")
                return None, ""
            value, how = value / (1 + self.rate / 100), [*(how or [inr(number)]), f"/ {1 + self.rate / 100:g}"]
        if self.percent:
            value, how = value * (1 + self.percent / 100), [*(how or [inr(number)]), f"+ {self.percent:g}% freight"]
        return whole(round(value, 2)), " ".join(how)

    def specification(self, item, entry):
        """Compares what was read with each requirement. True if it is the right product and nothing is open."""
        wrong, level, before = False, self.level("specification"), len(self.issues)
        ask = CONFIRM if level in (FAIL, CONFIRM) else level
        add = lambda level, text, words="": self.add(level, f"item.{item.id}", text, words, item.id)
        found = {r: c for r, c in entry["checks"].items() if c["result"] != "not_mentioned"}
        described = any(found.get(r) and found[r]["result"] == "same" for r in item.must_match) or not item.must_match
        for need in requirements(item):
            check = entry["checks"].get(need)
            words = " ".join(((check or {}).get("quote") or "").split())
            if check is None:
                add(ask, f"\u201c{need}\u201d was not checked in this reply. Read it again")
            elif check["result"] == "not_mentioned":
                add(NOTE if described else ask, f"\u201c{need}\u201d is not mentioned")
            elif not check["ok"]:
                add(ask, f"Check \u201c{need}\u201d. The AI\u2019s quote is not in the reply")
            elif check["result"] == "different":
                wrong = True    # stays wrong when the buyer accepts it
                add(level, f"Offered \u201c{words}\u201d, needs \u201c{need}\u201d", words)
            elif check["result"] == "unclear" or _numbers(words) and set(_numbers(need)) - set(_numbers(words)):
                add(ask, f"\u201c{words}\u201d may not be \u201c{need}\u201d", words)
        if item.makes_state == "not_verified":
            add(ask, "The approved makes are not confirmed in RFQ config")
        elif item.makes and not entry["make"]:
            add(ask, "Make is not stated")
        elif item.makes and not any(contains(entry["make"], m) for m in item.makes):
            wrong = wrong or entry["make_ok"]
            add(level if entry["make_ok"] else ask, f"{entry['make']} is not an approved make", entry["make"])
        if entry["offers"] > 1:     # ponytail: the first offer is used. Give each its own row when suppliers really do this
            add(CONFIRM, f"{entry['offers']} offers for this item. Only the first is compared")
        return not wrong and not any(i.level in (FAIL, CONFIRM) for i in self.issues[before:])

    def items(self):
        for item in self.rfq.items:
            entry, row = self.a["items"].get(item.id), f"item.{item.id}"
            price = f"price.{item.id}" in self.reply.edits
            if not entry or entry["status"] == "declined" and not price:
                self.add(NO_QUOTE, row, "Not quoted", entry["offered"] if entry else "", item.id)
                yield item, entry, None, "", False
            else:
                matches = self.specification(item, entry)
                yield item, entry, *self.price(item, entry["price"]), matches

    def total(self, found):
        """The supplier's own total against the supplier's own lines, before any conversion."""
        stated, lines = amount(self.a["total"]["amount"])[0], 0
        if stated is None or not self.a["total"]["ok"]:
            return
        for item, entry, *_ in found:
            if entry and entry["status"] == "quoted":
                p = entry["price"]
                line = amount(p["line_total"])[0]
                unit = amount(p["amount"])[0]
                if line is None and (unit is None or p["per"] != "item"):
                    return      # the lines are not all known, so there is nothing to compare
                lines += line if line is not None else unit * (p["quantity"] or item.quantity)
        with_gst = lines * (1 + (self.rate or 0) / 100)
        if min(abs(stated - lines), abs(stated - with_gst)) > max(1, lines * 0.0005):
            self.add(CONFIRM, "total", f"Stated total {inr(stated)} does not match its lines, {inr(lines)}", self.a["total"]["quote"])


# ---------- all replies ----------

def _names(replies):
    """The first word of the name, unless another supplier has the same first word."""
    full = [r.edits.get("supplier") or r.answer.get("supplier") or f"Reply {r.number}" for r in replies]
    first = Counter(w for w in {(n.split()[0].lower(), n.lower()) for n in full} for w in [w[0]])
    neat = lambda n: n.title() if n.isupper() else n
    return [(neat(n), neat(n.split()[0]) if first[n.split()[0].lower()] == 1 and len(n.split()[0]) > 2 and not n.startswith("Reply ") else neat(n)) for n in full]


def _and(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def evaluate(rfq, replies, today=None):
    """Everything on the sheets, from the saved RFQ and the replies. Runs again on every change."""
    today, count = today or date.today(), len(rfq.items)
    read, pending = [r for r in replies if r.state == "read"], [r for r in replies if r.state != "read"]
    names, work = _names(read), []
    same = Counter(full.lower() for full, _ in names)
    for reply, (full, _) in zip(read, names):
        w = _Reader(rfq, reply)
        if full.startswith("Reply "):
            w.add(CONFIRM, "supplier", "The supplier\u2019s name was not found. Enter it")
        elif same[full.lower()] > 1:
            w.add(CONFIRM, "supplier", f"{same[full.lower()]} replies from this supplier. Remove the old one")
        if reply.picture and not reply.checked and rfq.settings.scanned == "wait":
            w.add(CONFIRM, "scan", "Not checked against the scan yet", "Scanned page")
        shown = w.terms()
        found = list(w.items())
        w.total(found)
        work.append((w, shown, found))
    for n, item in enumerate(rfq.items):    # a price for ten, without the words "per 10"
        prices = [found[n][2] for _, _, found in work]
        for (w, _, _), price in zip(work, prices):
            others = [p for p in prices if p]
            if price and len(others) > 2:
                others.remove(price)
                if not 1 / 3 < price / median(others) < 3:
                    w.add(CONFIRM, f"item.{item.id}", "Price is far from the other suppliers. Check what it is for", item=item.id, about="price")

    suppliers = [_supplier(rfq, w, shown, found, full, short, today) for (w, shown, found), (full, short) in zip(work, names)]
    unread = [f"Reply {r.number}" for r in pending]
    suppliers = _rank(suppliers, unread, count)
    lowest = [_lowest(item, n, suppliers, unread) for n, item in enumerate(rfq.items)] if rfq.settings.split == "yes" else []
    waiting = [s.short for s in suppliers if s.status == OPEN] + unread
    undecided = sum(bool(low.ask) for low in lowest) if lowest else int(bool(waiting))
    issues = [i._replace(supplier=s.short, reply=s.reply.id) for s in suppliers for i in s.issues]
    issues += [Issue(f"Reply {r.number}", "", "", CONFIRM, f"Could not be read. {r.message}", found=CONFIRM, reply=r.id) for r in pending if r.state == "failed"]
    return Result(suppliers, sort_issues(issues, "urgent", rfq), lowest, undecided, _line(replies, pending, lowest, undecided, waiting))


def _supplier(rfq, w, shown, found, full, short, today):
    delivery, validity, payment, firm, freight = shown
    start = day(w.a["quote_date"])
    until = start + timedelta(validity) if start and validity is not None else None
    if until and until < today:
        w.add(NOTE, "validity", f"Quote ended on {show_day(until)}. Ask for an extension", w.a["validity"]["quote"])
    everywhere = [i for i in w.issues if not i.item]
    offers = []
    for item, entry, price, how, matches in found:
        own = [i for i in w.issues if i.item == item.id]
        levels = {i.level for i in own + everywhere}
        status = "No" if levels & {FAIL, NO_QUOTE} else OPEN if CONFIRM in levels or price is None else "Yes"
        p = entry["price"] if entry else None
        text = ". ".join(dict.fromkeys(i.text for i in sorted(everywhere + own, key=lambda i: LEVELS.index(i.level)) if i.level in (FAIL, CONFIRM, NO_QUOTE)))
        written = " ".join((p["quote"] or p["amount"] or "").split()) if p and entry["status"] == "quoted" else entry["offered"] if entry else ""
        if p and p["gst"] == "included" and p["gst_quote"] and not contains(written, p["gst_quote"]):
            written += f", {p['gst_quote']}"
        offers.append(Offer(item.id, entry["offered"] if entry else "", written, price, how, status, text or _met(everywhere + own, "Meets every rule"), matches))
    yes, maybe = sum(o.status == "Yes" for o in offers), sum(o.status == OPEN for o in offers)
    needed = len(rfq.items) if rfq.settings.needed == "all" else min(rfq.settings.needed, len(rfq.items))
    status = QUALIFIED if yes >= needed else OPEN if yes + maybe >= needed else OUT
    priced = [(o.price, i.quantity) for o, i in zip(offers, rfq.items) if o.price is not None]
    reasons = []
    names = {i.id: i.name for i in rfq.items}
    for i in sorted(w.issues, key=lambda i: [FAIL, NO_QUOTE, CONFIRM, WARNING, NOTE, ACCEPTED].index(i.level)):
        if i.level in (FAIL, CONFIRM, NO_QUOTE):
            reasons.append(f"{names[i.item]} not quoted" if i.level == NO_QUOTE else i.text)
    to_confirm = sum(i.level == CONFIRM for i in w.issues)
    return Supplier(w.reply, full, short, offers, w.issues, start, delivery, validity, until, payment, firm, freight, sum(o.matches for o in offers), yes, status,
                    f"{to_confirm} to confirm" if to_confirm else "", whole(round(sum(p * q for p, q in priced), 2)) if priced else None,
                    f"{_plural(len(priced), 'item')} only" if 0 < len(priced) < len(offers) else "",
                    ". ".join(dict.fromkeys(reasons)) or _met(w.issues, f"Meets every rule on all {_plural(len(offers), 'item')}"))


def _rank(suppliers, unread, count):
    """A rank only when nothing open can still change it."""
    waiting = [s.short for s in suppliers if s.status == OPEN] + unread
    order = sorted((s for s in suppliers if s.status == QUALIFIED), key=lambda s: (sum(o.price is None for o in s.offers), s.total or 0))
    def note(s):
        if s.status != QUALIFIED:
            return s.note
        rank = f"Rank waits for {waiting[0] if len(waiting) == 1 else f'{len(waiting)} suppliers'}" if waiting else f"Rank {order.index(s) + 1}"
        return ", ".join(t for t in (rank, s.note) if t)
    return [s._replace(note=note(s)) for s in suppliers]


def _lowest(item, n, suppliers, unread):
    offers = [(s.short, s.offers[n]) for s in suppliers]
    prices = [o.price for _, o in offers if o.status == "Yes"]
    best = min(prices, default=None)
    ask = [name for name, o in offers if o.status == OPEN and (best is None or o.price is None or o.price < best)] + unread
    return Lowest(item, [] if ask else [name for name, o in offers if o.status == "Yes" and o.price == best], None if ask else best, ask)


def _line(replies, pending, lowest, undecided, waiting):
    if not replies:
        return "No replies yet."
    if any(r.state in ("waiting", "reading") for r in replies):
        return f"Reading replies: {sum(r.state in ('read', 'failed') for r in replies)} of {len(replies)} done."
    failed = f" {_plural(len(pending), 'reply').replace('replys', 'replies')} could not be read." if pending else ""
    done = len(replies) - len(pending)
    start = f"{done} {'reply' if done == 1 else 'replies'} read.{failed}"
    if not undecided:
        return f"{start} Nothing is left to confirm for the decision."
    who = list(dict.fromkeys(n for low in lowest for n in low.ask)) if lowest else waiting
    what = f"{_plural(undecided, 'item')} cannot be decided" if lowest else "The order cannot be decided"
    who = _and(who) if len(who) < 4 else f"{len(who)} suppliers"
    return f"{start} {what} until {who} {'answers' if ' and ' not in who and not who.endswith('suppliers') else 'answer'}."


# ---------- the Detailed sheet, for the screen and for Excel ----------

class Point(NamedTuple):
    supplier: str
    price: float
    status: str         # Yes, Confirm, No
    text: str


class Range(NamedTuple):
    item: object
    points: list        # low to high
    most: tuple | None  # from, to, how many: the closest prices that more than half of the suppliers share
    missing: list       # suppliers without a price


def price_ranges(rfq, result):
    out = []
    for n, item in enumerate(rfq.items):
        offers = [(s.short, s.offers[n]) for s in result.suppliers]
        points = sorted((Point(name, o.price, o.status, o.text) for name, o in offers if o.price is not None), key=lambda p: p.price)
        half = len(points) // 2 + 1
        most = min(((points[i].price, points[i + half - 1].price, half) for i in range(len(points) - half + 1)), key=lambda m: m[1] - m[0]) if len(points) > 2 else None
        out.append(Range(item, points, most, [name for name, o in offers if o.price is None]))
    return out


def place(r, price):
    """Where a price lies between the lowest (0) and the highest (100)."""
    low, high = r.points[0].price, r.points[-1].price
    return 50 if high == low else (price - low) / (high - low) * 100


class Spot(NamedTuple):
    point: Point
    at: float       # 0 to 100 on the price line
    label: float    # where its name goes, moved aside if names would overlap
    above: bool


def spots(r):
    """Names go above and below the line in turn, at least 14 apart."""
    out = [None] * len(r.points)
    for side in (0, 1):
        at = [place(r, p.price) for p in r.points[side::2]]
        gap, label = min(14, 100 / max(len(at) - 1, 1)), []
        for x in at:
            label.append(max(x, label[-1] + gap) if label else x)
        label = [min(x, 100 - gap * (len(at) - 1 - i)) for i, x in enumerate(label)]
        out[side::2] = [Spot(*s, side == 0) for s in zip(r.points[side::2], at, label)]
    return out


STATUS = {"Yes": "Qualified", "No": "Not qualified"}      # anything else is "To confirm"


def cheapest_line(r):
    if not r.points:
        return "No supplier gave a price."
    say = lambda p: f"{p.supplier} \u20b9{inr(p.price)}"
    first, good = r.points[0], next((p for p in r.points if p.status == "Yes"), None)
    if first.status == "Yes":
        return f"Cheapest: {say(first)}."
    open_or_out = "but not qualified" if first.status == "No" else "still to confirm"
    return f"Cheapest: {say(first)}, {open_or_out}." + (f" Cheapest that qualifies: {say(good)}." if good else "")


def most_line(r):
    return f"{r.most[2]} of {len(r.points)} between \u20b9{inr(r.most[0])} and \u20b9{inr(r.most[1])}" if r.most else ""


def _candidate(offer):
    """Can this price be the lowest? Not for a wrong product or an offer that is out."""
    return offer.price is not None and (offer.status == "Yes" or offer.status == OPEN and offer.matches)


def _points(rfq, result, s):
    """What a supplier misses and where it is cheapest: [(text, "bad" or "good")] and {(item id, heading): tone}.
    An accepted point stays marked, because the fact has not changed."""
    lines, cells = [], {}
    names, rules = {i.id: i.name for i in rfq.items}, rfq.rules
    gaps = {"delivery": (s.delivery, 1, "Delivery {} days late"), "validity": (s.validity, -1, "Validity {} days short")}
    for rule, (value, sign, text) in gaps.items():
        limit = rules[rule].limit
        gap = 0 if None in (value, limit) or rules[rule].action == DO_NOT_CHECK else (value - limit) * sign
        if gap > 0:
            lines.append((text.format(gap).replace(" 1 days", " 1 day"), "bad"))
            cells["", rule.capitalize()] = "bad"
    known = set(cells)
    heading = {"delivery": "Delivery", "validity": "Validity", "payment": "Payment", "firm_price": "Firm price", "freight": "Freight"}
    for i in sorted(s.issues, key=lambda i: LEVELS.index(i.level)):
        if i.level not in (FAIL, CONFIRM, NO_QUOTE, ACCEPTED) or ("", heading.get(i.row)) in known:
            continue
        lines.append((f"{names[i.item]} not quoted" if i.level == NO_QUOTE else i.text, "bad"))
        if i.item or i.row in heading:
            cells[i.item, heading.get(i.row) or ("Price as quoted" if i.about else "Offered")] = "bad"

    def lowest(mine, prices, open_, where, text):
        if mine is not None and len(prices) > 1 and mine == min(prices):
            cells[where] = "good"
            lines.append((f"{text}{', to confirm' * open_}", "good"))

    for n, o in enumerate(s.offers):
        lowest(o.price if _candidate(o) else None, [x.offers[n].price for x in result.suppliers if _candidate(x.offers[n])], o.status != "Yes",
               (o.item, "Price before GST"), f"Lowest price: {names[o.item]}")
    whole_order = lambda x: all(_candidate(o) for o in x.offers)
    lowest(s.total if whole_order(s) else None, [x.total for x in result.suppliers if whole_order(x)], any(o.status != "Yes" for o in s.offers),
           ("", "Total before GST"), "Lowest total before GST")
    return list(dict.fromkeys(lines)) or [("Meets every rule", "good")], cells


def detailed(rfq, result):
    """Columns as (item name, heading), the row with what the RFQ needs, one row per reply, and the marked cells of each row."""
    rules, rate, count = rfq.rules, rfq.rules["gst"].limit, len(rfq.items)
    limit = lambda key, text: text.format(rules[key].limit) if rules[key].action != DO_NOT_CHECK and rules[key].limit is not None else "Not checked"
    needed = count if rfq.settings.needed == "all" else rfq.settings.needed
    columns, needs = [("", "Supplier"), ("", "Quote date"), ("", "Matching items")], ["RFQ needs", "", f"{count} of {count}"]
    for i in rfq.items:
        columns += [(i.name, t) for t in ("Offered", "Price as quoted", "Price before GST", "Quantity", "Total before GST", "GST", "Total with GST", "Qualified", "Status")]
        needs += [", ".join(i.must_match) + (f". {_and(i.makes[:-1]) if len(i.makes) == 2 else ', '.join(i.makes[:-1])} or {i.makes[-1]}" if len(i.makes) > 1 else f". {i.makes[0]}" if i.makes else ""),
                  "", "", i.quantity, "", f"{rate:g}%" if rate is not None else "", "", "", ""]
    columns += [("", t) for t in ("Delivery", "Validity", "Valid until", "Payment", "Firm price", "Freight", "Total before GST", "Total GST", "Total with GST", "Qualified items", "Overall status", "Summary")]
    needs += [limit("delivery", "At most {} days"), limit("validity", "At least {} days"), "", limit("payment", "{} days from receipt"),
              "Not checked" if rules["firm_price"].action == DO_NOT_CHECK else "Firm, in INR", "Not checked" if rules["freight"].action == DO_NOT_CHECK else "Included to site", "", "", "", f"At least {needed} of {count}", "", ""]
    rows, marks = [], []
    # by position, so two items with the same name stay apart
    position = {(item, text): n for n, (item, text) in enumerate([("", t) for _, t in columns[:3]] + [(i.id, t) for i in rfq.items for _, t in columns[3:12]] + [("", t) for _, t in columns[3 + 9 * count:]])}
    for s in result.suppliers:
        lines, cells = _points(rfq, result, s)
        row = [s.short, s.quote_date, f"{s.matching} of {count}"]
        for o, i in zip(s.offers, rfq.items):
            tax = None if o.price is None or rate is None else round(o.price * i.quantity * rate / 100, 2)
            row += [o.offered, o.written, o.price, i.quantity if o.price is not None else None, None if o.price is None else whole(round(o.price * i.quantity, 2)), tax, None if tax is None else round(o.price * i.quantity + tax, 2), o.status, o.text]
        tax = None if s.total is None or rate is None else round(s.total * rate / 100, 2)
        days = lambda n: "" if n is None else f"{n} days"
        row += [days(s.delivery), days(s.validity), s.valid_until, s.payment, s.firm, s.freight, s.total, tax, None if tax is None else round(s.total + tax, 2), f"{s.qualified} of {count}", s.status, lines]
        rows.append(row)
        marks.append({position[where]: tone for where, tone in cells.items()})
    # the result comes first, right after the supplier, and again at the end
    end = len(columns) - 4
    first = lambda row: row[:1] + row[end:] + row[1:]
    marks = [{n + 4 if n else 0: tone for n, tone in m.items()} | {n - end + 1: tone for n, tone in m.items() if n >= end} for m in marks]
    return first(columns), first(needs), [first(row) for row in rows], marks


def reply_status(r, supplier):
    """The words for the replies list, and the level that sets their colour."""
    if not supplier:
        return {"waiting": ("Waiting", ""), "reading": ("Reading", "")}.get(r.state, ("Could not be read", CONFIRM))
    count = lambda level: sum(i.level == level for i in supplier.issues)
    fails, questions = count(FAIL), count(CONFIRM)
    if any(i.row == "scan" and i.level == CONFIRM for i in supplier.issues):
        return "Compare with the scan", CONFIRM
    if fails:
        return f"Read. Fails {fails} point{'s' * (fails != 1)}", FAIL
    if questions:
        return f"Read. {questions} question{'s' * (questions != 1)}", CONFIRM
    if any(i.level == NO_QUOTE for i in supplier.issues):
        return "Read. Not every item quoted", CONFIRM
    if accepted := count(ACCEPTED):
        return f"Read. {accepted} point{'s' * (accepted != 1)} accepted", ACCEPTED
    return "Read. Meets every rule", ACCEPTED
