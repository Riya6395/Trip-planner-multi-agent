# Trip Planner — Multi-Agent System

A portfolio project showing end-to-end AI agent engineering: a LangGraph team of agents that plans a full trip from one sentence, with MCP tools, A2A, self-correction, guardrails, evals, and cost/latency tracking.

<!-- Later: demo GIF, architecture diagram, eval results table go here -->


See [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) for the full plan.

```
backend/app/agents/      one file per agent
backend/app/tools/       MCP servers wrapping external APIs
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
- Backend: http://localhost:8000/api/health (docs at /docs)

## Backend tests

```bash
cd backend && uv run pytest && uv run ruff check
```
