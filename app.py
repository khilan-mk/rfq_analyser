"""Quote Desk. Screens only: the rules are in src/schema.py, the calculation in src/compare.py and the AI in agents/."""
import re
from functools import partial
from datetime import datetime
from html import escape

import streamlit as st

from src import agent, compare, downloads, reading, reply_files, schema, store
from src.schema import ACTIONS, RULES, SCANNED, SPLIT
from src.source_check import InputError, check_answer, check_length, read_file

ss = st.session_state
TABS = ["Details", "Items", "Rules", "Settings"]
AMBER, GREEN, GREY = "amber", "green", "grey"

CSS = """
[data-testid=stHeader],[data-testid=stToolbar],[data-testid=stSidebarHeader]{display:none}
[data-testid=stSidebar]{width:248px!important;min-width:248px!important;border:0}
[data-testid=stSidebar]>*{border:0!important}
[data-testid=stSidebarContent]{padding:0;scrollbar-gutter:auto}
[data-testid=stSidebarUserContent]{padding:24px 16px;width:100%}
.st-key-head{margin-bottom:12px}
[data-testid=stMainBlockContainer]{padding:32px 36px 40px;max-width:none}
h1.t{margin:0;padding:0;font-size:30px;line-height:38px;font-weight:600;letter-spacing:0}
p.x{margin:0;font-size:16px;line-height:24px}p.h{font-weight:500}p.s{font-size:15px;line-height:22px}p.q{font-size:14px;line-height:22px}
p.right{text-align:right}p.big{font-size:20px;line-height:28px;font-weight:600}
.grey{color:#B4B7C0}.amber{color:#FBBF24}.green{color:#4ADE80}.red{color:#FCA5A5}p:is(.amber,.green,.red):is(.q,.s){font-weight:500}
.brand{padding:0 8px;font-size:17px;line-height:24px;font-weight:600}
[data-testid=stButton] button,[data-testid=stFileUploaderDropzone] button{min-height:44px;padding:0 18px;font-weight:500;background:transparent}
[data-testid=stButton] button p{font-size:15px;font-weight:500}
[data-testid=stButton] button[kind=primary]{background:#FAFAFA;color:#0B0C0E}
[data-testid=stButton] button[kind=primary] p{color:#0B0C0E}
[data-testid=stButton] button[kind=tertiary]{padding:0;min-height:32px}
[data-testid=stButton] button[kind=tertiary] p{font-size:14px;text-decoration:underline;color:#B4B7C0}
[data-testid=stButton] button:disabled{opacity:.45}
.st-key-new button{width:44px;padding:0}
.st-key-new button *{gap:0!important;margin:0!important}
.st-key-new button [data-testid=stIconMaterial]{font-size:22px}
.st-key-new button p{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
[class*=st-key-open-] button{height:auto;justify-content:flex-start;text-align:left;border:0;padding:12px}
[class*=st-key-open-] button>div{justify-content:flex-start}
[class*=st-key-open-] button p{text-align:left;line-height:21px}
[data-testid=stTabs] [role=tablist]{gap:24px}
[data-testid=stTab]{height:44px;padding:0 4px}
[data-testid=stTab] p{font-size:15px;font-weight:500;color:#A9ACB5}
[data-testid=stTab][aria-selected=true] p{color:#FAFAFA}
[data-testid=stTabs] [role=tabpanel]{padding-top:28px}
[data-testid=stWidgetLabel] p{font-size:15px;font-weight:500}
[data-testid=stNumberInputContainer],[data-testid=stTextInputRootElement]{min-height:44px}
[data-testid=stSelectbox] [role=group],[data-testid=stMultiSelect] [role=group]{min-height:44px}
[data-testid=stNumberInputStepUp],[data-testid=stNumberInputStepDown],[data-testid=stNumberInputClearButton]{display:none}
[class*=st-key-limit-]{min-height:44px}
[class*=st-key-qty-] input{padding:0 9px}
input,textarea{font-size:15px!important}textarea{line-height:22px!important}
[data-testid=stFileUploaderDropzone]{border:1px dashed #5A5D66;background:#141519;padding:20px;border-radius:8px;justify-content:flex-start;gap:14px}
[data-testid=stFileUploaderDropzoneInstructions]{display:none}
[data-testid=stFileUploaderDropzone]::after{align-self:center;content:"or drop it here";font-size:15px;color:#B4B7C0}
[data-testid=stFileUploaderDropzone]:has([data-testid=stFileChip])::after{display:none}
[data-testid=stFileUploaderDropzone] button[aria-label="Add files"]{display:none}
[class*=st-key-row-]{border-bottom:1px solid #292B31;padding-bottom:12px}
.st-key-changebox{background:#17191E;border-radius:8px;padding:18px}
.st-key-replybox{background:#141519;border:1px dashed #5A5D66;border-radius:8px;padding:20px}
.st-key-replybox [data-testid=stFileUploaderDropzone]{border:0;background:transparent;padding:0;height:auto!important;max-height:none!important;min-height:44px}
.st-key-replybox [data-testid=stFileUploaderDropzone] *{max-height:none!important}
.st-key-replybox [class*=st-key-upload-]:has([data-testid=stFileChip]){width:auto!important;min-width:250px}
.st-key-replybox{margin-bottom:20px}
.st-key-replybox [class*=st-key-upload-]:not(:has([data-testid=stFileChip])),.st-key-replybox [data-testid=stFileUploader]:not(:has([data-testid=stFileChip])){width:fit-content!important;flex:none!important;min-width:0!important}
.st-key-replybox [data-testid=stFileUploaderDropzone]::after,.st-key-replybox [data-testid=stFileUploaderDropzone] span>button span:has(>[data-testid=stIconMaterial]){display:none}
.st-key-replybox [data-testid=stFileUploaderDropzone] span>button p{font-size:0}
.st-key-replybox [data-testid=stFileUploaderDropzone] span>button p::after{content:"Choose files";font-size:15px;font-weight:500}
.st-key-replybox [data-testid=stFileUploaderDropzone]>button,.st-key-replybox [data-testid=stFileUploaderDropzone] span>button{background:#FAFAFA;color:#0B0C0E}
[data-testid=stDownloadButton] button{min-height:44px;padding:0 18px;background:transparent}
[data-testid=stDownloadButton] button p{font-size:15px;font-weight:500}
[class*=st-key-download-]{position:absolute;right:0;top:-50px;width:auto}
@media(max-width:640px){[class*=st-key-download-]{position:static}}
[data-testid=stTabs] [role=tabpanel]{position:relative;overflow:visible}
[data-testid=stTabs]:has([class*=st-key-download-]){margin-top:4px}
pre.paper{margin:0;padding:20px;background:#F4F4F2;color:#1B1C1F;border-radius:6px;white-space:pre-wrap;overflow-wrap:anywhere;font:14px/23px ui-monospace,monospace}
pre.paper mark{background:#FDE68A;color:#1B1C1F}
table.sheet{width:100%;border-collapse:collapse;font-size:15px;line-height:22px}
table.sheet :is(th,td){text-align:left;vertical-align:top;padding:12px 14px 12px 0;border:0;border-bottom:1px solid #292B31}
table.sheet th{vertical-align:bottom;font-size:14px;font-weight:400;color:#B4B7C0}
table.sheet b{font-weight:600}table.sheet th b,table.sheet td b+span{display:block}table.sheet th b{color:#FAFAFA;font-weight:500}
.wide{overflow-x:auto;padding-bottom:4px}
.wide :is(th,td):first-child{position:sticky;left:0;background:#0B0C0E;box-shadow:inset -1px 0 #5A5D66}
.wide :is(th,td):not(:first-child){padding:12px 10px}
.wide td:has(>.bad){background:rgba(248,113,113,.16)}.wide td:has(>.good){background:rgba(74,222,128,.14)}
.wide td:first-child+td,.wide th:first-child+th{padding-left:14px}
.wide tbody tr:first-child td{background:#1E1F25}
.dot{display:block;width:14px;height:14px;border-radius:50%;box-sizing:border-box}
.dot.yes{background:#4ADE80}.dot.ask{background:#0B0C0E;border:3px solid #FBBF24}.dot.no{background:#FCA5A5;border-radius:1px;transform:rotate(45deg) scale(.85)}
.ranges section{border-top:1px solid #292B31;padding:24px 0 28px}.ranges h4{font-size:17px;font-weight:600;color:#FAFAFA;margin:0 0 6px;padding:0}
.ranges p{font-size:15px;line-height:24px;color:#B4B7C0;margin:0}.ranges .swatch{display:inline-block;width:22px;height:12px;border-radius:6px;background:#4B4F5A;margin-right:8px}
.ranges .scroll{overflow-x:auto}.plot{display:flex;align-items:center;height:196px;margin-top:16px}
.plot .end{width:40px;flex:none;font-size:14px;color:#B4B7C0}.plot .end:last-child{text-align:right}
.plot .line{position:relative;flex:1;height:2px;margin:0 70px;background:#5A5D66}
.plot .band{position:absolute;top:-10px;height:22px;border-radius:11px;background:#4B4F5A}
.plot .join{position:absolute;height:28px;min-width:1px;background:#8A8E99}.plot .join.top{bottom:2px}.plot .join.low{top:2px}
.plot .falls{background:linear-gradient(to top right,transparent calc(50% - .7px),#8A8E99 0 calc(50% + .7px),transparent 0)}.plot .rises{background:linear-gradient(to bottom right,transparent calc(50% - .7px),#8A8E99 0 calc(50% + .7px),transparent 0)}
.plot .dot{position:absolute;top:-6px;margin-left:-7px;box-shadow:0 0 0 2px #0B0C0E}
.plot ul{list-style:none;margin:0;padding:0}.plot li{position:absolute;margin:0;padding:0;transform:translateX(-50%);text-align:center;white-space:nowrap;font-size:14px;line-height:20px;color:#FAFAFA}
.plot li.above{bottom:33px}.plot li.below{top:33px}.plot li :is(b,span,em){display:block;font-style:normal}.plot li b{font-weight:600;max-width:110px;overflow:hidden;text-overflow:ellipsis}
.plot em{font-size:13px}.plot em.yes{color:#4ADE80}.plot em.ask{color:#FBBF24}.plot em.no{color:#FCA5A5}
pre.src{margin:0;white-space:pre-wrap;font:14px/22px ui-monospace,monospace;color:#B4B7C0}
"""


