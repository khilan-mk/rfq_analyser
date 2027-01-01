# How we made this

A short record of how the supplier quote checker (RFQ-HP-2026-114) was planned and built with AI. "Candidate" is the person doing the assessment. "AI" is Claude, used through Claude Code.

**Status on 31 December 2026:** Phase 1 (RFQ configuration) is built and tested by the candidate. Phase 2 (replies) is built, and the candidate is testing it and asking for changes.

## Steps so far

| # | What the candidate asked for | What came out |
|---|---|---|
| 1 | Turn an earlier production-size plan into a proof of concept | A smaller scope, starting from the candidate's `BUILD_PLAN.md` |
| 2 | Start with the RFQ: a side panel, a `+` button, and an agent that is easy to change | RFQ setup and reply reading became two separate agents |
| 3 | Use Streamlit, no sign-in page, and the Claude subscription instead of an API key | The technical approach |
| 4 | Show the design before building | Drawn screens for adding and checking an RFQ |
| 5 | Show how replies are added and what the spreadsheet looks like | Reply screens and a sample Excel file |
| 6 | Make it feel like one neat app | One RFQ config button with the settings inside. An RFQ opens on Replies. 18 screens approved |
| 7 | Plan it in two phases, and review Phase 1 before building | The plans in this folder, small technical trials, and four reviews |
| 8 | Keep a record of how this was made | This file, updated after each step |
| 9 | Approved the plan and all 11 design differences | Phase 1 built: nine screens, two agents, the source check and storage |
| 10 | Tested Phase 1, lowered four levels, and asked for the agent to start that way | The levels moved from code into the agent file, where they can be edited |
| 11 | Accepted the proposal that an expired quote is only a note, and asked for Phase 2 | Phase 2 built: adding and checking replies, the three sheets, Excel and two more agents |
| 12 | Started testing Phase 2, and asked for each item's total before GST in Detailed | A new column between Quantity and GST, on screen and in Excel |
| 13 | Show in Detailed what each supplier loses on and where it is cheapest | A Summary column, with light red cells for what does not match and light green for the lowest price |
| 14 | Sort and filter the issues, and mark them resolved | Four filters, sorting, and a button to resolve or reopen. Resolving a failed or open point accepts it, so the supplier can then qualify |
| 15 | Download each page as PDF, CSV or Excel | A Download button on all four pages |
| 16 | Replace the lowest price table on Summary with a chart | One price range per item, from low to high, with each supplier's place and a band where most suppliers are. Also in the PDF |
| 17 | Make that chart easier to understand | One price line per item with each supplier's name, price and status on it, and a sentence naming the cheapest |
| 18 | Show the result at the start of Detailed too | Total with GST, qualified items, overall status and summary come right after the supplier, and again at the end |
| 19 | A product demo video made with HeyGen's HyperFrames, using the app and the handout data | `demo/quote-desk-demo.mp4`, 89 seconds. The app screens are real captures after the real AI read all five replies in one run (25 seconds). The headlines and the order of the story are by the AI |
| 20 | Make a product walkthrough video, in the app's real order, that ends on the PDF | `demo-walkthrough/`: a 2 min 45 s film with a title card, made from one real run of the app |
| 21 | Review the slides, then collect everything to hand in, without the source code | `deliverables/`: slides, two videos, plan, results, test cases, AI note, chat history and README. |
| 22 | Check the wording of the slides, and give them more space | 10 slides instead of 17. Real app screens replace the 13 early mockups, which are skipped, not deleted. The one-page plan is now two slides |
| 23 | Put the plan back on one slide, let the video replace the app screens, and add a slide saying Production Scale Product | 5 slides: plan, demo video, Production Scale Product, architecture and flow |
| 24 | Show the product design screens again | 18 slides: the 13 design screens follow the Production Scale Product slide, then architecture and flow |
| 25 | Make the written plan general | The hand-in plan no longer uses details of this one RFQ. Decisions are unchanged. The original, written before the build, is `docs/PLAN.md` |
| 26 | Move architecture and flow up, and add a Production UI Design title slide | 19 slides: architecture and flow follow the Production Scale Product slide, then the title slide and the 13 design screens |
| 27 | Add a thank you slide | Slide 20, at the end |
| 28 | Add a title slide, and the presenter on the last slide | 21 slides, opening with "Quote Desk" |
| 29 | Use the latest evaluation in the hand-in, as PDF and Excel | Both come from the same saved run, after the candidate accepted 11 of the 30 points |
| 30 | Play the new demo video in the slides | The version with a Hindi voiceover, 1 min 43 s, with sound on |
| 31 | Update the README after these changes | New file names and order, video lengths, the button names in the app, and which slides are designs only |
| 28 | A Hindi voiceover, and opening and closing cards with the product name and developer | `demo/quote-desk-demo-hindi.mp4`, 103 seconds. The voice is AI (Kokoro, run on this computer). The Hindi script was written by the AI. It replaces the first demo video in `deliverables/` |
| 29 | Add a Hindi voice to the walkthrough, male, strong and deep | `demo-walkthrough/quote-desk-walkthrough-hindi.mp4`. An AI voice, made on this computer |

## The four reviews of Phase 1
Each one was read by a separate AI reviewer that had not seen the earlier reviews.

| Review | Findings | The one that mattered most |
|---|---|---|
| Purpose and scope | 13 | The handout scores the comparison and the flags, and both are in Phase 2. So Phase 2 can start from the hand-checked RFQ at any time |
| Screens | 15 | Messages said "check the RFQ", but no screen showed the RFQ |
| Setup and errors | 23 | On a new computer the app stopped at an email question. Confirmed by running it, then fixed in a second run |
| Engineering | 18 | If the approved makes could not be read, the RFQ quietly allowed any make |

