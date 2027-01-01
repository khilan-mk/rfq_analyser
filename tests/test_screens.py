"""The screens, run by Streamlit's own test tool, with a fake `claude`."""
import json
import time

import pytest
from streamlit.testing.v1 import AppTest

from src import store
from src.schema import DO_NOT_CHECK, NOTE_ONLY
from src.source_check import check_answer
from tests.conftest import ANSWER, ROOT, SOURCE


def app():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()


def shown(at):
    """All text on the page."""
    assert not at.exception, at.exception
    parts = [e.proto.body for e in at.get("html")] + [m.value for m in at.markdown] + [b.label for b in at.button]
    return "\n".join(parts)


def click(at, label):
    return next(b for b in at.button if b.label == label).click().run()


def until(at, text):
    for _ in range(60):
        if text in shown(at):
            return at
        time.sleep(0.2)
        at.run()
    raise AssertionError(f"{text!r} never appeared in:\n{shown(at)}")


@pytest.fixture
def draft(answer, source):
    rfq = check_answer(answer, source)
    store.save(rfq, source)
    return rfq


@pytest.fixture
def saved(answer, source):
    rfq = check_answer(answer, source)
    rfq.state = "saved"
    store.save(rfq, source)
    return rfq


def number(at, rfq, field):
    return at.number_input(key=f"{rfq.id}:{field}")


# ---------- new RFQ ----------

def test_first_start():
    at = app()
    assert "New RFQ" in shown(at) and "No RFQs yet. Use + to add your first one." in shown(at)


def test_nothing_given():
    assert "Add a file or paste the RFQ first." in shown(click(app(), "Read RFQ"))


def test_both_given():
    at = app()
    at.file_uploader[0].set_value(("rfq.txt", SOURCE.encode(), "text/plain")).run()
    at.text_area(key="paste").input("x").run()
    assert "Use the file or the pasted text, not both." in shown(click(at, "Read RFQ"))


def test_file_without_text_asks_for_a_paste():
    at = app()
    at.file_uploader[0].set_value(("scan.txt", b"  ", "text/plain")).run()
    assert "No text found in scan.txt." in shown(click(at, "Read RFQ"))


def test_reading_ends_in_a_draft(fake):
    fake(f"time.sleep(1); print({json.dumps({'is_error': False, 'structured_output': ANSWER})!r})")
    at = app()
    at.text_area(key="paste").input(SOURCE).run()
    click(at, "Read RFQ")
    assert "Reading the RFQ" in shown(at) and "AI finds the items and rules" in shown(at)
    until(at, "Found 3 items and 7 rules. Check them, then save.")
    rfq = store.list_all()[0][0]
    assert rfq.state == "draft" and store.source(rfq.id) == SOURCE and rfq.read_by["model"] == "claude-opus-5-6"


def test_cancel_keeps_the_pasted_text(fake):
    fake("time.sleep(30)")
    at = app()
    at.text_area(key="paste").input(SOURCE).run()
    click(click(at, "Read RFQ"), "Cancel")
    assert at.text_area(key="paste").value == SOURCE and store.list_all() == ([], [])


def test_ai_failure_offers_the_form(fake):
    fake("sys.exit(3)")
    at = app()
    at.text_area(key="paste").input(SOURCE).run()
    click(at, "Read RFQ")
    until(at, "Reading failed. Try once more, or fill in the form by hand.")
    click(at, "Fill in by hand")
    assert "Check the new RFQ" in shown(at) and "need your input" in shown(at)
    assert store.source(store.list_all()[0][0].id) == SOURCE


# ---------- the form ----------

def test_missing_limit_blocks_and_opens_the_right_tab(draft):
    at = app()
    number(at, draft, "rule.validity.limit").set_value(None).run()
    assert "A rule has no limit. Enter one, or choose Do not check." in shown(at)
    assert number(at, draft, "rule.validity.limit").value is None
    click(at, "Save and add replies")
    assert at.session_state.tab == "Rules (7, 1 to fix)" and store.load(draft.id).state == "draft"
    number(at, draft, "rule.validity.limit").set_value(30).run()
    assert at.session_state.tab == "Rules (7)"
    click(at, "Save and add replies")
    assert "RFQ saved. Add the supplier replies." in shown(at) and "Add a supplier reply" in shown(at)
    assert store.load(draft.id).state == "saved"


def test_do_not_check_allows_a_blank_limit(draft):
    at = app()
    number(at, draft, "rule.validity.limit").set_value(None).run()
    at.selectbox(key=f"{draft.id}:rule.validity.action").set_value(DO_NOT_CHECK).run()
    click(at, "Save and add replies")
    assert store.load(draft.id).rules["validity"].limit is None


def test_a_draft_can_be_saved_with_blanks(draft):
    at = app()
    number(at, draft, "rule.validity.limit").set_value(None).run()
    click(at, "Save draft")
    assert "Saved." in shown(at) and store.load(draft.id).rules["validity"].limit is None