# ---------- showing text ----------

def say(text, style="x", colour="", **layout):
    """Text from outside always goes through here, so it can never act as markup."""
    st.html(f'<p class="x {style} {colour}">{escape(text)}</p>', **layout)


def plain(text):
    """The same for button labels, which only take markdown."""
    return re.sub(r"([^\w\s])", r"\\\1", " ".join(text.split()), flags=re.ASCII)


def quoted(quotes):
    return " ".join(f"\u201c{' '.join(q.split())}\u201d" for q in quotes)


def page_head(title, line, colour, buttons=()):
    with st.container(horizontal=True, horizontal_alignment="distribute", key="head"):
        st.html(f'<h1 class="t">{escape(title)}</h1><p class="x {colour}" role="status" style="margin-top:6px">{escape(line)}</p>', width="stretch")
        if buttons:
            with st.container(horizontal=True, width="content", gap="small"):
                for label, action, extra in buttons:
                    st.button(label, on_click=action, **extra)


# ---------- moving between screens ----------

def go(view, rfq_id=None):
    """Leaving a screen stops whatever the AI is doing there."""
    if ss.get("run"):
        ss.run.cancel()
    ss.run = None
    ss.view, ss.rfq_id = view, rfq_id
    ss.notice = ss.new_error = ss.suggestion = ss.reply_error = ss.check = None
    ss.pasting, ss.tab_index = False, 0


def open_rfq(rfq_id):
    go("config" if working_copy(rfq_id).state == "draft" else "rfq", rfq_id)


def working_copy(rfq_id):
    """Edits stay here until they are saved, also while the buyer looks at another RFQ."""
    if rfq_id not in ss.copies:
        ss.copies[rfq_id] = store.load(rfq_id)
    return ss.copies[rfq_id]


# ---------- side panel ----------

def panel_status(rfq):
    replies = reading.replies(rfq.id)
    if not replies:
        return ":gray[No replies yet]"
    if any(r.state in ("waiting", "reading") for r in replies):
        return ":gray[Reading replies]"
    n = compare.evaluate(rfq, replies).undecided
    if n:
        return f":orange[{n} item{'s' * (n != 1)} to confirm]" if rfq.settings.split == "yes" else ":orange[Order to confirm]"
    return f":green[{len(replies)} {'reply' if len(replies) == 1 else 'replies'} read]"


def side_panel(rfqs, broken):
    with st.sidebar:
        st.html('<div class="brand">Quote Desk</div>')
        with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
            st.html('<p class="x s h grey" style="padding-left:8px">RFQs</p>', width="content")
            st.button("New RFQ", key="new", icon=":material/add:", on_click=go, args=("new",))
        for rfq in rfqs:
            status = ":orange[Draft]" if rfq.state == "draft" else panel_status(rfq)
            label = f"{plain(rfq.name) or 'No name yet'}  \n:small[:gray[{plain(rfq.number) or 'No number yet'}]]  \n:small[{status}]"
            st.button(label, key=f"open:{rfq.id}", width="stretch", on_click=open_rfq, args=(rfq.id,))
        for path in broken:
            say(f"{path.parent.name}: Could not be opened. The file was not changed.", "s", AMBER)
        if not rfqs and not broken:
            say("No RFQs yet. Use + to add your first one.", "s", GREY)


