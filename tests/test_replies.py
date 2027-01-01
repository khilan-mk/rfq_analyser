"""Files, checks, conversion, rules and sheets for the supplier replies. No AI."""
import copy
import io
import zipfile
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook

from src import compare, excel, reply, reply_files, schema
from src.schema import CONFIRM, DO_NOT_CHECK, NOT_QUALIFIED, NOTE_ONLY
from src.source_check import InputError
from tests.reply_answers import ANSWERS, BENCHMARK, ROOT, TODAY, benchmark_rfq, five, make_reply, sample


@pytest.fixture
def rfq():
    return benchmark_rfq()


def run(rfq, replies, today=TODAY):
    return compare.evaluate(rfq, replies, today)


def one(rfq, supplier="Apex", change=None, text=None, **over):
    """One supplier evaluated, after `change` edited the AI's answer."""
    answer = copy.deepcopy(ANSWERS[supplier])
    if change:
        change(answer)
    source = (text or sample(supplier)[0])
    return run(rfq, [make_reply(rfq, supplier, 1, answer, source, **over)]).suppliers[0]


def texts(supplier, *levels):
    return [i.text for i in supplier.issues if not levels or i.level in levels]


def supplier(result, name):
    return next(s for s in result.suppliers if s.short == name)


# ---------- files ----------

def test_word_text_and_tables():
    text, files = sample("Bharat")
    assert "Rs 1,38,000 per 10 pcs." in text and files.how == "Text and tables from Word"


def test_word_keeps_table_rows_together_and_shows_tracked_insertions():
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    cell = lambda t: f"<w:tc><w:p><w:r><w:t>{t}</w:t></w:r></w:p></w:tc>"
    body = f"<w:tbl><w:tr>{cell('Hose')}{cell('3,850')}</w:tr></w:tbl><w:p><w:ins><w:r><w:t>Now 3,900</w:t></w:r></w:ins><w:del><w:r><w:delText>old</w:delText></w:r></w:del></w:p>"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")
    text = reply_files.join(reply_files.read_files([("a.docx", data.getvalue())]), [])
    assert "Hose | 3,850" in text and "Now 3,900" in text and "old" not in text


def test_excel_merged_cells_are_filled_in():
    text, files = sample("Kalinga")
    assert "Item 2 - SKF 22320 EK | 40 | 14,750 | incl. GST" in text and files.how == "Cells, with merged cells filled in"
    assert not any(line.endswith("|") for line in text.splitlines())
    book = Workbook()
    book.active["A1"], book.active["B1"], book.active["B2"] = "Bearing", 1, 2
    book.active.merge_cells("A1:A2")
    data = io.BytesIO()
    book.save(data)
    assert "Bearing | 2" in reply_files.join(reply_files.read_files([("a.xlsx", data.getvalue())]), [])


def test_scan_becomes_a_picture():
    files = sample("Sunrise")[1]
    assert len(files.pictures) == 1 and files.pictures[0].startswith(b"\x89PNG") and files.how == "Picture, copied out by AI"


def test_email_and_attachment_are_one_reply():
    text, files = sample("Meridian")
    assert "very competitive prices" in text and "TQ make" in text and files.how == "Both files, as one reply"


def test_unreadable_files_say_why():
    for name, data, words in (("a.msg", b"x", "not a Word, PDF, Excel, image or text file"), ("a.xls", b"x", "Save it as .xlsx"), ("a.docx", b"x", "could not be opened"),
                              ("a.xlsx", b"x", "could not be opened"), ("a.pdf", b"x", "could not be opened"), ("a.png", b"x", "could not be opened"), ("a.txt", b" ", "No text found")):
        with pytest.raises(InputError, match=words):
            reply_files.read_files([(name, data)])
    with pytest.raises(InputError, match="limit is 5 MB"):
        reply_files.read_files([("a.txt", b"x" * 5_300_000)])


# ---------- numbers ----------

@pytest.mark.parametrize("written,number,letters", [("3,850", 3850, False), ("Rs 1,38,000/-", 138000, False), ("3,99O", 3990, True), ("\u20b914,750.50", 14750.5, False),
                                                    ("l,950", 1950, True), ("1.38 lakh", None, False), ("", None, False), (None, None, False), ("3,99", None, False), ("10-12", None, False)])
def test_amounts_as_written(written, number, letters):
    assert compare.amount(written) == (number, letters)


