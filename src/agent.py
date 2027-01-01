"""Runs an agent file through Claude Code, on the user's own subscription. No API key."""
import atexit
import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import NamedTuple

from src.schema import ACTIONS, RULES

AGENTS = Path(__file__).resolve().parent.parent / "agents"
# Any of these would send the call somewhere other than the subscription.
REMOVED = ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"]

BY_HAND = "or fill in the form by hand."
MESSAGES = {
    "claude_not_found": f"Claude Code was not found on this computer. Install it and sign in, {BY_HAND}",
    "not_signed_in": f"Claude Code is not signed in. Run claude auth login in a terminal and try again, {BY_HAND}",
    "usage_limit": f"The Claude usage limit is reached. Try again after it resets, {BY_HAND}",
    "timeout": f"Reading took too long. Try once more, {BY_HAND}",
    "unusable_answer": f"The AI\u2019s answer could not be used. Try once more, {BY_HAND}",
    "failed": f"Reading failed. Try once more, {BY_HAND}",
    "not_saved": "Not saved. Check that the data folder can be written to, then try again.",
}


# ---------- the answer formats ----------

def _object(**fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def _list(of):
    return {"type": "array", "items": of}


def _one_of(*values):
    return {"type": "string", "enum": list(values)}


TEXT, MAYBE_TEXT, MAYBE_NUMBER = {"type": "string"}, {"type": ["string", "null"]}, {"type": ["number", "null"]}
LIMIT = _object(limit=MAYBE_NUMBER, quote=MAYBE_TEXT, problem=_one_of("none", "not_days", "other_start"))
STATED = _object(stated=_one_of("yes", "no", "not_stated"), quote=MAYBE_TEXT)

RFQ_ANSWER = _object(
    name=TEXT, description=TEXT, rfq_number=MAYBE_TEXT,
    items=_list(_object(name=TEXT, quotes=_list(TEXT), quantity_text=MAYBE_TEXT, unit=MAYBE_TEXT, must_match=_list(TEXT), makes=_list(TEXT))),
    delivery=LIMIT, validity=LIMIT, payment=LIMIT, gst=LIMIT,
    firm_price=STATED, currency=_object(code=MAYBE_TEXT, quote=MAYBE_TEXT), specification=STATED, freight=STATED, split=STATED,
    other_terms=_list(_object(text=TEXT, quote=TEXT)),
)
CHANGE_ANSWER = _object(changes=_list(_object(field=TEXT, value=TEXT)))

COPY_ANSWER = _object(pages=_list(TEXT))
PERIOD = _object(number=MAYBE_NUMBER, unit=_one_of("days", "weeks", "months", "other", "not_stated"), start=_one_of("as_asked", "other"), quote=MAYBE_TEXT)
GST = _one_of("included", "extra", "not_stated")
REPLY_ANSWER = _object(
    supplier=MAYBE_TEXT, quote_date=MAYBE_TEXT,
    items=_list(_object(
        item=TEXT, status=_one_of("quoted", "declined"), offered=MAYBE_TEXT, make=MAYBE_TEXT,
        checks=_list(_object(id=TEXT, result=_one_of("same", "different", "unclear", "not_mentioned"), quote=MAYBE_TEXT)),
        price=_object(amount=MAYBE_TEXT, quote=MAYBE_TEXT, per=_one_of("item", "pack", "measure", "unclear"), pack_size=MAYBE_NUMBER, measure_unit=MAYBE_TEXT,
                      measure_per_item=MAYBE_NUMBER, measure_quote=MAYBE_TEXT, quantity=MAYBE_NUMBER, line_total=MAYBE_TEXT, gst=GST, gst_quote=MAYBE_TEXT))),
    delivery=PERIOD, validity=PERIOD,
    payment=_object(kind=_one_of("credit", "advance", "other", "not_stated"), days=MAYBE_NUMBER, advance_percent=MAYBE_NUMBER, quote=MAYBE_TEXT),
    firm_price=STATED, freight=_object(stated=GST, percent=MAYBE_NUMBER, estimate={"type": "boolean"}, quote=MAYBE_TEXT),
    gst=_object(stated=GST, rate=MAYBE_NUMBER, quote=MAYBE_TEXT), currency=_object(code=MAYBE_TEXT, quote=MAYBE_TEXT),
    total=_object(amount=MAYBE_TEXT, quote=MAYBE_TEXT), other=_list(_object(text=TEXT, quote=TEXT)),
)


# ---------- the agent file ----------

class Agent(NamedTuple):
    model: str
    effort: str
    timeout_seconds: int
    version: str
    prompt: str
    levels: dict      # rule -> what happens if it is not met


def load_agent(path):
    """Reads `key: value` lines between two --- lines, then the prompt."""
    def wrong(what):
        return ValueError(f"agents/{path.name}: {what}")
    try:
        _, head, prompt = path.read_text(encoding="utf-8").split("---\n", 2)
    except (OSError, ValueError):
        raise wrong("it needs settings between two --- lines, then the prompt.") from None
    values = {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in head.splitlines() if line.strip())}
    for key in ("model", "effort", "timeout_seconds", "version"):
        if not values.get(key):
            raise wrong(f"{key} is missing.")
    if values["effort"] not in ("low", "medium", "high", "xhigh", "max"):
        raise wrong(f"effort is \u201c{values['effort']}\u201d. Use low, medium, high, xhigh or max.")
    if not values["timeout_seconds"].isdigit() or values["timeout_seconds"] == "0":
        raise wrong(f"timeout_seconds is \u201c{values['timeout_seconds']}\u201d. Use a whole number above 0.")
    levels = {k.removeprefix("level."): v for k, v in values.items() if k.startswith("level.")}
    for key, level in levels.items():
        if key not in RULES or level not in ACTIONS:
            raise wrong(f"level.{key} is \u201c{level}\u201d. The rules are {', '.join(RULES)}. The levels are {', '.join(ACTIONS)}.")
    if not prompt.strip():
        raise wrong("the prompt is empty.")
    return Agent(values["model"], values["effort"], int(values["timeout_seconds"]), values["version"], prompt.strip(), levels)


