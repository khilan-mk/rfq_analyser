"""Checks that need no AI: the source check, the rule table, saving and storage."""
import io
import json
from pathlib import Path

import pytest

from src import schema, source_check, store
from src.schema import DO_NOT_CHECK, NOT_QUALIFIED, NOTE_ONLY, CONFIRM

ROOT = Path(__file__).resolve().parent.parent


def fields(rfq, saved=()):
    return {p.field for p in schema.problems(rfq, saved)}


def message(rfq, field):
    return next((p.message for p in schema.problems(rfq) if p.field == field), None)


# ---------- quotes ----------

@pytest.mark.parametrize("quote, text", [
    ("delivery within 21 days", "Delivery  within\n21 days of PO"),
    ('bore 1" "tapered"', "bore 1\u201d \u201ctapered\u201d"),
    ("18 kg pail", "18\u00a0kg pail"),
    ("with end fittings", "with end fit-\ntings"),
    ("designation 22320-EK", "designation 22320-\nEK"),
    ("1,00,000 nos", "qty 100000 nos"),
])
def test_quote_is_found(quote, text):
    assert source_check.contains(text, quote)


@pytest.mark.parametrize("quote, text", [
    ("1 day", "within 21 days"),
    ("21 days", "within 210 days"),
    ("5 nos", "1.5 nos"),
    ("Approved makes: INA", "Approved makes: SKF"),
    ("", "anything"),
])
def test_quote_is_refused(quote, text):
    assert not source_check.contains(text, quote)


# ---------- the answer against the source ----------

def test_handout_matches_the_benchmark(answer, source):
    rfq = source_check.check_answer(answer, source)
    expected = schema.RFQ.model_validate_json((ROOT / "benchmark/rfq.json").read_text())
    assert rfq.facts() == expected.facts()
    assert schema.problems(rfq) == [] and schema.problems(expected) == []


def test_invented_make_leaves_makes_not_verified_and_does_not_block(answer, source):
    answer["items"][1]["makes"].append("INA")
    rfq = source_check.check_answer(answer, source)
    assert rfq.items[1].makes == [] and rfq.items[1].makes_state == "not_verified"
    assert schema.problems(rfq) == []
    assert "Approved makes: " in schema.makes_note(rfq.items[1])


def test_any_make_and_listed_makes_have_their_own_state(answer, source):
    rfq = source_check.check_answer(answer, source)
    assert [i.makes_state for i in rfq.items] == ["any", "listed", "any"]


@pytest.mark.parametrize("text", ["22320", "22320 EK", "41 nos", "40"])
def test_wrong_quantity_is_blank_and_blocks(answer, source, text):
    answer["items"][1]["quantity_text"] = text
    answer["items"][1]["quotes"][1] = "Timken"
    rfq = source_check.check_answer(answer, source)
    assert rfq.items[1].quantity is None and "item.2.quantity" in fields(rfq)


def test_wrong_unit_is_blank_and_blocks(answer, source):
    answer["items"][0]["unit"] = "sets"
    rfq = source_check.check_answer(answer, source)
    assert rfq.items[0].unit == "" and "item.1.unit" in fields(rfq)


def test_quantity_may_stand_alone_in_a_table(answer):
    text = "Quantity UoM Description\n1,200 nos Hex bolt M16"
    answer["items"] = [{"name": "Hex bolt", "quotes": ["1,200 nos Hex bolt M16"], "quantity_text": "1,200", "unit": "nos", "must_match": ["M16"], "makes": []}]
    assert source_check.check_answer(answer, text).items[0].quantity == 1200


def test_invented_must_match_is_removed_and_named(answer, source):
    answer["items"][0]["must_match"].append("stainless steel")
    item = source_check.check_answer(answer, source).items[0]
    assert item.must_match == ["1 inch bore", "2 metre", "with end fittings"]
    assert item.removed == ["stainless steel"]


def test_failed_item_quote_keeps_the_name_only(answer, source):
    answer["items"][0]["quotes"] = ["Rubber hose, 120 nos"]
    rfq = source_check.check_answer(answer, source)
    item = rfq.items[0]
    assert (item.name, item.quantity, item.unit, item.quotes) == ("Hydraulic hose assembly", None, "", [])
    assert item.makes_state == "not_verified"
    assert {"item.1.quantity", "item.1.unit"} <= fields(rfq)


