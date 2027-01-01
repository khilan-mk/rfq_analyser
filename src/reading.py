"""Reads replies in the background, a few at a time. The buyer can leave the page meanwhile."""
import sys
import threading
from datetime import datetime

from src import agent, store
from src.reply import Reply, check_reply, reader_text
from src.reply_files import Files, join, read_files

AT_ONCE = threading.Semaphore(3)
_jobs = {}      # reply id -> the AI call that runs now, or None between calls


def add(rfq, files):
    """Checks the files, stores the reply and starts reading. Raises InputError if a file cannot be used."""
    found = read_files(files)
    reply = Reply(files=[name for name, _ in files], how=found.how, picture=bool(found.pictures), text=join(Files([p for p in found.parts if isinstance(p, str)], ""), []))
    store.add_reply(rfq.id, reply, files, found.pictures)
    _start(rfq.id, reply.id, found)


def again(rfq_id, reply):
    """Reads the stored files once more. The buyer's own values and accepted points end, they belong to the old reading."""
    folder = store.reply_folder(rfq_id, reply.id)
    paths = sorted(folder.glob("file-*"), key=lambda p: int(p.stem.split("-")[1]))
    store.update_reply(rfq_id, reply.id, state="waiting", message="", edits={}, accepted=[], checked=False)
    _start(rfq_id, reply.id, read_files([(name, path.read_bytes()) for name, path in zip(reply.files, paths)]))


def remove(rfq_id, reply_id):
    """Takes the reply off every sheet. The files stay in the data folder."""
    store.update_reply(rfq_id, reply_id, removed=True)
    if run := _jobs.pop(reply_id, None):
        run.cancel()


def replies(rfq_id):
    """The stored replies. One that was being read when the app stopped is shown as failed, not as reading for ever."""
    return [r if r.state in ("read", "failed") or r.id in _jobs else r.model_copy(update={"state": "failed", "message": "Reading was stopped. Try again."})
            for r in store.replies(rfq_id)]


def _start(rfq_id, reply_id, files):
    _jobs[reply_id] = None
    threading.Thread(target=_work, args=(rfq_id, reply_id, files), daemon=True).start()


class _Failed(Exception):
    pass


def _call(reply_id, name, answer_format, text, pictures=()):
    if reply_id not in _jobs:
        raise _Failed("")
    run = _jobs[reply_id] = agent.Run(agent.AGENTS / name, answer_format, text, pictures=pictures)
    run.wait()
    if run.state != "done":
        raise _Failed((run.message or "").replace(agent.BY_HAND, "or paste the reply\u2019s text."))
    return run


def _work(rfq_id, reply_id, files):
    values = {}
    try:
        with AT_ONCE:
            store.update_reply(rfq_id, reply_id, state="reading")
            copied, used = [], {}
            if files.pictures:
                run = _call(reply_id, "scan_copier.md", agent.COPY_ANSWER, "Copy out these pages.", files.pictures)
                copied, used = run.result["pages"], {"copied by": f"{run.agent.model}, version {run.agent.version}"}
                if len(copied) != len(files.pictures) or not any(c.strip() for c in copied):
                    raise _Failed("The scan could not be copied out. Try once more, or paste the reply\u2019s text.")
            text, rfq = join(files, copied), store.load(rfq_id)
            run = _call(reply_id, "reply_reader.md", agent.REPLY_ANSWER, reader_text(rfq, text))
            used |= {"model": run.agent.model, "agent version": run.agent.version, "time": datetime.now().isoformat(timespec="seconds")}
            values = {"state": "read", "text": text, "answer": check_reply(run.result, text, rfq), "read_by": used}
    except _Failed as error:
        values = {"state": "failed", "message": str(error)}
    except Exception as error:      # whatever broke, the reply stays in the list with a reason
        print(f"\nReading a reply failed: {type(error).__name__}", file=sys.stderr, flush=True)
        values = {"state": "failed", "message": "Reading failed. Try once more, or paste the reply\u2019s text."}
    finally:
        try:
            store.update_reply(rfq_id, reply_id, **values)
        finally:
            _jobs.pop(reply_id, None)
