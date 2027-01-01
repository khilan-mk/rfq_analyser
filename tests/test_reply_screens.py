"""The reply screens, run by Streamlit's own test tool. Reading is replaced by the hand-written answers."""
import io

import pytest
from openpyxl import load_workbook

from src import excel, reading, reply, store
from tests.reply_answers import ANSWERS, ROOT, benchmark_rfq, five
from tests.test_reading import fake_reader
from tests.test_screens import app, click, shown, until


@pytest.fixture
def rfq(data_dir):
    rfq = benchmark_rfq()
    rfq.revision = 0
    store.save(rfq)
    return rfq


@pytest.fixture
def replies(rfq):
    found = five(rfq)
    for r in found:
        store.add_reply(rfq.id, r, [], [])
    return found


def stored(rfq, number):
    return next(r for r in store.replies(rfq.id) if r.number == number)


def test_empty(rfq):
    text = shown(app())
    assert "Add a supplier reply" in text and "No replies yet. Add the first one above" in text and "Phase 2" not in text


def test_add_a_file_and_see_it_read(rfq, fake):
    fake_reader(fake)
    at = app()
    at.file_uploader[0].set_value([("apex_email.txt", (ROOT / "samples/replies/apex_email.txt").read_bytes(), "text/plain")]).run()
    at = until(click(at, "Add reply"), "Read. Meets every rule")
    assert "1 reply read." in shown(at) and "apex_email.txt" in shown(at)


def test_several_files_ask_whether_they_belong_together(rfq, fake):
    fake_reader(fake)
    files = [(n, (ROOT / "samples/replies" / n).read_bytes(), "text/plain") for n in ("apex_email.txt", "meridian_email.txt")]
    at = app()
    at.file_uploader[0].set_value(files).run()
    assert "Add as one reply" in shown(at)
    at = until(click(at, "Add as 2 separate replies"), "2 replies read.")
    assert len(store.replies(rfq.id)) == 2


def test_paste_and_a_file_are_one_reply(rfq, fake):
    fake_reader(fake)
    at = click(app(), "Paste email text")
    at.text_area(key="pastedreply").input((ROOT / "samples/replies/apex_email.txt").read_text()).run()
    until(click(at, "Add reply"), "Read. Meets every rule")
    assert stored(rfq, 1).files == ["Pasted text.txt"]


def test_bad_file_says_why_and_nothing_is_added(rfq):
    at = app()
    at.file_uploader[0].set_value([("old.txt", b" ", "text/plain")]).run()
    assert "No text found in old.txt" in shown(click(at, "Add reply")) and store.replies(rfq.id) == []


def test_list_shows_what_each_reply_needs(rfq, replies):
    text = shown(app())
    for words in ("Read. Meets every rule", "Read. 3 questions", "Compare with the scan", "Read. Fails", "Both files, as one reply", "3 items cannot be decided", "3 items to confirm"):
        assert words in text, words


def test_check_screen_edit_accept_and_undo(rfq, replies):
    at = app()
    bharat = replies[1]
    at.button(key=f"check:{bharat.id}").click().run()
    text = shown(at)
    assert "Back to replies" in text and "1,950 x 2 metres + 3% freight" in text and "<mark" in text
    at.text_input(key=f"used:{bharat.id}:price.1").input("4,100").run()
    assert stored(rfq, 2).edits == {"price.1": 4100} and "Entered by you" in shown(at)
    at.text_input(key=f"used:{bharat.id}:price.1").input("abc").run()
    assert stored(rfq, 2).edits == {"price.1": 4100} and "is not a number" in shown(at)
    at.number_input(key=f"used:{bharat.id}:validity").set_value(30).run()
    assert "Valid 7 days, needs 30" not in shown(at)
    click(at, "Accept this")
    assert len(stored(rfq, 2).accepted) == 1 and "Accepted by you" in shown(at)
    click(at, "Undo")
    assert stored(rfq, 2).accepted == []


