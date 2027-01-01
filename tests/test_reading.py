"""Reading in the background and storing replies, with a fake `claude`."""
import json
import time

import pytest

from src import agent, reading, store
from src.source_check import InputError
from tests.reply_answers import ANSWERS, ROOT, SCAN_TEXT, benchmark_rfq

SAMPLES = ROOT / "samples/replies"


@pytest.fixture
def rfq(data_dir):
    rfq = benchmark_rfq()
    rfq.revision = 0
    store.save(rfq)
    return rfq


def fake_reader(fake, copied=None, before=""):
    """Answers with the sample whose name is in the text. For pictures, with the copied page."""
    fake(f"""{before}
answers = json.loads({json.dumps(json.dumps(ANSWERS))})
if "stream-json" in sys.argv:
    assert json.loads(text)["message"]["content"][0]["type"] == "image"
    out = {{"pages": {copied if copied is not None else [SCAN_TEXT]!r}}}
else:
    out = next(a for a in answers.values() if a["supplier"].split()[0].lower() in text.lower())
print(json.dumps({{"type": "result", "is_error": False, "structured_output": out}}))""")


def files(*names):
    return [(n, (SAMPLES / n).read_bytes()) for n in names]


def finished(rfq, count=1):
    for _ in range(150):
        found = reading.replies(rfq.id)
        if len(found) == count and all(r.state in ("read", "failed") for r in found):
            return found
        time.sleep(0.1)
    raise AssertionError([r.state for r in reading.replies(rfq.id)])


def test_reads_and_stores(rfq, fake):
    fake_reader(fake)
    reading.add(rfq, files("apex_email.txt"))
    reading.add(rfq, files("sunrise_scan.pdf"))
    apex, sunrise = finished(rfq, 2)
    assert (apex.number, apex.state, apex.answer["supplier"]) == (1, "read", "Apex Industrial Supplies")
    assert sunrise.picture and "3,99O" in sunrise.text and len(store.pages(rfq.id, sunrise.id)) == 1
    assert (store.reply_folder(rfq.id, sunrise.id) / "file-0.pdf").read_bytes() == (SAMPLES / "sunrise_scan.pdf").read_bytes()


def test_a_file_that_cannot_be_used_is_not_stored(rfq):
    with pytest.raises(InputError):
        reading.add(rfq, [("a.msg", b"x")])
    assert reading.replies(rfq.id) == []


def test_failure_keeps_the_reply_and_it_can_be_read_again(rfq, fake):
    fake("sys.exit(1)")
    reading.add(rfq, files("apex_email.txt"))
    failed = finished(rfq)[0]
    assert failed.state == "failed" and "paste the reply" in failed.message and "form" not in failed.message
    store.update_reply(rfq.id, failed.id, accepted=["x"], edits={"price.1": 1}, comment="call them")
    fake_reader(fake)
    reading.again(rfq.id, failed)
    read = finished(rfq)[0]
    assert (read.state, read.accepted, read.edits, read.comment) == ("read", [], {}, "call them")


def test_scan_with_a_page_missing_in_the_copy_fails(rfq, fake):
    fake_reader(fake, copied=[])
    reading.add(rfq, files("sunrise_scan.pdf"))
    assert "could not be copied out" in finished(rfq)[0].message


def test_removed_reply_stops_and_its_number_is_not_used_again(rfq, fake):
    fake_reader(fake, before="time.sleep(30)")
    reading.add(rfq, files("apex_email.txt"))
    time.sleep(0.5)
    reading.remove(rfq.id, reading.replies(rfq.id)[0].id)
    assert reading.replies(rfq.id) == []
    time.sleep(0.5)
    assert not agent._running
    fake_reader(fake)
    reading.add(rfq, files("apex_email.txt"))
    assert finished(rfq)[0].number == 2


def test_app_stopped_while_reading(rfq, fake):
    fake_reader(fake)
    reading.add(rfq, files("apex_email.txt"))
    reply = finished(rfq)[0]
    store.update_reply(rfq.id, reply.id, state="reading")
    assert reading.replies(rfq.id)[0].message == "Reading was stopped. Try again."


def test_file_names_never_become_paths(rfq, fake):
    fake_reader(fake)
    reading.add(rfq, [("../../x/../evil.txt", (SAMPLES / "apex_email.txt").read_bytes())])
    reply = finished(rfq)[0]
    assert sorted(p.name for p in store.reply_folder(rfq.id, reply.id).iterdir()) == ["file-0.txt", "reply.json"]