def test_removing_the_middle_item_keeps_the_others(draft):
    at = app()
    at.button(key=f"{draft.id}:remove.2").click().run()
    assert [at.text_area(key=f"{draft.id}:item.{n}.name").value for n in (1, 3)] == ["Hydraulic hose assembly", "Lithium complex EP grease"]
    assert number(at, draft, "item.3.quantity").value == 60 and number(at, draft, "settings.needed").value == 2
    click(at, "Add item")
    assert at.text_area(key=f"{draft.id}:item.4.name").value == "" and number(at, draft, "settings.needed").value == 3
    assert "Enter the item name." in shown(at)


def test_unsaved_edits_survive_a_visit_to_another_rfq(draft, answer, source):
    other = check_answer(answer, source)
    other.name = "Other"
    store.save(other, source)
    at = app()
    at.button(key=f"open:{draft.id}").click().run()
    number(at, draft, "rule.delivery.limit").set_value(28).run()
    at.button(key=f"open:{other.id}").click().run()
    assert number(at, other, "rule.delivery.limit").value == 21
    at.button(key=f"open:{draft.id}").click().run()
    assert number(at, draft, "rule.delivery.limit").value == 28


def test_same_number_is_refused(saved, draft):
    at = app()
    at.button(key=f"open:{draft.id}").click().run()
    assert "This RFQ number is already used by" in shown(at)
    click(at, "Save and add replies")
    assert store.load(draft.id).state == "draft" and at.session_state.tab.startswith("Details")


# ---------- a saved RFQ ----------

def test_settings_stay_after_a_reload(saved):
    at = app()
    assert "No replies yet." in shown(at)
    click(at, "RFQ config")
    number(at, saved, "settings.needed").set_value(1).run()
    click(at, "Save changes")
    assert "RFQ config saved." in shown(at)
    at = click(app(), "RFQ config")
    assert number(at, saved, "settings.needed").value == 1


def test_cancel_drops_the_edits(saved):
    at = click(app(), "RFQ config")
    number(at, saved, "rule.delivery.limit").set_value(99).run()
    click(at, "Cancel")
    click(at, "RFQ config")
    assert number(at, saved, "rule.delivery.limit").value == 21


def test_old_tab_is_refused_and_a_failed_write_keeps_the_edits(saved, monkeypatch):
    at = click(app(), "RFQ config")
    number(at, saved, "rule.delivery.limit").set_value(28).run()
    with monkeypatch.context() as m:
        m.setattr(store.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("full")))
        click(at, "Save changes")
    assert "Not saved. Your changes are still here." in shown(at) and number(at, saved, "rule.delivery.limit").value == 28
    store.save(store.load(saved.id))
    click(at, "Save changes")
    assert "changed in another tab" in shown(at) and store.load(saved.id).rules["delivery"].limit == 21


def test_broken_file_is_named_and_the_app_still_opens(saved, data_dir):
    (data_dir / "aaaaaaaaaaaa").mkdir()
    (data_dir / "aaaaaaaaaaaa/rfq.json").write_text("{")
    assert "Could not be opened. The file was not changed." in shown(app())


def test_outside_text_is_shown_as_plain_text(saved):
    saved.name = "<b>x</b> :red[y] $z$"
    store.save(saved)
    at = app()
    assert "&lt;b&gt;x&lt;/b&gt;" in shown(at) and "<b>x" not in shown(at)
    label = at.button(key=f"open:{saved.id}").label
    assert ":red[" not in label and "$z$" not in label


# ---------- change box ----------

def suggest(at, text):
    at.text_input(key="change").input(text).run()
    return click(at, "Suggest change")


def changes(*pairs):
    return f"print({json.dumps({'is_error': False, 'structured_output': {'changes': [{'field': f, 'value': v} for f, v in pairs]}})!r})"


def test_a_change_waits_for_apply(draft, fake):
    fake(changes(("rule.delivery.action", NOTE_ONLY), ("rule.delivery.limit", "soon")))
    at = until(suggest(app(), "delivery is a note"), "1 suggested change")
    action = f"{draft.id}:rule.delivery.action"
    assert "Not changed" in shown(at) and at.selectbox(key=action).value == "Confirm first"
    click(at, "Apply change")
    assert at.selectbox(key=action).value == NOTE_ONLY and "suggested change" not in shown(at)


def test_discard_changes_nothing(draft, fake):
    fake(changes(("rule.delivery.action", NOTE_ONLY)))
    at = click(until(suggest(app(), "x"), "1 suggested change"), "Discard")
    assert at.selectbox(key=f"{draft.id}:rule.delivery.action").value == "Confirm first"


def test_no_change_found(draft, fake):
    fake(changes())
    until(suggest(app(), "hello"), "No change found. Name the item or rule, and what to change.")
