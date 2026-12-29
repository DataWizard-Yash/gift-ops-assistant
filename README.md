# GIFT City Ops Assistant

[![CI](https://github.com/DataWizard-Yash/gift-ops-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/DataWizard-Yash/gift-ops-assistant/actions/workflows/ci.yml)

A chat API for facility operators. A 3.4B model running on your own machine picks tools, reads the results and answers. Python does the arithmetic, applies the SOP limits and checks every answer before it is returned.

## Run it

You need Docker with Compose v2 and about 6 GB of free memory. The first start downloads a 2.1 GB model.

```bash
docker compose up --build
```

Wait until this reports `"model_loaded": true`:

```bash
curl localhost:8000/health
```

Ask questions:

```bash
curl -s localhost:8000/chat -H 'Content-Type: application/json' \
  -d '{"session_id": "a1", "message": "Was anything wrong with the chilled water at the data centre this week?"}'
curl -s localhost:8000/work-orders
```

Run the tests (the model is mocked):

```bash
docker compose exec api python -m pytest -q -p no:cacheprovider
```

`./run_all.sh` does everything: start, tests, the 10 sample queries into `transcript.md`, then an API restart to show that work orders survive. It first clears this project's stored work orders and sessions.

## Development

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
mypy
pytest --cov
```

CI runs the same checks on every push to `main`, then builds the image and runs the tests inside it. The tests need no model: 94 tests, 96% coverage including branches. They cover each SOP rule at its limits, model mistakes seen in real runs, and API restarts.

## Architecture

```
POST /chat -> agent loop -> Ollama (granite4.1:3b)
                 |  model asks for a tool
                 v
              tools.py -> readings, SOP checks, SOP search, work orders (SQLite)
                 |  short result goes back to the model
                 v
              answer checks -> operator
```

| File | Job |
|---|---|
| `app/agent.py` | The loop, context building, work-order permission |
| `app/tools.py` | Five tools, their schemas and argument checks |
| `app/sop_checks.py` | The four SOP rules in Python |
| `app/data.py` | Loads the files, matches buildings, handles dates |
| `app/grounding.py` | Checks numbers, dates, times and IDs in answers |
| `app/store.py` | SQLite for work orders and sessions |
| `app/llm.py` | Ollama client, recovery of tool calls written as text |

There is no agent framework. The loop is about 85 lines and easy to follow in a debugger. The reasons and costs behind each main choice are in [docs/DECISIONS.md](docs/DECISIONS.md).

**The loop.** Each step sends the conversation and tool schemas to the model. If it asks for tools, they run and the results go back. If it answers, the answer is checked. It stops after 6 model calls.

| Small-model failure | What happens |
|---|---|
| Tool call is broken JSON | The model is told and tries again |
| Tool call written as plain text | It is parsed and run |
| Unknown tool or wrong arguments | A short error names the valid options |
| Asks about a building that does not exist, then looks up a different one | Blocked. The tool returns "no building" and the valid list |
| Names a tool as text instead of calling it, when a work order was requested | Asked again for the arguments only, with output limited to the tool's JSON schema |
| Correct value written with special hyphens, spaces or subscripts | Converted to plain characters before checking |
| Same call repeated | Not run again. Two repeats end the loop |
| Answers without using a tool | Challenged once |
| Says a work order was raised when it was not | Rejected |
| Value not found in any tool result | One rewrite, then the tool's own text is returned |

The `guard` field in each response shows which of these outcomes applied: `passed`, `corrected` or `fallback`.

**Tools.** `get_building`, `query_readings`, `check_sop`, `search_sops`, `create_work_order`. They return a short summary and never raw rows. `check_sop` exists because "above 9 °C for how many consecutive hours" is a counting problem that a 3B model gets wrong.

**Work orders.** Two conditions must hold: the model calls the tool, and code finds a request in the operator's own message. Code also sets the priority, team and evidence from the SOP check. The same incident never gets two orders. No tool can delete one.

## Model choice

`granite4.1:3b`: 3.4B parameters (as `ollama show` reports), 4-bit quantised, Apache 2.0, a 2.1 GB download, and built-in tool calling. It leaves plenty of room on a 16 GB laptop.

I ruled out `qwen3.5:4b`, a common choice at this size, because its Ollama page lists 4.21B parameters, over the 4B limit.

To try another model: `MODEL=<ollama tag> docker compose up`.

## Context strategy

The window is 8,192 tokens, with 400 kept for the reply. Each request contains:

1. The system prompt and tool schemas. These never change, so Ollama can reuse its prompt cache.
2. The last 4 turns, as text only.
3. The last 4 distinct tool summaries from the session. This is how "What does the SOP say?" and "Raise the work order" keep the right building and incident.
4. The new message.

If that is over budget, the oldest turn is dropped first, then the oldest fact. A third of the window is kept free for new tool results, and older results are shortened if a long loop fills it. Token counts are estimated on the high side, at 3 characters per token. Full history stays in SQLite.

## Data notes

- **Data centre water.** Its flow is about 1.6 kl/h day and night, so the written SOP-W01 rule fires on all 7 nights. The SOP excludes only residential buildings. The assistant reports it with a caution to verify, because flow that never changes looks like cooling water and not a new leak. The SOP probably needs a data-centre exception.
- **After-hours energy.** The daytime average uses weekday hours from 08:00 to 20:00 across the whole week. Runs of hours can cross midnight.
- **Hours.** Each reading counts as one hour. "14:00 to 17:00" means four readings, the last one at 17:00.

## Results

Measured on 30 December 2026 on a laptop with an AMD Ryzen 7 4800H and 16 GB RAM, CPU only, Ollama 0.40.26 (Docker in WSL, which had 7.5 GB).

| | |
|---|---|
| Sample queries with the right facts | 10 of 10, all in the model's own words (`transcript.md`) |
| Weak wording among those | Query 3 says the incident required activating the standby chiller. The SOP says to start it only if the duty chiller has tripped. Query 4 says to log the peak "for at least 4 hours". The SOP asks for the peak and the hours above 9.0 °C |
| Time per answer | 4.2 to 46.5 seconds, 18.6 on average |
| Memory | 3.0 GB for the model server, 44 MB for the API |
| Work orders | 1 created, still there after an API restart |

The quick check in `scripts/run_samples.py` only looks for key words, so the answers were also read against the expected facts in `docs/EXPECTED.md`.

**What the first runs showed.** The first real run returned raw tool text for 8 of the 10 queries. I suspected empty replies. Logging the raw replies showed usable answers (two had factual slips, since fixed), but Granite writes `GIFT-D1` with a non-breaking hyphen and `Tower 2` with a narrow space, so the answer check rejected them. Both are now converted first.

**Questions outside the sample list.** I also asked 14 other questions, on an earlier build, before the last fixes (subscript digits and the strict step limit). They found the building swap described above: asked about "Tower 9", the model reported Tower 1's average as Tower 9's. They also showed the answer check working: asked for a manager's phone number, the model made one up twice and both were blocked. Remaining weak answers are listed below.

## Known limitations

- The answer check confirms that a value exists in the tool results. It cannot tell whether the value is attached to the right building, or whether a sentence without numbers is true.
- Wording can still be looser than the SOP. Seen in testing: "confirmed" leak where the SOP says suspected, "the system continues to monitor" when nothing does, and advice for PM2.5 above 150 given for readings above 100.
- When a question cannot be answered from the data, such as a phone number, the reply is the nearest tool text and does not say plainly that the information is missing.
- Results vary slightly between runs, even at temperature 0.
- Numbers written as words ("four hours") are not checked.
- SOP limits are written in Python. Editing an SOP file changes what search returns but not what `check_sop` applies.
- `check_sop` always covers the whole week, not a chosen day.
- A work order needs an SOP incident behind it. Operators cannot raise a general one.
- Work-order permission uses English phrases, so unusual wording may be missed.
- There is no login. The API listens on localhost only.

## With another day

- Build a set of about 50 rephrased questions and compare two or three models on it.
- Check that each number belongs to the building it is attached to.
- Keep SOP limits in a data file that both search and checks read.
- Stream answers, so waiting on a CPU feels shorter.

## How I used AI assistants

I used Claude (Claude Code) for this project. It analysed the starter data, proposed the design, and wrote most of the code, tests and this README. It also ran the service on my laptop, tested it against the real model and fixed the problems it found. I set the direction, made the decisions and reviewed the result.

## Time log

| Time | Work |
|---|---|
| 1 h to 1 h 15 min | Planning and understanding the requirements |
| About 58 min | Building, including downloads and iterations |
| 1 h | Reviewing and testing the code Claude generated |
| 30 min | Creating the demo |
| **About 3.5 to 3.75 h** | **Total** |