def test_indian_grouping():
    assert [compare.inr(n) for n in (950, 3850, 1618000, 13500000, 4017.5)] == ["950", "3,850", "16,18,000", "1,35,00,000", "4,017.50"]


# ---------- the handout, against the hand-written benchmark ----------

@pytest.mark.parametrize("name", BENCHMARK)
def test_handout_values(rfq, name):
    wanted, got = BENCHMARK[name], supplier(run(rfq, five(rfq)), name)
    assert [o.price for o in got.offers] == wanted["prices"]
    assert (got.total, got.delivery, got.validity, got.valid_until.isoformat()) == (wanted["total"], wanted["delivery"], wanted["validity"], wanted["valid_until"])
    for text in wanted["issues"]:
        assert any(text in i for i in texts(got)), f"{text} is not in {texts(got)}"


def test_handout_status(rfq):
    result = run(rfq, five(rfq))
    assert {s.short: s.status for s in result.suppliers} == {"Apex": "Qualified", "Bharat": "Confirm", "Kalinga": "Not qualified", "Sunrise": "Confirm", "Meridian": "Not qualified"}
    assert {s.short: (s.matching, s.qualified) for s in result.suppliers} == {"Apex": (3, 3), "Bharat": (2, 0), "Kalinga": (2, 1), "Sunrise": (3, 0), "Meridian": (1, 0)}
    assert supplier(result, "Apex").reason == "Meets every rule on all 3 items"


def test_no_winner_while_an_open_question_could_change_it(rfq):
    result = run(rfq, five(rfq))
    assert "Rank" not in supplier(result, "Apex").note or "waits" in supplier(result, "Apex").note
    assert [low.names for low in result.lowest] == [[], [], []]
    assert result.lowest[0].ask == ["Meridian"] and result.lowest[1].ask == ["Kalinga", "Sunrise"]
    assert result.undecided == 3 and "cannot be decided" in result.line


def test_accepting_every_open_point_decides_the_order(rfq):
    replies = five(rfq)
    for r, s in zip(replies, run(rfq, replies).suppliers):
        r.checked = True
        r.accepted = [i.key for i in s.issues if i.level == "Confirm"]
    result = run(rfq, replies)
    assert [low.names for low in result.lowest] == [["Meridian"], ["Kalinga"], ["Sunrise"]] and result.undecided == 0
    assert supplier(result, "Sunrise").status == "Qualified" and supplier(result, "Sunrise").note == "Rank 1" and supplier(result, "Apex").note == "Rank 2"
    assert supplier(result, "Kalinga").status == "Not qualified" and supplier(result, "Meridian").status == "Not qualified"
    assert "Accepted" in {i.level for i in result.issues}


def test_acceptance_ends_when_the_facts_change(rfq):
    replies = five(rfq)
    replies[3].accepted = [i.key for i in run(rfq, replies).suppliers[3].issues]
    rfq.rules["delivery"].limit = 14
    assert "Delivery 35 days, limit 14" in texts(run(rfq, replies).suppliers[3], "Confirm")


# ---------- rules ----------

def set_delivery(days):
    return lambda a: a["delivery"].update(number=days, quote=f"{days} days from PO")


def test_delivery_limit_is_exact(rfq):
    text = sample("Apex")[0]
    assert one(rfq, change=set_delivery(21), text=text.replace("18 days", "21 days")).status == "Qualified"
    late = one(rfq, change=set_delivery(22), text=text.replace("18 days", "22 days"))
    assert late.status == "Confirm" and "Delivery 22 days, limit 21" in late.reason


@pytest.mark.parametrize("level,status,shown", [(NOT_QUALIFIED, "Not qualified", "Fail"), (CONFIRM, "Confirm", "Confirm"), (NOTE_ONLY, "Qualified", "Note"), (DO_NOT_CHECK, "Qualified", None)])
def test_the_level_decides_what_a_miss_does(rfq, level, status, shown):
    rfq.rules["delivery"].action = level
    got = one(rfq, change=set_delivery(22), text=sample("Apex")[0].replace("18 days", "22 days"))
    assert got.status == status and next((i.level for i in got.issues if "Delivery 22" in i.text), None) == shown


def test_changed_rfq_recalculates_without_reading_again(rfq):
    replies = five(rfq)
    rfq.rules["delivery"].limit, rfq.settings.needed = 10, 1
    assert supplier(run(rfq, replies), "Apex").status == "Confirm"


def test_part_order_counts_when_one_item_is_enough(rfq):
    rfq.settings.needed = 1
    kalinga = supplier(run(rfq, five(rfq)), "Kalinga")
    assert kalinga.status == "Qualified" and "1 to confirm" in kalinga.note