# ---------- new RFQ ----------

def start_reading():
    file, pasted = ss.get("file"), ss.get("paste", "").strip()
    ss.pasted, ss.new_error = ss.get("paste", ""), None
    try:
        if file and pasted:
            raise InputError("Use the file or the pasted text, not both.")
        if not file and not pasted:
            raise InputError("Add a file or paste the RFQ first.")
        text, missing = read_file(file.name, file.getvalue()) if file else (ss.pasted, [])
        check_length(text)
    except InputError as error:
        ss.new_error = (str(error), False)
        return
    ss.source, setup = text, agent.AGENTS / "rfq_setup.md"

    def finish(answer):
        used = agent.load_agent(setup)
        rfq = check_answer(answer, text, missing, {"model": used.model, "agent version": used.version, "time": datetime.now().isoformat(timespec="seconds")}, used.levels)
        store.save(rfq, text)
        return rfq.id

    ss.run, ss.view = agent.Run(setup, agent.RFQ_ANSWER, text, finish), "reading"


def fill_in_by_hand():
    rfq = schema.blank()
    try:
        store.save(rfq, ss.source)
    except OSError:
        ss.new_error = (agent.MESSAGES["not_saved"], True)
        return
    go("config", rfq.id)


def new_screen():
    page_head("New RFQ", "Add the RFQ you sent to suppliers. The AI fills in the items and rules, and you check them.", GREY)
    if "paste" not in ss:
        ss.paste = ss.get("pasted", "")
    with st.container(width=760, gap="medium"):
        st.file_uploader("Upload the RFQ (PDF or text)", key="file")
        if ss.get("new_error"):
            message, by_hand = ss.new_error
            say(message, "s", AMBER)
            if by_hand:
                st.button("Fill in by hand", on_click=fill_in_by_hand)
        st.text_area("Or paste the RFQ", key="paste", height=240)
        st.button("Read RFQ", type="primary", on_click=start_reading)


@st.fragment(run_every=0.5)
def wait_for_ai():
    if ss.get("run") and ss.run.state != "running":
        st.rerun()


def cancel_reading():
    go("new")


def reading_screen():
    run = ss.run
    if run.state == "done":
        ss.pasted = ""
        go("config", run.result)
        st.rerun()
    if run.state == "failed":
        go("new")
        ss.new_error = (run.message, True)
        st.rerun()
    page_head("Reading the RFQ", "You can check and change everything before you save.", GREY)
    now = 2 if run.checking else 1
    steps = ["Get the text from the file", "AI finds the items and rules", "Check that every quote is really in the RFQ"]
    rows = "".join(
        f'<div style="display:flex;padding:16px 0;{"border-bottom:1px solid #292B31" if n < 2 else ""}">'
        f'<span class="{"green" if n < now else "amber" if n == now else "grey"}" style="width:92px;font-weight:{400 if n > now else 500}">{"Done" if n < now else "Now" if n == now else "Next"}</span>'
        f'<span class="{"grey" if n > now else ""}">{step}</span></div>' for n, step in enumerate(steps))
    st.html(f'<div style="max-width:760px;font-size:16px;line-height:24px">{rows}</div>')
    st.button("Cancel", on_click=cancel_reading)
    wait_for_ai()


# ---------- the form ----------

def key_of(rfq, field):
    return f"{rfq.id}:{field}"


def edited(rfq, field):
    schema.set_field(rfq, field, ss[key_of(rfq, field)])
    ss.notice = None


def refresh(rfq, *fields):
    """After code changed a field, its box must take the new value."""
    for field in fields:
        ss.pop(key_of(rfq, field), None)


def box(rfq, field, make, label, **options):
    """Any input on the form. It shows the working copy and writes back to it."""
    key = key_of(rfq, field)
    if key not in ss:
        ss[key] = schema.get_field(rfq, field)
        if make is st.number_input and ss[key] is not None:
            ss[key] = (int if options.get("step") == 1 else float)(ss[key])
    if make is st.number_input:
        options = {"value": None, "width": 76} | options
    if make is st.selectbox:
        options = {"index": None if ss[key] is None else 0, "placeholder": "Choose", "filter_mode": None} | options
    make(label, key=key, on_change=edited, args=(rfq, field), **options)


def tab_clicked():
    ss.tab_index = next(n for n, name in enumerate(TABS) if ss.tab.startswith(name))


def save(rfq, state):
    """Saves the working copy. A saved RFQ must be complete, a draft need not be."""
    if state == "saved" and (todo := schema.problems(rfq, store.saved_numbers())):
        ss.tab_index = min(p.tab for p in todo)
        return
    before, rfq.state = rfq.state, state
    try:
        store.save(rfq)
    except store.StaleError:
        rfq.state, ss.notice = before, ("This RFQ was changed in another tab. Reload the page to see the latest version.", AMBER)
    except OSError:
        rfq.state, ss.notice = before, ("Not saved. Your changes are still here. Check that the data folder can be written to, then save again.", AMBER)
    else:
        if state == "draft":
            ss.notice = ("Saved.", GREEN)
        else:
            go("rfq", rfq.id)
            ss.notice = ("RFQ saved. Add the supplier replies." if before == "draft" else "RFQ config saved.", GREEN)


def cancel_edit(rfq):
    ss.copies.pop(rfq.id, None)
    go("rfq", rfq.id)


def add_item(rfq):
    schema.add_item(rfq)
    refresh(rfq, "settings.needed")
    ss.notice = None


def remove_item(rfq, item_id):
    schema.remove_item(rfq, item_id)
    refresh(rfq, "settings.needed")
    ss.notice = ss.suggestion = None


def config_screen(rfq):
    saved = store.saved_numbers()
    todo = {p.field: p.message for p in schema.problems(rfq, saved)}
    if todo:    # one amber border per field. The widget keeps its place, so the cursor does not jump.
        st.html("<style>" + ",".join(
            f".st-key-{re.sub(r'[^a-zA-Z0-9_-]', '-', key_of(rfq, f))} :is([data-testid=stNumberInputContainer],[data-testid=stTextInputRootElement],textarea,[data-testid=stSelectbox] [role=group])"
            for f in todo) + "{border:2px solid #FBBF24!important}</style>")
    line, amber = schema.header(rfq, saved)
    colour = AMBER if amber else GREY
    if ss.get("notice"):
        line, colour = ss.notice
    draft = rfq.state == "draft"
    page_head("Check the new RFQ" if draft else "RFQ config", line, colour, [
        ("Save draft", save, {"args": (rfq, "draft")}) if draft else ("Cancel", cancel_edit, {"args": (rfq,)}),
        ("Save and add replies" if draft else "Save changes", save, {"args": (rfq, "saved"), "type": "primary"})])
    for page in rfq.pages_without_text:
        say(f"Page {page} has no text and was not read. Check it yourself.", "s", AMBER)

    names = schema.tab_labels(rfq, saved)
    ss.tab = names[ss.tab_index]
    details, items, rules, settings = st.tabs(names, key="tab", on_change=tab_clicked)
    with details:
        details_tab(rfq, todo)
    with items:
        items_tab(rfq, todo)
    with rules:
        rules_tab(rfq, todo)
    with settings:
        settings_tab(rfq, todo)
    if text := store.source(rfq.id):
        with st.expander("Show RFQ text"):
            st.html(f'<pre class="src">{escape(text)}</pre>')
    change_box(rfq)


