"""The AI caller, with a fake `claude` command. No AI is called here."""
import json
import os
import time

import pytest

from src import agent

GOOD = {"is_error": False, "subtype": "success", "structured_output": {"name": "ok"}}
SIGNED_OUT = {"is_error": True, "subtype": "success", "api_error": "no_credential", "api_error_status": None, "result": "Not logged in \u00b7 Please run /login"}
BAD_MODEL = {"is_error": True, "subtype": "success", "api_error_status": 404, "api_error_type": "not_found_error", "result": "There's an issue with the selected model (x)."}

AGENT = "---\nmodel: claude-opus-5-6\neffort: low\ntimeout_seconds: 20\nversion: 7\n---\nRead the RFQ.\n"


@pytest.fixture
def agent_file(tmp_path):
    path = tmp_path / "test_agent.md"
    path.write_text(AGENT)
    return path


def says(answer, status=0, before=""):
    return f"print({before!r} + {json.dumps(answer)!r}); sys.exit({status})"


def finished(run):
    run.wait(15)
    assert run.state != "running"
    return run


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def gone(pid):
    for _ in range(50):
        if not alive(pid):
            return True
        time.sleep(0.1)
    return False


def until_file(path):
    for _ in range(100):
        if path.exists() and path.read_text():
            return path.read_text()
        time.sleep(0.1)
    raise AssertionError("the fake claude did not start")


def test_answer_reaches_finish(fake, agent_file):
    fake(says(GOOD))
    run = finished(agent.Run(agent_file, {}, "RFQ text", lambda a: a["name"].upper()))
    assert (run.state, run.result) == ("done", "OK")


def test_text_goes_in_on_standard_input_and_not_in_the_command(fake, agent_file):
    fake("print(json.dumps({'is_error': False, 'structured_output': {'text': text, 'args': sys.argv[1:], 'files': os.listdir('.')}}))")
    out = finished(agent.Run(agent_file, {"type": "object"}, "SECRET RFQ")).result
    assert out["text"] == "SECRET RFQ" and out["files"] == []
    assert not any("SECRET" in a for a in out["args"])
    pairs = dict(zip(out["args"], out["args"][1:]))
    assert pairs["--model"] == "claude-opus-5-6" and pairs["--effort"] == "low" and pairs["--tools"] == "" and pairs["--setting-sources"] == ""
    assert pairs["--system-prompt"] == "Read the RFQ." and "--strict-mcp-config" in out["args"] and "--no-session-persistence" in out["args"]


def test_key_settings_are_removed_so_the_subscription_is_used(fake, agent_file, monkeypatch):
    for name in agent.REMOVED:
        monkeypatch.setenv(name, "x")
    fake(f"print(json.dumps({{'is_error': False, 'structured_output': [n for n in {agent.REMOVED!r} if n in os.environ]}}))")
    assert finished(agent.Run(agent_file, {}, "x")).result == []


@pytest.mark.parametrize("body, cause, part", [
    (says(SIGNED_OUT, 1), "not_signed_in", "claude auth login"),
    (says({"is_error": True, "api_error_status": 401, "result": "x"}, 1), "not_signed_in", "claude auth login"),
    (says({"is_error": True, "api_error_status": 429, "result": "x"}, 1), "usage_limit", "usage limit is reached"),
    (says({"is_error": True, "result": "You've hit your usage limit"}, 1), "usage_limit", "usage limit is reached"),
    (says(BAD_MODEL, 1, "[claude-code:unrecognized_model] x\n"), "failed", "Reading failed. Try once more"),
    (says({"is_error": False, "structured_output": None}), "unusable_answer", "could not be used. Try once more"),
    ("print('not json')", "unusable_answer", "could not be used"),
    ("sys.exit(3)", "failed", "Reading failed."),
])
def test_each_failure_has_its_own_message(fake, agent_file, body, cause, part):
    fake(body)
    run = finished(agent.Run(agent_file, {}, "x"))
    assert (run.state, run.cause) == ("failed", cause)
    assert part in run.message and "fill in the form by hand" in run.message