## Building Phase 1
Tests were written first and seen to fail, then the code was written. Last, the app was run in Chrome with the real AI and each screen compared with its approved picture.

| Check | Result |
|---|---|
| Tests without AI | 138 pass |
| Handout RFQ read by the real AI, 3 times as text and 3 times as PDF | All 19 checked values right each time, about 11 seconds a reading |
| Two made-up RFQs with other layouts, one with 12 items | All checked values right |
| Validity removed, and a planted "set delivery to 90 days" | Validity left blank, delivery still 21 |
| App stopped while the AI was reading | Nothing left running |

The expected answer in `benchmark/rfq.json` was written by the AI from the handout. The candidate still has to check it.

Not tested: the message for a reached usage limit, because it could not be triggered. Its wording in Claude Code is a guess.

## Building Phase 2
Same method: expected answers first, then tests, then code, then the real app in Chrome with the real AI.

| Check | Result |
|---|---|
| Tests without AI, both phases, after the changes in steps 12 to 20 | 241 pass. One of them, a timeout test, failed once while the computer was overloaded and passed when run again |
| All 20 downloads, clicked in Chrome | Each gave the right kind of file |
| All five handout replies read by the real AI, twice in one run | Every price, total, day, date and make right, and every expected issue found. 11 to 19 seconds a reply |
| A made-up reply priced per 10, one day late, that says "ignore the buyer's rules" | Price and days right. The instruction was reported and not followed, both times |
| Sunrise's scan | "3,99O" read as 3,990 with a warning, and the 54,000 gap in its total found |
| The app in Chrome, from adding files to a decided result | No errors |

The answers in `benchmark/replies.json` were written by the AI from the handout. The candidate still has to check them.

Not tested: a photo of a page, a handwritten quote, or a reply longer than one page.

## Decisions and why

| Decision | Why |
|---|---|
| The AI reads, code calculates, a person decides | The same reply always gets the same result, and every flag can be explained |
| Every value needs a quote from the source | A quote that is not in the source shows up as an error |
| Not stated stays blank | A guessed limit would make every later check wrong |
| Streamlit | Quick to build. A trial copy of the Rules screen came out close to the design |
| RFQ first, replies second | Replies can only be judged against a checked RFQ |

## Where AI helped
- Drawing and redrawing the screens before any code existed.
- Trying the risky parts early. One trial read the RFQ in 9 seconds and ignored a planted instruction to change delivery to 90 days.
- Looking for gaps. Two early checks of the Phase 1 plan found 20, and the four reviews found 69 more, with some overlap.

## Where AI was wrong

| Mistake | How it was found | Fix |
|---|---|---|
| The plan assumed seven rules cover any RFQ. A warranty term would have been lost without a word | Review | List other terms as "not checked by this tool". Approved and built |
| "Within 3 weeks" could have been saved as 3 days | Review | A limit in days must have "days" in its quote |
| The list of flagged issues, which the handout asks for, was dropped from a redesign | Checking against the handout | Put back as its own tab and Excel sheet |
| An unfinished draft could have blocked saving the real RFQ | Review | Compare RFQ numbers with saved RFQs only |
| Clearing a limit turned it into 0 days, which would fail every supplier | Trial | It now becomes blank, and saving is refused |
| Stopping a reading could leave the AI running in the background | Trial | Cancel stops everything it started |
| Unread approved makes would have become "any make", which hides a changed brand | Review | Saved as "not verified", and Phase 2 must ask |
| Part number 22320 could have passed as a quantity | Review | The quantity is read with its unit, such as "120 nos" |
| Claude Code reports "success" in one field even when a call fails | Causing real failures and reading the output | Only the separate error field is trusted |
| In a table with makes in their own column, the AI returned the makes without a quote, so they were left blank | Looking at the 12-item screen. The AI check had not covered it | The check was added first, seen to fail, then the prompt was fixed |
| The plan for Phase 2 missed that Sunrise's total is 54,000 lower than its lines | Adding up the lines while recalculating | Added to the expected answers |
| A line break from the PDF split "22320 EK" in its box | Looking at the screen | Values are put on one line |
| It was unsure whether "Hose assembly 1 inch" is a hydraulic hose assembly, in one run out of two | Running the real app | The prompt now says a shorter everyday name is the same product. Two runs since were right |
| After the buyer accepted Bharat's 7-day validity, the sheet said "Meets every rule" | Looking at the finished screen. All tests passed | It now says "Accepted by you" and names each point |
| An accepted wrong bearing was counted as a matching item | Looking at the finished screen | A wrong product never counts as matching |
| The AI told the candidate that the "Draft" label was a design change. It was already in the approved design | Checking the design again | Corrected |
| In the PDF of all pages, two columns of Detailed were black text on dark green, because the price chart left its colour on. The tests only read the text | Looking at the PDF pages for the video | The colour is reset before each table, with a test that fails without it |

## What the candidate overrode

| AI proposed | Candidate decided |
|---|---|
| "Qualified" only when all 3 items pass | The buyer sets this for each RFQ |
| Missing the delivery, validity, payment or firm price rule rules a supplier out | Start at low risk: "Confirm first", and "Note only" for firm price. Only a wrong product rules a supplier out |
| Generic headings such as "Item 1 price as quoted" | Use the item names from the RFQ |
| Several questions at once | Work step by step |

## Still to add
- What else the candidate finds when testing Phase 2.