def problem(todo, field):
    if field in todo:
        say(todo[field], "q", AMBER)


def details_tab(rfq, todo):
    ai = " :orange[AI draft]"
    with st.container(width=760):
        left, right = st.columns([402, 342])
        with left:
            box(rfq, "name", st.text_input, "Name" + ai * rfq.name_by_ai)
            problem(todo, "name")
        with right:
            box(rfq, "number", st.text_input, "RFQ number")
            problem(todo, "number")
        box(rfq, "description", st.text_area, "Description" + ai * rfq.description_by_ai, height=130)


def table_head(name, widths, titles, right=()):
    with st.container(key=f"row-{name}-head"):
        for column, title in zip(st.columns(widths), titles):
            with column:
                say(title, "q" + " right" * (title in right), GREY)


def items_tab(rfq, todo):
    say("The item name is used as the column heading in the Detailed sheet.", colour=GREY)
    widths = [21, 22, 17, 17, 23]
    table_head("items", widths, ["Item name", "Must match", "Approved makes", "Quantity", "RFQ\u2019s words"])
    hidden = {"label_visibility": "collapsed"}
    for n, item in enumerate(rfq.items, 1):
        field = f"item.{item.id}."
        with st.container(key=f"row-item-{item.id}"):
            name, match, makes, quantity, words = st.columns(widths)
            with name:
                box(rfq, field + "name", st.text_area, f"Item {n} name", height=68, **hidden)
            with match:
                box(rfq, field + "must_match", st.text_area, f"Item {n} must match", height=68, **hidden)
            with makes:
                box(rfq, field + "makes", st.text_area, f"Item {n} approved makes", height=68, placeholder="Any make", **hidden)
            with quantity, st.container(horizontal=True, wrap=False, gap="xsmall", key=f"qty-{item.id}"):
                box(rfq, field + "quantity", st.number_input, f"Item {n} quantity", format="%g", **hidden)
                box(rfq, field + "unit", st.text_input, f"Item {n} unit", placeholder="Unit", **hidden)
            with words, st.container(gap="xxsmall"):
                for part in ("name", "quantity", "unit"):
                    problem(todo, field + part)
                for note in (schema.makes_note(item), schema.removed_note(item)):
                    if note:
                        say(note, "q", AMBER)
                if item.quotes:
                    say(quoted(item.quotes), "q", GREY)
                st.button("Remove", key=key_of(rfq, f"remove.{item.id}"), type="tertiary", on_click=remove_item, args=(rfq, item.id))
    problem(todo, "items")
    st.button("Add item", on_click=add_item, args=(rfq,))


# The words around each limit, as in the design
LIMIT_WORDS = {"delivery": ("At most", "days from PO"), "validity": ("At least", "days"), "payment": ("At least", "days from receipt"), "gst": ("Rate", "%, separate")}


def rule_words(key, rule):
    if key == "firm_price":
        # The RFQ may state only one of the two
        return "Firm, in INR" if rule.firm is not None and rule.currency == "INR" else "In INR" if rule.currency == "INR" else "Firm" if rule.firm is not None else "Firm, in INR"
    return {"specification": "Matches the item and makes", "freight": "Included to site"}[key]


def rules_tab(rfq, todo):
    widths = [15, 32, 21, 32]
    table_head("rules", widths, ["Rule", "Limit", "If not met", "RFQ\u2019s words"])
    for key, info in RULES.items():
        rule = rfq.rules[key]
        with st.container(key=f"row-rule-{key}"):
            name, limit, action, words = st.columns(widths)
            with name:
                say(info.name, "s h")
            with limit, st.container(horizontal=True, vertical_alignment="center", gap="xsmall", key=f"limit-{key}"):
                if info.has_limit:
                    before, after = LIMIT_WORDS[key]
                    say(before, "s", width=58)
                    how = {"format": "%g"} if key == "gst" else {"step": 1}
                    box(rfq, f"rule.{key}.limit", st.number_input, f"{info.name} limit", label_visibility="collapsed", **how)
                    say(after, "s", width="content")
                else:
                    say(rule_words(key, rule), "s")
            with action:
                box(rfq, f"rule.{key}.action", st.selectbox, f"If {info.name} is not met", options=ACTIONS, label_visibility="collapsed")
            with words, st.container(gap="xxsmall"):
                message = todo.get(f"rule.{key}.limit") or todo.get(f"rule.{key}.action")
                if message:
                    say(message, "q", AMBER)
                if rule.quotes and not (message and rule.quotes[0] in message):
                    say(quoted(rule.quotes), "q", GREY)
    if rfq.other_terms:
        say("Also in the RFQ, not checked by this tool", "s h")
        for term in rfq.other_terms:
            say(f"{term.text} {quoted([term.quote])}" if term.quote else f"{term.text} (the AI\u2019s quote is not in the RFQ)", "s", GREY)


def settings_tab(rfq, todo):
    count = len(rfq.items)
    split = f"The RFQ says: {quoted([rfq.settings.split_quote])}" if rfq.settings.split_quote else "Not stated in the RFQ."
    rows = [
        ("needed", "When is a supplier qualified?", f"Use {count} to accept only suppliers who pass on every item. Use 1 to include suppliers who can win part of the order."),
        ("split", "Can the order be split?", split),
        ("scanned", "Scanned replies", "A picture can be misread, so its values can wait for your check."),
    ]
    with st.container(width=900):
        for name, title, text in rows:
            field = f"settings.{name}"
            with st.container(key=f"row-setting-{name}"):
                left, right = st.columns([568, 300], vertical_alignment="center", gap="medium")
                with left, st.container(gap="xxsmall"):
                    say(title, "h")
                    say(text, "s", GREY)
                    problem(todo, field)
                with right:
                    if name == "needed":
                        with st.container(horizontal=True, vertical_alignment="center", gap="xsmall"):
                            say("At least", width="content")
                            box(rfq, field, st.number_input, "Items that must pass", step=1, label_visibility="collapsed")
                            say(f"of {count} item{'s' * (count != 1)} pass", width="content")
                    else:
                        choices = SPLIT if name == "split" else SCANNED
                        box(rfq, field, st.selectbox, title, options=list(choices), format_func=choices.get, label_visibility="collapsed")