def test_gst_choice(rfq, replies):
    at = app()
    kalinga = replies[2]
    at.button(key=f"check:{kalinga.id}").click().run()
    at.selectbox(key=f"used:{kalinga.id}:gst.2").select("extra").run()
    assert stored(rfq, 3).edits == {"gst.2": "extra"} and "Ask if" not in shown(at).split("Accept values")[0].split("Value")[-1]


def test_values_match_the_scan(rfq, replies):
    at = app()
    at.button(key=f"check:{replies[3].id}").click().run()
    click(at, "Values match the scan")
    assert stored(rfq, 4).checked and "Compare with the scan" not in shown(at)


def test_remove_reply(rfq, replies):
    at = app()
    at.button(key=f"check:{replies[4].id}").click().run()
    click(at, "Remove reply")
    assert len(store.replies(rfq.id)) == 4 and "Replies (4)" in str(at.tabs) + "".join(t.label for t in at.tabs)


def test_failed_reply_shows_the_reason_and_a_way_on(rfq):
    failed = reply.Reply(state="failed", message="Reading took too long.", files=["a.txt"], how="Text, read directly")
    store.add_reply(rfq.id, failed, [("a.txt", b"x")], [])
    at = app()
    assert "Could not be read" in shown(at)
    at.button(key=f"check:{failed.id}").click().run()
    assert "Reading took too long." in shown(at) and "Try again" in shown(at)


def test_summary_comment_edit_and_lowest_price(rfq, replies):
    at = app()
    text = shown(at)
    for words in ("Meets every rule on all 3 items", "Price range per item", "Most suppliers: 3 of 5 between", "\u20b916,18,000", "2 items only"):
        assert words in text, words
    at.text_input(key=f"comment:{replies[0].id}").input("Known supplier").run()
    assert stored(rfq, 1).comment == "Known supplier"
    at.button(key=f"edit:{replies[0].id}").click().run()
    assert "Back to replies" in shown(at)


def test_change_in_rfq_config_opens_settings(rfq, replies):
    at = click(app(), "Change in RFQ config")
    assert "When is a supplier qualified?" in shown(at) and at.session_state["tab_index"] == 3


def test_supplier_text_is_never_markup(rfq):
    bad = five(rfq)[0]
    bad.answer["supplier"] = "<img src=x onerror=alert(1)> Ltd"
    bad.answer["items"]["1"]["offered"] = "<script>alert(1)</script>"
    store.add_reply(rfq.id, bad, [], [])
    text = shown(app())
    assert "<img src=x" not in text and "<script>alert" not in text


def test_unsaved_config_edits_do_not_change_the_results(rfq, replies):
    at = click(app(), "RFQ config")
    at.number_input(key=f"{rfq.id}:rule.delivery.limit").set_value(5).run()
    at.button(key=f"open:{rfq.id}").click().run()
    assert "Delivery 18 days, limit 5" not in shown(at)


def test_issues_filter_sort_and_resolve(rfq, replies):
    at = app()
    sunrise = replies[3]
    rows = lambda: [b.key for b in at.button if str(b.key).startswith(("resolve:", "scan:"))]
    total = len(rows())
    at.multiselect(key="issues-supplier").select("Sunrise").run()
    assert 0 < len(rows()) < total and all(sunrise.id in k for k in rows())
    at.multiselect(key="issues-level").select("Confirm").run()
    late = next(k for k in rows() if "Delivery 35 days" in k)
    at.button(key=late).click().run()
    assert any("Delivery 35 days" in k for k in stored(rfq, 4).accepted)
    at.selectbox(key="issues-state").select("Resolved").run()
    assert rows() == [late] and "Showing 1 of" in shown(at)
    at.button(key=late).click().run()                   # open it again
    assert stored(rfq, 4).accepted == [] and "No issues match these filters." in shown(at)


def test_a_scan_is_resolved_on_its_own_screen(rfq, replies):
    at = app()
    at.button(key=f"scan:{replies[3].id}").click().run()
    assert "Values match the scan" in shown(at)
