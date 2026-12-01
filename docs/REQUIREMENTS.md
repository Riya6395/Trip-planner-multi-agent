# Trip Planner — Multi-Agent System: Requirements

## 0. The real goal

This is a **portfolio project for AI Engineer (AI agents) roles**. Trip planning is only the stage.
What we are really building is **proof that I can design, build, test, measure and ship a multi-agent system**.

So every decision follows one rule:

> **If a feature doesn't show an agent-engineering skill a hiring manager cares about, we skip it or keep it minimal.**

Two consequences:
- **Spend the effort on the agent side:** orchestration, tools, evals, guardrails, observability, failure handling.
- **Keep the rest thin:** the UI only needs to be good enough for a demo video; travel data can come from free/test APIs or mocks. No payments, no real bookings, no auth system.

---

## 1. Skills this project must prove (and how)

Each row is a skill → the feature that shows it → the **evidence** a reviewer can see in under 2 minutes.

| # | Skill to prove | Feature in the project | Evidence (README / demo) |
|---|---|---|---|
| 1 | Multi-agent orchestration | LangGraph supervisor + 6 specialist agents, parallel branches, shared typed state | Architecture diagram + graph image |
| 2 | **Why multi-agent at all** (design judgement) | Same tasks run by a **single-agent baseline** vs the multi-agent graph | Table: quality / cost / latency of both — honest result either way |
| 3 | Tool design & MCP | Each external API wrapped as an MCP server with clear schemas | `tools/` code + MCP Inspector screenshot |
| 4 | Agent-to-agent (A2A) | Weather agent runs as a separate A2A service | Two services in docker-compose, trace across them |
| 5 | Structured output & reliability | Pydantic outputs, validation, retries, timeouts, partial results when one agent fails | Failure-injection test: "hotel API down → plan still returned with warning" |
| 6 | Self-correction loop | Critic agent rejects bad plans → routes back to the agent at fault (max 2 retries) | Trace showing a fix after critique; % of plans fixed by the loop |
| 7 | Human-in-the-loop | LangGraph interrupt: user approves flights/hotel before itinerary | Demo video moment |
| 8 | Guardrails / grounding | Every price and place must come from a tool result; input filter for off-topic/unsafe requests | Eval metric: hallucinated items = 0 |
| 9 | Memory | Session checkpoints + long-term user preferences (Qdrant) | Second trip reuses "vegetarian, window seat" without asking |
| 10 | **Evals** (the strongest signal) | 30+ scenario eval set, rule checks + LLM-judge, run in CI | Results table in README; score trend across versions |
| 11 | Observability & cost | Langfuse traces, tokens / $ / latency per plan and per agent | Trace screenshot + "avg $0.0X and Ys per plan" |
| 12 | Model routing / cost control | Small model for parsing & simple agents, bigger model for planning/critic; caching | Cost before vs after |
| 13 | Production engineering | FastAPI streaming, Docker, CI with tests + evals, typed code | Green CI badge, one-command `docker compose up` |

Rows **2, 6, 10, 11** are what make this stand out from tutorial projects — most portfolio agents have no numbers. We will.

## 2. Agents