# ---------- one call ----------

def _command(agent, schema, pictures=()):
    # Pictures only go in as stream-json, and that needs stream-json out. The last line is the same result object.
    form = ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] if pictures else ["--output-format", "json"]
    return ["claude", "-p", *form, "--json-schema", json.dumps(schema), "--system-prompt", agent.prompt,
            "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
            "--model", agent.model, "--effort", agent.effort]


def _message(text, pictures):
    if not pictures:
        return text
    images = [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(p).decode()}} for p in pictures]
    return json.dumps({"type": "user", "message": {"role": "user", "content": [*images, {"type": "text", "text": text}]}}) + "\n"


def _read_output(stdout):
    """The JSON object in the output. Claude Code can print a warning line before it."""
    for line in reversed(stdout.splitlines()):
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return {}


def _cause(output, status):
    """Names a failure, or None. `subtype` says "success" even on failure, so only `is_error` counts."""
    if output.get("is_error"):
        code, text = output.get("api_error_status"), str(output.get("result", "")).lower()
        if output.get("api_error") == "no_credential" or code == 401 or "not logged in" in text:
            return "not_signed_in"
        # ponytail: the usage limit text is a guess, we could not trigger it. Correct it when it is first seen.
        if code == 429 or "usage limit" in text or "limit reached" in text:
            return "usage_limit"
        return "failed"
    if status:
        return "failed"
    return None if output.get("structured_output") is not None else "unusable_answer"


_running = set()


class Run:
    """One AI call in the background. The result is used only if nobody cancelled it first."""

    def __init__(self, agent_path, schema, text, finish=lambda answer: answer, pictures=()):
        self.state = "running"      # running, done, failed, cancelled
        self.checking = False       # the AI has answered, and the answer is being checked
        self.cause = self.message = self.result = self.agent = self.process = None
        self.lock = threading.RLock()
        self._finish, self._started = finish, time.monotonic()
        self._thread = None
        try:
            self.agent = load_agent(Path(agent_path))
            self._folder = tempfile.TemporaryDirectory()
            # Its own process group, so that cancelling also stops whatever Claude Code started.
            self.process = subprocess.Popen(
                [shutil.which("claude") or "claude", *_command(self.agent, schema, pictures)[1:]],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                cwd=self._folder.name, env={k: v for k, v in os.environ.items() if k not in REMOVED}, start_new_session=True)
        except ValueError as error:
            self._fail("agent_file", f"Reading failed. {error}")
        except FileNotFoundError:
            self._fail("claude_not_found")
        except OSError:
            self._fail("failed")
        else:
            _running.add(self)
            self._thread = threading.Thread(target=self._work, args=(_message(text, pictures),), daemon=True)
            self._thread.start()

    def wait(self, seconds=None):
        if self._thread:
            self._thread.join(seconds)

    def cancel(self):
        with self.lock:
            if self.state == "running":
                self.state = "cancelled"
                self._kill()

    def _kill(self):
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass    # it has already ended

    def _work(self, text):
        try:
            try:
                stdout, _ = self.process.communicate(text, timeout=self.agent.timeout_seconds)
            except subprocess.TimeoutExpired:
                self._kill()
                self.process.communicate()
                return self._fail("timeout")
            output, status = _read_output(stdout), self.process.returncode
            self.checking = True
            if cause := _cause(output, status):
                return self._fail(cause)
            with self.lock:
                if self.state != "running":
                    return
                try:
                    self.result = self._finish(output["structured_output"])
                    self.state = "done"
                except OSError:
                    self._fail("not_saved")
                except Exception as error:  # whatever the answer broke, the buyer can still fill in the form
                    self._fail("unusable_answer", detail=type(error).__name__)
        finally:
            _running.discard(self)
            self._folder.cleanup()

    def _fail(self, cause, message=None, detail=""):
        with self.lock:
            if self.state != "running":
                return
            self.cause, self.message = cause, message or MESSAGES[cause]
            self.state = "failed"
        # For whoever runs the app. Never the RFQ text, the AI's answer or the environment.
        lines = {"cause": f"{cause} {detail}".strip(), "exit status": self.process.returncode if self.process else "not started",
                 "Claude Code": _claude_version(), "agent": f"{self.agent.model}, version {self.agent.version}" if self.agent else "not loaded",
                 "seconds": round(time.monotonic() - self._started, 1)}
        print("\nAI call failed\n" + "\n".join(f"  {k}: {v}" for k, v in lines.items()), file=sys.stderr, flush=True)


def _claude_version():
    try:
        return subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=5).stdout.strip()[:60]
    except (OSError, subprocess.TimeoutExpired):
        return "not found"


@atexit.register
def stop_all():
    for run in list(_running):
        run.cancel()
