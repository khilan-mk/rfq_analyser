"""What an RFQ holds, how each rule starts, what blocks saving, and how a field is changed."""
import json
import re
import uuid
from typing import Literal, NamedTuple

from pydantic import BaseModel, Field

NOT_QUALIFIED, CONFIRM, NOTE_ONLY, DO_NOT_CHECK = "Not qualified", "Confirm first", "Note only", "Do not check"
ACTIONS = [NOT_QUALIFIED, CONFIRM, NOTE_ONLY, DO_NOT_CHECK]
SPLIT = {"yes": "Yes, item by item", "no": "No, one supplier only"}
SCANNED = {"wait": "Wait until I check them", "use": "Use straight away"}

Status = Literal["ok", "not_stated", "not_verified"]


class RuleInfo(NamedTuple):
    name: str
    start: str                # "If not met" when the RFQ states the rule
    has_limit: bool
    lowest: int = 1           # smallest limit that makes sense
    unstated: str = ""        # "If not met" when the RFQ says nothing. Limits stay blank instead
    counts_from: str = ""     # where the days start


# The seven rules. The starting levels are low risk: only a wrong product rules a supplier out by itself.
# agents/rfq_setup.md can set other levels. These are used for a form filled in by hand.
RULES = {
    "delivery": RuleInfo("Delivery", CONFIRM, True, counts_from="the PO"),
    "validity": RuleInfo("Price validity", CONFIRM, True, counts_from="the quote date"),
    "payment": RuleInfo("Payment", CONFIRM, True, counts_from="receipt"),
    "firm_price": RuleInfo("Firm price", NOTE_ONLY, False, unstated=DO_NOT_CHECK),
    "specification": RuleInfo("Specification", NOT_QUALIFIED, False, unstated=NOT_QUALIFIED),
    "freight": RuleInfo("Freight", CONFIRM, False, unstated=DO_NOT_CHECK),
    "gst": RuleInfo("GST", CONFIRM, True, lowest=0),
}


class Item(BaseModel):
    id: str
    name: str = ""
    must_match: list[str] = []
    makes: list[str] = []
    makes_state: Literal["any", "listed", "not_verified"] = "any"
    quantity: int | float | None = None
    unit: str = ""
    quotes: list[str] = []
    reason: str = ""            # why quantity or unit is blank
    removed: list[str] = []     # must-match values that are not in the RFQ


class Rule(BaseModel):
    limit: int | float | None = None
    action: str | None = None
    status: Status = "ok"
    reason: str = ""
    quotes: list[str] = []
    origin: Literal["ai", "buyer"] = "ai"
    firm: bool | None = None        # firm price only
    currency: str | None = None     # firm price only


class Settings(BaseModel):
    needed: int | Literal["all"] | None = "all"
    split: Literal["yes", "no"] | None = "no"
    split_quote: str = ""
    scanned: Literal["wait", "use"] = "wait"


class Term(BaseModel):
    text: str
    quote: str = ""
    verified: bool = True