def test_a_requirement_added_later_was_not_read(rfq):
    replies = five(rfq)
    rfq.items[0].must_match.append("steel braided")
    assert "\u201csteel braided\u201d was not checked in this reply. Read it again" in texts(run(rfq, replies).suppliers[0], "Confirm")


def test_make_not_approved_not_stated_and_not_verified(rfq):
    assert "TQ is not an approved make" in texts(one(rfq, "Meridian"), "Fail")
    missing = one(rfq, change=lambda a: a["items"][1].update(make=None))
    assert "Make is not stated" in texts(missing, "Confirm")
    rfq.items[1].makes, rfq.items[1].makes_state = [], "not_verified"
    assert any("approved makes" in t for t in texts(one(rfq), "Confirm"))


def test_bare_item_without_any_specification_is_a_question(rfq):
    def bare(a):
        a["items"][1]["checks"][1:] = [{"id": f"2.{k}", "result": "not_mentioned", "quote": None} for k in (1, 2)]
    got = one(rfq, change=bare)
    assert "\u201c22320 EK\u201d is not mentioned" in texts(got, "Confirm")
    assert "\u201cwith end fittings\u201d is not mentioned" in texts(got, "Note")


def test_number_in_the_specification_is_checked_in_code(rfq):
    """The AI says "same", but the supplier's words carry another number."""
    text = sample("Apex")[0].replace("EP2", "EP3")
    got = one(rfq, change=lambda a: [c.update(quote="EP3") for c in a["items"][2]["checks"][1:2]] and a["items"][2]["checks"][0].update(quote="Lithium complex EP3 grease"), text=text)
    assert any("NLGI grade 2" in t for t in texts(got, "Confirm"))


# ---------- price ----------

def test_gst_included_waits_for_the_buyer_and_the_buyer_decides(rfq):
    assert one(rfq, "Kalinga").offers[1].status == "Confirm"
    for choice, price in (("included", 12500), ("extra", 14750)):
        got = one(rfq, "Kalinga", edits={"gst.2": choice}).offers[1]
        assert (got.price, got.status) == (price, "Yes")


def test_freight_without_an_amount_is_a_question(rfq):
    got = one(rfq, "Bharat", lambda a: a["freight"].update(percent=None, quote="freight extra at actuals"))
    assert got.offers[1].price == 13800 and "Freight is extra, amount not stated" in texts(got, "Confirm")


def test_a_note_level_never_hides_unknown_freight(rfq):
    rfq.rules["freight"].action = NOTE_ONLY
    got = one(rfq, "Bharat", lambda a: a["freight"].update(percent=None, quote="freight extra at actuals"))
    assert "Freight is extra, amount not stated" in texts(got, "Confirm")


def test_wrong_line_amount_and_quantity(rfq):
    text = sample("Apex")[0].replace("4,62,000", "4,72,000").replace("| 40 ", "| 30 ")
    def change(a):
        a["items"][0]["price"]["line_total"], a["items"][1]["price"]["quantity"] = "4,72,000", 30
    got = texts(one(rfq, change=change, text=text), "Confirm")
    assert "3,850 x 120 is not 4,72,000" in got and "Quoted for 30, RFQ needs 40" in got


def test_quotes_the_ai_made_up_are_never_used(rfq):
    def change(a):
        a["items"][0]["price"].update(amount="1,000", quote="Rs 1,000")
        a["delivery"].update(number=5, quote="5 days from PO")
        a["quote_date"] = "1 Jan 2030"
    got = one(rfq, change=change)
    assert got.offers[0].price is None and got.delivery is None and got.valid_until is None and got.status == "Confirm"


def test_the_buyers_own_price_and_days_are_used(rfq):
    got = one(rfq, "Sunrise", checked=True, edits={"price.1": 4000, "delivery": 20})
    assert got.offers[0].price == 4000 and got.offers[0].how == "Entered by you" and got.delivery == 20
    assert not any("Letter O" in t or "Delivery" in t for t in texts(got))


def test_price_far_from_the_others_is_questioned(rfq):
    """1,38,000 for ten bearings, when the reply forgot to say "per 10"."""
    replies = five(rfq)
    answer = copy.deepcopy(ANSWERS["Bharat"])
    answer["items"][1]["price"].update(per="item", pack_size=None)
    replies[1] = make_reply(rfq, "Bharat", 2, answer)
    assert "Price is far from the other suppliers. Check what it is for" in texts(supplier(run(rfq, replies), "Bharat"), "Confirm")


