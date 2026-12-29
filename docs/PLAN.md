# Plan: 4 hours

## Design
FastAPI + plain Python loop + Ollama + SQLite. No agent framework, no vector DB (4 short SOPs: keyword search is enough and easy to defend).

Tools:
- get_building(query): id or name; no match returns the valid list
- query_readings(building, metric, start, end, stat): total/mean/min/max/latest with timestamps; never raw rows; out-of-range returns coverage
- compare_buildings(metric, start, end, stat): ranked, for "which building"
- check_sop(rule, building?): Python evaluates thresholds and consecutive hours
- search_sops(query): matching SOP sections with id
- create_work_order(building, sop_id, summary): code derives priority, team and evidence

Loop: max 6 steps, temperature 0, validate arguments with Pydantic, return short corrective errors, stop repeated identical calls, fallback answer at the limit.
Grounding: extract numbers from the answer and check against this session's tool results. One retry, then a safe answer built from the tool results.
Work orders: create tool works only when the current user message asks for one; idempotent per building/SOP/incident.
Context: system prompt + compact session facts (building, incident, SOP) + recent turns under a token budget; old tool results dropped first; num_ctx 8192.

## Phases
0:00-0:20  Repo, compose, model pull, one tool-calling smoke test
0:20-1:10  Data layer, tools, tool tests against docs/EXPECTED.md
1:10-2:00  Agent loop, failure handling, grounding check
2:00-2:30  API, SQLite sessions and work orders, health, restart test
2:30-3:10  Run the 10 queries, fix general causes, rerun with rephrased versions
3:10-3:35  Clean docker test, final transcript.md
3:35-4:00  README, time log, push. STOP.
After: record the demo, hand in on Invyte, email careers@iairo.ai

## If late, cut in this order
rephrased-query runs, compare_buildings (fold into query_readings), prompt polish. Never cut: docker, grounding, work-order gate, transcript, README.

## Risks
- CPU speed: short prompt and schemas, small tool results. Measure in phase 0.
- Weak tool choice by the 3B model: improve descriptions first, then reduce the number of tools.