# ---------- change box ----------

def suggest_change(rfq):
    ss.suggestion = None
    if request := ss.change.strip():
        ss.run = agent.Run(agent.AGENTS / "rfq_change.md", agent.CHANGE_ANSWER, schema.change_request(rfq, request), lambda answer: answer["changes"])


def apply_change(rfq):
    good, _ = ss.suggestion
    skipped = schema.apply_changes(rfq, good)
    refresh(rfq, *(c.field for c in good))
    ss.notice, ss.suggestion = None, ([], skipped) if skipped else None


def discard_change():
    ss.suggestion = None


def change_box(rfq):
    run = ss.get("run")
    if run and run.state != "running":
        ss.run = None
        ss.suggestion = schema.review_changes(rfq, run.result) if run.state == "done" else run.message
        run = None
    suggestion = ss.get("suggestion")
    with st.container(key="changebox"):
        if isinstance(suggestion, tuple) and suggestion[0]:
            good, bad = suggestion
            plural = "s" * (len(good) != 1)
            say(f"{len(good)} suggested change{plural}", "s h")
            for c in good:
                st.html(f'<p class="x">{escape(c.label)}: <span class="grey" style="text-decoration:line-through">{escape(c.old)}</span> becomes <b style="font-weight:600">{escape(c.new)}</b></p>')
            for reason in bad:
                say(f"Not changed. {reason}", "s", AMBER)
            with st.container(horizontal=True, gap="small"):
                st.button(f"Apply change{plural}", type="primary", on_click=apply_change, args=(rfq,))
                st.button("Discard", on_click=discard_change)
            return
        with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
            st.text_input("Tell the AI what to change", key="change", disabled=bool(run))
            st.button("Suggest change", on_click=suggest_change, args=(rfq,), disabled=bool(run))
        if isinstance(suggestion, str):
            say(suggestion, "s", AMBER)
        elif suggestion:
            for reason in suggestion[1]:
                say(f"Not changed. {reason}", "s", AMBER)
            if not suggestion[1]:
                say("No change found. Name the item or rule, and what to change.", "s", AMBER)
        if run:
            say("The AI is reading your request.", "s", GREY)
            wait_for_ai()


# ---------- replies ----------

RED = "red"
LEVEL_COLOURS = {compare.FAIL: RED, compare.CONFIRM: AMBER, compare.WARNING: AMBER, compare.ACCEPTED: GREEN,
                 compare.QUALIFIED: GREEN, compare.OUT: RED, "Yes": GREEN, "No": RED}
REPLY_TABS = ["Replies", "Summary", "Detailed", "Issues"]


def reply_tab_clicked():
    ss.tab_index = next(n for n, name in enumerate(REPLY_TABS) if ss.replytab.startswith(name))
    ss.notice = None


def check(reply_id):
    ss.check, ss.tab_index, ss.notice = reply_id, 0, None


def rfq_screen(rfq_id):
    rfq = store.load(rfq_id)        # as saved: unsaved edits in RFQ config do not count yet
    replies = reading.replies(rfq.id)
    result = compare.evaluate(rfq, replies)
    line, colour = ss.get("notice") or (result.line, GREY)
    page_head(rfq.name, line, colour, [("RFQ config", go, {"args": ("config", rfq.id), "icon": ":material/tune:"})])
    names = [f"Replies ({len(replies)})" if replies else "Replies", "Summary", "Detailed", f"Issues ({left})" if (left := sum(not i.resolved for i in result.issues)) else "Issues"]
    ss.replytab = names[ss.tab_index]
    tabs = st.tabs(names, key="replytab", on_change=reply_tab_clicked)
    with tabs[0]:
        opened = next((r for r in replies if r.id == ss.get("check") and r.state in ("read", "failed")), None)
        if opened:
            check_screen(rfq, opened, next((s for s in result.suppliers if s.reply.id == opened.id), None))
        else:
            if result.suppliers:
                with st.container(key="download-Replies"):
                    download_menu(rfq, replies, result, "Replies")
            replies_tab(rfq, replies, result)
    for tab, show in zip(tabs[1:], (summary_tab, detailed_tab, issues_tab)):
        with tab:
            if not result.suppliers:
                say("No replies read yet.", colour=GREY)
                continue
            page = show.__name__.removesuffix("_tab").capitalize()
            place = st.container(key=f"download-{page}")
            issues = show(rfq, result)      # Issues returns the list as filtered
            with place:
                download_menu(rfq, replies, result, page, issues)
    if any(r.state in ("waiting", "reading") for r in replies):
        wait_for_replies(rfq.id, [(r.id, r.state) for r in replies])


def download_menu(rfq, replies, result, page, issues=None):
    """The files are made when a button is clicked."""
    name = re.sub(r"[^A-Za-z0-9-]+", "-", rfq.number)
    with st.popover("Download", icon=":material/download:", key=f"menu-{page}"):
        for title, only, kinds in ((f"This page: {page}", page, ("pdf", "csv", "xlsx")), ("All pages in one file", None, ("pdf", "xlsx"))):
            say(title, "q", GREY)
            with st.container(horizontal=True, gap="xsmall"):
                for kind in kinds:
                    st.download_button(downloads.TYPES[kind], partial(downloads.make, kind, rfq, replies, result, only, issues if only else None),
                                       f"{name}-{(only or 'evaluation').lower()}.{kind}", key=f"get:{page}:{only}:{kind}", on_click="ignore")


@st.fragment(run_every=0.7)
def wait_for_replies(rfq_id, before):
    if [(r.id, r.state) for r in reading.replies(rfq_id)] != before:
        st.rerun()


def toggle_paste():
    ss.pasting = not ss.get("pasting")


def add_replies(rfq, groups):
    """Each group of files is one reply."""
    try:
        for files in groups:
            reading.add(rfq, files)
    except InputError as error:
        ss.reply_error = str(error)
        return
    except OSError:
        ss.reply_error = agent.MESSAGES["not_saved"]
        return
    ss.reply_error, ss.pasting, ss.notice = None, False, None
    ss.upload = ss.get("upload", 0) + 1     # a new key empties the uploader


