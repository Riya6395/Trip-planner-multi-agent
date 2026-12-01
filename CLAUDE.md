# Trip Planner Multi-Agent — project rules

Portfolio project for AI Engineer roles. Plan and scope: `docs/REQUIREMENTS.md`.

## Testing rule (mandatory)

- Every new module or new feature ships with **at least 4 test cases** for that module, in the same change.
- The 4+ tests must cover different aspects, not copies of one case. Aim for:
  1. the normal (happy) path,
  2. edge cases / boundaries (empty, min/max, defaults),
  3. invalid input or validation errors,
  4. failure handling (dependency down, bad LLM output, timeouts).
- One test file per module: `backend/tests/test_<module>.py` (frontend: `<Component>.test.tsx`).
- LLM calls are never made in unit tests — use `tests/fakes.py::FakeLLM`. Real-model checks belong in `evals/`.
- A phase is not done until `uv run pytest` and `uv run ruff check` pass.

## Commands

- Backend tests: `cd backend && uv run pytest && uv run ruff check`
- Run everything: `docker compose up --build` (frontend :5173, backend :8000, Ollama on the host)