class RFQ(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: Literal["draft", "saved"] = "draft"
    revision: int = 0
    updated: str = ""
    name: str = ""
    name_by_ai: bool = False
    description: str = ""
    description_by_ai: bool = False
    number: str = ""
    number_reason: str = ""
    items: list[Item] = []
    next_item: int = 1
    rules: dict[str, Rule] = {}
    settings: Settings = Settings()
    other_terms: list[Term] = []
    pages_without_text: list[int] = []
    read_by: dict[str, str] = {}    # model, agent version and time of the AI reading

    def facts(self):
        """The values that were read or decided, without wording, ids and dates."""
        return {
            "number": self.number,
            "items": [(i.name.lower(), [m.lower() for m in i.must_match], sorted(i.makes), i.makes_state, i.quantity, i.unit) for i in self.items],
            "rules": {k: (r.limit, r.action, r.status, r.firm, r.currency) for k, r in self.rules.items()},
            "settings": (self.settings.needed, self.settings.split, self.settings.scanned),
            "other_terms": len(self.other_terms),
        }


def blank():
    """An empty form, for filling in by hand."""
    rfq = RFQ(rules={k: Rule(status="not_stated", action=info.unstated or info.start) for k, info in RULES.items()})
    add_item(rfq)
    return rfq


# ---------- messages ----------

REASONS = {
    "quote_missing": "The AI\u2019s quote is not in the RFQ. Check the RFQ and enter it.",
    "number_missing": "The AI\u2019s number is not in the RFQ\u2019s words. Check the RFQ and enter it.",
    "value_missing": "The AI\u2019s value is not in the RFQ\u2019s words. Check the RFQ and enter it.",
}


def rule_message(key, rule):
    """What the buyer must do about this rule, or None."""
    info = RULES[key]
    if rule.action == DO_NOT_CHECK:
        return None
    if info.has_limit:
        if rule.limit is not None and rule.limit >= info.lowest:
            return None
        if rule.limit is not None or rule.origin == "buyer":
            return "Enter a limit, or choose Do not check."
    elif rule.action:
        return None
    if rule.status == "not_stated":
        return "Not stated in the RFQ. Enter a limit, or choose Do not check."
    if rule.reason == "not_days":
        return f"The RFQ says \u201c{' '.join(rule.quotes)}\u201d. Enter the limit in days."
    if rule.reason == "other_start":
        return f"The RFQ does not count from {info.counts_from}. Enter a limit, or choose Do not check."
    if rule.reason == "other_currency":
        return f"The RFQ asks for {rule.currency}. This tool checks INR only. Choose what to do."
    text = REASONS.get(rule.reason, REASONS["quote_missing"])
    return text if info.has_limit else text.replace("enter it", "choose what to do")


def makes_note(item):
    """Does not block saving, but the makes stay "not verified" until the buyer enters them."""
    if item.makes_state == "not_verified":
        return "Approved makes: " + REASONS["value_missing" if item.quotes else "quote_missing"]


def removed_note(item):
    return f"Not in the RFQ, so left out: {', '.join(item.removed)}." if item.removed else None


class Problem(NamedTuple):
    tab: int        # 0 Details, 1 Items, 2 Rules, 3 Settings
    field: str
    message: str


def _same_number(a, b):
    return "".join(a.split()).lower() == "".join(b.split()).lower()


def problems(rfq, saved=()):
    """Everything that blocks saving. `saved` is (id, name, number) of the saved RFQs."""
    out = []
    if not rfq.name.strip():
        out.append(Problem(0, "name", "Enter a name."))
    if not rfq.number.strip():
        out.append(Problem(0, "number", REASONS["quote_missing"] if rfq.number_reason else "Enter the RFQ number."))
    for other_id, other_name, other_number in saved:
        if other_id != rfq.id and rfq.number.strip() and _same_number(other_number, rfq.number):
            out.append(Problem(0, "number", f"This RFQ number is already used by \u201c{other_name}\u201d."))
    if not rfq.items:
        out.append(Problem(1, "items", "Add at least one item."))
    for i in rfq.items:
        if not i.name.strip():
            out.append(Problem(1, f"item.{i.id}.name", "Enter the item name."))
        if not i.quantity or i.quantity <= 0:
            out.append(Problem(1, f"item.{i.id}.quantity", REASONS[i.reason] if i.reason and i.quantity is None else "Enter a quantity above 0."))
        if not i.unit.strip():
            out.append(Problem(1, f"item.{i.id}.unit", "Enter the unit."))
    for key in RULES:
        if text := rule_message(key, rfq.rules[key]):
            out.append(Problem(2, f"rule.{key}.{'limit' if RULES[key].has_limit else 'action'}", text))
    needed = rfq.settings.needed
    if needed != "all" and not (needed and 1 <= needed <= len(rfq.items)):
        out.append(Problem(3, "settings.needed", f"Enter a number from 1 to {max(len(rfq.items), 1)}."))
    if rfq.settings.split is None:
        out.append(Problem(3, "settings.split", REASONS["quote_missing"].replace("enter it", "choose what to do")))
    return out


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def header(rfq, saved=()):
    """The line under the title, and whether it needs attention."""
    todo = problems(rfq, saved)
    off = [RULES[k].name for k, r in rfq.rules.items() if r.status == "not_stated" and r.action == DO_NOT_CHECK]
    tail = f" Not checked: {', '.join(off)}." if off else ""
    if len(todo) == 1 and todo[0].tab == 2 and todo[0].field.endswith(".limit"):
        return "A rule has no limit. Enter one, or choose Do not check." + tail, True
    if len(todo) == 1 and todo[0].field == "settings.needed":
        return "In Settings, e" + todo[0].message[1:] + tail, True
    needs = f"{len(todo)} need{'s' if len(todo) == 1 else ''} your input."
    if rfq.state == "saved":
        return (needs if todo else "Changes apply to every reply when you save. The replies are not read again.") + tail, bool(todo)
    if not rfq.read_by:
        return (needs if todo else "Everything is filled in. Check it, then save.") + tail, bool(todo)
    found = f"Found {_plural(len(rfq.items), 'item')} and {len(RULES)} rules. "
    return found + (needs if todo else "Check them, then save.") + tail, bool(todo)


def tab_labels(rfq, saved=()):
    count = [0, 0, 0, 0]
    for p in problems(rfq, saved):
        count[p.tab] += 1
    def label(name, tab, n=None):
        parts = ([str(n)] if n is not None else []) + ([f"{count[tab]} to fix"] if count[tab] else [])
        return f"{name} ({', '.join(parts)})" if parts else name
    return [label("Details", 0), label("Items", 1, len(rfq.items)), label("Rules", 2, len(RULES)), label("Settings", 3)]


# ---------- editing: the screens and the change box both use these ----------

def whole(n):
    return int(n) if isinstance(n, float) and n.is_integer() else n


def find_item(rfq, item_id):
    return next((i for i in rfq.items if i.id == item_id), None)


def add_item(rfq):
    item = Item(id=str(rfq.next_item))
    rfq.next_item += 1
    rfq.items.append(item)
    return item


def remove_item(rfq, item_id):
    rfq.items = [i for i in rfq.items if i.id != item_id]


def _split_list(text):
    return [p.strip() for p in re.split(r",\s+|\n|,(?=\D)", text or "") if p.strip(" ,")]


def get_field(rfq, field):
    """The value as the form shows it."""
    kind, *rest = field.split(".")
    if kind == "item":
        value = getattr(find_item(rfq, rest[0]), rest[1])
        return ", ".join(value) if isinstance(value, list) else value
    if kind == "rule":
        return getattr(rfq.rules[rest[0]], rest[1])
    if kind == "settings":
        value = getattr(rfq.settings, rest[0])
        return len(rfq.items) if value == "all" else value
    return getattr(rfq, field)


def set_field(rfq, field, value):
    """The one place where a value on the form changes."""
    kind, *rest = field.split(".")
    if kind == "item":
        item, name = find_item(rfq, rest[0]), rest[1]
        if name == "makes":
            item.makes = _split_list(value)
            item.makes_state = "listed" if item.makes else "any"
        elif name == "must_match":
            item.must_match, item.removed = _split_list(value), []
        else:
            setattr(item, name, whole(value))
    elif kind == "rule":
        rule = rfq.rules[rest[0]]
        setattr(rule, rest[1], whole(value))
        rule.origin = "buyer"
    elif kind == "settings":
        if rest[0] == "needed" and value == len(rfq.items):
            value = "all"
        setattr(rfq.settings, rest[0], value)
    else:
        setattr(rfq, field, value)
        if field in ("name", "description"):
            setattr(rfq, field + "_by_ai", False)


# ---------- change box ----------

class Change(NamedTuple):
    field: str
    label: str
    old: str
    new: str
    before: object
    value: object


def labels(rfq):
    """Every field the change box may touch, with the name the buyer knows it by."""
    out = {"name": "Name", "description": "Description", "number": "RFQ number"}
    for i in rfq.items:
        for field, text in (("name", "name"), ("must_match", "must match"), ("makes", "approved makes"), ("quantity", "quantity"), ("unit", "unit")):
            out[f"item.{i.id}.{field}"] = f"{i.name or 'Item ' + i.id}, {text}"
    for key, info in RULES.items():
        if info.has_limit:
            out[f"rule.{key}.limit"] = f"{info.name}, limit"
        out[f"rule.{key}.action"] = f"{info.name}, if not met"
    return out | {"settings.needed": "Items that must pass", "settings.split": "Order split", "settings.scanned": "Scanned replies"}


def _show(field, value):
    names = {"settings.split": SPLIT, "settings.scanned": SCANNED}.get(field, {})
    return names.get(value, "blank" if value in (None, "") else str(value))


def _parse(rfq, field, text):
    """The text from the AI as a value for this field. Raises ValueError with the reason."""
    text = str(text if text is not None else "").strip()
    if field.endswith(".action"):
        if text not in ACTIONS:
            raise ValueError(f"\u201c{text}\u201d is not one of the four choices")
        return text
    if field in ("settings.split", "settings.scanned"):
        names = SPLIT if field == "settings.split" else SCANNED
        if text not in names:
            raise ValueError(f"\u201c{text}\u201d is not one of the choices")
        return text
    if field.endswith((".limit", ".quantity", ".needed")):
        try:
            number = whole(float(text.replace(",", "")))
        except ValueError:
            raise ValueError(f"\u201c{text}\u201d is not a number") from None
        lowest = RULES[field.split(".")[1]].lowest if field.endswith(".limit") else 1 if field.endswith(".needed") else 0
        highest = len(rfq.items) if field.endswith(".needed") else 10**9
        if not lowest <= number <= highest or (field.endswith(".quantity") and not number):
            raise ValueError(f"{text} is not possible here")
        if not isinstance(number, int) and not field.endswith((".gst.limit", ".quantity")):
            raise ValueError(f"{text} is not a whole number")
        return number
    if not text and not field.endswith((".makes", ".must_match", "description")):
        raise ValueError("it cannot be blank")
    return text


def change_request(rfq, request):
    """What the change agent reads: the form as it is now, and the buyer's sentence."""
    form = []
    for field, label in labels(rfq).items():
        entry = {"field": field, "label": label, "value": get_field(rfq, field)}
        if field.endswith(".action"):
            entry["choices"] = ACTIONS
        elif field in ("settings.split", "settings.scanned"):
            entry["choices"] = SPLIT if field == "settings.split" else SCANNED
        form.append(entry)
    return f"FORM\n{json.dumps(form, ensure_ascii=False)}\nREQUEST\n{request.strip()}"


def review_changes(rfq, proposed):
    """Splits the AI's proposals into changes that can be applied and reasons for the rest."""
    known, good, bad = labels(rfq), [], []
    for p in proposed:
        field = str(p.get("field", ""))
        if field not in known:
            bad.append("The AI named a field that is not on this form.")
            continue
        try:
            value = _parse(rfq, field, p.get("value"))
        except ValueError as error:
            bad.append(f"{known[field]}: {error}.")
            continue
        before = get_field(rfq, field)
        if value == before:
            bad.append(f"{known[field]}: it is already {_show(field, value)}.")
        else:
            good.append(Change(field, known[field], _show(field, before), _show(field, value), before, value))
    return good, bad


def apply_changes(rfq, changes):
    """Applies the changes. A field the buyer edited meanwhile is left alone and named."""
    skipped, known = [], labels(rfq)
    for c in changes:
        if c.field not in known or get_field(rfq, c.field) != c.before:
            skipped.append(f"{c.label}: you changed it meanwhile.")
        else:
            set_field(rfq, c.field, c.value)
    return skipped