| Agent | Job | Tools |
|---|---|---|
| **Parser** (front of Supervisor) | Free text → `TripRequest`, one follow-up question if info is missing | LLM |
| **Supervisor** | Checks the destination is supported, splits budget (40% flights / 35% hotel / 25% daily), fans out | `get_city_info` (MCP) |
| **Flight** | Outbound + return: fewest stops, then cheapest, within flight budget | `search_flights` (MCP) → Amadeus later |
| **Hotel** | Best-rated hotel within hotel budget; rooms = ⌈travellers/2⌉ | `search_hotels` (MCP) → Amadeus later |
| **Weather** (A2A service later) | Daily forecast; flags rainy days | `get_weather` (MCP) → OpenWeather later |
| **Itinerary** | LLM arranges real places into days; code drops invented places, falls back to rules if the LLM fails | `search_places` (MCP) + LLM |
| **Budget** | Totals flights, hotel, activities, food; says what to cut if over | none (uses supervisor's city info) |
| **Critic** | Checks missing flights/hotel, over budget, outdoor-on-rain, empty days. Sends the top problem back to the one agent that owns it, with feedback and a tightened budget for that part. Max 2 rounds; keeps the best version if a revision made things worse | none (rules) |

Design rule: **LLM only where judgement is needed** (parsing, itinerary). Picking the cheapest/best option is plain code — cheaper, faster, testable.
| **Critic** | Checks dates, budget, grounding, clashes; sends work back | other agents' outputs |

## 3. Functional requirements (kept small on purpose)

- **FR1** Free text → structured `TripRequest`; ask one follow-up when something required is missing.
- **FR2** Flight, Hotel, Weather run in parallel → Itinerary → Budget → Critic.
- **FR3** Critic/Budget failure loops back to the agent at fault (max 2 retries).
- **FR4** Human approval step before the itinerary.
- **FR5** Output: structured JSON plan + readable summary, every item with its source.
- **FR6** Live streaming of agent progress to the UI.
- **FR7** Long-term preference memory.
- **Out of scope** (shows no new agent skill): editing plans in chat, real bookings, payments, user accounts.

## 4. Tech stack

- LangGraph, LangChain, MCP (Python SDK), A2A
- Claude (`claude-sonnet-5-5` for planning/critic, `claude-haiku-5-5` for parsing and simple agents); switchable to OpenAI / Ollama
- FastAPI (SSE streaming), Pydantic
- SQLite/Postgres checkpointer, Qdrant for memory
- Langfuse for tracing and eval scores
- pytest; GitHub Actions
- React — **minimal**: chat box, live agent timeline, itinerary cards
- Docker + docker-compose

## 5. Evals & testing (treat as a first-class feature)

- Unit tests per agent with mocked tools.
- Full graph test with all tools mocked (fast, runs in CI).
- Failure-injection tests (tool timeout, bad JSON, empty results).
- `evals/`: 30+ scenarios (easy, tight budget, missing info, impossible request, unsafe/off-topic).
  - Rule checks: budget met, dates valid, every item grounded in a tool result.
  - LLM-judge: plan quality, preference match.
  - Report: pass rate, hallucination rate, avg cost, avg latency — **single-agent vs multi-agent**.

## 6. Showcase deliverables (what recruiters actually see)

1. **README** that opens with: 1-line pitch, demo GIF, architecture diagram, results table.
2. **2-minute demo video** (request → agents streaming → human approval → final plan → Langfuse trace).
3. **`docs/DESIGN.md`**: key decisions and trade-offs (why supervisor pattern, why MCP, why A2A for weather, what failed and what I changed).
4. **Eval results table** with real numbers.
5. **Live demo link** (Render/Railway) — optional, nice to have.
6. **LinkedIn post / short blog**: "single-agent vs multi-agent: what I measured".
7. Resume bullet + interview talking points (below).

## 7. Build order (each step ends in something demo-able)

1. `TripRequest` parser + supervisor graph with mocked agents + graph test.
2. Eval harness early (so every next step shows a number going up).
3. Real tools as MCP servers: Weather → Flights → Hotels → Places.
4. Budget + Critic + retry loop; failure handling.
5. Single-agent baseline + comparison run.
6. FastAPI streaming + minimal React UI + human-in-the-loop.
7. Memory, guardrails, model routing, caching.
8. Weather as A2A service, Docker, CI, Langfuse.
9. README, diagram, demo video, DESIGN.md, deploy.

## 8. API keys

Anthropic (or OpenAI), Amadeus (free test tier), OpenWeather, Google Maps/Places, Langfuse. All free tiers.

---

## Resume bullet (fill numbers once built)

**Multi-Agent Trip Planner** — Designed a LangGraph supervisor system of 7 agents that turns a free-text
request into a validated, budget-aware travel plan; tools exposed as MCP servers and a weather agent over A2A;
critic-driven self-correction, human-in-the-loop approval and Qdrant preference memory. Built a 30+ scenario
eval suite in CI showing **X% plan validity, 0 hallucinated items, $Y and Zs per plan**, and benchmarked
against a single-agent baseline (**+N% quality**). Traced with Langfuse; FastAPI + React, Dockerised.

## Interview talking points this project gives you

- When multi-agent is worth it vs one agent with tools — with my own numbers.
- How I stop agents from inventing facts (grounding rule + eval metric).
- How the system behaves when a tool fails.
- How I measured and cut cost per run.
- MCP vs plain function tools; when A2A makes sense.