@pytest.mark.parametrize("quote, limit, problem, part", [
    ("deliver within 3 weeks", 3, "none", "Enter the limit in days"),
    ("deliver within 3 weeks", None, "not_days", "\u201cdeliver within 3 weeks\u201d"),
    ("21 days from drawing approval", None, "other_start", "does not count from the PO"),
    ("deliver within 9 days", 9, "none", "quote is not in the RFQ"),
    ("deliver within 210 days", 21, "none", "number"),
])
def test_unclear_delivery_is_blank_with_the_reason(answer, source, quote, limit, problem, part):
    text = source + "\ndeliver within 3 weeks. 21 days from drawing approval. deliver within 210 days."
    answer["delivery"] = {"limit": limit, "quote": quote, "problem": problem}
    rfq = source_check.check_answer(answer, text)
    assert rfq.rules["delivery"].limit is None
    assert part in message(rfq, "rule.delivery.limit")


def test_unstated_limit_is_blank_not_guessed(answer, source):
    answer["validity"] = {"limit": None, "quote": None, "problem": "none"}
    rfq = source_check.check_answer(answer, source)
    assert message(rfq, "rule.validity.limit") == "Not stated in the RFQ. Enter a limit, or choose Do not check."
    assert schema.header(rfq) == ("A rule has no limit. Enter one, or choose Do not check.", True)
    assert schema.tab_labels(rfq) == ["Details", "Items (3)", "Rules (7, 1 to fix)", "Settings"]


# rule, status of the fact, starting choice, blocks saving
@pytest.mark.parametrize("rule, stated, action, blocks", [
    ("firm_price", "yes", NOTE_ONLY, False), ("firm_price", "no", NOTE_ONLY, False),
    ("firm_price", "not_stated", NOTE_ONLY, False),  # the currency is still stated
    ("firm_price", "bad", None, True),
    ("specification", "yes", NOT_QUALIFIED, False), ("specification", "no", NOTE_ONLY, False),
    ("specification", "not_stated", NOT_QUALIFIED, False), ("specification", "bad", NOT_QUALIFIED, False),
    ("freight", "yes", CONFIRM, False), ("freight", "no", NOTE_ONLY, False),
    ("freight", "not_stated", DO_NOT_CHECK, False), ("freight", "bad", None, True),
])
def test_yes_or_no_rules(answer, source, rule, stated, action, blocks):
    if stated == "bad":
        answer[rule] = {"stated": "yes", "quote": "not in there at all"}
    elif stated == "not_stated":
        answer[rule] = {"stated": stated, "quote": None}
    else:
        answer[rule]["stated"] = stated
    rfq = source_check.check_answer(answer, source)
    assert rfq.rules[rule].action == action
    assert (f"rule.{rule}.action" in fields(rfq)) == blocks


def test_firm_price_and_currency_both_missing(answer, source):
    answer["firm_price"] = {"stated": "not_stated", "quote": None}
    answer["currency"] = {"code": None, "quote": None}
    rfq = source_check.check_answer(answer, source)
    assert rfq.rules["firm_price"].action == DO_NOT_CHECK
    assert "Not checked: Firm price." in schema.header(rfq)[0]


def test_other_currency_needs_a_decision(answer, source):
    answer["currency"] = {"code": "USD", "quote": "Quote in USD"}
    rfq = source_check.check_answer(answer, source + " Quote in USD")
    assert "asks for USD" in message(rfq, "rule.firm_price.action")


def test_unclear_split_needs_a_choice(answer, source):
    answer["split"] = {"stated": "yes", "quote": "May be split"}
    rfq = source_check.check_answer(answer, source)
    assert rfq.settings.split is None and "settings.split" in fields(rfq)
    answer["split"] = {"stated": "not_stated", "quote": None}
    assert source_check.check_answer(answer, source).settings.split == "no"


def test_other_terms_never_block(answer, source):
    text = source + " Warranty of two years."
    answer["other_terms"] = [{"text": "Two-year warranty", "quote": "Warranty of two years"}, {"text": "Paint it red", "quote": "red paint"}]
    rfq = source_check.check_answer(answer, text)
    assert [t.verified for t in rfq.other_terms] == [True, False]
    assert schema.problems(rfq) == []


def test_rfq_number_must_be_in_the_text(answer, source):
    answer["rfq_number"] = "RFQ-HP-2026-115"
    rfq = source_check.check_answer(answer, source)
    assert rfq.number == "" and "number" in fields(rfq)


# ---------- the text of the file ----------

def pdf(*pages):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(300, 300)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def refused(name, data):
    with pytest.raises(source_check.InputError) as error:
        source_check.read_file(name, data)
    return str(error.value)


def test_pages_without_text_are_named():
    text, missing = source_check.read_file("a.pdf", pdf("Hello", "", "World"))
    assert "Hello" in text and "World" in text and missing == [2]


def test_files_that_cannot_be_used():
    assert refused("scan.pdf", pdf("")) == "No text found in scan.pdf. It may be a scanned image. Paste the RFQ below instead."
    assert refused("a.pdf", b"not a pdf") == "This PDF could not be opened. Paste the RFQ below instead."
    assert refused("a.txt", "RFQ é".encode("utf-16")) == "This file could not be opened. Paste the RFQ below instead."
    assert refused("a.docx", b"x").startswith("a.docx is not a PDF or text file.")
    assert "The limit is 5 MB" in refused("a.txt", b"x" * (5 * 1024 * 1024 + 1))
    assert "101 pages, the limit is 100" in refused("a.pdf", pdf(*["x"] * 101))


