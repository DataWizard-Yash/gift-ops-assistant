# Brief (condensed from the Invyte page)
1. Local open-weight model, 4B parameters or fewer, CPU, 16 GB RAM. Explain the choice.
2. Agent loop: model picks tools, sees results, answers. Max steps. Handle malformed calls, unknown tools, wrong arguments, loops.
3. Tools: building lookup, sensor query, SOP search, create work order. Return only what the model needs.
4. Grounded: every number from a tool result. Say so when data does not exist.
5. Sessions by session_id. Stay within the context window. Explain the strategy.
6. Work orders survive an API restart. Create only when the user asks.
7. POST /chat {session_id, message} -> answer + tool calls with arguments. GET /work-orders. GET /health (is the model loaded).
8. `docker compose up` starts API + model server and pulls the model if needed. Document exact commands.
9. A few automated tests for tools and API. Mocked model is fine.
Rules: AI assistants allowed, README must say how they were used. Will be asked to explain and change code live. Stop at 4 hours.

## Hand in
- Source, Dockerfile, docker-compose.yml
- README.md: how to run, architecture, model choice, context strategy, limitations, what next with another day, AI use
- transcript.md: request and response for all 10 queries (3, 4, 5 share a session)
- Time log
- Invyte requires BOTH: code repo, and a demo with screen share
- Brief also says: send repo link or zip to careers@iairo.ai
- Optional: AI session log, work samples