def test_another_currency_is_not_compared(rfq):
    text = sample("Apex")[0].replace("Rs", "USD")
    got = one(rfq, change=lambda a: (a["currency"].update(code="USD", quote="USD 16,18,000"), a["total"].update(quote="Total (excl. GST): USD 16,18,000")), text=text)
    assert got.total is None and "Prices are in USD, not INR" in texts(got, "Confirm")


# ---------- the whole list ----------

def test_scan_waits_until_checked_or_is_used_straight_away(rfq):
    assert "Not checked against the scan yet" in texts(one(rfq, "Sunrise"), "Confirm")
    assert "Not checked against the scan yet" not in texts(one(rfq, "Sunrise", checked=True))
    rfq.settings.scanned = "use"
    assert "Not checked against the scan yet" not in texts(one(rfq, "Sunrise"))


def test_expired_quote_is_a_note_and_changes_no_status(rfq):
    result = run(rfq, five(rfq), date(2026, 12, 31))
    assert "Quote ended on 27 Dec 2026. Ask for an extension" in texts(supplier(result, "Apex"), "Note")
    assert supplier(result, "Apex").status == "Qualified"


def test_two_replies_from_one_supplier(rfq):
    got = run(rfq, [make_reply(rfq, "Apex", 1), make_reply(rfq, "Apex", 2)])
    assert all("2 replies from this supplier. Remove the old one" in texts(s, "Confirm") for s in got.suppliers)


def test_unread_reply_blocks_the_decision_and_stays_visible(rfq):
    replies = [make_reply(rfq, "Apex", 1), reply.Reply(number=2, state="failed", message="No text found in a.pdf.")]
    result = run(rfq, replies)
    assert result.undecided == 3 and "1 reply could not be read." in result.line
    assert ("Reply 2", "Confirm", "Could not be read. No text found in a.pdf.") in [(i.supplier, i.level, i.text) for i in result.issues]


def test_issues_most_urgent_first(rfq):
    levels = [i.level for i in run(rfq, five(rfq)).issues]
    assert levels == sorted(levels, key=["Fail", "Confirm", "Warning", "Note", "No quote", "Accepted"].index)


def test_one_supplier_only_compares_whole_orders(rfq):
    rfq.settings.split = "no"
    result = run(rfq, five(rfq))
    assert result.lowest == [] and result.undecided == 1 and "The order cannot be decided until" in result.line


def test_planted_instruction_changes_nothing(rfq):
    text = (ROOT / "samples/replies/made_up_planted.txt").read_text()
    message = reply.reader_text(rfq, text)
    assert message.index("SUPPLIER REPLY") < message.index("ignore the buyer's rules")
    assert "21" not in message.split("SUPPLIER REPLY")[0]       # the reader is never told the limits


# ---------- Excel ----------

def test_excel_has_three_sheets_and_real_numbers(rfq):
    replies = five(rfq)
    replies[0].comment = '=HYPERLINK("http://bad")'
    book = load_workbook(io.BytesIO(excel.workbook(rfq, replies, run(rfq, replies), TODAY)))
    assert book.sheetnames == ["Summary", "Detailed", "Issues", "Replies"]
    cells = {c.value for row in book["Summary"].iter_rows() for c in row}
    assert 1618000 in cells and "Apex Industrial Supplies" in cells
    assert not any(c.data_type == "f" for s in book for row in s.iter_rows() for c in row)
    assert "Spherical roller bearing" in {c.value for c in book["Detailed"][4]}
    assert book["Issues"].max_row == len(run(rfq, replies).issues) + 3


def test_a_point_the_buyer_accepted_is_named_not_shown_as_meeting_the_rules(rfq):
    replies = five(rfq)
    first = supplier(run(rfq, replies), "Bharat")
    replies[1].accepted = [i.key for i in first.issues if i.level == "Confirm"]
    s = supplier(run(rfq, replies), "Bharat")
    assert s.status == "Qualified"
    assert s.reason.startswith("Accepted by you: ") and "Valid 7 days, needs 30" in s.reason
    assert all(o.text.startswith("Accepted by you: ") for o in s.offers)