def replies_tab(rfq, replies, result):
    with st.container(key="replybox"):
        say("Add a supplier reply", "h")
        say("Word, PDF, Excel, image or text. Add an email and its attachments together: they count as one reply.", "s", GREY)
        with st.container(horizontal=True, gap="small", vertical_alignment="top"):
            chosen = st.file_uploader("Choose files", type=reply_files.KINDS, accept_multiple_files=True, key=f"upload-{ss.get('upload', 0)}", label_visibility="collapsed", width=250)
            st.button("Close the text box" if ss.get("pasting") else "Paste email text", on_click=toggle_paste)
        files = [(f.name, f.getvalue()) for f in chosen or []]
        if ss.get("pasting"):
            pasted = st.text_area("Email text", key="pastedreply", height=200)
            if pasted.strip():
                files.insert(0, ("Pasted text.txt", pasted.encode()))
        if ss.get("reply_error"):
            say(ss.reply_error, "s", AMBER)
        if files or ss.get("pasting"):
            with st.container(horizontal=True, gap="small"):
                together = len(files) > 1
                st.button("Add as one reply" if together else "Add reply", type="primary", on_click=add_replies, args=(rfq, [files]), disabled=not files)
                if together and not ss.get("pasting"):
                    st.button(f"Add as {len(files)} separate replies", on_click=add_replies, args=(rfq, [[f] for f in files]))
    if not replies:
        say("No replies yet. Add the first one above, and it will be read and checked against this RFQ.", colour=GREY)
        return
    widths, found = [156, 301, 249, 208, 100], {s.reply.id: s for s in result.suppliers}
    table_head("replies", widths, ["Supplier", "Files", "How it is read", "Status", "Check"])
    for r in replies:
        with st.container(key=f"row-reply-{r.id}"):
            name, files, how, status, button = st.columns(widths)
            supplier = found.get(r.id)
            with name:
                say(supplier.short if supplier else f"Reply {r.number}", "s h")
            with files, st.container(gap="xxsmall"):
                for n, file in enumerate(r.files):
                    say(file, "s" if not n else "q", "" if not n else GREY)
            with how:
                say(r.how, "s")
            with status:
                text, level = compare.reply_status(r, supplier)
                say(text, "s", LEVEL_COLOURS.get(level, GREY))
            with button:
                st.button("Open", key=f"check:{r.id}", on_click=check, args=(r.id,), disabled=r.state not in ("read", "failed"))


# ---------- check one reply ----------

def change_reply(rfq, r, **values):
    ss.notice = None
    store.update_reply(rfq.id, r.id, **values)


def enter(rfq, r, field):
    """The buyer's own value. An empty box goes back to what was read."""
    value = ss[f"used:{r.id}:{field}"]
    edits = {k: v for k, v in r.edits.items() if k != field}
    if field.startswith("price.") and value.strip():
        value, _ = compare.amount(value)
        if not value:
            ss.notice = ("The price is not a number, so it was not changed.", AMBER)
            return
    if value not in (None, ""):
        edits[field] = value.strip() if isinstance(value, str) else value
    change_reply(rfq, r, edits=edits)


def accept(rfq, r, key, yes):
    change_reply(rfq, r, accepted=[k for k in r.accepted if k != key] + [key] * yes)


def accept_values(rfq, r, supplier):
    change_reply(rfq, r, checked=True)
    left = sum(i.level == compare.CONFIRM and i.row != "scan" for i in supplier.issues)
    ss.check = None
    ss.notice = (f"Values accepted. {supplier.short} still has {left} open question{'s' * (left != 1)}.", AMBER) if left else (f"{supplier.short}: values accepted.", GREEN)


def read_again(rfq, r):
    ss.check = ss.notice = None
    try:
        reading.again(rfq.id, r)
    except (InputError, OSError):
        ss.notice = ("The stored files could not be opened. Add the reply again.", AMBER)


def remove_reply(rfq, r):
    ss.check = None
    reading.remove(rfq.id, r.id)
    ss.notice = (f"Reply {r.number} was removed.", GREEN)


def marked(text, phrases):
    """The reply with the words that matter highlighted. Line breaks and commas may differ."""
    spans = []
    for phrase in phrases:
        if tokens := re.findall(r"\w+", phrase or ""):
            if hit := re.search(r"(?<!\w)" + r"[\W_]*".join(map(re.escape, tokens)) + r"(?!\w)", text):
                spans.append(hit.span())
    out, at = "", 0
    for start, end in sorted(spans):
        if start >= at:
            out += f"{escape(text[at:start])}<mark>{escape(text[start:end])}</mark>"
            at = end
    return out + escape(text[at:])


def check_screen(rfq, r, supplier):
    st.button("Back to replies", on_click=check, args=(None,))
    if not supplier:
        say(f"Reply {r.number} could not be read", "big")
        say(r.message, colour=AMBER)
        with st.container(horizontal=True, gap="small"):
            st.button("Try again", type="primary", on_click=read_again, args=(rfq, r))
            st.button("Remove reply", on_click=remove_reply, args=(rfq, r))
        return
    say(supplier.name, "big")
    say("This reply is a picture, so compare each value with the scan before you accept it." if r.picture else "Prices are converted to one item, before GST, delivered to site.", colour=GREY)
    source, values = st.columns([435, 576], gap="medium")
    with source:
        for n, page in enumerate(store.pages(rfq.id, r.id) if r.picture else [], 1):
            st.image(page, alt=f"Page {n} of the scan from {supplier.short}", width="stretch")
        if r.picture:
            say("The text the AI copied from the scan:", "q", GREY)
        words = [i.words for i in supplier.issues if i.level != compare.NOTE] + [e["price"]["quote"] for e in r.answer["items"].values()]
        st.html(f'<pre class="paper">{marked(r.text, words)}</pre>')
    with values:
        values_table(rfq, r, supplier)
        with st.container(horizontal=True, gap="small"):
            st.button("Values match the scan" if r.picture else "Accept values", type="primary", on_click=accept_values, args=(rfq, r, supplier))
            st.button("Read again", on_click=read_again, args=(rfq, r))
            st.button("Remove reply", on_click=remove_reply, args=(rfq, r))
        if r.checked:
            say("You accepted these values.", "q", GREEN)


