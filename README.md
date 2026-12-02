# Trip Planner — Multi-Agent System

Type one sentence — *"Bhimtal from Kashipur, 10 to 12 April, 2 people, 20k, lakes and nature"* — and a team of AI
agents plans the trip: how to get there (flights, or bus / shared taxi / cab for short hops), a hotel, a
weather-aware day-by-day itinerary and a budget. A critic agent checks the result and sends problems back to the
agent that owns them. You approve the travel and hotel, edit the plan by chat or by button, and download it as a PDF.

A portfolio project for AI Engineer roles: it shows **multi-agent orchestration, MCP tools, A2A, human-in-the-loop,
self-correction, guardrails, evals and observability** in one working app.

## Results (45-scenario eval, local `qwen3.5:4b`)

| Metric | v1 (30 scenarios) | **v2 (45 scenarios)** |
|---|---|---|
| Scenarios fully passed | 23/30 (77%) | **41/45 (91%)** — 27/30 on the original set |
| Request understood correctly | 27/30 | 38/39 |
| Plans within budget when possible | 10/10 | 10/10 |
| Places/hotels invented by the model that reached the user | 0 | **0** (74 caught by grounding) |
| No outdoor plans on rainy days | 83% | 90% |
| Multi-turn conversations · departure city · chat edits | – | 5/5 understood · 4/4 · 6/6 |
| LLM judge, overall (1–5) | 2.78 | 2.94 |
| Avg latency per request | 13.0 s | 10.2 s |

Full reports: [`backend/evals/results/`](backend/evals/results/). Each failure the eval found became a fix
(date ranges, "3 lakh", rain handling, origin parsing) — see [docs/DESIGN.md](docs/DESIGN.md).

## Architecture

```mermaid
flowchart LR
    UI[React chat + planner] -- SSE --> API[FastAPI]
    API --> P[Parser agent<br/>fast model]
    API --> G

    subgraph G[LangGraph plan graph]
        S[Supervisor] --> F[Transport agent]
        S --> H[Hotel agent]
        S --> W[Weather agent]
        F & H & W --> A{{Approval<br/>human in the loop}}
        A --> I[Itinerary agent<br/>LLM + grounding]
        I --> B[Budget agent]
        B --> C[Critic]
        C -- "revise one agent<br/>(max 2 rounds)" --> F & H & I
    end

    F & H & I & S --> MCP[(MCP tool server<br/>mock travel data)]
    W -- A2A --> WA[Weather agent service]
    G --> PG[(Postgres<br/>checkpoints · preferences)]
    G -.-> LF[Langfuse traces]
```

- **Parser** turns chat into a structured trip request and asks one follow-up question for anything missing; planning
  starts automatically once everything is known.
- **Supervisor** checks the destination and splits the budget; **transport, hotel and weather agents run in parallel**.
- **Approval** pauses the graph (LangGraph interrupt, saved in Postgres) so you can pick other travel options or hotel.
- **Itinerary** is the only planning step that uses the LLM; code drops any place the model invents and swaps outdoor
  plans on rainy days. **Budget** totals everything. **Critic** finds the top problem and sends it to the one agent
  that owns it, keeps the best version if a revision gets worse, and explains in one line what it could not fix.
- All travel data goes through an **MCP server**; the weather agent also runs as a separate **A2A** service.

## Features

- Chat → plan in one go; multi-turn follow-ups ("10 jun 2027" → "5 days") and departure city ("from Kashipur")
- Destinations: Goa, Tokyo, Paris, Dubai and 12 Uttarakhand towns (Bhimtal, Nainital, Rishikesh, Mussoorie, …)
- Road travel for short trips (bus / shared taxi / cab with distance and time), flights for long ones, airport transfers
- Choose travel and hotel at approval; edit the plan by chat ("add Fort Aguada on day 2") or + Add / ×
- Map with day-numbered pins, Google Maps turn-by-turn link per day, one-click PDF download
- Guardrails (prompt injection, card numbers, off-topic, nothing un-sourced in the plan), preference memory
- Per-agent tracking in the terminal: `✓ ok`, `⚠ warning`, `✗ FAILED` with the reason
- Token / cost / latency on every plan; Langfuse tracing when keys are set; Claude or local Ollama models

## Run

```bash
cp .env.example .env          # mock data needs no keys
ollama pull qwen3.5:4b        # local model (or set LLM_PROVIDER=anthropic + ANTHROPIC_API_KEY)
docker compose up --build
```

- App: http://localhost:5173 · API docs: http://localhost:8000/docs
- Watch the agents: `docker compose logs -f backend | grep trip.agents`
- Optional in `.env`: `GOOGLE_MAPS_API_KEY` (map), `LANGFUSE_*` (traces), `DATA_SOURCE=real` + `OPENWEATHER_API_KEY`
  (live weather and Wikipedia places)

## Tests and evals

```bash
cd backend && uv run pytest && uv run ruff check     # 431 tests, no model or network needed
cd frontend && npm test && npm run lint              # 81 tests
cd backend && uv run python -m evals.run --judge     # real-model eval, writes evals/results/
uv run python -m evals.run --system single           # same scenarios, single-agent baseline
```

Every module ships with at least 4 tests (normal path, edge cases, invalid input, failures) — see [CLAUDE.md](CLAUDE.md).

## Project layout

```
backend/app/agents/       parser, supervisor, transport, hotel, weather, itinerary, budget, critic, editor, approval
backend/app/graph/        LangGraph graph, shared state, per-agent tracking
backend/app/tools/        MCP server, mock data (16 destinations), live-data adapters
backend/app/a2a_services/ weather agent as an A2A service
backend/app/guardrails/   input and output checks
backend/app/api/          streaming trip API (SSE + approval)
backend/evals/            scenarios, checks, LLM judge, runner, comparison
frontend/src/             React + Vite + Tailwind UI
docs/                     requirements and design notes
```

## Tech

Python 3.12 · FastAPI · LangGraph · LangChain · MCP · A2A · Pydantic · Postgres · Ollama / Claude · Langfuse ·
fpdf2 · React · Vite · TypeScript · Tailwind · Google Maps JS · Docker Compose · GitHub Actions · pytest · Vitest
