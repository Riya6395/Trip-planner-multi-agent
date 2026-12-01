# Trip Planner — Multi-Agent System

A portfolio project showing end-to-end AI agent engineering: a LangGraph team of agents that plans a full trip from one sentence, with MCP tools, A2A, self-correction, guardrails, evals, and cost/latency tracking.

<!-- Later: demo GIF, architecture diagram, eval results table go here -->


See [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) for the full plan.

```
backend/app/agents/      one file per agent
backend/app/tools/       MCP server + mock travel data
backend/app/graph/       LangGraph supervisor graph + state
backend/app/guardrails/  input/output checks
backend/app/api/         FastAPI routes
backend/tests/           pytest
evals/                   eval scenarios + scoring
frontend/                React app
```

## Run

```bash
cp .env.example .env   # add keys later; mock data needs none
docker compose up --build
```

- Frontend: http://localhost:5173
- Backend API docs: http://localhost:8000/docs
- Needs [Ollama](https://ollama.com) running on your machine with `qwen3.5:4b` (`ollama pull qwen3.5:4b`)

## API

| Endpoint | What it does |
|---|---|
| `GET /api/health` | backend + database status |
| `POST /api/parse` | free text → `TripRequest` + follow-up question if something is missing |
| `POST /api/plan` | complete `TripRequest` → full `TripPlan` from the agent graph |

## How it works

```
supervisor ──▶ flight ──┐
           ├─▶ hotel ───┼─▶ itinerary (LLM) ─▶ budget ─▶ critic ─▶ done
           └─▶ weather ─┘                        ▲          │
                                                 └─ revise ◀┘  (flight / hotel / itinerary, max 2 rounds)
```
The critic sends the top problem back to the one agent that owns it; every round is recorded in
`plan.review.history`, and the loop never returns a plan worse than one it already had.
Agents call travel tools only through an MCP server (`backend/app/tools/mcp_server.py`), backed by mock data
for Goa, Tokyo, Paris and Dubai. Every warning in the plan says which agent raised it.

## Backend tests

```bash
cd backend && uv run pytest && uv run ruff check
```
