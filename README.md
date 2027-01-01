# Quote Desk

A proof of concept for checking supplier quotes against an RFQ. Add an RFQ, let the AI fill in the items and rules, and check them. Then add the supplier replies and get a comparison, a list of issues, and downloads as PDF, CSV or Excel.

The AI reads. Code calculates. A person decides.

Every step in the app:

https://github.com/user-attachments/assets/2c7e7218-d085-4f9e-a883-98b052040ce8

Example output for the five sample replies: [PDF](samples/Quote_evaluation.pdf) and [Excel](samples/Quote_evaluation.xlsx)

## Run it
You need Python 3.14 and [Claude Code](https://claude.com/claude-code), signed in (`claude auth login`). No API key: it uses your Claude subscription.

```
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Open http://localhost:8501 and add `samples/rfq.pdf`. Reading takes about 10 seconds. Save it, then add the files in `samples/replies/`. Add the two Meridian files together, as one reply. The others are one reply each. A reply takes 10 to 20 seconds, three at a time.

Each page has a Download button for PDF, CSV or Excel. The Issues download has only the issues that your filters show. "Mark resolved" on a failed or open point accepts it, so it no longer stops the supplier from qualifying. "Open again" undoes that.

The RFQ and the replies are sent to Anthropic. Use only made-up ones.

## Change an agent
Edit the file, save, and read an RFQ again. No restart needed.

| File | What it does |
|---|---|
| `agents/rfq_setup.md` | Reads the RFQ into items and rules |
| `agents/rfq_change.md` | Turns "delivery should only be a note" into a change |
| `agents/scan_copier.md` | Copies the text out of a scan or photo |
| `agents/reply_reader.md` | Reads one reply: prices, terms and specifications, each with the supplier's words |

The top lines set the model, effort, time limit and version. In `rfq_setup.md`, the `level.` lines set what each rule starts with if it is not met: Not qualified, Confirm first, Note only or Do not check. The rest is the prompt. The answer format is in `src/agent.py`.

## Check it
```
.venv/bin/python -m pytest -q             # no AI, a few minutes
.venv/bin/python tests/check_agent.py     # RFQ agents: 10 real AI calls on your subscription, about 30 seconds
.venv/bin/python tests/check_replies.py   # reply agents: 14 real AI calls, about 1 minute
```

Run the one for the agent you changed. They compare the AI's reading with the expected answers in `benchmark/`.

## If something goes wrong
| You see | Do this |
|---|---|
| Claude Code was not found | Install it, then check that `claude --version` works in the same terminal |
| Claude Code is not signed in | `claude auth login` |
| Reading failed | The terminal shows the cause. You can also fill in the form by hand |
| Port 8501 is in use | Add `--server.port 8502` |

Saved RFQs and their replies are in `data/rfqs/`, one folder each. Delete a folder to delete that RFQ.

## What it assumes
- Prices are compared for one item, before GST, delivered to site. A freight percentage is added to the price, and marked as an estimate if the supplier says so.
- If a supplier does not mention part of the specification but states another part, that is a note, not a failure.
- "Lithium" and "lithium complex" may be different products, so the buyer is asked.
- An expired quote is a note: ask for an extension.

## What would break it
- A supplier who offers two options for one item. Only the first is compared, and this is flagged.
- Prices in another currency are flagged, not converted.
- The PDF shows Indian and other Asian scripts as empty boxes. Excel and CSV are fine.
- A misread digit in a scan that still looks sensible. That is why a scan waits for the buyer's check.
- Several people using it at the same time.

## What next
A saved example that opens without a Claude login, one row per alternative offer, and drafting the questions to each supplier.

## More
- [How we made this](docs/HOW_WE_MADE_THIS.md)
- [Phase 1 plan](docs/PHASE_1_RFQ_CONFIG.md) and [Phase 2 plan](docs/PHASE_2_REPLIES.md)
