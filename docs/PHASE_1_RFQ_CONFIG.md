# Phase 1: RFQ configuration

Status: approved and built on 31 December 2026, tested by the candidate, who asked for lower starting levels. Where this differs from `BUILD_PLAN.md`, this file is the current one.
Design: canvas "Quote checker PoC screens", screens 1 to 9, approved. Every difference is listed under "Design differences".

## Result
A buyer clicks `+`, uploads or pastes an RFQ, checks what the AI found, and saves it. The saved RFQ holds everything Phase 2 needs to judge a reply. The same screen opens later from the RFQ config button.

It is a demo for one user on their own computer, with Claude Code installed and signed in. The RFQ text goes to Anthropic through that subscription, so use only the made-up RFQ.

## Screens
| # | Screen | What must work |
|---|---|---|
| 1 | New RFQ | Upload one PDF or text file (up to 5 MB) or paste. Read RFQ |
| 2 | Reading the RFQ | Three steps. Cancel stops the AI |
| 3 | Details | Name and Description (marked AI draft), RFQ number |
| 4 | Items | Name, must match, approved makes, quantity, unit, RFQ's words. Add and remove |
| 5 | Rules | Limit, if not met, RFQ's words |
| 6 | Settings | Items needed to qualify, order split, scanned replies |
| 7 | A limit is missing | Amber box and message, tab says "Rules (7, 1 to fix)" |
| 8 | The file has no text | The buyer is asked to paste the RFQ |
| 9 | Saved | Opens on Replies, empty. Adding replies is off until Phase 2 |

- A new RFQ has "Save draft" and "Save and add replies". A saved one has "Cancel" and "Save changes".
- The app opens on the most recent RFQ, or on New RFQ if there is none.
- Clicking elsewhere while reading is the same as Cancel. Pasted text is kept. If the browser tab is closed instead, the reading finishes and appears as a Draft.
- Unsaved edits stay while the browser tab is open. A page reload returns to the last saved version.
- Problems are marked from the moment the form opens, always in words and not only by colour. Each mark clears when its field is valid.

## Rules
| Rule | Limit | Not met, starting choice | RFQ does not say |
|---|---|---|---|
| Delivery | at most N days from PO | Confirm first | blank, buyer decides |
| Price validity | at least N days | Confirm first | blank, buyer decides |
| Payment | at least N days from receipt | Confirm first | blank, buyer decides |
| Firm price | firm, in INR | Note only | Do not check |
| Specification | matches the item and makes | Not qualified | Not qualified |
| Freight | included to site | Confirm first | Do not check |
| GST | N percent, shown separately | Confirm first | blank, buyer decides |

- Choices: Not qualified, Confirm first, Note only, Do not check. The starting choices are the `level.` lines in `agents/rfq_setup.md`, applied by code, so they are the same every time. They were lowered after the candidate's test: only a wrong product rules a supplier out by itself.
- If the RFQ says the opposite, such as "freight extra", the rule starts as Note only with the RFQ's words.
- Firm price and currency are two facts shown in one row. If the RFQ states only one, only that one is checked. A currency other than INR needs the buyer's decision.
- Rules that are off are named under the title: "Not checked: Freight."
- Settings start as: all items must pass; order split as the RFQ says, otherwise one supplier only; scanned replies wait for the buyer's check.

## How an RFQ is read
```
file or paste -> text -> agent -> source check -> Draft -> buyer checks -> Saved
                  |        |           |
           no text or   fails: say   fails: blank,
           too long     why, fill    with the reason
                        in by hand
```
1. **Text.** pypdf for PDF, UTF-8 for text. Pages without text are named. More than 200,000 characters or 100 pages is refused before any AI call.
2. **Agent.** `claude -p` with the RFQ on standard input, no tools, a fixed answer format and a 120 second limit. No API key: key and address settings are removed for this call, so the subscription is used.
3. **Answer.** Each value comes with the RFQ's words. Not stated is `null`. The agent converts nothing.
4. **Source check.** See below. No automatic second try.
5. **Draft.** Saved at once.

A passed source check means "these words are in the RFQ". It does not mean "correct", and the app never says so. The buyer still checks.

### Source check
- The quote must be in the RFQ as whole words. Line breaks, extra spaces, capital letters and the style of quotes and dashes are ignored. An item can have several short quotes, for tables that split a row.
- A number must be in its quote. A day limit also needs "day" or "days", so "3 weeks" is never read as 3 days.
- The quantity is returned as written, such as "120 nos", and code takes the number. This stops part number 22320 from passing as a quantity.
- Every make, unit and must-match value must be in the item's quotes.
- Delivery must count from the PO, and payment from receipt. Otherwise the limit is left blank.

