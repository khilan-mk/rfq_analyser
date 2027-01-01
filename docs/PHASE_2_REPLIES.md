# Phase 2: Replies

Status: built on 31 December 2026. The candidate has not tested it yet.
Design: canvas "Quote checker PoC screens", screens 10 to 18. Upload replies is approved as drawn.

## Result
The buyer adds the supplier replies, checks what was read, and gets the comparison and the list of issues, on screen and as one Excel file.

## Steps
1. **Add replies.** Word, PDF, Excel, image or text. An email and its attachments count as one reply.
2. **Read.** Every file becomes text. A second agent, `agents/reply_reader.md`, returns each value as written, with its quote. It converts nothing.
3. **Check the source.** Same check as Phase 1. Values from a scan wait for the buyer.
4. **Convert, in code.** Price for one item, before GST, delivered.
5. **Apply the rules saved in Phase 1.** An item that fails a "Not qualified" rule is out. An open question shows "Confirm" and does not count.
6. **Show.** Summary, Detailed and Issues. A changed RFQ config recalculates without reading the replies again.

## From the Phase 1 review
- Results are worked out again from the saved RFQ each time they are shown, so they cannot go out of date.
- Approved makes marked "not verified" give "Confirm first", never a pass.
- A rule set to Note only is still shown, such as freight extra.
- A supplier who narrowly fails is shown with the reason, not hidden.

## Sheets
- **Summary:** one row per supplier: matching items, qualified items, status, total before GST, reason, the buyer's comment, edit. Below it, a price range chart per item: every supplier from low to high, and a band where most suppliers are (the closest prices that more than half of them share; needs 3 prices).
- **Detailed:** one row per reply. Each RFQ item has its own columns, headed with the item name. Total with GST, qualified items, overall status and a summary come right after the supplier, and again at the end. The summary says what is wrong and where the supplier is cheapest. Light red cells do not match, light green cells are the lowest price.
- **Issues:** supplier, item, level, what is wrong, the supplier's words, resolved or not. Most urgent first, with filters and sorting.
- **Download:** each page as PDF, CSV or Excel.

## Expected answers for the handout
With the candidate's levels: Delivery, Price validity, Payment, Freight and GST are "Confirm first", Firm price is "Note only", Specification is "Not qualified". All 3 items must pass.

Price for one item, before GST, delivered:

| Supplier | Hose | Bearing | Grease | Total | Status |
|---|---|---|---|---|---|
| Apex | 3,850 | 14,200 | 9,800 | 16,18,000 | Qualified |
| Sunrise | 3,990 | 13,950 | 9,650 | 16,15,800 | Confirm: 5 weeks delivery, scanned price "3,99O", total does not add up |
| Bharat | 4,017 | 14,214 | 9,682 | 16,31,520 | Confirm: valid 7 days, freight extra at about 3%, "Grease lithium EP 2" may not be lithium complex |
| Kalinga | 3,700 | 12,500 | no quote | 9,44,000 for 2 items | Not qualified: no grease. Bearing: confirm that 14,750 includes GST |
| Meridian | 3,600 | 9,900 | 8,700 | 13,50,000 | Not qualified: other bearing and make, grease NLGI 3. Also 100% advance, and price may change |

- Bharat: 1,950 per metre x 2 m, and 1,38,000 per 10, each plus 3% freight.
- Sunrise states a total of 15,61,800, but its lines add up to 16,15,800. The difference of 54,000 must be flagged.
- Sunrise is 2,200 cheaper than Apex. While its questions are open, the tool shows both and names no winner.
- With the earlier strict levels, Sunrise and Bharat were out, and only Apex was left.

## Decisions
1. **A quote that has expired by the day of evaluation** is a note, "ask for an extension". The status does not change. Decided by the candidate on 31 December 2026. On that day only Meridian's quote is still valid (until 13 January 2027). Apex's ended on 27 December.
2. Firm price when a supplier does not mention it: one note for each supplier, following that rule's level.
3. A reply that cannot be read: it stays in the list as "Could not be read", with the reason, and the buyer can try again or paste the text. It is never left out silently.
4. A specification the supplier does not mention is a note when they state another part of it, and a question when they state none.
5. The buyer can accept an open point or a failure. The supplier can then qualify, but the reason says "Accepted by you" and names the point. A wrong product still does not count as matching.
6. No rank and no lowest price while a cheaper offer has an open question. The sheet says who to ask.

## Then finish the hand-in
A saved example, so an assessor without a Claude login can see a result. README, the half-page note on where AI helped and was wrong, and the chat history.

## Later, if useful
Start a new RFQ from the settings of an earlier one.