def values_table(rfq, r, supplier):
    widths, a = [127, 127, 178, 144], r.answer
    table_head("values", widths, ["Value", "As written", "Used, before GST", "Check"])
    by_row = {}
    for i in supplier.issues:
        by_row.setdefault(i.row, []).append(i)

    def line(row, title, written, used):
        with st.container(key=f"row-value-{row.replace('.', '-')}"):
            columns = st.columns(widths, gap="small")
            with columns[0]:
                say(title, "s h")
            with columns[1]:
                say(" ".join((written or "").split()), "s")
            with columns[2], st.container(gap="xxsmall"):
                used()
            with columns[3], st.container(gap="xxsmall"):
                issues_of(rfq, r, by_row.pop(row, []))

    def price(item, offer):
        def show():
            key = f"used:{r.id}:price.{item.id}"
            ss[key] = compare.inr(offer.price)
            with st.container(horizontal=True, vertical_alignment="center", gap="xsmall", wrap=False):
                st.text_input(f"{item.name} price", key=key, on_change=enter, args=(rfq, r, f"price.{item.id}"), label_visibility="collapsed", width=110, placeholder="No price")
                say("each", "s", width="content")
            if offer.how:
                say(offer.how, "q", GREY)
            asked = any(i.text.startswith("Ask if") for i in supplier.issues if i.item == item.id)
            if asked or f"gst.{item.id}" in r.edits:
                key = f"used:{r.id}:gst.{item.id}"
                ss[key] = r.edits.get(f"gst.{item.id}", "")
                choices = {"": "Not confirmed", "included": "GST is included", "extra": "GST is extra"}
                st.selectbox(f"Does the {item.name} price include GST?", list(choices), key=key, format_func=choices.get, on_change=enter, args=(rfq, r, f"gst.{item.id}"), label_visibility="collapsed", filter_mode=None)
        return show

    def days(field, name, value):
        def show():
            key = f"used:{r.id}:{field}"
            ss[key] = value
            with st.container(horizontal=True, vertical_alignment="center", gap="xsmall", wrap=False):
                st.number_input(f"{name} in days", key=key, value=None, step=1, min_value=0, on_change=enter, args=(rfq, r, field), label_visibility="collapsed", width=110)
                say("days", "s", width="content")
        return show

    def supplier_name():
        key = f"used:{r.id}:supplier"
        ss[key] = r.edits.get("supplier", "")
        st.text_input("Supplier name", key=key, on_change=enter, args=(rfq, r, "supplier"), label_visibility="collapsed")

    if not a["supplier"]:
        line("supplier", "Supplier", "", supplier_name)
    for item, offer in zip(rfq.items, supplier.offers):
        line(f"item.{item.id}", item.name, offer.written, price(item, offer))
    line("delivery", "Delivery", a["delivery"]["quote"], days("delivery", "Delivery", supplier.delivery))
    line("validity", "Price validity", a["validity"]["quote"], days("validity", "Price validity", supplier.validity))
    line("payment", "Payment", a["payment"]["quote"], lambda: say(supplier.payment, "s"))
    line("freight", "Freight", a["freight"]["quote"], lambda: say(supplier.freight, "s"))
    if a["total"]["amount"]:
        line("total", "Total", a["total"]["amount"], lambda: say(f"\u20b9{compare.inr(supplier.total)}" if supplier.total else "", "s"))
    by_row.pop("scan", None)
    if rest := [i for issues in by_row.values() for i in issues]:
        say("Also in this reply", "s h")
        issues_of(rfq, r, rest)


def issues_of(rfq, r, issues):
    if not any(i.level in (compare.FAIL, compare.CONFIRM, compare.WARNING, compare.NO_QUOTE, compare.ACCEPTED) for i in issues) and not any(i.row in ("other", "firm_price", "gst", "currency", "supplier") for i in issues):
        say("Pass", "q", GREEN)
    for i in sorted(issues, key=lambda i: compare.LEVELS.index(i.level)):
        accepted = i.level == compare.ACCEPTED
        say(f"Accepted by you: {i.text}" if accepted else i.text, "q", LEVEL_COLOURS.get(i.level, GREY))
        if accepted or i.level in (compare.FAIL, compare.CONFIRM):
            st.button("Undo" if accepted else "Accept this", key=f"accept:{r.id}:{i.key}", type="tertiary", on_click=accept, args=(rfq, r, i.key, not accepted))


# ---------- the sheets ----------

def write_comment(rfq, r):
    store.update_reply(rfq.id, r.id, comment=ss[f"comment:{r.id}"].strip())


def open_settings(rfq):
    go("config", rfq.id)
    ss.tab_index = 3


def summary_tab(rfq, result):
    count, widths = len(rfq.items), [146, 156, 104, 104, 134, 286, 94]
    table_head("summary", widths, ["Supplier", "Status", "Matching items", "Qualified items", "Total before GST", "Reason and comment", "Edit"], right=["Total before GST"])
    for s in result.suppliers:
        r = s.reply
        with st.container(key=f"row-summary-{r.id}"):
            columns = st.columns(widths, vertical_alignment="center")
            for column, top, below, colour in ((columns[0], s.short, s.code, ""), (columns[1], s.status, s.note, LEVEL_COLOURS[s.status]), (columns[2], f"{s.matching} of {count}", "", ""),
                                               (columns[3], f"{s.qualified} of {count}", "", ""), (columns[4], f"\u20b9{compare.inr(s.total)}" if s.total else "No price", s.total_note, "")):
                with column, st.container(gap=None):
                    side = " right" * (column is columns[4])
                    say(top, ("s h" if column in columns[:2] else "s") + side, colour)
                    if below:
                        say(below, "q" + side, GREY)
            with columns[5], st.container(gap="xsmall"):
                say(s.reason, "q")
                key = f"comment:{r.id}"
                if key not in ss:
                    ss[key] = r.comment
                st.text_input(f"Comment on {s.short}", key=key, placeholder="Add a comment", on_change=write_comment, args=(rfq, r), label_visibility="collapsed")
            with columns[6]:
                st.button("Edit", key=f"edit:{r.id}", on_click=check, args=(r.id,))
    needed = count if rfq.settings.needed == "all" else rfq.settings.needed
    with st.container(horizontal=True, vertical_alignment="center", gap="small", key="matching"):
        say(f"Matching means the right specification. Qualified also means it passes your rules. A supplier needs at least {needed} of {count} items to be qualified.", colour=GREY, width="content")
        st.button("Change in RFQ config", type="tertiary", on_click=open_settings, args=(rfq,))
    price_chart(compare.price_ranges(rfq, result))


def price_chart(ranges):
    """One price line per item, low to high, with every supplier named on it."""
    say("Price range per item", "big")
    say("Each line runs from the lowest price to the highest, for one item before GST. The status is for that item only.", "s", GREY)
    shape = {"Yes": "yes", "No": "no"}
    charts = []
    for r in ranges:
        notes = f'<p>{escape(compare.cheapest_line(r))}</p>'
        if r.most:
            notes += f'<p><i class="swatch"></i>Most suppliers: {compare.most_line(r)}</p>'
        if r.missing:
            notes += f'<p>No price: {escape(", ".join(r.missing))}</p>'
        plot = ""
        if r.points:
            spots = compare.spots(r)
            band = ""
            if r.most:
                left, right = (compare.place(r, p) for p in r.most[:2])
                band = f'<i class="band" style="left:calc({left:.2f}% - 10px);width:calc({right - left:.2f}% + 20px)"></i>'
            lines = "".join(f'<i class="join {"top" if s.above else "low"} {"" if abs(s.at - s.label) < .2 else "falls" if s.above == (s.label < s.at) else "rises"}" style="left:{min(s.at, s.label):.2f}%;width:{abs(s.at - s.label):.2f}%"></i>' for s in spots)
            dots = "".join(f'<i class="dot {shape.get(s.point.status, "ask")}" style="left:{s.at:.2f}%"></i>' for s in spots)
            names = "".join(f'<li class="{"above" if s.above else "below"}" style="left:{s.label:.2f}%" title="{escape(s.point.text)}"><b>{escape(s.point.supplier)}</b><span>\u20b9{compare.inr(s.point.price)}</span>'
                            f'<em class="{shape.get(s.point.status, "ask")}">{compare.STATUS.get(s.point.status, "To confirm")}</em></li>' for s in spots)
            plot = (f'<div class="scroll"><div class="plot" style="min-width:{max(700, 55 * len(spots)) + 220}px"><span class="end">Low</span><div class="line">{band}'
                    f'{lines}{dots}<ul>{names}</ul></div><span class="end">High</span></div></div>')
        charts.append(f'<section><h4>{escape(r.item.name)}</h4>{notes}{plot}</section>')
    st.html(f'<div class="ranges">{"".join(charts)}</div>')