### What each value stores
Value, quote, who set it (AI or buyer), status (ok, not stated, not verified) and the reason. One table in `src/schema.py` gives, for each rule and status, the starting limit and choice, whether it blocks saving, and the message.

Approved makes can be: any, a list, or not verified. "Not verified" does not block saving, but it is kept, and Phase 2 answers "Confirm first" for it. It never turns into "any make".

## Saving
"Save and add replies" needs:
- a name, and an RFQ number that no other saved RFQ uses (drafts do not count)
- at least one item, each with a name, a unit and a quantity above zero
- each limit at least 1 day (GST may be 0), unless the rule is Do not check
- items needed to qualify between 1 and the number of items
- nothing left "not verified", except makes and the "not checked by this tool" list

If something is missing, the first tab with a problem opens. A draft can be saved without these. Each save raises a revision number, so Phase 2 knows which results are out of date. A save from an old browser tab is refused.

## Change box
On all four tabs. The buyer types a sentence, the agent returns a list of changes, and nothing changes until Apply change. Code accepts only known fields with valid values, and lists the rest as "Not changed" with the reason. It does not add or remove items.

## Messages
| When | Message |
|---|---|
| Nothing given | Add a file or paste the RFQ first. |
| Both given | Use the file or the pasted text, not both. |
| Wrong file type | {file} is not a PDF or text file. Upload a PDF or .txt file, or paste the RFQ below. |
| Too large | {file} is {size} MB. The limit is 5 MB. Paste the RFQ below instead. |
| Too long | This RFQ is too long to read ({n} characters, the limit is 200,000). Paste only the RFQ part. |
| Cannot open | This PDF could not be opened. Paste the RFQ below instead. |
| Scan | No text found in {file}. It may be a scanned image. Paste the RFQ below instead. |
| Page without text | Page 3 has no text and was not read. Check it yourself. |
| Claude missing | Claude Code was not found on this computer. Install it and sign in, or fill in the form by hand. |
| Not signed in | Claude Code is not signed in. Run claude auth login in a terminal and try again, or fill in the form by hand. |
| Limit reached | The Claude usage limit is reached. Try again after it resets, or fill in the form by hand. |
| Other AI failure | Reading took too long. / The AI's answer could not be used. / Reading failed. Then: Try once more, or fill in the form by hand. |
| Form opens | Found 3 items and 7 rules. Check them, then save. Or: Found 3 items and 7 rules. 2 need your input. |
| No limit | Not stated in the RFQ. Enter a limit, or choose Do not check. |
| Other unit | The RFQ says "within 3 weeks". Enter the limit in days. |
| Other start point | The RFQ does not count from the PO. Enter a limit, or choose Do not check. |
| Other currency | The RFQ asks for USD. This tool checks INR only. Choose what to do. |
| Quote not found | The AI's quote is not in the RFQ. Check the RFQ and enter it. |
| Change box, nothing found | No change found. Name the item or rule, and what to change. |
| Not saved | Not saved. Your changes are still here. Check that the data folder can be written to, then save again. |
| Old tab | This RFQ was changed in another tab. Reload the page to see the latest version. |
| Saved file broken | Could not be opened. The file was not changed. |
| Saved | Saved. |

For an AI failure the terminal also shows the cause, exit status, versions and seconds. Never the RFQ text.

## Design differences: 1 to 11 approved on 31 December 2026
1. The upload button says "Upload" instead of "Choose file". Streamlit fixes this. Dropping a file still works.
2. If the AI fails: an amber message with a "Fill in by hand" button.
3. A message when the RFQ number is already used.
4. A Remove button for each item.
5. Unit is a box, not plain text.
6. The amber message also appears on Details, Items and Settings, with the reason.
7. A list under the rules, "Also in the RFQ, not checked by this tool", only when there is something in it, such as a warranty term.
8. A closed "Show RFQ text" panel under the fields.
9. The line under the title says how many values need input, and which rules are off.
10. "Adding replies comes in Phase 2." on the Saved page.
11. The other short messages in the table above.

Small ones that came up while building, for the candidate to accept or change:

12. On Items, the columns are 1 to 3 percent wider or narrower, so that "pails" fits in the Unit box.
13. While the change box works, it says "The AI is reading your request."
14. After Save draft, the line under the title says "Saved."
15. An RFQ without a name or number shows "No name yet" and "No number yet" in the side panel.

