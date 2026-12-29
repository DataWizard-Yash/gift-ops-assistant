# Design decisions

Each entry gives the choice, the reason, what it costs, and what would change it.

## 1. A plain Python loop, no agent framework

- **Why:** there is one loop and five tools. Every step can be read, logged and tested directly.
- **Cost:** retries, context trimming and tool-call parsing are our own code to maintain.
- **Revisit when:** several agents have to work together, or runs must pause and resume.

## 2. The model chooses, code calculates

- **Why:** a 3B model picks tools well enough but miscounts hours and adds badly. Totals, averages and SOP limits are computed in `data.py`, `tools.py` and `sop_checks.py`. The model only sees a short summary.
- **Cost:** SOP limits exist twice, in the SOP text and in Python. Editing one does not update the other.
- **Revisit when:** SOPs change often. The limits should then move to a data file that both sides read.

## 3. Every answer is checked before it is returned

- **Why:** a wrong number that sounds right is the worst failure for an operator. Numbers, dates, times and IDs must appear in a tool result. After one failed rewrite, the operator gets the tool's own text.
- **Cost:** some answers are blunt tool text. The check proves that a value exists, not that it is attached to the right building.
- **Revisit when:** there is a larger test set to measure a stricter check against.

## 4. Code decides whether a work order is allowed

- **Why:** creating an order is the only action with a side effect, so a prompt is not enough protection. `wants_work_order()` reads the operator's own message. Priority, team and evidence come from the SOP check. There is no delete tool at all.
- **Cost:** it uses English phrases, so unusual wording can be missed. Missing a request is safer than creating an unwanted order.
- **Revisit when:** there is a user interface. An explicit confirm button would be better.

## 5. SQLite for work orders and sessions

- **Why:** one API process and little data. It survives restarts and needs no extra service. A unique constraint stops duplicate orders for the same incident, even if two requests arrive together.
- **Cost:** it does not suit several API instances. The per-session lock is also held in memory, so it covers one process only.
- **Revisit when:** a second API instance is needed. Then use PostgreSQL.

## 6. Keyword search for SOPs, no vector database

- **Why:** there are four short documents, and tests cover the search for each one.
- **Cost:** it depends on shared words, so unusual phrasing may find nothing.
- **Revisit when:** there are dozens of SOPs.

## 7. No fuzzy matching of building names

- **Why:** data for the wrong building is worse than an error. During testing the model was asked about "Tower 9" and looked up Tower 1, so code now blocks that swap.
- **Cost:** a typo gets an error with the list of valid buildings.