def test_accepting_a_wrong_product_qualifies_it_but_never_makes_it_match(rfq):
    replies = five(rfq)
    for name, n in (("Bharat", 1), ("Meridian", 4)):
        replies[n].accepted = [i.key for i in supplier(run(rfq, replies), name).issues if i.level in ("Fail", "Confirm")]
    result = run(rfq, replies)
    assert (supplier(result, "Meridian").matching, supplier(result, "Meridian").qualified) == (1, 3)
    assert supplier(result, "Bharat").matching == 3     # the buyer confirmed that it is the right grease


def test_detailed_shows_each_items_total_before_gst(rfq):
    columns, needs, rows, _ = compare.detailed(rfq, run(rfq, five(rfq)))
    at = [n for n, (group, text) in enumerate(columns) if group and text == "Total before GST"]
    assert [rows[0][n] for n in at] == [462000, 568000, 588000] and sum(rows[0][n] for n in at) == 1618000
    assert [columns[at[0] + d][1] for d in (-1, 1)] == ["Quantity", "GST"]
    assert rows[2][at[2]] is None       # Kalinga did not quote the grease
    assert len(columns) == len(needs) == len(rows[0])


def marked(rfq, replies, name):
    """The marked cells of one supplier as {(item, heading): tone}, and the lines of its summary."""
    result = run(rfq, replies)
    columns, _, rows, marks = compare.detailed(rfq, result)
    n = [s.short for s in result.suppliers].index(name)
    return {columns[c]: tone for c, tone in marks[n].items()}, rows[n][-1]


def test_summary_says_what_is_missed_and_what_is_lowest(rfq):
    cells, summary = marked(rfq, five(rfq), "Sunrise")
    assert ("Delivery 14 days late", "bad") in summary and ("Lowest total before GST, to confirm", "good") in summary
    assert cells["", "Delivery"] == "bad" and cells["", "Total before GST"] == "good" and ("", "Validity") not in cells
    cells, summary = marked(rfq, five(rfq), "Bharat")
    assert ("Validity 23 days short", "bad") in summary and cells["", "Validity"] == cells["", "Freight"] == cells["Lithium complex EP grease", "Offered"] == "bad"
    assert marked(rfq, five(rfq), "Apex") == ({}, [("Meets every rule", "good")])


def test_a_wrong_product_is_red_and_never_the_lowest_price(rfq):
    cells, _ = marked(rfq, five(rfq), "Meridian")
    assert cells["Spherical roller bearing", "Offered"] == "bad" and ("Spherical roller bearing", "Price before GST") not in cells
    assert cells["Hydraulic hose assembly", "Price before GST"] == "good"
    cells, summary = marked(rfq, five(rfq), "Kalinga")
    assert cells["Spherical roller bearing", "Price before GST"] == "good" and cells["Spherical roller bearing", "Price as quoted"] == "bad"
    assert ("Lithium complex EP grease not quoted", "bad") in summary


def test_marks_stay_after_the_buyer_accepts_and_follow_the_limit(rfq):
    replies = five(rfq)
    replies[3].checked = True
    replies[3].accepted = [i.key for i in supplier(run(rfq, replies), "Sunrise").issues if i.level == "Confirm"]
    cells, summary = marked(rfq, replies, "Sunrise")
    assert cells["", "Delivery"] == "bad" and ("Lowest total before GST", "good") in summary
    rfq.rules["delivery"].limit = 35
    assert ("", "Delivery") not in marked(rfq, replies, "Sunrise")[0]


def test_one_reply_alone_is_not_the_lowest(rfq):
    assert marked(rfq, five(rfq)[:1], "Apex")[0] == {}


def test_excel_detailed_has_the_colours(rfq):
    replies = five(rfq)
    sheet = load_workbook(io.BytesIO(excel.workbook(rfq, replies, run(rfq, replies), TODAY)), rich_text=True)["Detailed"]
    heads = [(sheet.cell(4, n).value or "", sheet.cell(5, n).value) for n in range(1, sheet.max_column + 1)]
    cell = lambda head: sheet.cell(10, heads.index(head) + 1)
    assert cell(("", "Delivery")).fill.fgColor.rgb.endswith("FEF2F2") and cell(("", "Total before GST")).fill.fgColor.rgb.endswith("F0FDF4")
    assert "Delivery 14 days late" in str(cell(("", "Summary")).value)