def test_text_file_with_a_byte_order_mark():
    assert source_check.read_file("a.txt", "RFQ 1".encode("utf-8-sig")) == ("RFQ 1", [])


def test_text_length_limit():
    source_check.check_length("x" * 200_000)
    with pytest.raises(source_check.InputError, match="200,001 characters"):
        source_check.check_length("x" * 200_001)


# ---------- editing and saving ----------

@pytest.fixture
def rfq(answer, source):
    return source_check.check_answer(answer, source)


@pytest.mark.parametrize("field, value", [
    ("name", " "), ("number", ""), ("rule.delivery.limit", None), ("rule.delivery.limit", 0),
    ("item.1.quantity", 0), ("item.1.unit", ""), ("item.1.name", ""),
    ("settings.needed", 0), ("settings.needed", 4),
])
def test_save_is_blocked(rfq, field, value):
    schema.set_field(rfq, field, value)
    assert field in fields(rfq)


def test_save_is_allowed(rfq):
    schema.set_field(rfq, "rule.delivery.limit", 1)
    schema.set_field(rfq, "rule.gst.limit", 0)
    schema.set_field(rfq, "rule.validity.limit", None)
    schema.set_field(rfq, "rule.validity.action", DO_NOT_CHECK)
    assert schema.problems(rfq) == []


def test_cleared_limit_does_not_claim_the_rfq_is_silent(rfq):
    schema.set_field(rfq, "rule.delivery.limit", None)
    assert message(rfq, "rule.delivery.limit") == "Enter a limit, or choose Do not check."


def test_no_items_blocks(rfq):
    for i in list(rfq.items):
        schema.remove_item(rfq, i.id)
    assert "items" in fields(rfq)


def test_duplicate_number_ignores_case_and_spaces(rfq):
    saved = [("other", "Older RFQ", " rfq-hp-2026-114 ")]
    assert "Older RFQ" in next(p.message for p in schema.problems(rfq, saved) if p.field == "number")
    assert schema.problems(rfq, [(rfq.id, "Itself", "RFQ-HP-2026-114")]) == []


def test_all_items_stays_all_when_an_item_is_added(rfq):
    assert rfq.settings.needed == "all" and schema.get_field(rfq, "settings.needed") == 3
    schema.add_item(rfq)
    assert schema.get_field(rfq, "settings.needed") == 4


def test_item_ids_are_never_reused(rfq):
    schema.remove_item(rfq, "3")
    assert schema.add_item(rfq).id == "4" and [i.id for i in rfq.items] == ["1", "2", "4"]


def test_buyer_can_fill_in_makes_that_were_not_verified(rfq):
    rfq.items[0].makes_state = "not_verified"
    schema.set_field(rfq, "item.1.makes", "Parker, Gates")
    assert rfq.items[0].makes == ["Parker", "Gates"] and rfq.items[0].makes_state == "listed"
    schema.set_field(rfq, "item.1.makes", "")
    assert rfq.items[0].makes_state == "any"


# ---------- change box ----------

def test_change_is_listed_then_applied(rfq):
    good, bad = schema.review_changes(rfq, [{"field": "rule.delivery.action", "value": "Note only"}])
    assert bad == [] and (good[0].label, good[0].old, good[0].new) == ("Delivery, if not met", "Confirm first", "Note only")
    assert rfq.rules["delivery"].action == CONFIRM
    assert schema.apply_changes(rfq, good) == []
    assert rfq.rules["delivery"].action == NOTE_ONLY


@pytest.mark.parametrize("field, value", [
    ("rule.colour.action", "Note only"), ("rule.delivery.action", "Ignore"), ("rule.delivery.limit", "soon"),
    ("rule.delivery.limit", "0"), ("item.9.name", "x"), ("settings.needed", "7"), ("settings.split", "maybe"),
    ("id", "x"), ("rule.freight.limit", "3"),
])
def test_bad_changes_are_refused_with_a_reason(rfq, field, value):
    before = rfq.model_dump()
    good, bad = schema.review_changes(rfq, [{"field": field, "value": value}])
    assert good == [] and len(bad) == 1 and bad[0] and rfq.model_dump() == before


def test_field_edited_meanwhile_is_skipped(rfq):
    good, _ = schema.review_changes(rfq, [{"field": "rule.delivery.limit", "value": "14"}, {"field": "name", "value": "New"}])
    schema.set_field(rfq, "rule.delivery.limit", 10)
    skipped = schema.apply_changes(rfq, good)
    assert rfq.rules["delivery"].limit == 10 and rfq.name == "New"
    assert len(skipped) == 1 and "Delivery" in skipped[0]