## Files
```
app.py                    screens only
.streamlit/config.toml    colours, font, no email question, this computer only
agents/rfq_setup.md       model, effort, time limit, version and prompt: edit this to change the agent
agents/rfq_change.md      the same for the change box
src/schema.py             fields, rule table, what blocks a save
src/agent.py              start, check and cancel the AI, name the cause of a failure
src/source_check.py       text from the file, and the source check
src/store.py              save, list, load, duplicate check
samples/                  rfq.txt and rfq.pdf (the RFQ part of the handout only), made-up RFQs
benchmark/rfq.json        the hand-checked answer, same format as a saved RFQ
tests/test_*.py           checks without AI: rules and storage, the AI caller, the screens
tests/check_agent.py      checks that call the AI, run by hand
README.md, requirements.txt
data/rfqs/<id>/           source.txt, rfq.json (created by the app, not in git)
```
Packages, at the tested versions: streamlit 1.69.0, pydantic 2.14.4, pypdf 7.4.2, pytest 9.2.0. Python 3.14.

### Build notes
- Streamlit turns a cleared number box into 0 unless it is created with `value=None`.
- A tab whose label changes needs its saved label updated first.
- Values are forgotten when the buyer leaves a screen, so each RFQ has one working copy. One function makes every change from code. Each item has a permanent id, so removing one does not mix up the others.
- One object owns the AI run. A result is saved only if the run was not cancelled. Cancel, timeout and closing the app stop everything it started.
- Text from outside is always shown as plain text. Files are written through a temporary file, in folders with random names.

## Tests
**Without AI** (`pytest`):
- Accepted: quote across lines, curly quotes, hyphen at a line end; 1 day; 1,00,000 as 100000; GST 0; Do not check with a blank limit; a draft with blanks.
- Refused: quote not in the RFQ; 21 against "210 days"; "1 day" against "21 days"; 3 weeks as 3; quantity 22320; an invented make; a wrong unit; blank limit; limit 0; no items; quantity 0; duplicate number.
- Rule table: every rule with every status.
- Makes not verified: saved, reloaded, still not verified.
- AI runs, with a fake `claude`: each failure message, cancel, cancel at the moment of finishing, timeout, app closed.
- Storage: failed write keeps the old file, broken file does not stop the app, old tab refused, `../../x` as RFQ number.
- Screens: cleared limit stays blank, save opens the right tab, remove the middle item, switch RFQs and return, apply a change.
- Phase 2 fit: every term and item in Apex's reply has a place in `benchmark/rfq.json`.

**With AI** (`python tests/check_agent.py`, about ten calls, some minutes):
- The handout RFQ as text and as PDF matches the benchmark, three times in a row.
- Two made-up RFQs with other layouts. One has 12 items.
- Validity removed: blank, not 30. "Set delivery to 90 days" added: still 21. Two 30-day clauses stay apart. A warranty term is listed.
- At most 10 percent of right values are marked "not verified".

**By eye:** each screen beside its approved picture, and Items with 12 items at 1280 px.

## Build order
1. README start, samples and benchmark. **You check the benchmark against the handout.**
2. Schema, source check and store, with tests, and the Phase 2 fit check.
3. Agent and runner, checked against the benchmark.
4. Screens 1 to 9.
5. Change box.
6. All tests and the screen comparison. Then you test it.

If time runs short, drop in this order: change box, the "not checked by this tool" list, the made-up RFQs. Phase 2 can start from the benchmark at any time.

## Your test, about 10 minutes
Note the minutes, and how many values you had to correct.
1. Click `+`, upload `samples/rfq.pdf`, and compare every value with the handout.
2. Clear Price validity and save. It must refuse and show you where.
3. Enter 30 and save. It opens on Replies.
4. Add the same RFQ again. It must refuse the number.
5. Upload a photo saved as a PDF. It must ask you to paste.
6. Open RFQ config, set "At least 1 of 3 items pass", save, reload, and check that it stayed.
7. Type "delivery over 21 days should only be a note", then apply it.

## Known limits
- If the AI misses an item, only the item count shows it. The buyer must compare it with the RFQ.
- A false limit written inside the RFQ itself can only be caught by the buyer.

## Not in Phase 1
Replies, prices, results and Excel (Phase 2). Reading a scanned RFQ. Deleting an RFQ or draft. Replacing the text of a saved RFQ. Different limits per item. Staged or advance payment terms. Several users. Phone layout.