def html_table(heads, rows, widths, style=""):
    """The cells are HTML, so every value from outside is escaped before it gets here."""
    columns = "".join(f'<col style="width:{w}%">' for w in widths)
    head = "".join(f'<th scope="col">{h}</th>' for h in heads)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="sheet" style="{style}"><colgroup>{columns}</colgroup><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def detailed_tab(rfq, result):
    say("One row per reply. The first row is what the RFQ needs. The result comes first. Scroll right for each item and the terms; the result is repeated at the end.", colour=GREY)
    say("Red: does not match the RFQ, or still to confirm. Green: lowest price for the right product.", "s", GREY)
    columns, needs, rows, marks = compare.detailed(rfq, result)
    wide = {"Offered": 200, "Price as quoted": 180, "Status": 240, "Payment": 160, "Freight": 160, "Supplier": 130, "Matching items": 90, "Summary": 320}
    tones = {"bad": RED, "good": GREEN}
    widths = [wide.get(text, 130) for _, text in columns]

    def cell(value, text, tone=""):
        if isinstance(value, list):
            return "".join(f'<div class="{tones[t]}">{escape(line)}</div>' for line, t in value)
        value = round(value) if text in ("GST", "Total with GST", "Total GST") and isinstance(value, float) else value
        shown = compare.show_day(value) if hasattr(value, "year") else compare.inr(value) if isinstance(value, (int, float)) else value or ""
        colour = LEVEL_COLOURS.get(shown, "") if text in ("Qualified", "Overall status") else ""
        return f'<span class="{colour} {tone}">{escape(shown)}</span>'

    head = [f"<b>{escape(group)}</b>{escape(text)}" if group else escape(text) for group, text in columns]
    body = [[cell(v, text, mark.get(n, "")) for n, (v, (_, text)) in enumerate(zip(row, columns))] for row, mark in zip([needs, *rows], [{}, *marks])]
    body[0][0] = f"<b>{body[0][0]}</b>"
    for row, s in zip(body[1:], result.suppliers):
        row[0] = f'<b>{escape(s.short)}</b><span class="grey">{s.code}</span>'
    table = html_table(head, body, [w * 100 / sum(widths) for w in widths], f"table-layout:fixed;width:{sum(widths)}px")
    st.html(f'<div class="wide" tabindex="0" role="region" aria-label="Detailed sheet, scrolls sideways">{table}</div>')


def issues_tab(rfq, result):
    names = {"": "All items"} | {i.id: i.name for i in rfq.items}
    say("Resolve a Fail or a Confirm only if you accept it: it then no longer stops the supplier from qualifying.", colour=GREY)
    with st.container(key="issuefilters"):
        boxes = st.columns([20, 24, 18, 16, 22])
    with boxes[0]:
        suppliers = st.multiselect("Supplier", list(dict.fromkeys(i.supplier for i in sorted(result.issues, key=lambda i: i.supplier))), key="issues-supplier", placeholder="All")
    with boxes[1]:
        items = st.multiselect("Item", list(names), key="issues-item", format_func=names.get, placeholder="All")
    with boxes[2]:
        levels = st.multiselect("Level", compare.LEVELS[:-1], key="issues-level", placeholder="All")
    with boxes[3]:
        state = st.selectbox("Resolved or not", ["All", "Open", "Resolved"], key="issues-state", filter_mode=None)
    with boxes[4]:
        orders = {"urgent": "Most urgent first", "supplier": "Supplier", "item": "Item"}
        by = st.selectbox("Sort by", list(orders), key="issues-sort", format_func=orders.get, filter_mode=None)
    found = [i for i in compare.sort_issues(result.issues, by, rfq) if (not suppliers or i.supplier in suppliers) and (not items or i.item in items)
             and (not levels or i.found in levels) and (state == "All" or i.resolved == (state == "Resolved"))]
    say(f"Showing {len(found)} of {len(result.issues)} issues. {sum(not i.resolved for i in result.issues)} open.", "s", GREY)
    if not found:
        say("No issues match these filters.", colour=GREY)
        return found
    replies, used = {s.reply.id: s.reply for s in result.suppliers}, set()
    widths = [12, 19, 10, 27, 20, 14]
    table_head("issues", widths, ["Supplier", "Item", "Level", "What is wrong", "Supplier\u2019s words", "Resolved"])
    for n, i in enumerate(found):
        with st.container(key=f"row-issue-{n}"):
            columns = st.columns(widths)
            for column, text, style, colour in zip(columns, (i.supplier, names[i.item], i.found, i.text, quoted([i.words]) if i.words else ""),
                                                   ("s h", "s", "s h", "s", "s"), ("", "", LEVEL_COLOURS.get(i.found, GREY), "", GREY)):
                with column:
                    say(text, style, colour)
            with columns[5], st.container(gap="xxsmall"):
                say("Resolved" if i.resolved else "Open", "s", GREEN if i.resolved else GREY)
                key = f"resolve:{i.reply}:{i.key}"
                if i.row == "scan" or i.reply not in replies:     # settled by looking at the reply itself
                    st.button("Open reply", key=f"scan:{i.reply}", type="tertiary", on_click=check, args=(i.reply,))
                elif key not in used:       # the same point twice in one reply has one button
                    used.add(key)
                    st.button("Open again" if i.resolved else "Mark resolved", key=key, type="tertiary", on_click=accept, args=(rfq, replies[i.reply], i.key, not i.resolved))
    return found


# ---------- start ----------

st.set_page_config(page_title="Quote Desk", layout="wide", initial_sidebar_state="expanded")
st.html(f"<style>{CSS}</style>")
rfqs, broken = store.list_all()
if "view" not in ss:
    ss.copies = {}
    if rfqs:
        open_rfq(rfqs[0].id)
    else:
        go("new")
if ss.rfq_id:
    st.html(f"<style>.st-key-open-{ss.rfq_id} button{{background:#292B31!important}}</style>")
side_panel(rfqs, broken)
if ss.view == "new":
    new_screen()
elif ss.view == "reading":
    reading_screen()
elif ss.view == "config":
    config_screen(working_copy(ss.rfq_id))
else:
    rfq_screen(ss.rfq_id)