# ---------- storage ----------

def test_save_and_load(rfq, source):
    rfq.items[1].makes, rfq.items[1].makes_state = [], "not_verified"
    store.save(rfq, source)
    again = store.load(rfq.id)
    assert again == rfq and again.items[1].makes_state == "not_verified"
    assert store.source(rfq.id) == source


def test_revision_goes_up_and_an_old_tab_is_refused(rfq, source):
    store.save(rfq, source)
    old = store.load(rfq.id)
    store.save(rfq)
    assert rfq.revision == 2
    with pytest.raises(store.StaleError):
        store.save(old)
    assert store.load(rfq.id).revision == 2 and old.revision == 1


def test_only_saved_rfqs_count_as_duplicates(rfq, source):
    store.save(rfq, source)
    assert store.saved_numbers() == []
    rfq.state = "saved"
    store.save(rfq)
    assert store.saved_numbers() == [(rfq.id, rfq.name, rfq.number)]


def test_rfq_number_cannot_change_the_folder(rfq, source, data_dir):
    rfq.number = "../../x"
    store.save(rfq, source)
    assert [p.name for p in data_dir.iterdir()] == [rfq.id]


def test_failed_write_keeps_the_old_file(rfq, source, monkeypatch):
    store.save(rfq, source)
    rfq.name = "New name"
    monkeypatch.setattr(store.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        store.save(rfq)
    assert store.load(rfq.id).name != "New name" and rfq.revision == 1


def test_broken_file_does_not_hide_the_others(rfq, source, data_dir):
    store.save(rfq, source)
    (data_dir / "broken").mkdir()
    (data_dir / "broken/rfq.json").write_text("{oops")
    good, broken = store.list_all()
    assert [r.id for r in good] == [rfq.id] and [p.parent.name for p in broken] == ["broken"]


# ---------- does the format hold what Phase 2 needs? ----------

def test_every_part_of_a_reply_has_a_place_in_the_rfq():
    rfq = schema.RFQ.model_validate_json((ROOT / "benchmark/rfq.json").read_text())
    reply = json.loads((ROOT / "tests/apex_reply.json").read_text())
    for line in reply["items"]:
        item = next(i for i in rfq.items if i.id == line["rfq_item"])
        assert item.quantity == line["quantity"]
        assert item.makes_state == "any" or line["make"] in item.makes
    for term, value in reply["terms"].items():
        assert term in rfq.rules, term
        limit = rfq.rules[term].limit
        assert limit is None or isinstance(value, (int, float))
    assert {rfq.rules["firm_price"].firm, rfq.rules["firm_price"].currency} == {True, "INR"}


def test_change_request_lists_every_field_and_the_request(rfq):
    text = schema.change_request(rfq, "delivery is only a note")
    form = json.loads(text.split("FORM\n")[1].split("\nREQUEST\n")[0])
    assert {f["field"] for f in form} == set(schema.labels(rfq))
    action = next(f for f in form if f["field"] == "rule.delivery.action")
    assert action["choices"] == schema.ACTIONS and action["value"] == schema.CONFIRM
    assert text.endswith("REQUEST\ndelivery is only a note")


def test_line_breaks_from_a_pdf_do_not_reach_the_form(answer, source):
    answer["items"][1]["must_match"] = ["22320\nEK"]
    answer["items"][1]["name"] = "Spherical roller\nbearing"
    item = source_check.check_answer(answer, source).items[1]
    assert (item.name, item.must_match) == ("Spherical roller bearing", ["22320 EK"])


def test_header_names_the_settings_problem(rfq):
    schema.set_field(rfq, "settings.needed", 9)
    assert schema.header(rfq)[0] == "In Settings, enter a number from 1 to 3."


def test_makes_note_does_not_blame_a_quote_that_is_there(answer, source):
    answer["items"][0]["makes"] = ["Parker"]
    item = source_check.check_answer(answer, source).items[0]
    assert item.quotes and "value is not in the RFQ" in schema.makes_note(item)


def test_the_agent_file_sets_the_starting_levels(answer, source):
    answer["freight"] = {"stated": "no", "quote": "freight to site included"}
    answer["validity"] = {"limit": None, "quote": None, "problem": "none"}
    rules = source_check.check_answer(answer, source, levels={"delivery": NOT_QUALIFIED, "validity": NOTE_ONLY, "freight": NOT_QUALIFIED}).rules
    assert rules["delivery"].action == NOT_QUALIFIED and rules["validity"].action == NOTE_ONLY
    assert rules["freight"].action == NOTE_ONLY     # the RFQ says the opposite
    assert rules["payment"].action == CONFIRM       # not named, so the usual level