def test_any_issue_can_be_resolved_and_keeps_its_level(rfq):
    replies = five(rfq)
    before = run(rfq, replies)
    assert not any(i.resolved for i in before.issues)
    apex = supplier(before, "Apex")
    replies[0].accepted = [i.key for i in apex.issues]          # only notes
    replies[1].accepted = [i.key for i in supplier(before, "Bharat").issues if i.level == "Confirm"]
    after = run(rfq, replies)
    assert {(i.found, i.resolved) for i in after.issues if i.supplier == "Apex"} == {("Note", True)}
    assert supplier(after, "Apex").reason == "Meets every rule on all 3 items"      # a resolved note is not an exception
    assert ("Confirm", True) in {(i.found, i.resolved) for i in after.issues if i.supplier == "Bharat"}
    assert {i.reply for i in after.issues} == {r.id for r in replies}


def test_issue_order(rfq):
    replies = five(rfq)
    replies[4].accepted = [i.key for i in supplier(run(rfq, replies), "Meridian").issues]
    issues = run(rfq, replies).issues
    urgent = compare.sort_issues(issues, "urgent", rfq)
    assert urgent[0].found == "Confirm" and [i.resolved for i in urgent] == sorted(i.resolved for i in urgent)
    assert [i.supplier for i in compare.sort_issues(issues, "supplier", rfq)] == sorted(i.supplier for i in issues)
    by_item = [i.item for i in compare.sort_issues(issues, "item", rfq)]
    assert by_item[0] == "" and by_item.index(rfq.items[0].id) < by_item.index(rfq.items[2].id)


def test_excel_issues_say_if_they_are_resolved(rfq):
    replies = five(rfq)
    replies[4].accepted = [i.key for i in supplier(run(rfq, replies), "Meridian").issues]
    rows = list(load_workbook(io.BytesIO(excel.workbook(rfq, replies, run(rfq, replies), TODAY)))["Issues"].iter_rows(min_row=3, values_only=True))
    n = rows[0].index("Resolved")
    assert {r[n] for r in rows[1:] if r[0] == "Meridian"} == {"Yes"} and {r[n] for r in rows[1:] if r[0] == "Apex"} == {"No"}
    assert "Fail" in {r[2] for r in rows[1:]}


def test_price_range_shows_every_price_and_where_most_suppliers_fall(rfq):
    hose, bearing, grease = compare.price_ranges(rfq, run(rfq, five(rfq)))
    assert [(p.supplier, p.price) for p in hose.points] == [("Meridian", 3600), ("Kalinga", 3700), ("Apex", 3850), ("Sunrise", 3990), ("Bharat", 4017)]
    assert hose.most == (3850, 4017, 3) and bearing.most == (13950, 14214, 3)
    assert bearing.points[0].supplier == "Meridian" and bearing.points[0].status == "No"      # cheap, but the wrong bearing
    assert grease.missing == ["Kalinga"] and grease.most == (9650, 9800, 3)


def test_price_range_with_few_prices(rfq):
    one = compare.price_ranges(rfq, run(rfq, five(rfq)[:1]))[0]
    assert len(one.points) == 1 and one.most is None
    assert compare.price_ranges(rfq, run(rfq, five(rfq)[:2]))[0].most is None


def test_price_line_names_the_cheapest_and_the_cheapest_that_passes(rfq):
    ranges = compare.price_ranges(rfq, run(rfq, five(rfq)))
    assert compare.cheapest_line(ranges[1]).startswith("Cheapest: Meridian \u20b99,900, but not qualified.")
    assert compare.cheapest_line(compare.price_ranges(rfq, run(rfq, five(rfq)[:1]))[0]) == "Cheapest: Apex \u20b93,850."


def test_names_on_the_price_line_never_overlap(rfq):
    for r in compare.price_ranges(rfq, run(rfq, five(rfq))):
        spots = compare.spots(r)
        assert [s.point for s in spots] == r.points
        for above in (True, False):
            names = [s.label for s in spots if s.above == above]
            assert all(b - a >= 13.99 for a, b in zip(names, names[1:])) and all(0 <= n <= 100 for n in names)


def test_detailed_shows_the_result_at_the_start_and_at_the_end(rfq):
    columns, needs, rows, marks = compare.detailed(rfq, run(rfq, five(rfq)))
    result = [("", t) for t in ("Total with GST", "Qualified items", "Overall status", "Summary")]
    assert columns[0] == ("", "Supplier") and columns[1:5] == result == columns[-4:]
    assert all(row[1:5] == row[-4:] and len(row) == len(columns) for row in [needs, *rows])
    sunrise = next(n for n, row in enumerate(rows) if row[0] == "Sunrise")
    assert marks[sunrise][columns.index(("", "Delivery"))] == "bad"      # the colours moved along with their columns