def test_claude_is_missing(agent_file, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    run = finished(agent.Run(agent_file, {}, "x"))
    assert (run.state, run.cause) == ("failed", "claude_not_found") and "Install it and sign in" in run.message


def test_terminal_names_the_cause_and_never_the_text(fake, agent_file, capsys):
    fake("print(text, file=sys.stderr); print(text); sys.exit(4)")
    finished(agent.Run(agent_file, {}, "SECRET RFQ"))
    shown = capsys.readouterr().err
    assert "failed" in shown and "exit status: 4" in shown and "9.9.9" in shown and "SECRET" not in shown


def test_an_answer_that_finish_cannot_use(fake, agent_file):
    fake(says(GOOD))
    assert finished(agent.Run(agent_file, {}, "x", lambda a: a["missing"])).cause == "unusable_answer"


def test_a_draft_that_cannot_be_written(fake, agent_file):
    def finish(_):
        raise PermissionError("read only")
    fake(says(GOOD))
    run = finished(agent.Run(agent_file, {}, "x", finish))
    assert run.cause == "not_saved" and "data folder" in run.message


SLOW = "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\nopen({pids!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}')\ntime.sleep(60)"


def test_cancel_stops_everything_it_started(fake, agent_file, tmp_path):
    fake(SLOW.format(pids=str(tmp_path / "pids")))
    called = []
    run = agent.Run(agent_file, {}, "x", called.append)
    pids = [int(p) for p in until_file(tmp_path / "pids").split()]
    run.cancel()
    finished(run)
    assert run.state == "cancelled" and called == [] and all(gone(p) for p in pids)


def test_timeout_stops_everything_it_started(fake, agent_file, tmp_path):
    agent_file.write_text(AGENT.replace("20", "2"))
    fake(SLOW.format(pids=str(tmp_path / "pids")))
    run = finished(agent.Run(agent_file, {}, "x"))
    assert run.cause == "timeout" and "too long" in run.message
    assert all(gone(int(p)) for p in until_file(tmp_path / "pids").split())


def test_cancel_after_the_answer_arrived_saves_nothing(fake, agent_file):
    fake(says(GOOD))
    called = []
    run = agent.Run(agent_file, {}, "x", called.append)
    with run.lock:          # the answer is in, but the worker cannot save it yet
        run.process.wait(10)
        run.cancel()
    finished(run)
    assert run.state == "cancelled" and called == []


def test_cancel_after_finishing_changes_nothing(fake, agent_file):
    fake(says(GOOD))
    run = finished(agent.Run(agent_file, {}, "x"))
    run.cancel()
    assert run.state == "done"


def test_closing_the_app_stops_the_ai(fake, agent_file, tmp_path):
    fake(SLOW.format(pids=str(tmp_path / "pids")))
    agent.Run(agent_file, {}, "x")
    pids = [int(p) for p in until_file(tmp_path / "pids").split()]
    agent.stop_all()
    assert all(gone(p) for p in pids)


@pytest.mark.parametrize("old, new, part", [
    ("timeout_seconds: 20", "timeout_seconds: soon", "timeout_seconds"),
    ("model: claude-opus-5-6\n", "", "model"),
    ("effort: low", "effort: huge", "effort"),
    ("Read the RFQ.", "", "prompt"),
    ("effort: low", "effort: low\nlevel.delivery: Reject", "level.delivery"),
    ("effort: low", "effort: low\nlevel.dilivery: Note only", "level.dilivery"),
])
def test_a_mistake_in_the_agent_file_is_named(fake, agent_file, old, new, part):
    agent_file.write_text(AGENT.replace(old, new))
    fake(says(GOOD))
    run = finished(agent.Run(agent_file, {}, "x"))
    assert run.cause == "agent_file" and "test_agent.md" in run.message and part in run.message


def test_the_real_agent_files_load():
    for name in ("rfq_setup", "rfq_change"):
        assert agent.load_agent(agent.AGENTS / f"{name}.md").prompt


def test_levels_are_read_from_the_agent_file(agent_file):
    agent_file.write_text(AGENT.replace("effort: low", "effort: low\nlevel.firm_price: Note only"))
    assert agent.load_agent(agent_file).levels == {"firm_price": "Note only"}


def test_the_real_agent_starts_at_low_risk():
    levels = agent.load_agent(agent.AGENTS / "rfq_setup.md").levels
    assert [k for k, v in levels.items() if v == "Not qualified"] == ["specification"] and len(levels) == 7
