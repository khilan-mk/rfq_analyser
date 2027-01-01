"""One folder per RFQ: source.txt, rfq.json, and one folder per reply. Folder names are random, never taken from a document."""
import os
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

from src.reply import Reply
from src.schema import RFQ


class StaleError(Exception):
    """The RFQ on disk is newer than the one being saved."""


def folder():
    return Path(os.environ.get("RFQ_DATA") or Path(__file__).resolve().parent.parent / "data/rfqs")


def _path(rfq_id, name):
    if not re.fullmatch(r"[0-9a-f]{12}", rfq_id):
        raise ValueError("not an RFQ id")
    return folder() / rfq_id / name


def _write(path, text):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def save(rfq, source=None):
    """Writes the RFQ and raises its revision number by one."""
    path = _path(rfq.id, "rfq.json")
    if path.exists() and load(rfq.id).revision != rfq.revision:
        raise StaleError
    path.parent.mkdir(parents=True, exist_ok=True)
    if source is not None:
        _write(path.with_name("source.txt"), source)
    new = rfq.model_copy(update={"revision": rfq.revision + 1, "updated": datetime.now(timezone.utc).isoformat()})
    _write(path, new.model_dump_json(indent=2))
    rfq.revision, rfq.updated = new.revision, new.updated


def load(rfq_id):
    return RFQ.model_validate_json(_path(rfq_id, "rfq.json").read_text(encoding="utf-8"))


def source(rfq_id):
    path = _path(rfq_id, "source.txt")
    return path.read_text(encoding="utf-8") if path.exists() else ""


def list_all():
    """The RFQs, newest first, and the paths of files that cannot be read."""
    good, broken = [], []
    for path in sorted(folder().glob("*/rfq.json")):
        try:
            good.append(RFQ.model_validate_json(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            broken.append(path)
    return sorted(good, key=lambda r: r.updated, reverse=True), broken


def saved_numbers():
    return [(r.id, r.name, r.number) for r in list_all()[0] if r.state == "saved"]


# ---------- replies ----------

_lock = threading.RLock()       # the reader and the screen write to the same reply


def reply_folder(rfq_id, reply_id):
    if not re.fullmatch(r"[0-9a-f]{12}", reply_id):
        raise ValueError("not a reply id")
    return _path(rfq_id, "replies") / reply_id


def replies(rfq_id, removed=False):
    """The replies in the order they were added."""
    found = [Reply.model_validate_json(p.read_text(encoding="utf-8")) for p in _path(rfq_id, "replies").glob("*/reply.json")]
    return sorted((r for r in found if removed or not r.removed), key=lambda r: r.number)


def add_reply(rfq_id, reply, files, pictures):
    """Keeps the files as they arrived, next to the pictures the buyer compares with."""
    with _lock:
        reply.number = max([r.number for r in replies(rfq_id, removed=True)], default=0) + 1
        path = reply_folder(rfq_id, reply.id)
        path.mkdir(parents=True)
        for n, (name, data) in enumerate(files):
            kind = re.sub(r"[^a-z0-9]", "", name.lower().rsplit(".", 1)[-1])[:5]
            (path / f"file-{n}.{kind}").write_bytes(data)
        for n, data in enumerate(pictures):
            (path / f"page-{n:02}.png").write_bytes(data)
        _write(path / "reply.json", reply.model_dump_json(indent=2))


def update_reply(rfq_id, reply_id, **values):
    with _lock:
        path = reply_folder(rfq_id, reply_id) / "reply.json"
        reply = Reply.model_validate_json(path.read_text(encoding="utf-8")).model_copy(update=values)
        _write(path, reply.model_dump_json(indent=2))
        return reply


def pages(rfq_id, reply_id):
    return [p.read_bytes() for p in sorted(reply_folder(rfq_id, reply_id).glob("page-*.png"))]
